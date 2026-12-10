# Architecture

## Call flow

```
Caller (phone)
   │ PSTN
   ▼
Twilio phone number ──► POST /voice ──► TwiML: <Connect><ConversationRelay>
   │                                        url=wss://<public>/ws
   │ WebSocket (wss, TLS required)
   ▼
FastAPI server  ──► RelaySession ──► BookingAgent.handle_turn()
   │                    │ setup / prompt / interrupt / dtmf / error
   │                    │ text tokens (last:true ends the turn)
   │                    ▼
   │              BookingStore (SQLite)
   │              tables: 6×2, 6×4, 3×6, 2×8 · 90-min seating
   │              bookings: code / name / date / time / table / status
   ▼
LLM (OpenAI-compatible /chat/completions, or offline MockLLM)
   │ tool calls: check_availability · create_booking · get_booking
   │             cancel_booking · get_restaurant_info
```

Twilio owns ASR, TTS and turn-taking (including barge-in: an
`interrupt` message cancels the in-flight LLM turn). Our server owns
all decisions and all state. The LLM never talks to Twilio directly.

## Why ConversationRelay (not Media Streams / SIP)

- It is one of the two recommended paths in the hackathon rules.
- It removes STT/TTS/streaming plumbing, so the code can focus on the
  agent: tools, language switching, graceful errors.
- It handles interruptions natively, which is one of the judging
  criteria ("handles real-time speech, interruptions, latency").

## Why Track 1, and why a restaurant booking hotline

| Option | Verdict |
| --- | --- |
| **Track 1 — booking hotline (chosen)** | Real, verifiable work with state changes (a booking row + confirmation code). Tool calling = non-trivial implementation. Demo is crisp: call → book → code read back. |
| Track 1 — A-share briefing hotline | Rejected: needs a live market-data source and risks sounding like financial advice. The user's own stock tools explicitly do not predict moves. |
| Track 1 — campus competition helpdesk | Rejected: narrower audience, and a lookup-only agent shows less "real work" than a booking with state. |
| Track 2 — voice-first NPC (dragon storyteller) | Rejected: judging is more subjective, persona quality is hard to differentiate, and there is no verifiable task completion. |

Bilingual (Chinese-first, English on demand) is the differentiator:
most entries will be English-only, and the user is a Chinese speaker.
The agent detects CJK characters in the transcript and switches both
its reply language and Twilio's TTS/STT language mid-call.

## Key design decisions

- **LLM is pluggable, never hard-coded.** `LLM_BASE_URL` /
  `LLM_API_KEY` / `LLM_MODEL` point at any OpenAI-compatible endpoint
  (OpenAI, DeepSeek, Gemini, local models). No key ⇒ the offline
  `MockLLM`, so tests and demos cost $0 and need no accounts.
- **Tools run server-side, looped.** The agent may chain up to 4 tool
  calls per turn (check → create; lookup → cancel). Tool errors are
  returned to the LLM as tool results instead of crashing the call.
- **Confirmation codes are spoken one character at a time**
  (`L B - H X P M 3 B`) — a small touch that matters on a phone call.
  Codes avoid 0/O/1/I so they cannot be misheard.
- **Availability is honest.** The store only offers tables that are
  really free for the full 90 minutes, snaps requests to the 30-minute
  grid, refuses parties over 8, and suggests nearby times when full.
- **One WebSocket = one call.** `CallSession` holds history and
  language; nothing leaks between callers.
- **The server is testable without Twilio.** `RelaySession` takes a
  `send` callable; tests drive it with a fake Twilio client over the
  real FastAPI WebSocket, and `simulate_call.py` replays full calls
  offline.

## Deployment options

1. **Local + ngrok** (development): `uvicorn` on :8000, `ngrok http
   8000`, set `PUBLIC_WS_URL=wss://<ngrok-domain>/ws`. Twilio needs
   `wss://` (TLS) — ngrok provides it.
2. **Altare sandbox** (public, long-running): the user's `muse-sandbox`
   (Ubuntu 26.04, public SSH) is the natural host for the judging
   period — the project must stay reachable until judging ends
   (Feb 16, 2027). Needs a TLS terminator (Caddy/nginx) in front of
   uvicorn. Not deployed yet — blocked on the Twilio account (no number
   to point at the server until then).

## What is NOT in scope

- SMS confirmations (Twilio Messaging — trial can only text verified
  numbers; add later if the trial allows it).
- Streaming LLM tokens to TTS (currently the full reply is generated,
  then chunked into sentence tokens). Streaming would cut latency and
  is a clear follow-up once a real model is wired in.
- Payment / deposits: bookings are free; no money moves.
