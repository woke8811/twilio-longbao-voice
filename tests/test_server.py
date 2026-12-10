"""Tests for the FastAPI server + ConversationRelay WebSocket handler.

The WebSocket test drives the endpoint with a fake Twilio client: it sends
a ``setup`` message and a final ``prompt`` message, then collects the
``text`` tokens until the ``last: true`` marker — exactly what Twilio does.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.bookings import BookingStore
from app.config import Settings
from app.llm import MockLLM
from app.server import create_app

TODAY = date(2026, 12, 10)


def make_client():
    settings = Settings(
        public_ws_url="wss://example.ngrok.app/ws",
        llm_provider="mock",
        bookings_db=":memory:",
    )
    app = create_app(
        settings=settings,
        store=BookingStore(":memory:"),
        llm=MockLLM(today=TODAY),
        today=TODAY,
    )
    return TestClient(app)


def test_health():
    client = make_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_voice_returns_conversation_relay_twiml():
    client = make_client()
    resp = client.post("/voice")
    assert resp.status_code == 200
    body = resp.text
    assert "<ConversationRelay" in body
    assert "wss://example.ngrok.app/ws" in body
    assert "Polly.Zhiyu" in body
    assert 'language="zh-CN"' in body


def test_bookings_endpoints_start_empty():
    client = make_client()
    assert client.get("/bookings").json() == {"bookings": []}
    assert client.get("/bookings/LB-XXXXXX").status_code == 404


def test_websocket_relay_greeting_and_booking():
    client = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_json(
            {
                "type": "setup",
                "callSid": "CA123",
                "from": "+8613800000000",
                "to": "+15551234567",
            }
        )
        ws.send_json(
            {"type": "prompt", "voicePrompt": "你好", "lang": "zh-CN", "last": True}
        )
        greeting = _collect_turn(ws)
        assert "龙宝小馆" in greeting or "小龙" in greeting

        ws.send_json(
            {
                "type": "prompt",
                "voicePrompt": "我想订明晚7点，4个人，我叫小王",
                "lang": "zh-CN",
                "last": True,
            }
        )
        reply = _collect_turn(ws)
        assert "订好了" in reply

        # The booking really landed: visible via the REST endpoint.
        bookings = client.get("/bookings").json()["bookings"]
        assert len(bookings) == 1
        # The agent reads the code aloud one character at a time.
        assert " ".join(bookings[0]["code"]) in reply


def test_websocket_partial_prompts_are_ignored():
    client = make_client()
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "setup", "callSid": "CA124"})
        # last=false: no reply must be sent for a partial transcript.
        ws.send_json(
            {"type": "prompt", "voicePrompt": "我想订", "lang": "zh-CN", "last": False}
        )
        ws.send_json(
            {"type": "prompt", "voicePrompt": "我想订位", "lang": "zh-CN", "last": True}
        )
        reply = _collect_turn(ws)
        assert "哪天" in reply or "几点" in reply


def _collect_turn(ws, timeout=10):
    """Read text tokens until the last:true marker; return joined text."""
    parts = []
    for _ in range(50):
        msg = ws.receive_json()
        assert msg["type"] in ("text", "language"), msg
        if msg["type"] == "text":
            if msg.get("last"):
                break
            parts.append(msg.get("token", ""))
    return "".join(parts)
