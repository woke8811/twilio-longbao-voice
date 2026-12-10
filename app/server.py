"""FastAPI server: TwiML webhook + Twilio ConversationRelay WebSocket.

Endpoints:
- ``GET /health`` — liveness check.
- ``POST /voice`` — Twilio incoming-call webhook, returns TwiML that hands
  the call to ConversationRelay (``wss://.../ws``).
- ``GET /bookings`` / ``GET /bookings/{code}`` — read-only view of the
  booking store, so a demo can show a booking actually landed.
- ``WebSocket /ws`` — the ConversationRelay session. One connection = one
  call = one :class:`CallSession`.

ConversationRelay protocol (Twilio docs, "Getting and sending WebSocket
messages"):
- Incoming: ``setup`` (callSid/from/to/customParameters),
  ``prompt`` (voicePrompt/lang/last), ``dtmf`` (digit),
  ``interrupt`` (utteranceUntilInterrupt), ``info``, ``error``.
- Outgoing: ``text`` (token/last/interruptible), ``language``
  (ttsLanguage/transcriptionLanguage), ``end`` (handoffData).
- The WebSocket must be ``wss://`` (TLS); plain ``ws://`` is rejected.
- Always finish a turn with a ``text`` message with ``last: true`` and an
  empty token, or Twilio waits in silence.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date as _date

from fastapi import FastAPI
from fastapi import Request
from fastapi import WebSocket
from fastapi import WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.responses import Response

from .agent import BookingAgent
from .agent import CallSession
from .bookings import BookingStore
from .config import Settings
from .llm import build_llm
from .twiml import build_twiml

logger = logging.getLogger("longbao")


def split_text_tokens(text: str, max_len: int = 120) -> list[str]:
    """Split a reply into TTS-friendly chunks (sentences, then clauses)."""
    if not text:
        return []
    pieces = re.split(r"(?<=[。！？!?])", text)
    tokens: list[str] = []
    for piece in pieces:
        piece = piece.strip()
        if not piece:
            continue
        while len(piece) > max_len:
            cut = max(
                piece.rfind(sep, 0, max_len)
                for sep in ("，", "、", "；", ";", ",", " ")
            )
            if cut <= 0:
                cut = max_len
            tokens.append(piece[: cut + 1].strip())
            piece = piece[cut + 1 :].strip()
        if piece:
            tokens.append(piece)
    return tokens


class RelaySession:
    """One ConversationRelay call, driven by JSON messages.

    ``send`` is an async callable taking one dict; the FastAPI WebSocket
    handler passes ``ws.send_json``, while tests pass a recording stub.
    """

    def __init__(self, agent: BookingAgent, send):
        self.agent = agent
        self.send = send
        self.session = CallSession()
        self.current_task: asyncio.Task | None = None

    async def handle_message(self, message: dict) -> None:
        msg_type = message.get("type")
        if msg_type == "setup":
            self.session.call_sid = message.get("callSid", "")
            self.session.from_number = message.get("from", "")
            self.session.to_number = message.get("to", "")
            logger.info(
                "call setup sid=%s from=%s to=%s",
                self.session.call_sid,
                self.session.from_number,
                self.session.to_number,
            )
        elif msg_type == "prompt":
            if not message.get("last"):
                return  # partial transcript; wait for the final one
            text = (message.get("voicePrompt") or "").strip()
            if not text:
                return
            if self.current_task and not self.current_task.done():
                self.current_task.cancel()
            self.current_task = asyncio.create_task(self._run_turn(text))
        elif msg_type == "interrupt":
            if self.current_task and not self.current_task.done():
                self.current_task.cancel()
                self.current_task = None
            self.session.last_interrupt_utterance = message.get(
                "utteranceUntilInterrupt", ""
            )
            logger.info(
                "caller interrupted: %r",
                self.session.last_interrupt_utterance,
            )
        elif msg_type == "dtmf":
            logger.info("dtmf digit=%s", message.get("digit"))
        elif msg_type == "info":
            logger.debug("relay info: %s", message)
        elif msg_type == "error":
            logger.warning("relay error: %s", message.get("description"))
        else:
            logger.debug("unknown relay message: %s", message)

    async def _run_turn(self, text: str) -> None:
        try:
            result = await asyncio.to_thread(
                self.agent.handle_turn, self.session, text
            )
        except asyncio.CancelledError:
            return  # caller barged in; drop this turn
        except Exception:
            logger.exception("agent turn failed")
            result = {
                "reply": (
                    "不好意思，刚才出了一点问题，能麻烦您再说一遍吗？"
                    if self.session.language == "zh-CN"
                    else "Sorry, something went wrong. Could you say that again?"
                ),
                "language_switched": False,
            }
        try:
            if result.get("language_switched"):
                lang = self.session.language
                await self.send(
                    {
                        "type": "language",
                        "ttsLanguage": lang,
                        "transcriptionLanguage": lang,
                    }
                )
            for token in split_text_tokens(result["reply"]):
                await self.send(
                    {"type": "text", "token": token, "last": False}
                )
            await self.send({"type": "text", "token": "", "last": True})
        except Exception:
            logger.exception("failed to send reply to Twilio")


def create_app(
    settings: Settings | None = None,
    store: BookingStore | None = None,
    llm=None,
    today: _date | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    store = store or BookingStore(settings.bookings_db, seed=settings.seed_demo_data)
    llm = llm if llm is not None else build_llm(settings)
    agent = BookingAgent(store, llm, today=today)

    app = FastAPI(title="LongBao Kitchen — Voice Booking Hotline")

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "service": "longbao-voice-hotline",
            "llm_provider": settings.llm_provider,
            "language": settings.language,
        }

    @app.post("/voice")
    async def voice(request: Request):
        if not settings.public_ws_url:
            logger.warning(
                "PUBLIC_WS_URL is not set; TwiML points at a placeholder URL"
            )
        return Response(
            content=build_twiml(settings), media_type="application/xml"
        )

    @app.get("/bookings")
    async def list_bookings(date: str | None = None):
        return {"bookings": store.list_bookings(date)}

    @app.get("/bookings/{code}")
    async def get_booking(code: str):
        booking = store.get_booking(code)
        if booking is None:
            return JSONResponse(
                {"error": "not_found"}, status_code=404
            )
        return booking

    @app.websocket("/ws")
    async def relay_websocket(websocket: WebSocket):
        await websocket.accept()
        session = RelaySession(agent, websocket.send_json)
        try:
            while True:
                raw = await websocket.receive_text()
                try:
                    message = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning("non-JSON message on /ws: %r", raw[:200])
                    continue
                await session.handle_message(message)
        except WebSocketDisconnect:
            logger.info(
                "call ended sid=%s", session.session.call_sid
            )
        finally:
            if session.current_task and not session.current_task.done():
                session.current_task.cancel()

    return app


app = create_app()


def main() -> None:  # pragma: no cover
    import uvicorn

    settings = Settings.from_env()
    logging.basicConfig(level=logging.INFO)
    uvicorn.run(
        "app.server:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
