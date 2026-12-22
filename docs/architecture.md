# Architecture

## Goals

- A local-first personal coach for **running performance, strength preservation, and recovery**, balanced rather than optimizing one at the expense of the others.
- **Hybrid interaction:** a scheduled daily review plus on-demand chat.
- **Recommendations grounded in data:** performance (Garmin activities), recovery (sleep, HRV, resting HR), and subjective feedback (RPE, soreness, mood, pain notes).
- **Human in the loop for any external write.** The calendar is never modified without explicit approval of a specific change.

## Non-goals (for now)

- Cloud hosting, multi-user support, or mobile apps.
- Medical diagnosis. The coach flags pain or illness signals and recommends rest or a professional; it does not diagnose.
- Writing anything to Garmin. The Personal API is read-only as documented.

## High-level diagram

```
 ┌──────────────────────── external (untrusted) ────────────────────────┐
 │ Garmin Personal API        Google Calendar API v3      Anthropic API │
 └──────┬─────────────────────────────┬──────────────────────▲──────────┘
        │ pull (GET), read-only       │ read-only (phase 6)  │ minimized context
        ▼                             ▼                      │
 ┌─────────────────┐       ┌───────────────────┐    ┌────────┴─────────┐
 │ integrations/   │       │ integrations/gcal │    │ coach/ (LLM)     │
 │  garmin, files  │       │                   │    │  prompt builder  │
 └──────┬──────────┘       └────────┬──────────┘    │  review, chat    │
        │ Pydantic-validated domain models          │  output schemas  │
        ▼                           ▼               └──▲───────┬───────┘
 ┌──────────────────────────────────────────────┐      │       │ proposals (JSON)
 │ db/ repositories  ──  SQLite (single file)   │◄─────┘       ▼
 └──────┬──────────────────────────▲────────────┘   ┌──────────────────────┐
        ▼                          │                │ proposals/           │
 ┌──────────────┐   ┌──────────────┴──┐             │  store (state machine)│
 │ analytics/   │──►│ engine/         │─guardrails─►│  executor (write)    │──► Google Calendar
 │ load, readiness,│ │ rules, plan     │            │  only after approval │    (phase 9 only)
 │ strength volume │ │ adjustments     │            └──────────▲───────────┘
 └──────────────┘   └─────────────────┘                        │ Approve click
                                                    ┌──────────┴───────────┐
   jobs/daily_review (OS scheduler) ───────────────►│ ui/ Streamlit+Plotly │ ◄── user
                                                    └──────────────────────┘
```

## Layers and responsibilities

| Package (`src/coach/`) | Responsibility | May depend on |
|---|---|---|
| `config` | Typed settings (pydantic-settings) from env/`.env`; secrets from keyring | – |
| `logging` | Structured logging with a redaction filter (tokens, emails, auth headers) | config |
| `domain` | Pydantic models: Activity, DailyWellness, StrengthSession/Set, Feedback, PlannedWorkout, Recommendation, Proposal | – |
| `db` | SQLite connection, migrations, repositories (all SQL lives here) | domain |
| `integrations/garmin` | Official **Garmin Connect Personal API** (pull-only; API key from keyring → 24 h bearer token, in memory) + mapper → domain; see `garmin-api.md` | domain, config |
| `integrations/gcal` | Google OAuth (installed-app flow), read events, map → domain; write client isolated in `writer.py` and only callable by the executor | domain, config |
| `analytics` | Pure functions: TRIMP/load, ATL/CTL/TSB, ACWR, monotony, readiness score, weekly strength volume per muscle group | domain |
| `engine` | Deterministic rules turning analytics + feedback + upcoming plan into recommendations and **guardrails** | analytics, domain |
| `coach` | LLM client wrapper, context builder (minimization + data delimiting), daily review, chat, output schema validation | engine, db, domain |
| `proposals` | Proposal store + state machine + executor (the only calendar-write path) + audit log | db, gcal writer |
| `jobs` | CLI entry points (`daily_review`, `sync`) invoked by Windows Task Scheduler or cron | services |
| `services` | Thin orchestration used by both UI and jobs (sync, review, chat, approve) | everything below |
| `ui` | Streamlit pages: Today, Trends, Strength, Calendar/Plan, Coach chat, Proposals, Settings | services only |
| `synthetic` | Deterministic, seeded fake-data generator for tests and demo | domain |

Dependency rule: arrows point downward only. `ui` never imports `db` or integrations directly. `analytics` and `engine` are pure (no I/O), which makes them trivially testable.

## Key flows

### 1. Sync
1. `services.sync` asks each integration for data since `sync_state.cursor`.
2. Raw payloads are validated against Pydantic models (`extra="forbid"` on our side, unknown fields dropped/logged as counts, never logged as values).
3. Repositories upsert by `(source, source_id)` so re-syncs are idempotent.
4. `analytics` recomputes derived daily tables for the affected date range.

### 2. Daily review (scheduled)
1. The OS scheduler runs `python -m coach.jobs.daily_review` (default 06:30 local).
2. Sync → analytics → `engine` produces today's recommendation + guardrails.
3. `coach.context` builds a **minimized** context: aggregates and recent sessions, no raw GPS, no calendar attendee data, free text wrapped in `<untrusted_data>` blocks.
4. The LLM returns JSON matching `ReviewOutput` (summary, rationale, recommended session, optional `proposed_changes[]`). Invalid output → one retry → fall back to the deterministic engine text.
5. Any proposed changes are validated against guardrails; violations are dropped and logged. Survivors are stored as `proposed`.
6. The review is stored in `coach_reviews`, and the UI shows it on next open.

### 3. Chat (on demand)
Same context builder, plus conversation history (bounded). The chat can explain, answer questions, and *create proposals*; it cannot execute anything. Subjective feedback stated in chat (e.g., "my calf is sore") is extracted as a structured `feedback` candidate that the user confirms with one click before it is saved.

### 4. Calendar change (approval workflow, phase 9)
```
proposed ──approve (UI click)──► approved ──executor──► applied
   │                                 │                    
   ├──reject──► rejected             └──conflict/error──► failed
   └──TTL / plan changed──► expired
```
- A proposal stores the exact diff (create/move/delete, target calendar, event id, and the event `etag` observed when proposed).
- The executor re-reads the event; if the `etag` changed, it aborts (`failed: stale`) and asks for a new proposal.
- Writes are restricted to a **dedicated "Training" calendar** configured by the user. The executor refuses other calendar IDs.
- Every transition is written to `audit_log`.

## Recommendation logic (balance of goals)

Full detail in [`coaching-methodology.md`](coaching-methodology.md). In short:
- Priorities: (1) running performance, (2) strength and muscle mass, (3) recovery and load management. **Deterministic safety rules outrank all priorities** and are kept in a separate module (`engine.safety`) from any AI output.
- ATL/CTL/TSB/ACWR are **descriptive indicators**, not injury predictors or absolute thresholds. They are combined with individualized HRV/RHR/sleep baselines, subjective fatigue, soreness, pain, and recent training history.
- Missing data is never invented: metrics carry an `ok / incomplete / insufficient_baseline` status.
- All thresholds are config values in `athlete_profile.settings_json`.

## v2: the phone app (since 2026-11-30)

```
web/ (React + Vite + TS + Tailwind PWA, "Pre-dawn" design in DESIGN.md)
   │  fetch /api/today, POST /api/checkin   (same origin; offline copy of Today)
   ▼
coach.api (Starlette + uvicorn)  ── auth: IAP JWT (cloud) / loopback only (local)
   │                                 serves web/dist as static files
   ▼
services.today  ── the same rules as the Streamlit Today tab, as JSON-ready data
   ▼
week_plan · workout_analysis · morning_brief · engine.safety · checkins · services.checkin
```

- **No logic in the API or the app.** `services/today.py` builds Today from the existing pure modules, and the Streamlit tab now shares its helpers (`pace_hint`, `plan_progress_pct`, …), so the two can't drift apart.
- **No AI import:** the API never imports `coach.ai.coach` or `coach.ai.llm`; `coach.ai.context` is plain Python.
- **Screens:** Today · Plan · Progress · Coach, in a bottom bar. The tab is kept in the URL hash, so Android's back gesture works.
- **Progress** (`services/progress.py`, `GET /api/progress?weeks=4|8|12|26`) shows:
  - 7-day tiles against the 4-week average, and the goal's long-run progress;
  - weekly km, a pace trend (each run plus a 28-day median), weekly training time (run plus gym) and gym working sets;
  - HRV against your personal range, resting HR against baseline, and sleep.
  
  Every chart is hand-built SVG (`web/src/components/charts.tsx`, maths in `web/src/lib/chart.ts`; no chart library) and follows the dataviz rules:
  - one axis; text in text colours; a legend for two or more series;
  - a tooltip on touch, hover and keyboard (arrow keys), and a "Show table" view;
  - a minimum value span so small wobbles aren't exaggerated.
  
  Missing values stay as gaps.
- **Coach** (`services/coach_view.py`, `GET /api/coach`): this week so far and last week's review (the one posted on Saturdays), plus the numbers-only summary to copy into the athlete's own Claude chat. No AI call.
- **Fresh data** (`POST /api/sync`, `services.sync.refresh`): when the app opens or returns to the foreground, it shows the last data at once, then asks the server to sync.
  - The rules are the old dashboard's: Calendar is re-read when older than 5 minutes, Garmin when older than 30 (shared constants). Both reads are free and read-only.
  - "Sync now" (the sync time in the Today header) forces a sync at most once a minute.
  - One sync runs at a time. A failed source is reported, redacted, and the last data stays on screen.
  - Today also lists the last 7 days of workouts (`recent`).
- **Plan** (`services/plan.py`, `GET /api/plan`): this week from `week_plan.build_week_plan`, with each day's status (done, missed, today, upcoming, rest), what was done instead, and the week's suggestions. It also returns the full program and whether the calendar can be read and written.
- **Sending the plan** to the calendar uses `POST /api/calendar/preview`, which returns a one-time ID, then `POST /api/calendar/apply`. Both go through `services.calendar_write` (see `security.md` → "Phone app API").
- **Coach suggests** (v2-3c): `engine/proposals.py` (pure rules) → `services/proposals.py` (stores them in the `proposals` table; `find`, `refresh`, `dismiss`, `preview`, `mark_applied`) → `GET /api/proposals`, `POST /api/proposals/dismiss` and `/preview`, then the usual `/api/calendar/apply`. The calendar read goes through `services.calendar_write.existing_events`, so `integrations/gcal/writer.py` is still imported only by the write services. On Today, `web/src/components/Suggestions.tsx`; the preview list is shared with Plan (`PreviewList.tsx`).
- **Notifications** (v2-4): `integrations/webpush` (`keys.py`: the VAPID key; `sender.py`: RFC 8291 encryption via `http-ece`, RFC 8292 signing via `py-vapid`, one POST with `requests`, known push hosts only) → `services/push.py` (subscriptions, `send_all`, the brief and check-in messages, once a day each via `sync_state`) → `/api/push*` and the jobs: `morning-brief` also notifies; the new `evening` job (daily 17:30) sends the check-in reminder and posts the Saturday review. In the app: `web/public/push-sw.js` (imported into the Workbox service worker: shows the notification, a tap opens `/` or `/#checkin`), `web/src/lib/push.ts` (subscribe/unsubscribe/test) and `components/NotificationsCard.tsx` on Coach.
- **Dev:** `python -m coach.api` (port 8600, loopback) and `npm run dev` in `web/` (Vite proxies `/api`). Alternatively, `npm run build`, then the API serves `web/dist`.
- **Deploy (v2-2d):** a second Cloud Run service behind the same IAP, for phone testing. In v2-2e it takes over the main URL and Streamlit is retired.

## v3: the coach makes the plan (since 2026-12-10)

- **Plan generator** (v3-1): `analytics/baseline.py` (recent weekly km and longest run, pure)
  + `analytics/fitness.py` (VDOT) → `engine/plan_generator.py` (pure: `PlanRequest` +
  `Baseline` → `GeneratedPlan` = a `Program`, a goal check and warnings; `PlanError` with
  reasons when it can't) → `services/plan_setup.py` (reads the DB read-only, combines it with
  what the athlete entered, text summary) → `python -m coach.plan_generate` (preview; `--out`
  writes a new file and never replaces one). The output is the existing `Program` model, so
  nothing downstream changes. Rules: `coaching-methodology.md` → "Plan generator".
- **v3-2a:** 10K; generated gym sessions; `Program.origin` (`PlanOrigin`: how the plan was
  made) and `generate(..., restart=Restart(week, weekly_km, long_km))` to rebuild from a week.
- **Re-planning** (v3-2b): `engine/replan.py` (pure: `replan(program, today, activities,
  estimate)` → `Replan` with rules, reasons, the new `Program` or advice only, week-by-week
  changes, pace changes, goal check; it calls the generator with `restart` and keeps past
  weeks) → `services/plan_setup.replan_from_data` / `replan_summary` →
  `python -m coach.replan` (preview; `--out` writes a new file). Rules:
  `coaching-methodology.md` → "Re-planning".
- **The active plan in the database** (v3-2c): `services/program_store` is the one way to
  read the plan: the newest `programs` row (migration 0009, append-only versions), else
  `COACH_PROGRAM_FILE` as before. The API, jobs, brief, review, push and Streamlit all read
  through it; with an empty table nothing changes. `services/plan_updates` runs the re-plan
  check on the active plan, stores the result in `plan_updates` (dismiss-once keys), and
  `apply` adds the new version only if the active plan is still the one the update was
  made from (content hash). CLI: `python -m coach.active_plan status|activate|history|
  restore|check|apply|dismiss`. Nothing in this path writes to Google Calendar.
- **Chosen training days** (v3-3b step 1): a week may carry `ProgramWeek.layout`
  (`WeekLayout`: the quality, easy and gym days, and `long_day` 5 when the long run moves to
  Saturday); None is today's fixed week. `engine/week_layout.place(TrainingDays)` (pure)
  chooses the layout; `services/plan_days` previews and applies a change of days
  (`/api/days`, `/api/days/preview`, `/api/days/apply` → `web/src/components/ChangeDays.tsx`
  and `DayPicker.tsx`); `engine.replan` copies each week's layout onto the rebuilt weeks.
  **Readers never look at the weekday:** use `program.session_for` (kind, title,
  `gym_role`) and `Program.strength_workout_on(date)`. The calendar card after "Use these
  days" asks the preview for `leftovers` (training events no planned event uses, with
  repeating series named) and only lists them. Design:
  `docs/designs/v3-3b/training_days.md`.
- **A new plan in the app** (v3-3a): `GET /api/setup` (`plan_setup.setup_view`: running and
  fitness from the data, the distances, the current plan), `POST /api/setup/preview` (the
  form → `plan_setup.build`, shared with the CLI → `plan_view`; the generated `Program` is held
  for 10 minutes under a one-time id, nothing stored), `POST /api/setup/create` (stores
  exactly that plan with `program_store.replace`, which first keeps a plan still read from
  the file as its own version, so Undo can go back). `web/src/components/NewPlan.tsx`, from
  the Plan screen ("New plan", or straight away when there is no plan). The calendar is
  only changed from the Plan screen's calendar card.
- **Plan updates in the app** (v3-2d): `GET /api/plan-updates` (runs the check, like
  `/api/proposals`; returns the open updates and the last applied one that can be undone),
  `POST /api/plan-updates/apply` (returns the new version and the changed days, from
  tomorrow, for the calendar preview), `/dismiss`, `/undo` (only the newest version, only
  within 7 days, only if nothing changed the plan since). `web/src/components/PlanUpdates.tsx`
  on Today and Plan (Plan also shows Undo); after applying, its preview uses the usual
  `/api/calendar/preview` → `/apply`. The `nightly` job runs the same check after syncing.

## v3-7: ideas from similar projects (2026-12-19)

- **Injury period:** `engine/injury.py` (pure: `InjuryPeriod`, `adjust`) ← `services/injury.py`
  (validation, the `injury_periods` table) → `DashboardData.injury` → `week_plan.scheduled_session`
  / `build_week_plan(..., injury)`, so Today, Plan, the brief, the weekly review, proposals and
  the forecast all see the same adjusted sessions. `replan(..., paused_until=return_end)`.
  `/api/injury*` → `web/src/components/InjuryCard.tsx` (Plan).
- **If tired:** `coach/if_tired.py` → the Today session payload (`if_tired`) and the brief.
- **After a change:** `db.read_models.changes_frame` → `analytics/before_after.py` →
  `services/changes.py` → `/api/coach` `changes` → `ChangesCard` (Coach).
- **Interval reps:** `GarminClient.activity_file` → `integrations/garmin/fit_file.py` (ZIP + FIT,
  Garmin's SDK) → `analytics/intervals.py` → `IntervalRepository` (`activity_intervals`) in
  `sync.fetch_files` → `DashboardData.intervals` → `today._take` `intervals` → `RepsTable`.
- **One run in detail (v3-8a):** the same file → `fit_file.read_fit` (laps + track) →
  `analytics/run_detail.py` → `DetailRepository` (`activity_details`) in `sync.fetch_files` →
  `services/run_detail.py` → `GET /api/run/{id}` → `web/src/screens/Run.tsx` (`#run-{id}`).
- **Strength by exercise (v3-8b):** `mapping.map_exercises` → `StrengthRepository`
  (`strength_exercises`) → `DashboardData.exercises` → `analytics/strength_progress.py` →
  `/api/progress` `exercises` → `web/src/components/ExerciseProgress.tsx`.
- **Last 12 months (v3-8c):** `analytics/year.py` → `/api/progress` `year` →
  `web/src/components/YearMap.tsx` (layout in `web/src/lib/year.ts`).
- **Workout file:** `coach/workout_file.py` (parse the session text, encode FIT) ←
  `services/workout_export.py` (the same data and safety as Today) → `GET /api/workout/{day}.fit`
  → `WatchFile` (Today and Tomorrow cards, `watch_file` flag).
- **Race-morning form:** `analytics/forecast.py` (pure) → `services/progress._race_forecast` →
  `load.race_forecast` → `RaceMorning` (Progress).
- **Simulation tests:** `tests/engine/test_simulation.py` runs 35 synthetic athletes through a
  season of weekly re-planning and checks the generator's rules on every version.

## Deployment and decisions (confirmed 2026-11-17)
Local Windows machine only; `venv` + `pip`; Windows Task Scheduler for the daily review; timezone `Asia/Jerusalem`; Anthropic with default model `claude-sonnet-5-5`; Google Calendar read-only at first.

## Technology choices

Phase 1 installs only `pydantic`, `pydantic-settings`, `tzdata` and the dev tools. Every other row is added in its phase, after approval.

| Need | Choice | Why |
|---|---|---|
| Runtime | Python ≥ 3.12 (developed on 3.14), `src/` layout, `pyproject.toml` | Modern typing, simple packaging |
| Storage | SQLite via stdlib `sqlite3` + hand-rolled numbered SQL migrations | Zero dependencies, transparent schema |
| Models/validation | `pydantic` v2, `pydantic-settings` | Boundary validation for untrusted data |
| Data wrangling | `pandas` | Rolling-window analytics |
| Dashboard | `streamlit`, `plotly` | As required |
| Phone app (v2) | React 19 + Vite 8 + TypeScript + Tailwind 4 + `vite-plugin-pwa`, `lucide-react` icons, Barlow fonts (`@fontsource`, self-hosted) | Same stack as the owner's baby-tracker PWA; installable, works offline |
| Phone charts (v2) | Hand-built SVG (no package; the user chose this on 2026-11-30) | About 6 KB, exact Pre-dawn styling and accessibility |
| Phone API (v2) | `starlette` + `uvicorn` (already installed with Streamlit) | Small, no new dependency |
| HTTP | `httpx` | Timeouts and easy mocking (`respx`) |
| Google | `google-auth-oauthlib`, `google-api-python-client` | Official libraries |
| Garmin | Official `garmin-connect-personal-api-python` client (recommended), with key from keyring and no file caches | Maintained by Garmin, Apache-2.0, only depends on `requests` |
| LLM | `anthropic` SDK, `COACH_LLM_MODEL` (default `claude-sonnet-5-5`) | Structured JSON output |
| Secrets | `keyring` (Windows Credential Manager) | Tokens never on disk in plaintext |
| Timezones | `zoneinfo` + `tzdata` (Windows has no system tz database) | Correct local dates for Asia/Jerusalem DST |
| Scheduling | Windows Task Scheduler → CLI job | No long-running daemon to babysit |
| Dev | `pytest`, `pytest-cov`, `respx`, `freezegun`, `ruff`, `mypy` | Tests, lint, types |
