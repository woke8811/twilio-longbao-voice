"""Tests for the booking agent turn loop, using the offline MockLLM."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import BookingAgent
from app.agent import CallSession
from app.agent import detect_language
from app.bookings import BookingStore
from app.llm import MockLLM

TODAY = date(2026, 12, 10)  # a Thursday


def make_agent():
    store = BookingStore(":memory:")
    return BookingAgent(store, MockLLM(today=TODAY)), store


def turn(agent, session, text):
    return agent.handle_turn(session, text)["reply"]


def test_detect_language():
    assert detect_language("你好，我想订位") == "zh-CN"
    assert detect_language("Hello, I'd like a table") == "en-US"
    assert detect_language("明晚7点4个人") == "zh-CN"


def test_chinese_booking_flow_end_to_end():
    agent, store = make_agent()
    session = CallSession()
    reply1 = turn(agent, session, "你好，我想订明晚7点，4个人")
    assert "4" in reply1 and "名字" in reply1  # asks for the name
    reply2 = turn(agent, session, "我叫小王")
    assert "订好了" in reply2
    assert "2026-12-11" in reply2 and "19:00" in reply2
    bookings = store.list_bookings("2026-12-11")
    assert len(bookings) == 1
    assert bookings[0]["name"] == "小王"
    assert bookings[0]["party_size"] == 4
    # The agent reads the code aloud one character at a time for the caller.
    assert " ".join(bookings[0]["code"]) in reply2


def test_booking_missing_details_asks_for_them():
    agent, _ = make_agent()
    session = CallSession()
    reply = turn(agent, session, "我想订位")
    assert "哪天" in reply or "几点" in reply


def test_english_hours_question():
    agent, _ = make_agent()
    session = CallSession()
    reply = turn(agent, session, "What time do you open?")
    assert "11" in reply and "22" in reply
    assert agent.handle_turn(session, "hello")["language_switched"] is False


def test_language_switch_zh_to_en():
    agent, _ = make_agent()
    session = CallSession()
    turn(agent, session, "你好")
    assert session.language == "zh-CN"
    result = agent.handle_turn(session, "What time do you close?")
    assert result["language_switched"] is True
    assert session.language == "en-US"


def test_lookup_and_cancel_flow():
    agent, store = make_agent()
    session = CallSession()
    turn(agent, session, "明晚7点4个人，我叫小王")
    code = store.list_bookings("2026-12-11")[0]["code"]
    reply = turn(agent, session, f"帮我查一下 {code}")
    assert "查到了" in reply and "小王" in reply
    reply = turn(agent, session, f"取消 {code}")
    assert "取消" in reply
    assert store.get_booking(code)["status"] == "cancelled"


def test_cancel_unknown_code_is_handled_gracefully():
    agent, _ = make_agent()
    session = CallSession()
    reply = turn(agent, session, "取消 LB-XXXXXX")
    assert "没找到" in reply


def test_party_too_large_is_refused_politely():
    agent, _ = make_agent()
    session = CallSession()
    reply = turn(agent, session, "我想订明晚7点，20个人")
    assert "8" in reply  # largest table seats 8
