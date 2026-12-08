#!/usr/bin/env python3
"""Send today's study reminder by push notification (ntfy) and/or email.

Usage:
    python scripts/notify.py                     # send if today is a study day
    python scripts/notify.py --dry-run           # print the message instead of sending
    python scripts/notify.py --today 2027-01-14  # pretend it's another day (good for testing)

Configure with environment variables (GitHub Actions secrets in .github/workflows/remind.yml):
    NTFY_TOPIC                   push: your private topic name on ntfy.sh (install the ntfy app and subscribe)
    NTFY_SERVER                  optional, defaults to https://ntfy.sh
    NTFY_TOKEN                   optional access token if your topic is protected
    SMTP_HOST, SMTP_PORT         email: e.g. smtp.gmail.com and 587
    SMTP_USER, SMTP_PASSWORD     for Gmail, an app password (needs 2-Step Verification)
    MAIL_TO                      where to send it; MAIL_FROM defaults to SMTP_USER

Only standard library modules plus PyYAML, so it runs anywhere build_pages.py runs.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import smtplib
import sys
import urllib.request
from email.message import EmailMessage

import yaml

import build_pages as bp  # same folder: data loading, validation and the site URL
import timeline


def compose(sessions: list, st: dict, today: dt.date, url: str | None) -> tuple[str, str, str | None]:
    """Return (title, body, click_url) for today's reminder."""
    page = lambda s: f"{url.rstrip('/')}/plan/{s.week.slug}/#{s.anchor}" if url else None
    todays = st["today"]
    lines = []
    if todays:
        title = "Today: " + " + ".join(s.label for s in todays)
        for s in todays:
            moved = f" (moved {'up ' if s.moved_up else ''}from {timeline.day_label(s.planned)})" if s.moved else ""
            lines.append(f"• {s.label}{moved}")
            if page(s):
                lines.append(f"  {page(s)}")
    else:
        nxt = st["next"]
        title = "No session today"
        if nxt:
            lines.append(f"Next: {timeline.day_label(nxt.projected)} · {nxt.label}")
    lines += ["", timeline.summary_line(st)]
    if today.weekday() == 0:  # Monday: a short look back at last week
        last_mon = today - dt.timedelta(days=7)
        due = [s for s in sessions if last_mon <= s.planned < today]
        done = [s for s in due if s.done]
        if due:
            lines.append(f"Last week: {len(done)} of {len(due)} planned sessions done.")
    lines += ["", "When you finish, log it in data/progress.yaml and push. Did extra? Log it with its date and "
                  "everything after moves up. Can't study today? Add today to days_off in data/progress.yaml, "
                  "or just skip it: unlogged sessions move forward on their own."]
    click = page(todays[0]) if todays else (f"{url.rstrip('/')}/progress/" if url else None)
    return title, "\n".join(lines), click


def send_ntfy(title: str, body: str, click: str | None) -> None:
    topic = os.environ["NTFY_TOPIC"].strip()
    server = os.environ.get("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
    req = urllib.request.Request(f"{server}/{topic}", data=body.encode("utf-8"), method="POST")
    # HTTP headers must be latin-1, so keep the title plain ASCII and put the rest in the body.
    req.add_header("Title", title.encode("ascii", "ignore").decode())
    req.add_header("Tags", "books")
    if click:
        req.add_header("Click", click)
    if os.environ.get("NTFY_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['NTFY_TOKEN']}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"ntfy returned HTTP {resp.status}")


def send_email(title: str, body: str) -> None:
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT") or 587)  # unset secrets arrive as ""
    user, password = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = title, os.environ.get("MAIL_FROM", user), os.environ["MAIL_TO"]
    msg.set_content(body)
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=30) as smtp:
            smtp.login(user, password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=30) as smtp:
            smtp.starttls()
            smtp.login(user, password)
            smtp.send_message(msg)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the reminder instead of sending it")
    parser.add_argument("--force", action="store_true", help="send even if today has no session")
    parser.add_argument("--today", type=dt.date.fromisoformat, default=None, help="pretend today is this date")
    args = parser.parse_args(argv)

    plan = yaml.safe_load((bp.DATA / "plan.yaml").read_text())
    progress = yaml.safe_load((bp.DATA / "progress.yaml").read_text()) or {}
    weeks = bp.schedule(plan)
    errors = bp.validate(plan, progress, weeks)
    if errors:
        print("✗ data/ has problems, fix them first:", *errors, sep="\n  - ", file=sys.stderr)
        return 1

    cfg = timeline.settings(progress)
    today = args.today or timeline.today_in(cfg["timezone"])
    sessions = timeline.build(weeks, progress, timeline.parse_days_off(plan.get("days_off")),
                              timeline.parse_days_off(progress.get("days_off")), today)
    st = timeline.status(sessions, today)
    if not st["today"] and not args.force:
        print(f"No session on {timeline.day_label(today)}; nothing sent.")
        return 0

    title, body, click = compose(sessions, st, today, bp.site_url())
    if args.dry_run:
        print(f"[dry run] {title}\n\n{body}\n\nclick: {click}")
        return 0

    channels = {
        "push (ntfy)": ("NTFY_TOPIC", lambda: send_ntfy(title, body, click)),
        "email": ("SMTP_HOST", lambda: send_email(title, body)),
    }
    sent, failed = [], []
    for name, (needs, send) in channels.items():
        if not os.environ.get(needs):
            continue
        try:
            send()
            sent.append(name)
        except Exception as e:  # report every channel, then fail the job if any broke
            failed.append(f"{name}: {e}")
    if not sent and not failed:
        print("No channel configured. Set NTFY_TOPIC and/or SMTP_* secrets (see README). Message was:\n")
        print(f"{title}\n\n{body}")
        return 0
    for name in sent:
        print(f"✓ sent by {name}: {title}")
    for f in failed:
        print(f"✗ {f}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
