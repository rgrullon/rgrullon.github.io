"""The rolling schedule: when each session was planned, and when it will really happen.

Every study week has four sessions in order: three lessons, then the Thursday reading lab
and checkpoint. Sessions only happen Monday to Thursday, never on a day off.

- planned:   where the session lands if you never miss one. Holidays and your trip are
             skipped, and catch-up weeks are left empty as buffer.
- projected: where it lands given what you've actually logged. Anything not done moves
             to the next free session (today at the earliest), and everything after it
             shifts with it. Catch-up weeks absorb the slip, so you can get back on plan.
             Work ahead (any day, Friday to Sunday included) and the rest moves up by the
             same number of sessions. Set schedule.move_up: false to keep the dates instead.

Used by build_pages.py (site pages and the calendar feed) and notify.py (reminders).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from zoneinfo import ZoneInfo

SESSION_WEEKDAYS = {0, 1, 2, 3}  # Monday to Thursday
DEFAULTS = {"timezone": "America/New_York", "study_time": "19:00", "session_minutes": 90, "move_up": True}


@dataclass
class Session:
    key: str            # a day id, or "<week key>:thu" for the Thursday session
    kind: str           # "lesson" or "thursday"
    week: object        # the Week it belongs to
    day: object = None  # the Day, for lessons
    done: bool = False
    done_on: dt.date | None = None
    planned: dt.date | None = None
    projected: dt.date | None = None

    @property
    def label(self) -> str:
        if self.kind == "lesson":
            return f"Day {self.day.n} · {self.day.title}"
        return f"Week {self.week.n} · Code reading lab + checkpoint"

    @property
    def anchor(self) -> str:
        return f"day-{self.day.n}" if self.kind == "lesson" else "code-reading-lab"

    @property
    def moved(self) -> bool:
        return not self.done and self.projected != self.planned

    @property
    def moved_up(self) -> bool:
        return self.moved and self.projected < self.planned


def _date(value) -> dt.date:
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value).strip())


def parse_days_off(entries) -> set[dt.date]:
    """Accepts 2027-05-31, "2027-03-25..2027-04-14", or {date|from+to: ..., note: ...}."""
    days: set[dt.date] = set()
    for entry in entries or []:
        if isinstance(entry, dict):
            if "date" in entry:
                start = end = _date(entry["date"])
            else:
                start, end = _date(entry["from"]), _date(entry["to"])
        elif isinstance(entry, str) and ".." in entry:
            a, b = entry.split("..", 1)
            start, end = _date(a), _date(b)
        else:
            start = end = _date(entry)
        if end < start:
            raise ValueError(f"days_off range ends before it starts: {entry}")
        while start <= end:
            days.add(start)
            start += dt.timedelta(days=1)
    return days


def settings(progress: dict) -> dict:
    return {**DEFAULTS, **((progress or {}).get("schedule") or {})}


def today_in(tz_name: str) -> dt.date:
    return dt.datetime.now(ZoneInfo(tz_name)).date()


def _week_kind(weeks, day: dt.date) -> str:
    for w in weeks:
        if w.start <= day <= w.start + dt.timedelta(days=6):
            return w.kind
    return "study"  # past the end of the plan: slipped sessions still need somewhere to go


def _is_session_day(day, weeks, off, use_catchup) -> bool:
    if day.weekday() not in SESSION_WEEKDAYS or day in off:
        return False
    kind = _week_kind(weeks, day)
    return kind == "study" or (kind == "catchup" and use_catchup)


def _first_session_on_or_after(day, weeks, off, use_catchup) -> dt.date:
    for _ in range(3000):
        if _is_session_day(day, weeks, off, use_catchup):
            return day
        day += dt.timedelta(days=1)
    raise RuntimeError("no free session day found within 3000 days")


def build(weeks, progress: dict, plan_off: set[dt.date], personal_off: set[dt.date], today: dt.date) -> list[Session]:
    """Make every session and fill in its planned and projected dates."""
    days_log = (progress or {}).get("days") or {}
    checkpoints = (progress or {}).get("checkpoints") or {}
    sessions: list[Session] = []
    for w in weeks:
        if not w.n:
            continue
        for d in w.days:
            entry = days_log.get(d.id) or {}
            done = entry.get("status") == "done"
            sessions.append(Session(d.id, "lesson", w, d, done, _date(entry["date"]) if done and entry.get("date") else None))
        cp = checkpoints.get(w.key) or {}
        sessions.append(Session(f"{w.key}:thu", "thursday", w, None, bool(cp.get("passed")),
                                _date(cp["date"]) if cp.get("passed") and cp.get("date") else None))

    # Planned: back to back from the first Monday, skipping days off, vacation and catch-up weeks.
    day = weeks[0].start
    for s in sessions:
        day = _first_session_on_or_after(day, weeks, plan_off, use_catchup=False)
        s.planned = day
        day += dt.timedelta(days=1)

    # Projected: done sessions stay where they happened; the rest go to the next free day.
    # Each open session waits for its planned date, unless you're ahead: then it may take the
    # planned date of the session `credit` places earlier, so extra work pulls everything up.
    off = plan_off | personal_off
    credit = sessions_ahead(sessions, today) if settings(progress)["move_up"] else 0
    cursor: dt.date | None = None
    for i, s in enumerate(sessions):
        if s.done:
            s.projected = s.done_on or s.planned
            cursor = s.projected if cursor is None else max(cursor, s.projected)
            continue
        floor = sessions[max(0, i - credit)].planned
        earliest = max(floor, today, cursor + dt.timedelta(days=1) if cursor else floor)
        s.projected = _first_session_on_or_after(earliest, weeks, off, use_catchup=True)
        cursor = s.projected

    for w in weeks:  # each study week's date range comes from its planned sessions
        own = [s.planned for s in sessions if s.week is w]
        if own:
            w.first, w.last = min(own), max(own)
    return sessions


def sessions_ahead(sessions: list[Session], today: dt.date) -> int:
    """Sessions done beyond what the plan expects by now (0 if on track or behind).

    "By now" means everything planned before today, plus today's session if you did it today:
    finishing today's lesson tonight is on track, not ahead. Doing it on Saturday was ahead.
    """
    due = sum(1 for s in sessions if s.planned < today or (s.planned == today and s.done_on == today))
    return max(0, sum(1 for s in sessions if s.done) - due)


def status(sessions: list[Session], today: dt.date) -> dict:
    """What's due today, how far behind or ahead you are, and where the finish line is now."""
    open_ = [s for s in sessions if not s.done]
    behind = [s for s in open_ if s.planned < today]
    return {
        "today": [s for s in open_ if s.projected == today],
        "next": open_[0] if open_ else None,
        "behind": len(behind),
        "ahead": sessions_ahead(sessions, today),
        "finish_planned": sessions[-1].planned,
        "finish_projected": sessions[-1].projected,
        "done": len(sessions) - len(open_),
        "total": len(sessions),
    }


def day_label(day: dt.date, year: bool = False) -> str:
    text = f"{day:%a}, {day:%b} {day.day}"
    return f"{text}, {day.year}" if year else text


def summary_line(st: dict) -> str:
    if st["next"] is None:
        return "Program complete."
    finish = day_label(st["finish_projected"], year=True)
    if st["behind"]:
        n = st["behind"]
        lead = f"{n} session{'s' if n != 1 else ''} behind. Unfinished sessions moved forward"
        if st["finish_projected"] == st["finish_planned"]:
            return f"{lead}; the catch-up weeks absorb it, so you still finish {finish}."
        return f"{lead}; finish is now {finish} (planned {day_label(st['finish_planned'], year=True)})."
    if st["ahead"]:
        lead = f"{st['ahead']} session{'s' if st['ahead'] != 1 else ''} ahead"
        if st["finish_projected"] < st["finish_planned"]:
            return f"{lead}. Finish moved up to {finish} (planned {day_label(st['finish_planned'], year=True)})."
        return f"{lead}. Finish: {finish}."
    return f"On track. Finish: {finish}."


# ---------------------------------------------------------------------------
# Calendar feed (.ics) — subscribe once and your calendar follows every shift
# ---------------------------------------------------------------------------

def _ics_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, raw = [], line.encode("utf-8")
    while len(raw) > 75:
        cut = 75 if not out else 74
        while cut > 0 and (raw[cut] & 0xC0) == 0x80:  # never split a UTF-8 character
            cut -= 1
        out.append(raw[:cut].decode("utf-8"))
        raw = raw[cut:]
    out.append(raw.decode("utf-8"))
    return "\r\n ".join(out)


def ics(sessions: list[Session], cfg: dict, site_url: str | None, now: dt.datetime) -> str:
    tz = ZoneInfo(cfg["timezone"])
    hour, minute = (int(x) for x in str(cfg["study_time"]).split(":"))
    length = dt.timedelta(minutes=int(cfg["session_minutes"]))
    stamp = now.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//learning-log//schedule//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Learning plan", "X-PUBLISHED-TTL:PT6H", "REFRESH-INTERVAL;VALUE=DURATION:PT6H"]
    for s in sessions:
        start = dt.datetime.combine(s.projected, dt.time(hour, minute), tz)
        end = start + length
        url = f"{site_url.rstrip('/')}/plan/{s.week.slug}/#{s.anchor}" if site_url else ""
        summary = ("✓ " if s.done else "") + s.label
        desc = f"Planned {day_label(s.planned)}." + (f" Moved to {day_label(s.projected)}." if s.moved else "")
        if url:
            desc += f"\n{url}"
        lines += ["BEGIN:VEVENT", f"UID:{s.key}@learning-log", f"DTSTAMP:{stamp}",
                  f"DTSTART:{start.astimezone(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
                  f"DTEND:{end.astimezone(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
                  f"SUMMARY:{_ics_text(summary)}", f"DESCRIPTION:{_ics_text(desc)}"]
        if url:
            lines.append(f"URL:{url}")
        if not s.done:
            lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_ics_text(s.label)}", "TRIGGER:-PT15M", "END:VALARM"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
