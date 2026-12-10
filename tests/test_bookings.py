"""Tests for the SQLite booking store (no network, no keys)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.bookings import BookingStore


def fresh_store():
    return BookingStore(":memory:")


def test_availability_picks_smallest_table():
    store = fresh_store()
    result = store.check_availability("2026-12-11", "19:00", 2)
    assert result["available"] is True
    assert result["seats"] == 2  # smallest fitting table


def test_double_booking_blocks_table_but_not_restaurant():
    store = fresh_store()
    first = store.create_booking("2026-12-11", "19:00", 2, "小王")
    assert first["ok"] is True
    # Same slot, same party size: another 2-top is still free.
    second = store.create_booking("2026-12-11", "19:00", 2, "小李")
    assert second["ok"] is True
    assert second["table_id"] != first["table_id"]
    # Fill all six 2-tops at 19:00, then the 7th 2-person booking must fail
    # (a 4-top would still be offered, so check the 4-tops too is overkill;
    # instead verify the store reports the smallest free table correctly).
    for name in ("A", "B", "C", "D"):
        assert store.create_booking("2026-12-11", "19:00", 2, name)["ok"] is True
    result = store.check_availability("2026-12-11", "19:00", 2)
    assert result["available"] is True  # a 4-top is offered instead
    assert result["seats"] == 4


def test_same_table_free_after_90_minutes():
    store = fresh_store()
    booking = store.create_booking("2026-12-11", "19:00", 8, "大桌")
    assert booking["ok"] is True
    # 20:30 is exactly when the 19:00 seating ends.
    later = store.check_availability("2026-12-11", "20:30", 8)
    assert later["available"] is True
    assert later["table_id"] == booking["table_id"]


def test_party_too_large_and_outside_hours():
    store = fresh_store()
    assert store.check_availability("2026-12-11", "19:00", 10)["available"] is False
    assert store.check_availability("2026-12-11", "19:00", 10)["reason"] == "party_too_large"
    assert store.check_availability("2026-12-11", "23:00", 2)["reason"] == "outside_hours"
    assert store.check_availability("2026-12-11", "09:00", 2)["reason"] == "outside_hours"


def test_cancel_frees_the_table_and_lookup_works():
    store = fresh_store()
    booking = store.create_booking("2026-12-11", "19:00", 8, "大桌")
    code = booking["code"]
    assert store.get_booking(code)["status"] == "active"
    assert store.cancel_booking(code)["ok"] is True
    assert store.get_booking(code)["status"] == "cancelled"
    # Cancelling again fails, and the table is free for a new booking.
    assert store.cancel_booking(code)["ok"] is False
    assert store.create_booking("2026-12-11", "19:00", 8, "新人")["ok"] is True


def test_unknown_code_returns_none():
    store = fresh_store()
    assert store.get_booking("LB-XXXXXX") is None
    assert store.cancel_booking("LB-XXXXXX")["ok"] is False


def test_full_slot_offers_alternatives():
    store = fresh_store()
    # Book every table at 19:00 (17 tables) via 8-person parties on 8-tops
    # plus 2/4/6-tops: simpler — book all tables by party size sweep.
    for seats, count in [(2, 6), (4, 6), (6, 3), (8, 2)]:
        for i in range(count):
            assert store.create_booking("2026-12-11", "19:00", seats, f"G{i}")["ok"] is True
    result = store.check_availability("2026-12-11", "19:00", 2)
    assert result["available"] is False
    assert result["reason"] == "full"
    assert result["alternatives"], "should suggest nearby times"
