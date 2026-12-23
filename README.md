# Adaptive AI Coach

A personal running and strength coach that I built and use every day. It pulls my workouts from **Garmin** and my planned sessions from **Google Calendar**. A **phone app** (a React PWA installed on my home screen) shows today's session, the week's plan, progress and recovery. It gives rule-based feedback: a morning brief before each workout, an evening check-in, a weekly review every Saturday, and "Coach suggests" plan changes I can send to my calendar with one tap. Phone notifications remind me of each.

It runs on **Google Cloud** for free. It works from my phone with the PC switched off, behind Google sign-in that lets only my account in.

> Built for a real training block: a half marathon followed by a full marathon, with 3 runs and 3 gym sessions a week.

<table>
  <tr>
    <td width="33%"><img src="docs/screenshots/app-today.png" alt="Today: a sunrise over the day's run, 5.7 km, and the coach's note that it was shorter than planned"><br><sub><b>Today</b>: the day's workout as a skyline, and the coach's take on it</sub></td>
    <td width="33%"><img src="docs/screenshots/app-plan.png" alt="Plan: the plan's weeks as a mountain range with the sun over this week, then the week day by day"><br><sub><b>Plan</b>: every week of the plan, and this one day by day</sub></td>
    <td width="33%"><img src="docs/screenshots/app-coach.png" alt="Coach: the week as hills, solid for done and dotted for planned, then the week's numbers"><br><sub><b>Coach</b>: the week, done (solid) against planned (dotted)</sub></td>
  </tr>
</table>

<sub>All screenshots use the built-in synthetic demo data and a made-up race; no real training data is shown.</sub>

---

## What it does

| | |
|---|---|
| **Today** | The day's session with the full workout, tomorrow's session, and a "Coach's take" card. It compares the latest workout with what was planned (pace zones, Garmin Training Effect, check-in) and suggests the next step. |
| **Coach suggests** | Rule-based plan changes, such as shortening a long run after a short week. They never add intensity. Each one shows planned vs. suggested, and goes to the calendar only after a preview and one tap. |
| **Plan** | This week day by day (done, missed, today, upcoming), what was done instead, and the full program. The program can be sent to Google Calendar: a **preview first**, nothing written until you tap once, existing events updated in place with an etag check, and nothing ever deleted. |
| **Progress** | A race prediction from training runs (labelled as a lower bound), paces from current fitness, weekly distance, a pace trend with a 28-day median, training time, gym sets, and HRV, resting HR and sleep against your own baseline. Every chart is hand-built SVG with a "Show table" view. |
| **Daily loop** | A **05:30 morning brief**, a **17:30 check-in** (RPE, soreness, sleep, pain or illness) and a **Saturday weekly review**, as phone notifications and private calendar events. |
| **Safety rules** | Deterministic rules (`engine.safety`) look at HRV against your personal range, resting HR against a 60-day baseline, sleep, jumps in run volume, and reported pain or illness. They always override any suggestion. |
| **Live sync** | Garmin (official Personal API) and Google Calendar are synced on a schedule and on demand, read-only. |

### Progress

<table>
  <tr>
    <td width="33%"><img src="docs/screenshots/app-progress.png" alt="Progress: a predicted half-marathon time above the last 12 months of training drawn as mountains"><br><sub><b>Race prediction</b>, above the last 12 months of training</sub></td>
    <td width="33%"><img src="docs/screenshots/app-progress-charts.png" alt="Weekly running distance, pace trend with a 28-day median, and weekly training time split into running and gym"><br><sub><b>Training</b>: weekly distance, pace trend, running and gym time</sub></td>
    <td width="33%"><img src="docs/screenshots/app-progress-recovery.png" alt="HRV against your normal range and resting heart rate against your baseline"><br><sub><b>Recovery</b>: HRV and resting HR against your own baseline</sub></td>
  </tr>
</table>

Each screen opens with a sky and a skyline drawn from its own data ("Horizon", see [DESIGN.md](DESIGN.md)); one run shows the [real ground it was run on](docs/screenshots/app-run.png).

The first version was a Streamlit dashboard. It still runs locally; its screenshots are in [docs/screenshots/v1-streamlit](docs/screenshots/v1-streamlit).

Training-load numbers (ATL/CTL/TSB, ACWR) are shown as **descriptive indicators only**, never as injury predictions. Missing data stays missing: the app shows `incomplete` or `insufficient_baseline` rather than guessing.

## Architecture

```
api + phone app ─► services / jobs ─► coach (rules, dormant LLM) ─► engine (safety) ─► analytics (pure) ─► db ─► domain
                                        ▲                                                             │
                     integrations: Garmin Personal API, Google Calendar  ◄────── untrusted input, validated at the boundary
```

- **Strict layering.** `analytics` and `engine` are pure (no I/O). The phone app (`web/`, React + TypeScript) talks only to a small Starlette API (`coach.api`), which holds no logic: it returns what the `services` layer builds.
- **One validation boundary.** `domain/models.py` holds frozen Pydantic models (`extra="forbid"`, UTC-normalized datetimes, range checks, truncation of untrusted text).
- **One database API, two engines.** The app uses SQLite locally and **Postgres** in the cloud. A small `psycopg` wrapper behaves like `sqlite3` (placeholders, rows, transactions). Forward-only SQL migrations are translated for Postgres.
- **One calendar write path.** Events are written only after the user clicks, or for the app's own privately tagged messages (brief, review, reminder). The calendar reader ignores those tagged events, so they're never mistaken for training sessions.

More detail: [architecture](docs/architecture.md) · [data model](docs/data-model.md) · [coaching methodology](docs/coaching-methodology.md) · [Garmin API notes](docs/garmin-api.md) · [security](docs/security.md) · [cloud deployment](docs/cloud-deployment.md) · [project journey](docs/project-journey.md)

## Cloud setup (free tier)

| Piece | Service |
|---|---|
| Phone app | Cloud Run (gen2, max 1 instance, request-based billing) serves the API and the built PWA |
| Login | Identity-Aware Proxy on Cloud Run. The app **also** verifies IAP's signed JWT (signature, issuer, audience, expiry, allow-listed email) and refuses access if any check fails. |
| Scheduled work | 3 Cloud Run jobs run by Cloud Scheduler: morning brief, evening (check-in reminder and the Saturday review), and a nightly sync plus backup |
| Notifications | Web Push (VAPID), sent straight to the phone's push service. No third-party notification service. |
| Database | Neon Postgres (TLS enforced) |
| Secrets | Secret Manager. A least-privilege service account with no project-wide roles. |
| Calendar access | The user shares their calendar with the app's own service account. No refresh tokens are stored. |
| Backups | A JSON export written nightly to a private Cloud Storage bucket, kept for 40 days |
| Cost guards | A hard spending cap on Cloud Run plus a budget alert |

## Security

- **No credentials in code, logs, chat or Git.** Locally, secrets live in Windows Credential Manager (`keyring`) and the user types them at a `getpass` prompt. In the cloud they come from Secret Manager. All logging goes through a redacting logger that masks bearer and API keys, Google tokens, emails and Postgres passwords.
- **All external data is untrusted.** Garmin payloads, calendar text, imports and LLM output are validated with Pydantic before use.
- **Official APIs only.** The Garmin Connect Personal API (no scraping or unofficial libraries). Every endpoint is checked against the official spec.
- **Hardened container.** Runs as a non-root user, with nothing personal in the image. Every write request needs a custom header, and a calendar write needs a one-time preview ID from the same caller within 10 minutes.

## Tech stack

Python 3.12+ · Starlette / uvicorn · React · TypeScript · Vite · Tailwind · PWA + Web Push · pandas · Pydantic / pydantic-settings · SQLite / Postgres (psycopg 3) · Google Calendar API · Garmin Connect Personal API · Streamlit and Plotly (v1, local) · Docker · Google Cloud Run, IAP, Secret Manager, Cloud Scheduler, Cloud Storage · pytest · ruff · mypy

## Testing

About **1,100 Python tests** (plus the app's Vitest suite) run on **synthetic data only**. `tests/conftest.py` blocks every non-loopback socket and swaps in an in-memory keyring, so tests can never reach the network or real credentials. The suite covers:

- migrations (fresh, idempotent, rollback);
- repositories and database constraints;
- analytics against hand-computed fixtures;
- safety rules;
- calendar preview and apply;
- IAP token checks;
- log redaction;
- the phone app's API (auth, previews, notifications) and a headless render of the Streamlit app (`AppTest`).

The Postgres tests run against a disposable database when `COACH_TEST_DATABASE_URL` is set.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe -m ruff check . && .venv/Scripts/python.exe -m mypy
```

## Try it with demo data

```bash
.venv/Scripts/python.exe -m coach.synthetic --days 120 --db data/dev.sqlite
cd web && npm install && npm run build && cd ..
COACH_DB_PATH=data/dev.sqlite .venv/Scripts/python.exe -m coach.api
```

The phone app opens at http://localhost:8600 with a **Demo data** note. A training program is a JSON file (`COACH_PROGRAM_FILE`); the real one is personal and not in Git. The v1 Streamlit dashboard still runs with `python -m streamlit run src/coach/ui/app.py`. Connecting real Garmin and Google accounts is described in [docs/garmin-api.md](docs/garmin-api.md) and [docs/cloud-deployment.md](docs/cloud-deployment.md).

## Roadmap

The next step is to turn it into a **multi-user product**: anyone could connect their own Garmin account and get a personalized plan for a race they choose.
