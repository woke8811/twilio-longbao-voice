# LongBao Table — a bilingual restaurant booking hotline

**Twilio Voice AI Hackathon — Track 1: The Voice AI Agent**
`https://twilio.devpost.com/`

Callers phone a real Twilio number and talk to 小龙 (Xiao Long), the
receptionist of 龙宝小馆 (LongBao Kitchen). The agent checks real table
availability, books a table, reads back a confirmation code, looks a
booking up, or cancels it — in Chinese or English, in one natural
conversation.

- **What it does:** a working voice agent doing real work (booking with
  state), not a chatbot demo. Every booking is a real row in a SQLite
  store with a confirmation code you can verify at `GET /bookings`.
- **How it works:** Twilio **ConversationRelay** owns speech recognition,
  text-to-speech and turn-taking. Our FastAPI server owns the logic: it
  receives transcripts over a WebSocket, calls an LLM (bring your own —
  OpenAI-compatible), executes tool calls against the booking store, and
  streams text back for Twilio to speak.
- **Bilingual:** Chinese-first, English on demand. The agent detects the
  caller's language mid-call and switches Twilio's TTS/STT language with
  a `language` message.
- **$0 to test:** a deterministic `MockLLM` runs the whole booking flow
  offline — no Twilio account, no phone call, no LLM key needed.

## Quickstart (offline, $0)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/simulate_call.py   # replays two scripted calls
pytest tests/ -q                  # 20 tests
```

## Run the server (local)

```bash
cp .env.example .env   # edit PUBLIC_WS_URL when you have a tunnel
uvicorn app.server:app --host 0.0.0.0 --port 8000
curl localhost:8000/health
curl -X POST localhost:8000/voice   # TwiML for Twilio
```

For a real call you need a public `wss://` URL (ngrok, or the Altare
sandbox — see `docs/SETUP_TWILIO.md`), a Twilio number, and a Twilio
account with ConversationRelay access (see below).

## Configuration

| Variable | Default | Notes |
| --- | --- | --- |
| `PUBLIC_WS_URL` | _(unset)_ | Public `wss://…/ws` URL for TwiML |
| `LLM_PROVIDER` | `mock` | `mock` (offline) or `openai_compatible` |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | Any OpenAI-compatible endpoint |
| `LLM_API_KEY` | _(unset)_ | Your LLM key; unset ⇒ mock |
| `LLM_MODEL` | `gpt-4o-mini` | Model name for your endpoint |
| `BOOKINGS_DB` | `bookings.db` | SQLite file (`:memory:` in tests) |
| `SEED_DEMO_DATA` | _(unset)_ | `1` to seed two demo bookings |
| `TWILIO_TTS_VOICE` | `Polly.Zhiyu` | Amazon Polly Mandarin voice |
| `TWILIO_LANGUAGE` | `zh-CN` | Default ConversationRelay language |

## Project layout

```
app/
  config.py    env settings
  bookings.py  SQLite store: tables, availability, bookings
  llm.py       OpenAI-compatible client + offline MockLLM
  agent.py     system prompt, tools, turn loop, language detection
  twiml.py     TwiML builder for the /voice webhook
  server.py    FastAPI app: /health, /voice, /bookings, /ws
scripts/simulate_call.py   scripted offline calls (demo rehearsal)
tests/                     20 tests, incl. a fake-Twilio WebSocket test
docs/
  ARCHITECTURE.md          diagram + design decisions
  SETUP_TWILIO.md          trial account, $25 promo code, phone number
  SUBMISSION_CHECKLIST.md  what Devpost needs + status
  DEMO_SCRIPT.md           <3 min video script
```

## Hackathon facts (verified 2026-12-10 from the official rules)

- **Prizes:** $30,000 — Track 1 1st $7,500 / 2nd $3,000; Track 2 1st
  $7,500 / 2nd $3,000; six $1,500 honourable mentions (10 winners).
- **Dates:** submissions Dec 1, 2026 9:00 AM PT – Jan 25, 2027 5:00 PM PT
  (Jan 26, 2027 09:00 CST). Judging Feb 4–16, 2027. Winners Feb 19, 2027.
- **Judging (equally weighted):** Technological Implementation, Design,
  Potential Impact, Innovation/Idea, Presentation.
- **Submission needs:** working project + text description + public repo
  with a visible open-source licence + public YouTube demo video under 3
  minutes + the phone number used (or an outbound-call trigger).
- **Eligibility:** adults, most countries. NOT open to residents of
  Brazil, Quebec, Russia, Crimea, Cuba, Iran, North Korea or sanctioned
  regions. **China is not on the excluded list** — but prizes are subject
  to verification, tax forms (e.g. W-8BEN for non-US winners) and
  "void where prohibited", so confirm at registration.
- **Twilio access:** free trial account (no card, 30 days, 75 voice
  minutes) — but **ConversationRelay is NOT available on trial accounts**.
  Request one free $25 promo code via the credit form by **Jan 22, 2027
  12:00 PM PT** (first come, first served; no fulfilment Dec 23–Jan 4;
  codes expire Jan 25, 2027 5:00 PM PT).

## Current status (2026-12-10)

- [x] Rules read, track + idea chosen, architecture fixed
- [x] Booking store, agent, LLM clients, TwiML, server built
- [x] 20 tests pass; offline simulated calls pass; server smoke-tested
- [ ] **BLOCKED — Twilio account:** the user only has a mainland-China
  mobile and Twilio cannot send the SMS verification code there. The
  user was also rate-limited ("操作次数频繁") on 2026-12-10 — **do not
  retry signup today**. Next attempt: tomorrow, **voice-call
  verification, once only**. See `docs/SETUP_TWILIO.md` for alternatives.
- [ ] Live call test, demo video, Devpost submission (user submits)

## Licence

MIT — see `LICENSE`.
