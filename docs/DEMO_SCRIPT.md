# Demo video script (< 3 minutes, public YouTube)

Rules: show a live call working in the first 10–15 seconds. Cut setup,
loading screens and dead air. Save the team story for the written
description. All materials in English or with English translation —
the call itself is in Chinese, so add **English subtitles**.

## Script (about 2 minutes)

**0:00–0:15 — the live call, immediately.**
Phone on speaker. Dial the Twilio number. Subtitle the call.
- Caller (Chinese): "你好，我想订明晚七点，四个人。"
- Agent: "2026年12月11日晚上七点，四位有位子，是一张四人桌。请问订位用哪位的名字？"
- Caller: "我叫小王。"
- Agent: "订好了！…确认码是 L B - X X X X X X。到了请报确认码或者名字。"

**0:15–0:45 — prove it is real.**
Screen-record `GET /bookings`: the booking row with the same
confirmation code, date, time and name. Then a second short call:
"帮我查一下 LB-XXXXXX" → agent reads the booking back; "取消"
→ agent confirms the cancellation; refresh `/bookings` → status
`cancelled`.

**0:45–1:15 — what it is and who it is for (voiceover, English).**
"LongBao Table is a bilingual restaurant booking hotline. Small
restaurants lose bookings to hold music and missed calls. This agent
answers in Chinese or English, checks real table availability, books,
and reads back a confirmation code — no app, no hold music."

**1:15–1:45 — how Twilio powers it (diagram on screen).**
"Twilio ConversationRelay handles speech recognition, text-to-speech
and interruptions. Our FastAPI server handles the conversation, calls
the LLM, and runs tool calls against a real booking database. Bring
your own LLM — any OpenAI-compatible endpoint works."

**1:45–2:00 — close.**
Show the repo URL and the phone number on screen. "Call it yourself:
[phone number]. Code and setup: github.com/woke8811/twilio-longbao-voice."

## Recording notes

- Record the call with a second phone (speaker) or a call recorder;
  make sure the agent's voice is clearly audible.
- Do the booking for a real near-future date so the confirmation is
  believable; cancel it on camera afterwards (good demo anyway).
- Keep the video public on YouTube and unlisted nowhere — judges must
  be able to open it from the Devpost form.
