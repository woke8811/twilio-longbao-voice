"""SQLite booking store for LongBao Kitchen (龙宝小馆).

Restaurant facts (single source of truth, shared by the agent prompt):
- Open daily 11:00-22:00, last seating 20:30, 90-minute seating.
- Tables: 6 x 2-top, 6 x 4-top, 3 x 6-top, 2 x 8-top (17 tables).
- Largest party: 8 guests.
"""
from __future__ import annotations

import secrets
import sqlite3
from datetime import date as _date
from datetime import timedelta

TABLE_LAYOUT = [(2, 6), (4, 6), (6, 3), (8, 2)]
SEATING_MINUTES = 90
OPEN_MINUTES = 11 * 60
CLOSE_MINUTES = 22 * 60
LAST_SEATING_MINUTES = CLOSE_MINUTES - SEATING_MINUTES  # 20:30
MAX_PARTY = 8

_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def new_confirmation_code() -> str:
    return "LB-" + "".join(secrets.choice(_CODE_ALPHABET) for _ in range(6))


def to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class BookingStore:
    """Thread-safe-enough SQLite store (one connection, check_same_thread=False).

    The FastAPI server runs the agent turn in a worker thread, so all store
    access happens off the event loop; a single connection is fine here.
    """

    def __init__(self, path: str = "bookings.db", seed: bool = False):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()
        if seed:
            self._seed_demo()

    def _init_schema(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """CREATE TABLE IF NOT EXISTS tables (
                   id INTEGER PRIMARY KEY, seats INTEGER NOT NULL)"""
        )
        cur.execute(
            """CREATE TABLE IF NOT EXISTS bookings (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   code TEXT UNIQUE NOT NULL,
                   name TEXT NOT NULL, phone TEXT,
                   date TEXT NOT NULL, start_minutes INTEGER NOT NULL,
                   party_size INTEGER NOT NULL, table_id INTEGER NOT NULL,
                   status TEXT NOT NULL DEFAULT 'active',
                   created_at TEXT NOT NULL DEFAULT (datetime('now')))"""
        )
        if cur.execute("SELECT COUNT(*) FROM tables").fetchone()[0] == 0:
            table_id = 0
            for seats, count in TABLE_LAYOUT:
                for _ in range(count):
                    table_id += 1
                    cur.execute(
                        "INSERT INTO tables (id, seats) VALUES (?, ?)",
                        (table_id, seats),
                    )
        self.conn.commit()

    def _seed_demo(self) -> None:
        """A couple of realistic existing bookings so availability is not
        always trivially open in demos. Only seeds into an empty store."""
        if self.conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]:
            return
        tomorrow = (_date.today() + timedelta(days=1)).isoformat()
        self.create_booking(tomorrow, "19:00", 4, "陈先生")
        self.create_booking(tomorrow, "19:30", 2, "Li Wei")

    def _table_free(
        self, table_id: int, date: str, start: int, end: int
    ) -> bool:
        row = self.conn.execute(
            f"""SELECT COUNT(*) FROM bookings
                WHERE table_id = ? AND date = ? AND status = 'active'
                AND start_minutes < ? AND start_minutes + {SEATING_MINUTES} > ?""",
            (table_id, date, end, start),
        ).fetchone()
        return row[0] == 0

    def check_availability(
        self, date: str, time: str, party_size: int
    ) -> dict:
        try:
            start = to_minutes(time)
        except Exception:
            return {
                "available": False,
                "reason": "bad_time",
                "message": f"Time {time!r} is not a valid HH:MM time.",
            }
        if party_size < 1:
            return {
                "available": False,
                "reason": "bad_party_size",
                "message": "Party size must be at least 1.",
            }
        if party_size > MAX_PARTY:
            return {
                "available": False,
                "reason": "party_too_large",
                "message": (
                    "Our largest table seats 8 guests. "
                    "For larger parties, please book two tables."
                ),
            }
        if start < OPEN_MINUTES or start > LAST_SEATING_MINUTES:
            return {
                "available": False,
                "reason": "outside_hours",
                "message": (
                    "We seat tables from 11:00 to 20:30. "
                    "The restaurant closes at 22:00."
                ),
            }
        start = (start // 30) * 30  # snap to the 30-minute grid
        end = start + SEATING_MINUTES
        tables = self.conn.execute(
            "SELECT id, seats FROM tables WHERE seats >= ? ORDER BY seats, id",
            (party_size,),
        ).fetchall()
        for table in tables:
            if self._table_free(table["id"], date, start, end):
                return {
                    "available": True,
                    "date": date,
                    "time": to_hhmm(start),
                    "party_size": party_size,
                    "table_id": table["id"],
                    "seats": table["seats"],
                }
        alternatives = []
        for delta in (-60, -30, 30, 60, 90, 120):
            alt = start + delta
            if alt < OPEN_MINUTES or alt > LAST_SEATING_MINUTES:
                continue
            for table in tables:
                if self._table_free(
                    table["id"], date, alt, alt + SEATING_MINUTES
                ):
                    alternatives.append(
                        {
                            "time": to_hhmm(alt),
                            "table_id": table["id"],
                            "seats": table["seats"],
                        }
                    )
                    break
            if len(alternatives) >= 2:
                break
        return {
            "available": False,
            "reason": "full",
            "date": date,
            "time": to_hhmm(start),
            "party_size": party_size,
            "alternatives": alternatives,
        }

    def create_booking(
        self,
        date: str,
        time: str,
        party_size: int,
        name: str,
        phone: str | None = None,
    ) -> dict:
        if not name or not name.strip():
            return {"ok": False, "reason": "missing_name"}
        avail = self.check_availability(date, time, party_size)
        if not avail.get("available"):
            return {
                "ok": False,
                "reason": avail.get("reason", "unavailable"),
                "availability": avail,
            }
        code = new_confirmation_code()
        self.conn.execute(
            """INSERT INTO bookings
               (code, name, phone, date, start_minutes, party_size, table_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                code,
                name.strip(),
                phone,
                date,
                to_minutes(avail["time"]),
                party_size,
                avail["table_id"],
            ),
        )
        self.conn.commit()
        return {
            "ok": True,
            "code": code,
            "date": date,
            "time": avail["time"],
            "party_size": party_size,
            "name": name.strip(),
            "table_id": avail["table_id"],
            "seats": avail["seats"],
        }

    def get_booking(self, code: str) -> dict | None:
        code = (code or "").strip().upper()
        row = self.conn.execute(
            "SELECT * FROM bookings WHERE code = ?", (code,)
        ).fetchone()
        if row is None:
            return None
        return self._row_to_dict(row)

    def cancel_booking(self, code: str) -> dict:
        booking = self.get_booking(code)
        if booking is None:
            return {"ok": False, "reason": "not_found"}
        if booking["status"] != "active":
            return {"ok": False, "reason": "already_cancelled"}
        self.conn.execute(
            "UPDATE bookings SET status = 'cancelled' WHERE code = ?",
            (booking["code"],),
        )
        self.conn.commit()
        return {"ok": True, "code": booking["code"]}

    def list_bookings(self, date: str | None = None) -> list[dict]:
        if date:
            rows = self.conn.execute(
                "SELECT * FROM bookings WHERE date = ? ORDER BY start_minutes",
                (date,),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM bookings ORDER BY date, start_minutes"
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        return {
            "code": row["code"],
            "name": row["name"],
            "phone": row["phone"],
            "date": row["date"],
            "time": to_hhmm(row["start_minutes"]),
            "party_size": row["party_size"],
            "table_id": row["table_id"],
            "status": row["status"],
        }
