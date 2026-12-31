#!/usr/bin/env python3
"""Turn data/plan.yaml + data/progress.yaml into the site's Markdown pages.

Usage:
    python scripts/build_pages.py          # validate, then write pages into docs/
    python scripts/build_pages.py --check  # validate only (CI runs this on every push)

Run it before `zensical serve` or `zensical build`. The pages it writes are listed in
.gitignore: the YAML files are the source of truth, the Markdown is generated.

This file is also the Week 18 code reading lab: it was written by AI, and your job
is to explain every function in your own words.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from urllib.parse import quote
from dataclasses import dataclass, field
from pathlib import Path

import yaml

import dashboard  # scripts/dashboard.py: the Dashboard page and its data
import timeline  # scripts/timeline.py: the rolling schedule and calendar feed

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DOCS = ROOT / "docs"
CONFIG = ROOT / "zensical.toml"
NAV_BEGIN = "# BEGIN GENERATED NAV"
NAV_END = "# END GENERATED NAV"

# How AI may be used in each phase. The key is the `mode` field in plan.yaml.
AI_MODES = {
    "tutor": ("AI as tutor", "AI explains and quizzes. You write the labs."),
    "pair": ("AI as pair", "You write it first, AI reviews. Keep only what you can explain."),
    "build": ("AI in the build", "Build with AI. Commit nothing you can't explain and test."),
}
CERT_STATUS = {"studying": "Studying", "booked": "Booked", "passed": "Passed"}
LEVELS = ["Not yet", "Can follow it", "Can do it with docs", "Can do it from memory and teach it"]
WEEKDAYS = ["Mon", "Tue", "Wed"]  # lessons; Thursday is the reading lab and checkpoint; Fri–Sun off


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class Day:
    id: str
    n: int  # running day number across the whole program
    title: str
    lab: str  # "Do it": the hands-on task
    watch_first: list[dict] = field(default_factory=list)  # up to three short animated lessons to see before this one
    core: str = ""  # the one idea to understand, in a sentence or two
    visual: str = ""  # optional Mermaid diagram of that idea
    how: list[str] = field(default_factory=list)  # how it works: the mechanics, a few bullets
    example: dict | None = None  # {"lang": "bash", "code": "..."}: a short worked example
    output: str = ""  # what you'll see when the example runs (a sample from a lab)
    watch: str = ""  # how to watch it happen yourself (bash -x, --diff, plan, -w ...)
    step: str = ""  # self-contained Python for a "step through it" Python Tutor link
    pitfall: str = ""  # the most common mistake
    checks: list[dict] = field(default_factory=list)  # [{"q": ..., "a": ...}]: test yourself
    secure: dict | None = None  # a security step on this topic: {title, why, do} plus optional run, lang, see, time
    reading: list[dict] = field(default_factory=list)  # up to two links
    project: bool = False
    no_ai: bool = False
    practice: bool = False  # a "rebuild it from memory" session


@dataclass
class Week:
    key: str
    n: int | None  # None for catch-up and break weeks
    start: dt.date
    phase: dict | None
    title: str
    theme: str = ""
    days: list[Day] = field(default_factory=list)
    checkpoint: dict | None = None
    reading_lab: str = ""
    kind: str = "study"  # "study", "catchup" or "break"
    note: str = ""

    @property
    def end(self) -> dt.date:
        return self.start + dt.timedelta(days=6)

    @property
    def slug(self) -> str:
        return f"week-{self.n:02d}" if self.n else self.key

    @property
    def path(self) -> str:
        return f"plan/{self.slug}.md"


def to_date(value) -> dt.date | None:
    """YAML gives us date objects for unquoted 2027-01-11 and strings for quoted ones."""
    if value in (None, ""):
        return None
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(str(value))


def schedule(plan: dict) -> list[Week]:
    """Give every week its number and dates, and every day its running number."""
    phases = {p["key"]: p for p in plan["phases"]}
    start = to_date(plan["start"])
    weeks: list[Week] = []
    week_n = day_n = 0
    counts = {"catchup": 0, "break": 0}
    for i, raw in enumerate(plan["weeks"]):
        week_start = start + dt.timedelta(weeks=i)
        kind = "catchup" if raw.get("catchup") else "break" if raw.get("break") else "study"
        if kind != "study":
            counts[kind] += 1
            default = "Catch-up week" if kind == "catchup" else "Break"
            weeks.append(Week(
                key=f"{'catch-up' if kind == 'catchup' else 'break'}-{counts[kind]}", n=None, start=week_start,
                phase=None, title=raw.get("title", default), kind=kind, note=raw.get("note", ""),
            ))
            continue
        week_n += 1
        days = []
        for d in raw["days"]:
            day_n += 1
            days.append(Day(n=day_n, **d))
        weeks.append(Week(
            key=raw["key"], n=week_n, start=week_start, phase=phases[raw["phase"]], title=raw["title"],
            theme=raw.get("theme", ""), days=days, checkpoint=raw.get("checkpoint"), reading_lab=raw.get("reading_lab", ""),
        ))
    return weeks


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

URL = re.compile(r"^https?://\S+$")


def validate(plan: dict, progress: dict, weeks: list[Week]) -> list[str]:
    """Return a list of problems. An empty list means everything is consistent."""
    errors: list[str] = []
    day_ids = {d.id for w in weeks for d in w.days}
    loggable = day_ids | {d["id"] for d in plan.get("optional", [])}  # optional extras can be logged too
    week_keys = {w.key for w in weeks if w.n}
    skill_ids = {s["id"] for s in plan["skills"]}
    prep_ids = {t["id"] for p in plan["prep"] for t in p["tasks"]}
    certs = (plan.get("certs") or {}).get("list") or []
    cert_ids = {c["id"] for c in certs}

    if len(day_ids) != sum(len(w.days) for w in weeks):
        errors.append("plan.yaml has duplicate day ids")
    for d in (d for w in weeks for d in w.days):
        if any(not (isinstance(c, dict) and c.get("q") and c.get("a")) for c in d.checks):
            errors.append(f"day {d.id}: every check needs both q and a")
        if d.example is not None and not (isinstance(d.example, dict) and d.example.get("code")):
            errors.append(f"day {d.id}: example needs lang and code")
        if d.secure is not None and not all(d.secure.get(k) for k in ("title", "why", "do")):
            errors.append(f"day {d.id}: secure needs a title, why and do")
        if len(d.reading) > 2:
            errors.append(f"day {d.id}: keep reading to 2 links")
        if len(d.watch_first) > 3:
            errors.append(f"day {d.id}: keep watch_first to 3 links")
    for s in plan["skills"]:
        for ref in s["taught"]:
            if ref not in day_ids and ref not in week_keys:
                errors.append(f"skill {s['id']} points at unknown day or week '{ref}'")

    for step in (plan.get("security") or {}).get("build") or []:
        if step["day"] not in day_ids:
            errors.append(f"security.build points at unknown day '{step['day']}'")
    for c in certs:
        if c["after"] not in week_keys:
            errors.append(f"cert {c['id']}: 'after' points at unknown week '{c['after']}'")

    def check_url(where: str, value) -> None:
        if value and not URL.match(str(value)):
            errors.append(f"{where} must be a full http(s):// link")

    def check_date(where: str, value) -> None:
        try:
            to_date(value)
        except ValueError:
            errors.append(f"{where} must be a date like 2027-01-11")

    for key, entry in (progress.get("days") or {}).items():
        if key not in loggable:
            errors.append(f"days: unknown day id '{key}'")
            continue
        entry = entry or {}
        if entry.get("status") not in ("doing", "done"):
            errors.append(f"days.{key}.status must be 'doing' or 'done'")
        check_date(f"days.{key}.date", entry.get("date"))
        check_url(f"days.{key}.link", entry.get("link"))
    for key, entry in (progress.get("checkpoints") or {}).items():
        if key not in week_keys:
            errors.append(f"checkpoints: unknown week key '{key}'")
        check_date(f"checkpoints.{key}.date", (entry or {}).get("date"))
    for key, entry in (progress.get("reading_labs") or {}).items():
        if key not in week_keys:
            errors.append(f"reading_labs: unknown week key '{key}'")
        check_url(f"reading_labs.{key}.link", (entry or {}).get("link"))
    for key, entry in (progress.get("skills") or {}).items():
        if key not in skill_ids:
            errors.append(f"skills: unknown skill id '{key}'")
            continue
        if (entry or {}).get("level", 0) not in (0, 1, 2, 3):
            errors.append(f"skills.{key}.level must be 0, 1, 2 or 3")
        check_url(f"skills.{key}.evidence", (entry or {}).get("evidence"))
    for key, entry in (progress.get("certs") or {}).items():
        if key not in cert_ids:
            errors.append(f"certs: unknown cert id '{key}'")
            continue
        if (entry or {}).get("status") not in CERT_STATUS:
            errors.append(f"certs.{key}.status must be one of: {', '.join(CERT_STATUS)}")
        check_date(f"certs.{key}.date", (entry or {}).get("date"))
        check_url(f"certs.{key}.link", (entry or {}).get("link"))
    for key in (progress.get("prep") or {}):
        if key not in prep_ids:
            errors.append(f"prep: unknown task id '{key}'")
    for key in ("github", "linkedin"):
        check_url(f"profile.{key}", (progress.get("profile") or {}).get(key))
    for where, entries in (("plan.yaml days_off", plan.get("days_off")), ("progress.yaml days_off", progress.get("days_off"))):
        try:
            timeline.parse_days_off(entries)
        except (ValueError, KeyError, TypeError) as e:
            errors.append(f"{where}: {e} (use 2027-02-03 or \"2027-02-03..2027-02-05\")")
    cfg = timeline.settings(progress)
    try:
        timeline.ZoneInfo(str(cfg["timezone"]))
    except Exception:
        errors.append(f"schedule.timezone '{cfg['timezone']}' isn't a known time zone (try America/New_York)")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(cfg["study_time"])):
        errors.append("schedule.study_time must look like \"19:00\"")
    if not str(cfg["session_minutes"]).isdigit():
        errors.append("schedule.session_minutes must be a whole number")
    if not isinstance(cfg["move_up"], bool):
        errors.append("schedule.move_up must be true or false")
    return errors


# ---------------------------------------------------------------------------
# Small formatting helpers
# ---------------------------------------------------------------------------

def fmt(d: dt.date | None, year: bool = False) -> str:
    if not d:
        return ""
    return f"{d:%b} {d.day}, {d.year}" if year else f"{d:%b} {d.day}"


def date_range(w: Week) -> str:
    first, last = getattr(w, "first", None), getattr(w, "last", None)  # set by timeline.build for study weeks
    if first and last:
        return f"{fmt(first)} – {fmt(last, year=True)}"
    return f"{fmt(w.start)} – {fmt(w.end, year=True)}"


def when(s) -> str:
    """'Planned Tue, Jan 12' plus where it moved to, for a timeline.Session."""
    if s.done:
        return ""
    text = f" · Planned {timeline.day_label(s.planned)}"
    if s.moved:
        text += f" · **moved {'up ' if s.moved_up else ''}to {timeline.day_label(s.projected)}**"
    return text


def site_url() -> str | None:
    """The public URL from zensical.toml, or None while it's still the placeholder."""
    m = re.search(r'^site_url\s*=\s*"([^"]+)"', CONFIG.read_text(), re.M)
    return m.group(1) if m and "YOUR-GITHUB-USERNAME" not in m.group(1) else None


def progress_edit_url(progress: dict) -> str | None:
    """GitHub's edit page for progress.yaml, when the site is a github.io user site and the profile has a GitHub link."""
    host, github = (site_url() or "").removeprefix("https://").strip("/"), (progress.get("profile") or {}).get("github")
    return f"{github.rstrip('/')}/{host}/edit/main/data/progress.yaml" if github and host.endswith(".github.io") else None


def indent(text: str, spaces: int = 4) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else line for line in text.splitlines())


def cell(text: str) -> str:
    """Make text safe inside a Markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def day_entry(progress: dict, day: Day) -> dict:
    return (progress.get("days") or {}).get(day.id) or {}


def is_done(progress: dict, day: Day) -> bool:
    return day_entry(progress, day).get("status") == "done"


def status_badge(entry: dict) -> str:
    status, date = entry.get("status"), to_date(entry.get("date"))
    if status == "done":
        return f'<span class="ll-badge ll-done">Done · {fmt(date)}</span>' if date else '<span class="ll-badge ll-done">Done</span>'
    if status == "doing":
        return '<span class="ll-badge ll-doing">In progress</span>'
    return '<span class="ll-badge">Not started</span>'


def dots(level: int) -> str:
    return f'<span class="ll-dots" title="{LEVELS[level]}">' + "●" * level + "○" * (3 - level) + "</span>"


def bar(done: int, total: int) -> str:
    pct = round(100 * done / total) if total else 0
    return f'<span class="ll-bar"><span style="width:{pct}%"></span></span>'


# ---------------------------------------------------------------------------
# Prompts you copy into Claude
# ---------------------------------------------------------------------------

def learning_prompt(day: Day, mode: str) -> str:
    """A short prompt to paste into Claude. Kept brief on purpose: one job per prompt."""
    if day.practice:
        return (
            "(No AI until you're done.) I rebuilt this from memory. Here's mine and the original. "
            "What did I miss, why does it matter, and what two short drills would close the gap?"
        )
    if day.no_ai:
        return (
            f'(No AI until it works.) Review my "{day.title}". Rank bugs and missing tests by severity. '
            "Ask me questions; don't rewrite it."
        )
    if day.project and mode != "build":
        return (
            f'I\'m building "{day.title}": {day.lab}\n\n'
            "Don't write it. First walk me through what it looks like running: inputs, each step, outputs. "
            "Then ask how I'll structure it, push on weak spots, and list the edge cases to test."
        )
    if mode == "tutor":
        return (
            f'Show me "{day.title}" in action first: one short, real example and the exact output it produces, '
            f"step by step. Then explain why it behaved that way, for a Linux/OpenStack engineer. Core idea: {day.core}\n\n"
            "Then quiz me with 3 questions, one at a time. Don't write my lab."
        )
    if mode == "pair":
        return (
            f'Show me "{day.title}" in action first: a short example and its output. Then the core idea and the '
            f"common mistakes. I'll write the lab myself, then paste it for review: {day.lab}"
        )
    return (
        f'Help me build "{day.title}": {day.lab}\n\n'
        "First show me a tiny working version and its output, so I can see the flow. Then ask questions, propose "
        "the full approach with its safety checks, and build it in small pieces, waiting for me to explain each one back."
    )


def reading_prompt(week: Week) -> str:
    return (
        f"Write this the way a senior engineer would, with no comments:\n\n{week.reading_lab}\n\n"
        "Then stop. I'll explain it line by line. Grade me, then ask 3 'what happens if…' questions."
    )


def checkpoint_prompt(week: Week) -> str:
    items = "\n".join(f"- {m}" for m in week.checkpoint["mustKnow"])
    return (
        f'Quiz me on "{week.title}" without notes:\n{items}\n\n'
        "One question at a time, getting harder. No answers until I try. End with pass/fail per item."
    )


def prompt_block(title: str, prompt: str) -> str:
    return f'??? tip "{title}"\n\n    ```text\n{indent(prompt, 4)}\n    ```\n'


def mermaid(src: str) -> str:
    return f"```mermaid\n{src.strip()}\n```\n"


def tutor_url(code: str) -> str:
    """A Python Tutor link that opens the code ready to step through, one line at a time."""
    return f"https://pythontutor.com/visualize.html?via=ai#code={quote(code, safe='')}&mode=display&py=311"


def watch_block(d: Day) -> list[str]:
    """The watch-it-first block: the example, what it prints, and how to watch it yourself."""
    out = []
    if d.example:
        out.append("**Watch it run**\n" if d.output else "**See it first**\n")
        out.append(f'```{d.example.get("lang", "text")} title="Example"\n{d.example["code"].rstrip()}\n```\n')
        if d.output:
            out.append(f'```text title="What you\'ll see"\n{d.output.rstrip()}\n```\n')
    if d.watch:
        out.append(f":material-eye-outline: **Watch it yourself:** {d.watch}\n")
    if d.step:
        same = d.example and d.step.strip() == d.example["code"].strip()
        label = "Step through this example" if same else "Step through a mini version"
        out.append(f"[:material-play-circle-outline: {label} in Python Tutor]({tutor_url(d.step)})"
                   "{ .md-button target=_blank rel=noopener }\n")
    return out


def secure_block(d: Day) -> str:
    """The security step for a lesson, boxed so it reads as its own small task. Also watch-it-first."""
    s = d.secure
    body = []
    if s.get("run"):
        body.append(f'```{s.get("lang", "bash")} title="Run it"\n{s["run"].rstrip()}\n```\n')
    if s.get("see"):
        body.append(f'```text title="What you\'ll see"\n{s["see"].rstrip()}\n```\n')
    body += [f"**Why it matters.** {s['why']}\n", f"**Do it.** {s['do']}"]
    return f'!!! example "Security step: {s["title"]} · {s.get("time", "15–20 min")}"\n\n' + indent("\n".join(body)) + "\n"


def reading_line(reading: list[dict]) -> str:
    links = [f"[{r['title']}]({r['url']})" if r.get("url") else r["title"] for r in reading]
    return ("**Read:** " + " · ".join(links) + "\n") if links else ""


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def render_week(w: Week, weeks: list[Week], progress: dict, sess: dict) -> str:
    if not w.n:
        return render_catchup(w, weeks, progress)
    mode_label, mode_rule = AI_MODES[w.phase["mode"]]
    done = sum(is_done(progress, d) for d in w.days)
    out = [
        f"# Week {w.n} · {w.title}\n",
        f"**{date_range(w)}** · {w.phase['name']} · {done} of {len(w.days)} done · "
        f"*{mode_label}: {mode_rule}*\n",
    ]
    for d in w.days:
        out.append(render_lesson(d, w, progress, sess[d.id]))
    lab = (progress.get("reading_labs") or {}).get(w.key) or {}
    thu = sess[f"{w.key}:thu"]
    out.append(f"## {thu.planned:%a} · Read AI code {{ #code-reading-lab }}\n")
    state = ("✅ Done" + (f" · [annotated code]({lab['link']})" if lab.get("link") else "")) if lab.get("done") else "Not done yet"
    out.append(state + when(thu) + "\n")
    out.append(f"{w.reading_lab} Save your annotated copy in `reading-labs/`.\n")
    out.append(prompt_block("Claude prompt", reading_prompt(w)))
    cp = (progress.get("checkpoints") or {}).get(w.key) or {}
    out.append(f"## {thu.planned:%a} · Checkpoint {{ #checkpoint }}\n")
    out.append((f'<span class="ll-badge ll-done">Passed · {fmt(to_date(cp.get("date")))}</span>' if cp.get("passed") else '<span class="ll-badge">Not passed yet</span>') + "\n")
    out.append("Without notes:\n")
    mark = "x" if cp.get("passed") else " "
    out.append("\n".join(f"- [{mark}] {m}" for m in w.checkpoint["mustKnow"]) + "\n")
    out.append(f"**Prove it:** {w.checkpoint['drill']}\n")
    if cp.get("note"):
        out.append(f"**Notes:** {cp['note']}\n")
    out.append(prompt_block("Claude prompt", checkpoint_prompt(w)))
    return "\n".join(out)


def render_lesson(d: Day, w: Week, progress: dict, s) -> str:
    """One lesson, watch-it-first: see it run, then the picture, what happened, how it works, then do it."""
    entry = day_entry(progress, d)
    tags = (" · Project" if d.project else "") + (" · No AI" if d.no_ai else "") + (" · Practice" if d.practice else "")
    out = [f"## {s.planned:%a} · Day {d.n} · {d.title} {{ #day-{d.n} }}\n", f"{status_badge(entry)}{tags}{when(s)}\n"]
    if d.watch_first:
        links = " · ".join(f"[{x['title']}]({x['url']})" for x in d.watch_first)
        out.append(f":material-play-box-multiple-outline: **Watch first:** {links}\n")
    if d.example:
        out += watch_block(d)
    if d.visual:
        out.append(mermaid(d.visual))
    if d.core:
        out.append(f"**{'What just happened.' if d.example else 'Core idea.'}** {d.core}\n")
    if d.how:
        label = "How to practice" if d.practice else "Steps" if d.project else "How it works"
        out.append(f"**{label}**\n\n" + "\n".join(f"- {point}" for point in d.how) + "\n")
    if not d.example:
        out += watch_block(d)
    if d.pitfall:
        out.append(f'!!! warning "Watch out"\n    {d.pitfall}\n')
    out.append(f"**Do it.** {d.lab}\n")
    for c in d.checks:
        out.append(f'??? question "Check yourself: {c["q"]}"\n\n    {c["a"]}\n')
    if d.secure:
        out.append(secure_block(d))
    out.append(reading_line(d.reading))
    out.append(prompt_block("Claude prompt", learning_prompt(d, w.phase["mode"])))
    if entry.get("note") or entry.get("link"):
        log = entry.get("note", "")
        if entry.get("link"):
            log += f" [View the work →]({entry['link']})"
        out.append(f"**Log:** {log.strip()}\n")
    return "\n".join(x for x in out if x)


def render_catchup(w: Week, weeks: list[Week], progress: dict) -> str:
    if w.kind == "break":
        return f"# {w.title}\n\n**{date_range(w)}**\n\n{w.note or 'No study this week.'}\n"
    before = [x for x in weeks if x.n and x.start < w.start]
    open_days = [(x, d) for x in before for d in x.days if not is_done(progress, d)]
    open_cps = [x for x in before if not ((progress.get("checkpoints") or {}).get(x.key) or {}).get("passed")]
    out = [f"# {w.title}\n", f"**{date_range(w)}**\n",
           (w.note or "No new material. Finish what's open, re-run any checkpoint you scraped through, and rest if you're caught up.") + "\n",
           "## Open days\n"]
    out.append("\n".join(f"- [Day {d.n} · {d.title}]({x.slug}.md#day-{d.n})" for x, d in open_days) or "Nothing open. Nice.")
    out.append("\n## Checkpoints not yet passed\n")
    out.append("\n".join(f"- [Week {x.n} · {x.title}]({x.slug}.md#checkpoint)" for x in open_cps) or "All passed.")
    return "\n".join(out) + "\n"


def render_plan_index(plan: dict, weeks: list[Week], progress: dict, st: dict) -> str:
    total = sum(len(w.days) for w in weeks)
    study = sum(1 for w in weeks if w.n)
    catchup = sum(1 for w in weeks if w.kind == "catchup")
    breaks = sum(1 for w in weeks if w.kind == "break")
    out = [
        "# The Plan\n",
        f"{total} lessons over {study} study weeks, plus {catchup} catch-up and {breaks} vacation weeks: "
        f"**{fmt(weeks[0].start, True)} to {fmt(st['finish_planned'], True)}**. "
        "Monday to Thursday, 1–2 hours a day; Friday to Sunday off. Everything builds on OpenStack, Ceph, "
        "Kolla-Ansible, Linux and Azure. [Prep](prep.md) starts December 7; some extras are [optional](optional.md).\n",
        f"**Right now:** {timeline.summary_line(st)}\n",
        "## How a week works\n",
        mermaid('flowchart LR\n'
                '  A["Mon–Wed: watch it run<br>→ understand → do it → check"] --> B["Thu: read AI code<br>explain every line"]\n'
                '  B --> C["Thu: checkpoint<br>pass before moving on"] --> D["Fri–Sun: off"]'),
        "Every lesson is **watch it first**. It opens with an example and **what you'll see** when it runs, a way "
        "to **watch it yourself** (`bash -x`, `--diff`, `tofu plan`, `kubectl get -w`…), and for Python a "
        "**Python Tutor** link that steps through the code line by line. Then a **diagram**, **what just happened**, "
        "**how it works**, the classic mistake to **watch out** for, one **do it** lab, and **check yourself** "
        "questions with hidden answers. Most lessons end with a boxed **security step** on the same topic "
        "([all of them](../security.md)). Outputs are samples from a lab cloud; your names and numbers will differ.\n",
        "## Dates move with you\n",
        "Miss a session and it moves to your next free day; catch-up weeks absorb the slip. Work ahead on any day, "
        "weekends included, and log it with the real date: everything after moves up, finish date too "
        "(`move_up: false` in `data/progress.yaml` keeps the dates instead). Add personal days off in "
        "`data/progress.yaml`. A reminder goes out on study days, and [`schedule.ics`](../schedule.ics) keeps "
        "your calendar in step.\n",
        "## How AI is used\n",
        "| Phase | Mode | Rule |", "| --- | --- | --- |",
    ]
    for p in plan["phases"]:
        label, rule = AI_MODES[p["mode"]]
        out.append(f"| {cell(p['name'])} | {label} | {cell(rule)} |")
    out += ["", "## Calendar\n", "| Week | Dates | Phase | Topic | Done |", "| --- | --- | --- | --- | --- |"]
    for w in weeks:
        if not w.n:
            out.append(f"| – | {date_range(w)} | – | [{cell(w.title)}]({w.slug}.md) | |")
            continue
        done = sum(is_done(progress, d) for d in w.days)
        out.append(f"| {w.n} | {date_range(w)} | {cell(w.phase['name'])} | [{cell(w.title)}]({w.slug}.md) | {done}/{len(w.days)} |")
    return "\n".join(out) + "\n"


def render_prep(plan: dict, progress: dict) -> str:
    done = progress.get("prep") or {}
    out = ["# Prep: December to January\n",
           "Light setup before Day 1 on **Monday, January 11, 2027**. The holiday weeks are deliberately small.\n"]
    for p in plan["prep"]:
        start = to_date(p["start"])
        out.append(f"## {fmt(start)} – {fmt(start + dt.timedelta(days=6), True)} · {p['title']}\n")
        for t in p["tasks"]:
            entry = done.get(t["id"])
            finished = entry == "done" or (isinstance(entry, dict) and entry.get("status") == "done")
            out.append(f"- [{'x' if finished else ' '}] {t['text']}")
        out.append("")
    return "\n".join(out) + "\n"


def stats(plan: dict, weeks: list[Week], progress: dict) -> dict:
    days = [d for w in weeks for d in w.days]
    skills = progress.get("skills") or {}
    inter = [s for s in plan["skills"] if s["tier"] == "Intermediate"]
    devops = [s for s in plan["skills"] if s["tier"] == "DevOps"]
    security = [s for s in plan["skills"] if s["tier"] == "Security"]
    return {
        "days_total": len(days),
        "days_done": sum(is_done(progress, d) for d in days),
        "checkpoints": sum(1 for w in weeks if w.n and ((progress.get("checkpoints") or {}).get(w.key) or {}).get("passed")),
        "weeks": sum(1 for w in weeks if w.n),
        "projects_total": sum(d.project for d in days),
        "projects_done": sum(d.project and is_done(progress, d) for d in days),
        "inter_ready": sum(1 for s in inter if (skills.get(s["id"]) or {}).get("level", 0) >= 2),
        "inter_total": len(inter),
        "devops_ready": sum(1 for s in devops if (skills.get(s["id"]) or {}).get("level", 0) >= 2),
        "devops_total": len(devops),
        "security_ready": sum(1 for s in security if (skills.get(s["id"]) or {}).get("level", 0) >= 2),
        "security_total": len(security),
    }


def where_now(weeks: list[Week], st: dict, today: dt.date) -> str:
    """The 'what do I do today' block at the top of the home page."""
    if today < weeks[0].start:
        return f"In prep. Week 1 starts **{timeline.day_label(weeks[0].start, year=True)}**."
    if st["next"] is None:
        return "Program complete."
    link = lambda s: f"[{s.label}](plan/{s.week.slug}.md#{s.anchor})"
    if st["today"]:
        head = "**Today:** " + " and ".join(link(s) for s in st["today"])
    else:
        s = st["next"]
        head = f"**Next session:** {timeline.day_label(s.projected)} · {link(s)}"
    return f"{head}  \n{timeline.summary_line(st)}"


def journal(weeks: list[Week], progress: dict, limit: int | None = None) -> list[str]:
    rows = []
    for w in weeks:
        for d in w.days:
            e = day_entry(progress, d)
            if e.get("note") or e.get("status") == "done":
                rows.append((to_date(e.get("date")) or dt.date.min, w, d, e))
    rows.sort(key=lambda r: (r[0], r[2].n), reverse=True)
    lines = []
    for date, w, d, e in rows[:limit]:
        link = f" · [work]({e['link']})" if e.get("link") else ""
        note = f" — {e['note']}" if e.get("note") else ""
        lines.append(f"- **{fmt(date) if date != dt.date.min else '–'}** · [Day {d.n}: {d.title}](plan/{w.slug}.md#day-{d.n}){note}{link}")
    return lines


def render_home(plan: dict, weeks: list[Week], progress: dict, today: dt.date, st: dict) -> str:
    prof = progress.get("profile") or {}
    s = stats(plan, weeks, progress)
    links = ["[Dashboard](dashboard.md)", "[Resume](resume.md)", "[Projects](projects/index.md)", "[Security](security.md)", "[The plan](plan/index.md)",
             "[Certifications](certs.md)",
             "[Calendar feed](schedule.ics)"]
    if prof.get("github"):
        links.append(f"[GitHub]({prof['github']})")
    if prof.get("linkedin"):
        links.append(f"[LinkedIn]({prof['linkedin']})")
    out = [
        f"# {prof.get('name') or 'My'} · Learning Log\n",
        f'<p class="ll-lede">{prof.get("headline", "")}</p>\n',
        " · ".join(links) + "\n",
        f"{where_now(weeks, st, today)}\n",
        '<div class="ll-stats" markdown>\n',
        f'<div><span>{s["days_done"]}<small>/{s["days_total"]}</small></span>days done</div>',
        f'<div><span>{s["projects_done"]}<small>/{s["projects_total"]}</small></span>projects shipped</div>',
        f'<div><span>{s["inter_ready"]}<small>/{s["inter_total"]}</small></span>intermediate Python skills</div>',
        f'<div><span>{s["devops_ready"]}<small>/{s["devops_total"]}</small></span>DevOps skills</div>',
        "\n</div>\n",
        "## By phase\n",
        '<div class="ll-phases">',
    ]
    for p in plan["phases"]:
        days = [d for w in weeks if w.phase is p for d in w.days]
        done = sum(is_done(progress, d) for d in days)
        out.append(f'<div><span class="ll-pname">{p["name"]}</span>{bar(done, len(days))}<span class="ll-pval">{done}/{len(days)}</span></div>')
    out.append("</div>\n")
    out.append("## Recent work\n")
    out.append("\n".join(journal(weeks, progress, 8)) or "Nothing logged yet. Day 1 is Monday, January 11, 2027.")
    out.append("\n\n[Full progress log →](progress.md)\n")
    return "\n".join(out)


def render_progress(plan: dict, weeks: list[Week], progress: dict, sessions: list, st: dict) -> str:
    out = ["# Progress\n", f"{timeline.summary_line(st)}\n", "## Coming up\n",
           "| Date | Session | Note |", "| --- | --- | --- |"]
    for s in [x for x in sessions if not x.done][:8]:
        note = f"moved {'up ' if s.moved_up else ''}from {timeline.day_label(s.planned)}" if s.moved else ""
        out.append(f"| {timeline.day_label(s.projected)} | [{cell(s.label)}](plan/{s.week.slug}.md#{s.anchor}) | {note} |")
    out += ["", "## Checkpoints\n", "| Week | Topic | Result |", "| --- | --- | --- |"]
    for w in weeks:
        if not w.n:
            continue
        cp = (progress.get("checkpoints") or {}).get(w.key) or {}
        result = f"Passed {fmt(to_date(cp.get('date')))}" if cp.get("passed") else "–"
        out.append(f"| {w.n} | [{cell(w.title)}](plan/{w.slug}.md#checkpoint) | {result} |")
    labs = progress.get("reading_labs") or {}
    out += ["", f"## Code reading labs\n", f"{sum(1 for v in labs.values() if (v or {}).get('done'))} of {sum(1 for w in weeks if w.n)} done.\n", "## Journal\n"]
    out.append("\n".join(journal(weeks, progress)) or "Nothing logged yet.")
    posts = progress.get("posts") or []
    if posts:
        out.append("\n## Posts\n")
        out += [f"- [{p['title']}]({p['url']}) · {fmt(to_date(p.get('date')))}" for p in posts]
    return "\n".join(out) + "\n"


def render_skills(plan: dict, weeks: list[Week], progress: dict) -> str:
    where = {}
    for w in weeks:
        if w.n:
            where[w.key] = (f"W{w.n} reading", f"plan/{w.slug}.md#code-reading-lab")
        for d in w.days:
            where[d.id] = (f"Day {d.n}", f"plan/{w.slug}.md#day-{d.n}")
    s = stats(plan, weeks, progress)
    out = ["# Skills\n",
           f"**{s['inter_ready']} of {s['inter_total']}** intermediate Python, "
           f"**{s['devops_ready']} of {s['devops_total']}** DevOps and "
           f"**{s['security_ready']} of {s['security_total']}** security skills at level 2 or higher. "
           "The goal is every skill in those three tables at level 2+, each with a link to work that proves it.\n",
           "Levels: " + " · ".join(f"{dots(i)} {label}" for i, label in enumerate(LEVELS)) + "\n"]
    tiers = list(dict.fromkeys(sk["tier"] for sk in plan["skills"]))
    for tier in tiers:
        out += [f"## {tier}\n", "| Skill | Taught | Level | Evidence |", "| --- | --- | --- | --- |"]
        for sk in (x for x in plan["skills"] if x["tier"] == tier):
            e = (progress.get("skills") or {}).get(sk["id"]) or {}
            taught = ", ".join(f"[{where[r][0]}]({where[r][1]})" for r in sk["taught"] if r in where)
            ev = f"[code]({e['evidence']})" if e.get("evidence") else "–"
            out.append(f"| {cell(sk['name'])} | {taught} | {dots(int(e.get('level', 0)))} | {ev} |")
        out.append("")
    return "\n".join(out)


def cert_when(cert: dict, weeks: list[Week], sessions: list) -> tuple[dt.date, str]:
    """When a cert fits: the week it follows, plus any extra study weeks. Moves when the schedule moves."""
    last = max(s.done_on or s.projected for s in sessions if s.week.key == cert["after"])
    if not cert.get("weeks"):
        return last, f"Week of {fmt(last - dt.timedelta(days=last.weekday()), True)}"
    target = last + dt.timedelta(weeks=cert["weeks"])
    return target, f"Around {target:%B %Y}"


def cert_badge(entry: dict) -> str:
    status, date = entry.get("status"), to_date(entry.get("date"))
    if status not in CERT_STATUS:
        return '<span class="ll-badge">Planned</span>'
    css = "ll-done" if status == "passed" else "ll-doing"
    return f'<span class="ll-badge {css}">{CERT_STATUS[status]}{" · " + fmt(date, True) if date else ""}</span>'


def render_certs(plan: dict, weeks: list[Week], progress: dict, sessions: list) -> str:
    """Certifications in date order, each one placed after the lessons that teach it."""
    data = plan.get("certs") or {}
    log = progress.get("certs") or {}
    by_key = {w.key: w for w in weeks}
    rows = sorted(((*cert_when(c, weeks, sessions), c) for c in data.get("list") or []), key=lambda r: r[0])
    out = ["# Certifications\n",
           "Each one comes after the lessons that teach it, so the studying is mostly done by then. Dates move with the "
           "schedule. Certifications already earned are on the [resume](resume.md).\n"]
    nodes = [f'  {c["id"].replace("-", "_")}["{c["short"]}<br>{when.removeprefix("Around ").removeprefix("Week of ")}"]' for _, when, c in rows]
    links = " --> ".join(c["id"].replace("-", "_") for *_, c in rows)
    out.append(mermaid("\n".join(["flowchart LR", *nodes, f"  {links}"])))
    out += ["| When | Certification | Priority | Cost | Status |", "| --- | --- | --- | --- | --- |"]
    for _, when, c in rows:
        out.append(f"| {when} | [{cell(c['short'])}](#{c['id']}) | {cell(c['priority'])} | {cell(c['cost'].split(',')[0])} | {cert_badge(log.get(c['id']) or {})} |")
    out.append("")
    for _, when, c in rows:
        entry, w = log.get(c["id"]) or {}, by_key[c["after"]]
        proof = f" · [Verify →]({entry['link']})" if entry.get("link") else ""
        out += [f"## {c['name']} {{ #{c['id']} }}\n", f"{cert_badge(entry)} · {when}, after [Week {w.n}: {w.title}]({w.path}){proof}\n",
                f"{c['why']}\n", f"- **Exam:** {c['exam']}\n- **Cost:** {c['cost']}\n- **The plan covers:** {c['covers']}\n- **Still to study:** {c['gap']}\n"]
        if c.get("steps"):
            out.append("**Steps**\n\n" + "\n".join(f"- {s}" for s in c["steps"]) + "\n")
        out.append(f"[Official page]({c['url']})\n")
    if data.get("skip"):
        out += ["## Skipping, and why\n", "| Certification | Reason |", "| --- | --- |"]
        out += [f"| {cell(s['name'])} | {cell(s['why'])} |" for s in data["skip"]]
        out.append("")
    if data.get("checked"):
        out.append(f"*Prices and exam details checked {fmt(to_date(data['checked']), True)}. Confirm on the official page before buying.*\n")
    return "\n".join(out)


def render_security(plan: dict, weeks: list[Week], progress: dict) -> str:
    """How security runs through the plan. Never lists findings: those stay in a private repo."""
    data = plan.get("security") or {}
    where = {d.id: (w, d) for w in weeks for d in w.days}
    link = lambda day_id: "[Week {0.n} · {1.title}](plan/{0.slug}.md#day-{1.n})".format(*where[day_id])
    steps = [(w, d) for w in weeks for d in w.days if d.secure]
    done = sum(is_done(progress, d) for _, d in steps)
    out = ["# Security\n", f"{data.get('intro', '')}\n", f"**{done} of {len(steps)}** security steps done.\n",
           mermaid('flowchart LR\n'
                   '  A["Check<br>a step in most lessons"] --> B["Log it<br>private repo"] --> C["Decide<br>what matters first"]\n'
                   '  C --> D["Fix it<br>in code"] --> E["Scan again<br>prove it\'s gone"] --> A')]
    if data.get("tools"):
        out += ["## Tools\n", "| Looking at | Tool | What it shows |", "| --- | --- | --- |"]
        out += [f"| {cell(x['look'])} | [{cell(x['tool'])}]({x['url']}) | {cell(x['why'])} |" for x in data["tools"]]
        out.append("")
    if data.get("build"):
        out += ["## The tool that ties it together\n",
                "`vulntriage` starts as a small Python class and gets a new part every few weeks:\n"]
        out += [f"{n}. {x['what']} · {link(x['day'])}" for n, x in enumerate(data["build"], 1)]
        out.append("")
    if data.get("rules"):
        out += ["## Ground rules\n", *[f"- {r}" for r in data["rules"]], ""]
    out += ["## Every step\n", "| Week | Security step | In the lesson |", "| --- | --- | --- |"]
    for w, d in steps:
        title = "Requirements for the project" if str(d.secure.get("time", "")).startswith("part of") else d.secure["title"]
        mark = "✓ " if is_done(progress, d) else ""
        out.append(f"| {w.n} | {mark}{cell(title)} | [{cell(d.title)}](plan/{w.slug}.md#day-{d.n}) |")
    return "\n".join(out) + "\n"


def render_projects(weeks: list[Week], progress: dict) -> str:
    out = ["# Projects\n",
           "Built during the program, each with a README and tests. Case studies go in `docs/projects/` "
           "(copy `templates/case-study.md`) and are linked below once written.\n"]
    studies = sorted(p for p in (DOCS / "projects").glob("*.md") if p.name != "index.md")
    if studies:
        out.append("## Case studies\n")
        for p in studies:
            first = next((l for l in p.read_text().splitlines() if l.startswith("# ")), f"# {p.stem}")
            out.append(f"- [{first[2:]}]({p.name})")
        out.append("")
    out.append("## Program projects\n")
    out.append('<div class="grid cards" markdown>\n')
    for w in weeks:
        for d in w.days:
            if not d.project:
                continue
            e = day_entry(progress, d)
            lab = d.lab if len(d.lab) < 200 else d.lab[: d.lab.rfind(" ", 0, 195)].rstrip(".,;:") + "…"
            repo = f" · [Repo →]({e['link']})" if e.get("link") else ""
            out.append(f"-   **[{d.title.removeprefix('Project: ')}](../plan/{w.slug}.md#day-{d.n})**\n\n"
                       f"    ---\n\n    {w.phase['name']} · Week {w.n}\n\n    {lab}\n\n    {status_badge(e)}{repo}\n")
    out.append("</div>\n")
    return "\n".join(out)


def render_optional(plan: dict, weeks: list[Week], progress: dict) -> str:
    """Lessons taken off the schedule to fit a 5-day week, plus where merged lessons went."""
    out = ["# Optional extras\n",
           "Off the schedule to fit Monday to Thursday. None is a fundamental: pick one up on a catch-up week, or skip it.\n"]
    fields = Day.__dataclass_fields__
    for raw in plan.get("optional", []):
        d = Day(n=0, **{k: v for k, v in raw.items() if k in fields and k != "n"})
        out.append(f"## {d.title} {{ #{d.id} }}\n")
        out.append(f"{status_badge(day_entry(progress, d))} · *{raw.get('why_optional', '')}*\n")
        out.append(f"**Do it.** {d.lab}\n")
        out.append(reading_line(d.reading))
        out.append(prompt_block("Claude prompt", learning_prompt(d, "pair")))
    merged = (plan.get("cuts") or {}).get("merged") or {}
    if merged:
        out.append("## Merged into other lessons\n")
        out.append("These topics weren't dropped. They now live inside another lesson or project:\n")
        out.append("| Was | Now part of |\n| --- | --- |")
        for item in merged.values():
            out.append(f"| {cell(item['was'])} | {cell(item['into'])} |")
        out.append("")
    return "\n".join(out) + "\n"


def render_nav(weeks: list[Week], plan: dict) -> str:
    """The nav block written into zensical.toml between the marker comments."""
    lines = [
        NAV_BEGIN,
        "nav = [",
        '  { "Home" = "index.md" },',
        '  { "Dashboard" = "dashboard.md" },',
        '  { "Resume" = "resume.md" },',
        '  { "Projects" = "projects/index.md" },',
        '  { "Security" = "security.md" },',
        '  { "Progress" = ["progress.md", { "Skills" = "skills.md" }, { "Certifications" = "certs.md" }] },',
        '  { "Plan" = [',
        '    "plan/index.md",',
        '    { "Prep (Dec–Jan)" = "plan/prep.md" },',
    ]
    for p in plan["phases"]:
        items = []
        for w in weeks:
            if w.phase is p:
                items.append(f'{{ "Week {w.n} · {w.title}" = "{w.path}" }}')
        lines.append(f'    {{ "{p["name"]}" = [{", ".join(items)}] }},')
    for w in weeks:
        if not w.n:
            lines.append(f'    {{ "{w.title} ({fmt(w.start)})" = "{w.path}" }},')
    lines.append('    { "Optional extras" = "plan/optional.md" },')
    lines += ["  ] },", '  { "Posts" = "posts/index.md" },', "]", NAV_END]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Writing files
# ---------------------------------------------------------------------------

def write_if_changed(path: Path, text: str) -> bool:
    """Only touch files whose content changed, so `zensical serve` doesn't reload for nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() == text:
        return False
    path.write_text(text)
    return True


def update_nav(nav: str) -> bool:
    config = CONFIG.read_text()
    pattern = re.compile(re.escape(NAV_BEGIN) + r".*?" + re.escape(NAV_END), re.S)
    if not pattern.search(config):
        sys.exit(f"{CONFIG.name} is missing the '{NAV_BEGIN}' / '{NAV_END}' markers")
    return write_if_changed(CONFIG, pattern.sub(lambda _: nav, config))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="validate the YAML and exit without writing pages")
    parser.add_argument("--today", type=dt.date.fromisoformat, default=None, help="pretend today is this date (YYYY-MM-DD)")
    args = parser.parse_args(argv)

    plan = yaml.safe_load((DATA / "plan.yaml").read_text())
    progress = yaml.safe_load((DATA / "progress.yaml").read_text()) or {}
    weeks = schedule(plan)

    errors = validate(plan, progress, weeks)
    if errors:
        print(f"✗ {len(errors)} problem(s) in data/:", *errors, sep="\n  - ", file=sys.stderr)
        return 1

    cfg = timeline.settings(progress)
    today = args.today or timeline.today_in(cfg["timezone"])
    plan_off, personal_off = timeline.parse_days_off(plan.get("days_off")), timeline.parse_days_off(progress.get("days_off"))
    sessions = timeline.build(weeks, progress, plan_off, personal_off, today)
    st = timeline.status(sessions, today)
    sess = {s.key: s for s in sessions}
    if args.check:
        print(f"✓ data OK: {sum(1 for w in weeks if w.n)} weeks, {sum(len(w.days) for w in weeks)} days. {timeline.summary_line(st)}")
        return 0

    entry = lambda day: day_entry(progress, day)
    pages = {
        DOCS / "index.md": render_home(plan, weeks, progress, today, st),
        DOCS / "dashboard.md": dashboard.page(plan, weeks, entry, stats(plan, weeks, progress), sessions, st, plan_off | personal_off, today),
        DOCS / "dashboard.json": dashboard.data(plan, weeks, progress, entry, sess, AI_MODES,
                                                {"lesson": learning_prompt, "checkpoint": checkpoint_prompt}, progress_edit_url(progress)),
        DOCS / "progress.md": render_progress(plan, weeks, progress, sessions, st),
        DOCS / "skills.md": render_skills(plan, weeks, progress),
        DOCS / "certs.md": render_certs(plan, weeks, progress, sessions),
        DOCS / "security.md": render_security(plan, weeks, progress),
        DOCS / "projects" / "index.md": render_projects(weeks, progress),
        DOCS / "plan" / "index.md": render_plan_index(plan, weeks, progress, st),
        DOCS / "plan" / "prep.md": render_prep(plan, progress),
        DOCS / "plan" / "optional.md": render_optional(plan, weeks, progress),
        DOCS / "schedule.ics": timeline.ics(sessions, cfg, site_url(),
                                            dt.datetime.combine(today, dt.time(0), timeline.ZoneInfo(cfg["timezone"]))),
    }
    for w in weeks:
        pages[DOCS / w.path] = render_week(w, weeks, progress, sess)
    changed = sum(write_if_changed(p, t) for p, t in pages.items())
    for stale in (DOCS / "plan").glob("*.md"):  # e.g. a week page left over after the schedule changed
        if stale not in pages:
            stale.unlink()
            changed += 1
    changed += update_nav(render_nav(weeks, plan))
    print(f"✓ {len(pages)} pages, {changed} changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
