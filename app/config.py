"""Configuration for the LongBao voice hotline.

All settings come from environment variables (optionally via a ``.env`` file).
No secrets are committed: copy ``.env.example`` to ``.env`` and fill it in.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

try:  # python-dotenv is optional; the server runs fine without it.
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


@dataclass
class Settings:
    # Public WebSocket URL Twilio connects to, e.g. wss://abc123.ngrok.app/ws
    public_ws_url: str = ""
    # Twilio ConversationRelay voice settings
    tts_voice: str = "Polly.Zhiyu"  # Amazon Polly Mandarin voice
    language: str = "zh-CN"
    transcription_provider: str = "Google"
    tts_provider: str = "Amazon"
    welcome_greeting: str = (
        "您好，这里是龙宝小馆，我是小龙。想订位、查订位、取消订位，"
        "或者问营业时间，都可以直接跟我说。Hello, this is LongBao Kitchen."
    )
    # LLM settings. Provider "mock" = deterministic offline responder ($0, no keys).
    llm_provider: str = "mock"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 30.0
    # Booking store
    bookings_db: str = "bookings.db"
    seed_demo_data: bool = False
    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            public_ws_url=os.environ.get("PUBLIC_WS_URL", ""),
            tts_voice=os.environ.get("TWILIO_TTS_VOICE", "Polly.Zhiyu"),
            language=os.environ.get("TWILIO_LANGUAGE", "zh-CN"),
            transcription_provider=os.environ.get(
                "TWILIO_TRANSCRIPTION_PROVIDER", "Google"
            ),
            tts_provider=os.environ.get("TWILIO_TTS_PROVIDER", "Amazon"),
            welcome_greeting=os.environ.get("WELCOME_GREETING", cls.welcome_greeting),
            llm_provider=os.environ.get("LLM_PROVIDER", "mock"),
            llm_base_url=os.environ.get(
                "LLM_BASE_URL", "https://api.openai.com/v1"
            ),
            llm_api_key=os.environ.get("LLM_API_KEY", ""),
            llm_model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            llm_timeout_seconds=float(
                os.environ.get("LLM_TIMEOUT_SECONDS", "30")
            ),
            bookings_db=os.environ.get("BOOKINGS_DB", "bookings.db"),
            seed_demo_data=os.environ.get("SEED_DEMO_DATA", "").lower()
            in ("1", "true", "yes"),
            host=os.environ.get("HOST", "0.0.0.0"),
            port=int(os.environ.get("PORT", "8000")),
        )
