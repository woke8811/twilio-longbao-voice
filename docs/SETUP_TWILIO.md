# Twilio setup — what the user must do (Muse cannot do this)

Everything below needs the user's own phone, email and clicks. Muse
cannot create Twilio or Devpost accounts for the user.

## ⚠️ Current blocker (2026-12-10, read first)

- The user only has a **mainland-China mobile number**. Twilio cannot
  send the SMS verification code to mainland China (Twilio SMS is
  unavailable there under PRC messaging restrictions since Mar 30, 2021).
- On 2026-12-10 the user was **rate-limited ("操作次数频繁")** after
  repeated signup attempts. **Do NOT try again today.**
- **Next attempt: tomorrow (Dec 11), voice-call verification, once only.**
  On the Twilio signup/verification screen, choose the **voice call**
  option instead of SMS — a robot call reading the code may get through
  where SMS cannot.

### If voice verification also fails

1. **A Hong Kong / Macau / overseas number you control** (family or a
   second SIM you already own) — use it only with that person's
   permission; the number stays tied to the account for recovery.
2. **Contact Twilio support / the hackathon organisers**
   (support@devpost.com is listed in the rules; the Devpost page lists
   Twilio developer evangelists) and explain: mainland-China number,
   SMS undeliverable, asking for a manual verification path.
3. **Do NOT use** public free SMS-receiving websites (Twilio blocks
   them and the account can be flagged) or a rented China number
   (paid, and you lose account recovery when the rental expires).
4. **Meanwhile, the build does not stop.** Everything in this repo
   runs offline (mock LLM + simulated calls). The only things that need
   a live Twilio account are the first real test call and the demo
   video. Deadline is Jan 25, 2027 — there is time.

## Step 1 — Devpost account (done ✅ 2026-12-10)

The user already registered for the hackathon on Devpost
(`https://twilio.devpost.com/`). The final submission is made from
that same account by **Jan 25, 2027 5:00 PM PT (Jan 26, 09:00 CST)**.

## Step 2 — Twilio trial account (pending the blocker above)

1. Go to `https://www.twilio.com/try-twilio` and sign up (email +
   phone verification). **No credit card is required.**
2. Trial includes 30 days and **75 voice call minutes**.
3. Trial accounts **cannot use ConversationRelay**. That is what the
   promo code below is for.

## Step 3 — $25 promo code (do this as soon as the account exists)

1. Fill in the Twilio credit request form linked in the official rules
   ("Twilio Promo Codes", Section 4) **by Jan 22, 2027 12:00 PM PT**.
2. One code per entrant, first come first served — a request does not
   guarantee a code. Allow 3 business days for processing.
3. **No fulfilment Dec 23 – Jan 4** (winter holidays). Request before
   Dec 22 if possible, otherwise after Jan 4.
4. Codes expire **Jan 25, 2027 5:00 PM PT**.
5. Redeem it when upgrading the trial account (or Billing → Add Funds
   → Promo Code on an upgraded account).

## Step 4 — Phone number + wiring

1. In the Twilio Console, buy/get a voice-capable phone number
   (a trial number works; it can only call verified numbers until the
   account is upgraded — verify the numbers you will demo with).
2. Set the number's Voice webhook to `POST https://<your-public-host>/voice`
   (or point it at a TwiML Bin containing the same TwiML).
3. Deploy this server somewhere public with TLS (ngrok for testing,
   Altare sandbox + Caddy for the judging period) and set
   `PUBLIC_WS_URL=wss://<host>/ws` in `.env`.
4. Call the Twilio number from a verified phone. You should hear the
   greeting, then book a table by voice. Check `GET /bookings` to see
   the booking land.

## Step 5 — LLM key (before the first live call)

The live path needs a real model. Set in `.env`:

```
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1     # or DeepSeek / Gemini endpoint
LLM_API_KEY=<your key>
LLM_MODEL=gpt-4o-mini                     # or the model for your endpoint
```

Any OpenAI-compatible endpoint works. Without a key the server falls
back to the mock responder, which is fine for tests but not for the
demo video.
