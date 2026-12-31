# Learning Log

My public learning site: a year-long plan toward a DevOps role (Linux + Bash → Python → intermediate Python → CI/CD + containers → Ansible, Kolla, S3 on Ceph, OpenTofu, OpenBao → Kubernetes and the CKA, GitOps + observability → Azure + hybrid → AI for OpenStack and Linux → capstone), studied Monday to Thursday, plus my progress, resume and projects.

Built with [Zensical](https://zensical.org) (from the Material for MkDocs team), entirely in a Python venv, hosted free on GitHub Pages.

## Run it locally (Ubuntu)

```bash
sudo apt install -y python3-venv          # once
cd learning-log
python3 -m venv .venv
source .venv/bin/activate                 # every new terminal
pip install -r requirements.txt

python scripts/build_pages.py             # data/*.yaml → docs/*.md
zensical serve                            # http://localhost:8000
```

`zensical serve` reloads when Markdown changes. After editing `data/progress.yaml` or `data/plan.yaml`, run `python scripts/build_pages.py` again.

## Publish on GitHub Pages

1. Create a public repo named `learning-log` and push this folder to `main`.
2. Repo **Settings → Pages → Source: GitHub Actions**.
3. In `zensical.toml`, set `site_url` to `https://<your-username>.github.io/learning-log/`.
4. Push. `.github/workflows/deploy.yml` checks your data, builds the pages and publishes the site. Pull requests run the same checks without deploying.

## Daily routine

1. Do the day's work in your work repos (`sysadmin-scripts`, `python-tools`, …).
2. Log it in `data/progress.yaml`:
   ```yaml
   days:
     b1: { status: done, date: 2027-01-11, link: "https://github.com/you/sysadmin-scripts/commit/abc123", note: "What clicked" }
   ```
3. `python scripts/build_pages.py --check`, then commit and push. The site updates in about a minute.

Week keys for `checkpoints:` and `reading_labs:` are listed at the top of `progress.yaml`. Day ids are in `data/plan.yaml`. A Thursday session counts as done when its checkpoint is marked `passed: true`.

## Certifications

The Certifications page comes from `certs:` in `data/plan.yaml`. Each one follows the week that finishes teaching it, so its date moves with the schedule. Log yours in `data/progress.yaml`:

```yaml
certs:
  cka: { status: booked, date: 2027-10-14 }      # studying, booked or passed
  # after you pass: { status: passed, date: 2027-10-14, link: "https://www.credly.com/badges/..." }
```

## Security

The Security page is built from two places in `data/plan.yaml`: the `secure:` step inside each lesson, and the `security:` block (tools, ground rules, how `vulntriage` grows). It never lists findings. Those go in a separate private repo, `security-lab`, and only fixed ones get written up here.

## How a lesson is built

Every lesson is **watch it first**: you see it run before you read why. The fields in `data/plan.yaml`, in the order they appear on the page:

| Field | Shown as | What it's for |
| --- | --- | --- |
| `watch_first` | **Watch first** | Up to three short animated lessons to see beforehand (most are from [Kubestronaut Learn](https://camilool8.github.io/kubestronaut-learn/)) |
| `example` | **Watch it run** | A short, commented example (`lang` + `code`) |
| `output` | **What you'll see** | What it prints when it runs (a sample from a lab) |
| `watch` | **Watch it yourself** | How to see it happen live: `bash -x`, `--diff`, `tofu plan`, `kubectl get -w`… |
| `step` | **Python Tutor** button | Self-contained Python that opens in Python Tutor to step through line by line |
| `visual` | A diagram | Mermaid source; preview at [mermaid.live](https://mermaid.live) |
| `core` | **What just happened** | The one idea, in a sentence or two |
| `how` | **How it works** | 3–5 bullets on the mechanics (**Steps** on projects) |
| `pitfall` | **Watch out** | The classic mistake |
| `lab` | **Do it** | Your hands-on task |
| `checks` | **Check yourself** | Questions with the answers folded away |
| `secure` | **Security step** | A 15–20 minute security task on the same topic: `title`, `why`, `do`, plus optional `run`, `lang`, `see` and `time` |
| `reading` | **Read** | Two links at most, for after you've seen it work |

Only `id`, `title` and `lab` are required, so you can add a quick lesson and fill it in later. Python Tutor runs only plain Python (no files, network or subprocess), so `step` code uses inline sample data.

## A schedule that moves with you

You never have to reschedule by hand. Every morning the site rebuilds (`deploy.yml` runs daily) and recalculates:

- Any session you haven't logged moves to your next free study day (Monday to Thursday), and everything after it shifts.
- Holidays and your trip are blocked out in `days_off` in `data/plan.yaml`. Add your own days in `data/progress.yaml`:
  ```yaml
  days_off:
    - 2027-02-03
    - "2027-06-14..2027-06-17"
  ```
- Catch-up weeks soak up the slip, so a few missed days don't move your finish date.
- Working ahead counts too. Do extra sessions on any day (Friday to Sunday included) and log them with the real date: everything after moves up by the same number of sessions, and so does your finish date. Prefer to keep the dates and bank the slack? Set `move_up: false` under `schedule:` in `data/progress.yaml`.

The home page shows today's session, how far behind or ahead you are, and the finish date. The Progress page lists the next eight sessions, and each week page shows where any session has moved.

Try it locally: `python scripts/build_pages.py --today 2027-01-20` shows the site as it would look on that date.

## Reminders

Pick any or all three. Nothing here is required.

**Calendar (no setup beyond subscribing).** Subscribe to `https://<your-username>.github.io/learning-log/schedule.ics`. In Google Calendar: Other calendars → + → From URL. On iPhone: Settings → Calendar → Accounts → Add Subscribed Calendar. Every session is an event at `study_time` from `data/progress.yaml` with a 15-minute alert, and moved sessions move in your calendar too. Google Calendar can take up to a day to pick up changes; Apple Calendar lets you set how often it refreshes.

**Push to your phone (about 2 minutes).**
1. Install the ntfy app (iOS or Android) and subscribe to a topic with a long, random name, like `ramon-study-7f3k9q2x`. Anyone who knows the name can read it, so make it hard to guess.
2. In the repo: Settings → Secrets and variables → Actions → New repository secret: `NTFY_TOPIC` = that name.

**Email.**
1. For Gmail, turn on 2-Step Verification and create an app password. Any SMTP provider works.
2. Add repo secrets: `SMTP_HOST` (`smtp.gmail.com`), `SMTP_PORT` (`587`), `SMTP_USER` (your address), `SMTP_PASSWORD` (the app password), `MAIL_TO` (where to send it).

`remind.yml` runs Monday to Thursday at 7:30 AM Eastern (6:30 AM in winter, because GitHub's schedule uses UTC). It sends today's session, says if anything moved, and on Mondays adds last week's count. To test it: Actions → Daily reminder → Run workflow (dry run is on by default). Locally: `python scripts/notify.py --dry-run --today 2027-01-14`.

GitHub turns off scheduled workflows in public repos after 60 days with no commits. Logging your progress counts as activity, so this only matters if you pause for two months.

## What goes where

| Path | What it is | Who edits it |
| --- | --- | --- |
| `data/progress.yaml` | Your progress, profile and post list | You, daily |
| `data/plan.yaml` | The whole curriculum | You, when you change the plan |
| `docs/resume.md` | Resume | You |
| `docs/projects/*.md` | Case studies (copy `templates/case-study.md`) | You |
| `docs/posts/` | Posts | You |
| `scripts/build_pages.py` | Generates Home, Dashboard, Progress, Skills, Security, Projects and Plan pages | Week 18 reading lab: read it and explain it |
| `scripts/dashboard.py` | The Dashboard page and the data behind it | Read it with `docs/javascripts/dashboard.js`, which draws the lesson browser |
| `scripts/timeline.py` | Planned vs moved dates, and the calendar feed | Read it alongside build_pages.py |
| `scripts/notify.py` | Daily push and email reminder | Secrets only, no edits needed |
| `zensical.toml` | Site config. The nav between the GENERATED markers is rewritten by the script | You, outside the markers |

Generated pages are in `.gitignore`, so the YAML stays the single source of truth.

## Other hosting options

The site is plain static files in `site/`, so any of these work with the same repo:

- **GitHub Pages** (set up here): free, deploys from Actions, sits next to your code.
- **Cloudflare Pages** or **Netlify**: connect the repo and set the build command to
  `pip install -r requirements.txt && python scripts/build_pages.py && zensical build`, output dir `site`. Free tiers, preview URLs for every pull request, easy custom domains.
- **Custom domain**: point a domain at any of the above.
