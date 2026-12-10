"""LLM clients for the voice hotline.

Two implementations share one interface, ``chat(messages, tools)``:

- :class:`OpenAICompatibleLLM` — POSTs to any OpenAI-compatible
  ``/chat/completions`` endpoint (OpenAI, DeepSeek, Gemini, a local model,
  ...). Configured with ``LLM_BASE_URL`` / ``LLM_API_KEY`` / ``LLM_MODEL``.
- :class:`MockLLM` — deterministic, rule-based, offline ($0, no keys).
  It speaks the same tool-call protocol so the whole booking flow can be
  tested end to end without a phone call, a Twilio account, or an LLM key.
  The mock is for local testing and the demo harness only; the live call
  path should use a real model.

Message format is the OpenAI chat format throughout:
``{"role": "user"|"assistant"|"tool", ...}``.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from dataclasses import field
from datetime import date as _date
from datetime import timedelta

from .config import Settings

CJK_RE = re.compile(r"[\u4e00-\u9fff]")


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResponse:
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"


class OpenAICompatibleLLM:
    """Minimal OpenAI-compatible chat client (httpx, non-streaming)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds

    def chat(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> LLMResponse:
        import httpx

        payload: dict = {"model": self.model, "messages": messages}
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout_seconds,
        )
        resp.raise_for_status()
        choice = resp.json()["choices"][0]
        message = choice["message"]
        tool_calls = [
            ToolCall(
                id=tc.get("id", f"call_{i}"),
                name=tc["function"]["name"],
                arguments=json.loads(tc["function"].get("arguments") or "{}"),
            )
            for i, tc in enumerate(message.get("tool_calls") or [])
        ]
        return LLMResponse(
            content=message.get("content"),
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason", "stop"),
        )


# ---------------------------------------------------------------------------
# MockLLM: deterministic offline stand-in, used by tests and simulate_call.py
# ---------------------------------------------------------------------------

_HOUR_WORDS = {"早上": 0, "上午": 0, "中午": 0, "下午": 12, "晚上": 12, "夜里": 12}


def _parse_date(text: str, today: _date) -> str | None:
    if re.search(r"大后天", text):
        return (today + timedelta(days=3)).isoformat()
    if re.search(r"后天|day after tomorrow", text, re.I):
        return (today + timedelta(days=2)).isoformat()
    if re.search(r"明天|明日|明晚|明早|明午|tomorrow", text, re.I):
        return (today + timedelta(days=1)).isoformat()
    if re.search(r"今天|今日|今晚|今早|今午|today|tonight", text, re.I):
        return today.isoformat()
    m = re.search(
        r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{1,2})",
        text,
        re.I,
    )
    if m:
        months = {n: i + 1 for i, n in enumerate(
            ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}
        month = months[m.group(1).title()]
        day = int(m.group(2))
        year = today.year
        if (month, day) < (today.month, today.day):
            year += 1
        return f"{year:04d}-{month:02d}-{day:02d}"
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"(\d{1,2})月(\d{1,2})[日号]", text)
    if m:
        year = today.year
        month, day = int(m.group(1)), int(m.group(2))
        if (month, day) < (today.month, today.day):
            year += 1
        return f"{year:04d}-{month:02d}-{day:02d}"
    return None


def _parse_time(text: str) -> str | None:
    m = re.search(r"(\d{1,2})[:：](\d{2})", text)
    if m:
        return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}"
    m = re.search(r"(早上|上午|中午|下午|晚上|夜里)?\s*(\d{1,2})\s*点(?:\s*半)?", text)
    if m:
        hour = int(m.group(2))
        period = m.group(1) or ""
        if period in ("下午", "晚上", "夜里") and hour < 12:
            hour += 12
        elif not period and 1 <= hour <= 10:
            hour += 12  # "7点" at a restaurant means 19:00
        minutes = 30 if "半" in text[m.start() : m.end()] else 0
        return f"{hour:02d}:{minutes:02d}"
    m = re.search(r"(\d{1,2})\s*(am|pm)", text, re.I)
    if m:
        hour = int(m.group(1))
        if m.group(2).lower() == "pm" and hour < 12:
            hour += 12
        if m.group(2).lower() == "am" and hour == 12:
            hour = 0
        return f"{hour:02d}:00"
    return None


def _parse_party(text: str) -> int | None:
    m = re.search(r"(\d+)\s*(?:个人|位|人|guests?|people)", text)
    if m:
        return int(m.group(1))
    m = re.search(r"(?:table for|party of|for)\s+(\d+)\b", text, re.I)
    if m:
        return int(m.group(1))
    return None


def _parse_name(text: str) -> str | None:
    m = re.search(r"(?:我叫|我是)\s*([^\s，。,.!！？?]{1,12})", text)
    if m:
        return m.group(1).strip("，。,.!！？?")
    m = re.search(
        r"(?:my name is|call me)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)", text, re.I
    )
    if m:
        return m.group(1).strip()
    return None


def _parse_code(text: str) -> str | None:
    m = re.search(r"LB-[A-Za-z0-9]{6}", text, re.I)
    if m:
        return m.group(0).upper()
    return None


def _is_zh(text: str) -> bool:
    return bool(CJK_RE.search(text))


class MockLLM:
    """Rule-based stand-in that follows the same tool protocol as a real LLM.

    It reads the whole conversation, so multi-turn flows (ask for the date,
    then the name, then book) work without any model.
    """

    def __init__(self, today: _date | None = None):
        self.today = today or _date.today()

    # -- helpers ---------------------------------------------------------
    def _user_texts(self, messages: list[dict]) -> list[str]:
        return [m["content"] for m in messages if m.get("role") == "user"]

    def _last_tool_result(
        self, messages: list[dict]
    ) -> tuple[str | None, dict | None]:
        """Return (tool_name, parsed_result) of the most recent tool call."""
        for i in range(len(messages) - 1, -1, -1):
            m = messages[i]
            if m.get("role") == "tool":
                for j in range(i - 1, -1, -1):
                    prev = messages[j]
                    if prev.get("role") == "assistant" and prev.get(
                        "tool_calls"
                    ):
                        for tc in prev["tool_calls"]:
                            if tc.get("id") == m.get("tool_call_id"):
                                try:
                                    return tc["function"]["name"], json.loads(
                                        m["content"]
                                    )
                                except Exception:
                                    return tc["function"]["name"], {}
                return None, None
        return None, None

    def _pending_availability(
        self, messages: list[dict]
    ) -> dict | None:
        """The latest check_availability result, if no booking followed it."""
        seen_create = any(
            m.get("role") == "assistant"
            and any(
                tc.get("function", {}).get("name") == "create_booking"
                for tc in (m.get("tool_calls") or [])
            )
            for m in messages
        )
        if seen_create:
            return None
        name, result = self._last_tool_result(messages)
        if name == "check_availability" and isinstance(result, dict):
            return result
        return None

    def _details(self, messages: list[dict]) -> dict:
        joined = " ".join(self._user_texts(messages))
        return {
            "date": _parse_date(joined, self.today),
            "time": _parse_time(joined),
            "party_size": _parse_party(joined),
            "name": _parse_name(joined),
        }

    # -- main entry ------------------------------------------------------
    def chat(
        self, messages: list[dict], tools: list[dict] | None = None
    ) -> LLMResponse:
        zh = _is_zh(" ".join(self._user_texts(messages)) or "")
        last = messages[-1] if messages else {}

        # 1) React to a tool result first.
        if last.get("role") == "tool":
            name, result = self._last_tool_result(messages)
            result = result or {}
            if name == "check_availability":
                return self._after_availability(messages, result, zh)
            if name == "create_booking":
                return self._after_create(result, zh)
            if name == "get_booking":
                return self._after_lookup(result, zh)
            if name == "cancel_booking":
                return self._after_cancel(result, zh)
            if name == "get_restaurant_info":
                return self._after_info(result, zh)
            return LLMResponse(content=self._t("我这边刚查了一下，请问还有什么可以帮您？", "I just checked that. What else can I do for you?", zh))

        text = (last.get("content") or "").strip()
        details = self._details(messages)

        # 2) A name arriving while a table is on hold -> complete the booking.
        pending = self._pending_availability(messages)
        if pending and pending.get("available") and details["name"]:
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_mock_1",
                        name="create_booking",
                        arguments={
                            "date": pending["date"],
                            "time": pending["time"],
                            "party_size": pending["party_size"],
                            "name": details["name"],
                        },
                    )
                ],
                finish_reason="tool_calls",
            )

        # 3) Cancel / lookup by confirmation code.
        code = _parse_code(text)
        if re.search(r"取消|cancel", text, re.I) and code:
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_mock_1",
                        name="cancel_booking",
                        arguments={"code": code},
                    )
                ],
                finish_reason="tool_calls",
            )
        if re.search(r"查询|查一下|看看我的|lookup|check my|my booking|my reservation", text, re.I) and code:
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_mock_1",
                        name="get_booking",
                        arguments={"code": code},
                    )
                ],
                finish_reason="tool_calls",
            )

        # 4) Hours / info.
        if re.search(r"营业|几点开门|开门|关门|几点关|hours|what time.*open|when.*open|open.*close", text, re.I):
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_mock_1",
                        name="get_restaurant_info",
                        arguments={},
                    )
                ],
                finish_reason="tool_calls",
            )

        # 5) Booking intent: an explicit booking word, or a complete
        # date + time + party size (e.g. "明晚7点4个人，我叫小王").
        has_booking_words = re.search(
            r"订|预订|预约|book|reserve|table for|seat", text, re.I
        )
        has_all_details = (
            details["date"] and details["time"] and details["party_size"]
        )
        if has_booking_words or has_all_details:
            missing = [
                k
                for k in ("date", "time", "party_size")
                if not details[k]
            ]
            if missing:
                return LLMResponse(content=self._ask_missing(missing, zh))
            return LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="call_mock_1",
                        name="check_availability",
                        arguments={
                            "date": details["date"],
                            "time": details["time"],
                            "party_size": details["party_size"],
                        },
                    )
                ],
                finish_reason="tool_calls",
            )

        # 6) Greeting / fallback.
        if re.search(r"^(你好|您好|喂|hello|hi|hey)\b", text, re.I):
            return LLMResponse(content=self._t(
                "您好，这里是龙宝小馆，我是小龙。想订位、查订位、取消订位，或者问营业时间，都可以直接跟我说。",
                "Hello, this is LongBao Kitchen, I'm Xiao Long. I can help you book a table, look up or cancel a booking, or tell you our opening hours.",
                zh,
            ))
        return LLMResponse(content=self._t(
            "我可以帮您订位、查询订位、取消订位，也可以介绍营业时间和菜品。请问您想做什么？",
            "I can help you book a table, look up or cancel a booking, or tell you about our hours and menu. What would you like to do?",
            zh,
        ))

    # -- tool-result reactions -------------------------------------------
    def _after_availability(
        self, messages: list[dict], result: dict, zh: bool
    ) -> LLMResponse:
        if result.get("available"):
            details = self._details(messages)
            if details["name"]:
                return LLMResponse(
                    tool_calls=[
                        ToolCall(
                            id="call_mock_2",
                            name="create_booking",
                            arguments={
                                "date": result["date"],
                                "time": result["time"],
                                "party_size": result["party_size"],
                                "name": details["name"],
                            },
                        )
                    ],
                    finish_reason="tool_calls",
                )
            return LLMResponse(content=self._t(
                f"{result['date']} {result['time']}，{result['party_size']} 位有位子，是一张 {result['seats']} 人桌。请问订位用哪位的名字？",
                f"We have a {result['seats']}-person table for {result['party_size']} on {result['date']} at {result['time']}. Under what name should I book it?",
                zh,
            ))
        alts = result.get("alternatives") or []
        alt_text = ""
        if alts:
            times = "、".join(a["time"] for a in alts)
            alt_text = self._t(
                f"附近还有 {times} 有位子。", f"Nearby times {times} are available.", zh
            )
        reason = result.get("reason", "")
        if reason == "party_too_large":
            return LLMResponse(content=self._t(
                "不好意思，我们最大的桌子坐 8 位。超过 8 位的话，可以帮您订两张桌子。",
                "Sorry, our largest table seats 8 guests. For larger parties I can book two tables.",
                zh,
            ))
        if reason == "outside_hours":
            return LLMResponse(content=self._t(
                "不好意思，我们每天 11 点到 22 点营业，最后入座是 20 点 30 分。",
                "Sorry, we're open daily 11:00 to 22:00, with last seating at 20:30.",
                zh,
            ))
        return LLMResponse(content=self._t(
            f"不好意思，{result.get('date', '')} {result.get('time', '')} 这个时间已经满了。{alt_text}您看换个时间可以吗？",
            f"Sorry, {result.get('date', '')} at {result.get('time', '')} is fully booked. {alt_text}Would another time work?",
            zh,
        ))

    def _after_create(self, result: dict, zh: bool) -> LLMResponse:
        if result.get("ok"):
            code = result["code"]
            spaced = " ".join(code)
            return LLMResponse(content=self._t(
                f"订好了！{result['date']} {result['time']}，{result['party_size']} 位，{result['name']}，"
                f"确认码是 {spaced}。到了请报确认码或者名字。期待您的光临！",
                f"Booked! {result['party_size']} guests on {result['date']} at {result['time']} "
                f"under {result['name']}. Your confirmation code is {spaced}. "
                f"Please give the code or your name when you arrive. See you soon!",
                zh,
            ))
        return LLMResponse(content=self._t(
            "不好意思，这次没订上。请问您想换个时间再试试吗？",
            "Sorry, I couldn't complete that booking. Would you like to try another time?",
            zh,
        ))

    def _after_lookup(self, result: dict, zh: bool) -> LLMResponse:
        if not result or result.get("reason") == "not_found" or not result.get("code"):
            return LLMResponse(content=self._t(
                "没查到这个确认码，请您再核对一下，或者告诉我订位用的名字。",
                "I couldn't find that confirmation code. Could you double-check it, or tell me the name on the booking?",
                zh,
            ))
        status = "已确认" if result.get("status") == "active" else "已取消"
        status_en = "confirmed" if result.get("status") == "active" else "cancelled"
        return LLMResponse(content=self._t(
            f"查到了：{result['date']} {result['time']}，{result['party_size']} 位，{result['name']}，状态{status}。",
            f"Found it: {result['party_size']} guests on {result['date']} at {result['time']} under {result['name']}, status {status_en}.",
            zh,
        ))

    def _after_cancel(self, result: dict, zh: bool) -> LLMResponse:
        if result.get("ok"):
            return LLMResponse(content=self._t(
                f"已经帮您取消了，确认码 {result.get('code', '')} 的订位不再保留。欢迎下次再来！",
                f"Done — the booking {result.get('code', '')} has been cancelled. Hope to see you another time!",
                zh,
            ))
        return LLMResponse(content=self._t(
            "没找到这个确认码的订位，请您再核对一下确认码。",
            "I couldn't find a booking with that confirmation code. Could you double-check it?",
            zh,
        ))

    def _after_info(self, result: dict, zh: bool) -> LLMResponse:
        return LLMResponse(content=self._t(
            "我们每天 11 点到 22 点营业，最后入座 20 点 30 分，用餐时间 90 分钟。地址在龙宝小馆，欢迎光临！",
            "We're open daily 11:00 to 22:00, last seating 20:30, with 90-minute seating. You're welcome any time!",
            zh,
        ))

    # -- small helpers ----------------------------------------------------
    @staticmethod
    def _t(zh_text: str, en_text: str, zh: bool) -> str:
        return zh_text if zh else en_text

    def _ask_missing(self, missing: list[str], zh: bool) -> str:
        labels = {"date": "哪天", "time": "几点", "party_size": "几位"}
        labels_en = {"date": "which day", "time": "what time", "party_size": "how many guests"}
        if zh:
            return f"好的，请问您想订{'、'.join(labels[k] for k in missing)}？比如说明天晚上 7 点，4 位。"
        return (
            "Sure — could you tell me "
            + ", ".join(labels_en[k] for k in missing)
            + "? For example: tomorrow at 7 pm for 4 guests."
        )


def build_llm(settings: Settings):
    """Return a real client when keys are configured, else the mock."""
    if settings.llm_provider == "mock" or not settings.llm_api_key:
        return MockLLM()
    return OpenAICompatibleLLM(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
