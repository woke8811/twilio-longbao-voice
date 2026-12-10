"""TwiML builder for the incoming-call webhook.

Twilio fetches ``POST /voice`` when a call comes in; we answer with TwiML
that hands the call to ConversationRelay, which owns speech recognition,
text-to-speech and turn-taking over a WebSocket to our server.

Reference: Twilio ConversationRelay docs and the Twilio blog tutorial
"Build a Real-Time Voice AI Assistant with Twilio's Conversation Relay,
LiteLLM, and Python".
"""
from __future__ import annotations

from xml.sax.saxutils import escape

from .config import Settings


def build_twiml(settings: Settings) -> str:
    ws_url = settings.public_ws_url or "wss://REPLACE-WITH-YOUR-PUBLIC-WS-URL/ws"
    attrs = {
        "url": ws_url,
        "welcomeGreeting": settings.welcome_greeting,
        "voice": settings.tts_voice,
        "language": settings.language,
        "transcriptionProvider": settings.transcription_provider,
        "ttsProvider": settings.tts_provider,
        "dtmfDetection": "true",
        "interruptible": "true",
    }
    attr_text = " ".join(
        f'{key}="{escape(value)}"' for key, value in attrs.items()
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Response>\n"
        "  <Connect>\n"
        f"    <ConversationRelay {attr_text} />\n"
        "  </Connect>\n"
        "</Response>\n"
    )
