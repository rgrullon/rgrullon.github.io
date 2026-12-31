"""The Dashboard page: every lesson as a square, plus a panel to browse them.

Python writes the parts that work without JavaScript (the numbers, the route of squares, the
activity grid) into docs/dashboard.md, and the lesson details into docs/dashboard.json.
docs/javascripts/dashboard.js reads that file and draws the list and the lesson card.
Nothing here is typed by hand: it all comes from data/plan.yaml and data/progress.yaml.
"""

from __future__ import annotations

import datetime as dt
import json
from html import escape

import timeline

# One colour per phase: (light theme, dark theme). Neighbours were checked to stay distinct for
# colour-blind readers in both themes, so keep the order if you change one.
COLORS = {
    "linux": ("#0b6fc2", "#2f86e0"),
    "python": ("#008a17", "#5aa820"),
    "pyplus": ("#9a6b00", "#c78a10"),
    "cicd": ("#8b2fa0", "#b05cc8"),
    "iac": ("#c42f7c", "#dd4f95"),
    "k8s": ("#008f79", "#00a888"),
    "azure": ("#007fa3", "#0795bd"),
    "security": ("#c8262b", "#e5484d"),
    "ai": ("#5b3fd0", "#9887ef"),
    "capstone": ("#d9480f", "#e8702f"),
}
OTHER = ("#5f6b76", "#9aa4ad")  # a phase added later, until it gets a colour above
SHORT = {"linux": "Bash", "python": "Python", "pyplus": "Python+", "cicd": "CI/CD", "iac": "IaC", "k8s": "Kubernetes",
         "azure": "Azure", "security": "Security", "ai": "AI", "capstone": "Capstone"}
GRID_WEEKS = 26


def _style(key: str) -> str:
    light, dark = COLORS.get(key, OTHER)
    return f"--pl:{light};--pd:{dark}"


def _monday(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def done_dates(sessions) -> list[dt.date]:
    return [s.done_on for s in sessions if s.done and s.done_on]


def week_streak(sessions, weeks, days_off: set[dt.date], today: dt.date) -> int:
    """Study weeks in a row with at least one session done. Trips, catch-up weeks and a week that's still open don't break it."""
    worked = {_monday(d) for d in done_dates(sessions)}
    if not worked:
        return 0
    free = {w.start for w in weeks if w.kind != "study"}
    week, streak = _monday(today), 0
    while week >= min(worked):
        if week in worked:
            streak += 1
        elif week != _monday(today) and week not in free and not all(week + dt.timedelta(days=i) in days_off for i in range(4)):
            break
        week -= dt.timedelta(weeks=1)
    return streak


def _figures(st: dict, stats: dict, streak: int) -> str:
    pct = round(100 * st["done"] / st["total"]) if st["total"] else 0
    ready = sum(stats[f"{k}_ready"] for k in ("inter", "devops", "security"))
    total = sum(stats[f"{k}_total"] for k in ("inter", "devops", "security"))
    boxes = [
        ("Complete", f"{pct}%", ""),
        ("Lessons done", stats["days_done"], f"/{stats['days_total']}"),
        ("Streak", streak, " week" if streak == 1 else " weeks"),
        ("Skills ready", ready, f"/{total}"),
    ]
    return '<dl class="db-figures">' + "".join(
        f"<div><dt>{a}</dt><dd>{b}<small>{c}</small></dd></div>" for a, b, c in boxes) + "</dl>"


def _route(plan: dict, weeks, entry, next_id: str | None) -> str:
    legs = []
    for p in plan["phases"]:
        cells, done, total = [], 0, 0
        for w in (w for w in weeks if w.phase is p):
            for d in w.days:
                status = entry(d).get("status", "")
                done, total = done + (status == "done"), total + 1
                classes = " ".join(c for c in ("db-cell", status, "project" if d.project else "", "here" if d.id == next_id else "") if c)
                cells.append(f'<a class="{classes}" tabindex="-1" data-day="{d.n}" href="plan/{w.slug}/#day-{d.n}" '
                             f'title="{escape(f"Day {d.n} · {d.title}")}"></a>')
        legs.append(f'<div class="db-leg" style="{_style(p["key"])};flex-grow:{total}">'
                    f'<div class="db-cells" aria-hidden="true">{"".join(cells)}</div>'
                    f'<div class="db-leg-label"><b>{escape(SHORT.get(p["key"], p["name"]))}</b><span>{done}/{total}</span></div></div>')
    return f'<div class="db-route">{"".join(legs)}</div>'


def _activity(sessions, first: dt.date, today: dt.date) -> str:
    counts: dict[dt.date, int] = {}
    for d in done_dates(sessions):
        counts[d] = counts.get(d, 0) + 1
    start = max(_monday(first), _monday(today) - dt.timedelta(weeks=GRID_WEEKS - 1))
    if counts:
        start = min(start, max(_monday(min(counts)), _monday(today) - dt.timedelta(weeks=GRID_WEEKS - 1)))
    squares, months, seen = [], [], None
    for col in range(GRID_WEEKS):
        monday = start + dt.timedelta(weeks=col)
        if monday.month != seen:
            seen = monday.month
            if not months or col - months[-1][0] >= 3:  # leave room so labels never touch
                months.append((col, f"{monday:%b}"))
        for row in range(7):
            day = monday + dt.timedelta(days=row)
            n = counts.get(day, 0)
            classes = f"db-sq l{min(n, 3)}" + (" future" if day > today else "") + (" today" if day == today else "")
            squares.append(f'<span class="{classes}" title="{timeline.day_label(day)}: {n} done"></span>')
    labels = "".join(f'<span style="grid-column:{c + 1}/span 3">{m}</span>' for c, m in months)
    logged = sum(counts.values())
    note = (f"{logged} session{'s' if logged != 1 else ''} logged. Each column is a week, Monday at the top. A stronger color means more done that day."
            if logged else f"Nothing logged yet. This starts filling in on {timeline.day_label(first)}. Each column is a week, Monday at the top.")
    return (f'<div class="db-activity"><div class="db-months" aria-hidden="true">{labels}</div>'
            f'<div class="db-grid" role="img" aria-label="{logged} sessions logged">{"".join(squares)}</div></div>\n'
            f'<p class="db-note">{note}</p>')


def page(plan: dict, weeks, entry, stats: dict, sessions, st: dict, days_off: set[dt.date], today: dt.date) -> str:
    nxt = next((s for s in sessions if s.kind == "lesson" and not s.done), None)
    return "\n".join([
        "---", "hide:", "  - navigation", "  - toc", "---", "",
        "# Dashboard", "",
        '<link rel="stylesheet" href="stylesheets/dashboard.css">', "",
        '<div class="db" id="db-root" data-src="../dashboard.json">',
        '<div class="db-top">',
        f'<p class="db-lede">{stats["days_total"]} lessons from Bash to Kubernetes to AI, on OpenStack and Ceph. '
        f'Every square is a lesson and every circle is a project. They fill in as the work gets done.<br><b>{escape(timeline.summary_line(st))}</b></p>',
        _figures(st, stats, week_streak(sessions, weeks, days_off, today)),
        "</div>",
        _route(plan, weeks, entry, nxt.key if nxt else None),
        '<div class="db-plan" id="db-plan"><p class="db-note"><a href="plan/">Browse the plan</a></p></div>',
        "</div>", "",
        "## Activity", "",
        _activity(sessions, sessions[0].planned, today), "",
        "More detail: [Progress](progress.md) · [Skills](skills.md) · [Projects](projects/index.md) · [Security](security.md)", "",
        '<script src="javascripts/dashboard.js"></script>', "",
    ])


def data(plan: dict, weeks, progress: dict, entry, sess: dict, modes: dict, prompts: dict, edit_url: str | None) -> str:
    """Everything the lesson browser shows. `prompts` holds the functions that write the Claude prompts."""
    def when(session) -> str:
        if session.done:
            return f"Done {timeline.day_label(session.done_on)}" if session.done_on else "Done"
        return f"Planned {timeline.day_label(session.projected)}"

    phases = []
    for p in plan["phases"]:
        own = []
        for w in (w for w in weeks if w.phase is p):
            cp = (progress.get("checkpoints") or {}).get(w.key) or {}
            days = []
            for d in w.days:
                e = entry(d)
                item = {
                    "id": d.id, "n": d.n, "title": d.title, "when": when(sess[d.id]), "status": e.get("status", ""),
                    "core": d.core, "lab": d.lab, "reading": d.reading, "prompt": prompts["lesson"](d, p["mode"]),
                    "project": d.project, "noAI": d.no_ai, "practice": d.practice, "note": e.get("note", ""), "link": e.get("link", ""),
                    "secure": {"title": d.secure["title"], "time": d.secure.get("time", "15–20 min")} if d.secure else None,
                }
                days.append({k: v for k, v in item.items() if v})
            own.append({
                "key": w.key, "n": w.n, "title": w.title, "url": f"../plan/{w.slug}/", "days": days,
                "checkpoint": {
                    "when": when(sess[f"{w.key}:thu"]), "passed": bool(cp.get("passed")), "note": cp.get("note", ""),
                    "lab": w.reading_lab, "mustKnow": (w.checkpoint or {}).get("mustKnow", []),
                    "drill": (w.checkpoint or {}).get("drill", ""), "prompt": prompts["checkpoint"](w),
                },
            })
        label, rule = modes[p["mode"]]
        phases.append({"name": p["name"], "short": SHORT.get(p["key"], p["name"]), "style": _style(p["key"]), "mode": [label, rule], "weeks": own})
    return json.dumps({"edit": edit_url, "phases": phases}, ensure_ascii=False, separators=(",", ":")) + "\n"
