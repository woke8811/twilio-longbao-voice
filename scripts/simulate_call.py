"""Offline call simulator: replays scripted calls through the real agent.

No Twilio account, no phone call, no LLM key needed — the MockLLM stands
in for the model. Useful for rehearsing the demo and for regression checks.

Usage:
    python scripts/simulate_call.py            # both scenarios
    python scripts/simulate_call.py booking    # scenario 1 only
    python scripts/simulate_call.py english    # scenario 2 only
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import BookingAgent
from app.agent import CallSession
from app.bookings import BookingStore
from app.llm import MockLLM

TODAY = date(2026, 12, 10)  # a Thursday


def run_scenario(name: str, utterances: list[str]) -> BookingAgent:
    store = BookingStore(":memory:")
    agent = BookingAgent(store, MockLLM(today=TODAY))
    session = CallSession(call_sid=f"SIM-{name}")
    print(f"\n===== Scenario: {name} =====")
    for text in utterances:
        print(f"\n[caller] {text}")
        reply = agent.handle_turn(session, text)["reply"]
        print(f"[小龙]   {reply}")
    return agent


def scenario_booking():
    agent = run_scenario(
        "booking (Chinese)",
        [
            "你好",
            "我想订明晚7点，4个人",
            "我叫小王",
        ],
    )
    bookings = agent.store.list_bookings("2026-12-11")
    assert len(bookings) == 1, bookings
    assert bookings[0]["name"] == "小王"
    print(f"\n[store] booking landed: {bookings[0]}")
    return agent


def scenario_english():
    agent = run_scenario(
        "english hours + cancel",
        [
            "Hello, what time do you open?",
            "I'd like to book tomorrow at 7pm for 2, my name is Li Wei",
        ],
    )
    bookings = agent.store.list_bookings("2026-12-11")
    assert len(bookings) == 1, bookings
    code = bookings[0]["code"]
    session = CallSession(call_sid="SIM-english-2")
    # New call, same store: look the booking up, then cancel it.
    agent2 = BookingAgent(agent.store, MockLLM(today=TODAY))
    print(f"\n[caller] Please cancel booking {code}")
    reply = agent2.handle_turn(session, f"Please cancel booking {code}")["reply"]
    print(f"[小龙]   {reply}")
    assert agent.store.get_booking(code)["status"] == "cancelled"
    print(f"\n[store] booking {code} cancelled")
    return agent


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "booking"):
        scenario_booking()
    if which in ("all", "english"):
        scenario_english()
    print("\nAll simulated calls passed.")
