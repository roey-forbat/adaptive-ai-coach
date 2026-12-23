# Roadmap

Each phase is small, ends with green tests and updated docs, and **stops for user review**. 🔒 marks an approval gate where something needs the user's explicit OK before that step.

Ordering principle: build and validate everything on **synthetic data** first, so the coach is useful and tested before any external account is connected.

| # | Phase | Status |
|---|---|---|
| 0 | Architecture & plan | ✅ approved 2026-11-17 |
| 1 | Project skeleton, config, DB, synthetic data | ✅ 2026-11-17 |
| 2 | **Streamlit dashboard on synthetic data** (+ basic analytics, planned workouts) | ✅ 2026-11-17 |
| 3 | **Real data: Garmin Personal API + Google Calendar (read-only)** | ✅ both live, 2026-11-17 |
| 3b | Training-load analytics (ATL/CTL/TSB, ACWR, readiness) + manual feedback & strength logging | ⏳ partly: daily check-in done (2026-11-18); load charts still to come |
| 4 | **Coach (free, rule-based)**: goals, safety rules, workout feedback, weekly review, goal progress, redesigned Today tab | ✅ 2026-11-18 (paid AI kept but switched off) |
| 8 | Scheduled brief / review / sync | ✅ 2026-11-18 on Windows; moved to Cloud Scheduler 2026-11-19 |
| 9 | Calendar write via approved preview | ✅ 2026-11-18 |
| 10 | Hardening & polish: backups, cloud deployment (Cloud Run + IAP + Neon) | ✅ 2026-11-19, see `cloud-deployment.md` |
| 11 | Multi-user product: anyone connects their Garmin and gets a plan for their race | 💡 later (v2 Phase 6) |

The full story is in [`project-journey.md`](project-journey.md).

## v2: the best adaptive coach (plan approved 2026-11-30)

The goal is a phone-first app that looks good and a coach that *adapts* the plan. The method comes from the owner's baby-tracker project: a written product brief, a design system checked for contrast, evidence-based UX audits, and a polish pass. Each phase stops for review.

| # | Phase | Status |
|---|---|---|
| v2-1 | **Design foundation:** design skills in `.claude/skills/` (git-ignored), [`PRODUCT.md`](../PRODUCT.md), [`DESIGN.md`](../DESIGN.md) (the "Pre-dawn" direction), and the [UX audit of the current app](ux-audit-current-app-2026-11-30.md) | ✅ 2026-11-30 |
| v2-1b | Fix the audit's shared-logic findings: FLOW-01 (swapped session), FORM-01 (check-in starts unanswered), COPY-01 (plan said once), COPY-02 (gym titles without filler, "Long run (Fri or Sat)") | ✅ 2026-11-30, local; not yet deployed to the cloud |
| v2-2 | **New phone-first app:** a React + Vite + TS + Tailwind PWA and a JSON API over the existing services, served from the same Cloud Run service behind IAP. Screens: Today · Plan · Progress · Coach. Streamlit stays until parity. | ✅ 2026-12-01 (2a–2e) |
| v2-2a | API (`coach.api`: auth, `/api/today`, `POST /api/checkin`), `services/today.py`, PWA shell (Pre-dawn tokens, bottom bar, icons, offline copy), the Today screen and the check-in panel | ✅ 2026-11-30, local only |
| v2-2b | Plan: the week, the full program, plan → calendar (preview + one click; one-time preview IDs) | ✅ 2026-11-30, local only |
| v2-2c | Progress (hand-built SVG charts, no library) and Coach (weekly reviews, copy-summary) | ✅ 2026-11-30, local only |
| v2-2d | Deploy as a second Cloud Run service behind the same IAP; test on the phone | ✅ 2026-12-01: `coach-app` deployed; the user confirmed it works on their phone (signed in, real data) |
| v2-2d+ | Before switching: sync on open + "Sync now" (`POST /api/sync`, same freshness rules as the dashboard) and the last-7-days workout list | ✅ 2026-12-01 |
| v2-2d fix | Renewing Google sign-in after IAP's ~1 h session expires (`/api/signin`, automatic at most once a minute); the offline copy had blocked reloads | ✅ 2026-12-01, confirmed on the phone |
| v2-2e | Switch the main URL to the new app; retire Streamlit | ✅ 2026-12-01, confirmed on the phone: `coach` runs the v2 app (revision coach-00009) and the jobs use the same build; Streamlit revision coach-00008 is kept for rollback. Cleaned up the same day: `coach-app` deleted; 6 unused images removed (464 MB left, within the free tier). Still to do, later and with the user's OK: remove the Streamlit code. |
| v2-3 | **Adaptive engine** (pure, tested): training load (descriptive), your own paces and a predicted race time, plan-change *proposals* with reasons (approve → calendar), check-ins that close the loop | ✅ 2026-12-01 (3a–3d) |
| v2-3a | Training load: Garmin load per session, ATL / CTL / TSB / ACWR with status flags (`analytics/load.py`), shown on Progress | ✅ 2026-12-01, deployed (revision coach-00010; the jobs use the same build) |
| v2-3b | Your own paces and a predicted half-marathon time against the 1:50 goal (Daniels VDOT, labelled estimate / lower bound; zones; weekly trend) | ✅ 2026-12-01, deployed (revision coach-00011; the jobs use the same build) |
| v2-3c | Plan-change proposals with reasons, approve → calendar: low recovery → run tomorrow's quality/test easy; short or missed long run → cap this week's; pain in a check-in → shorten tomorrow's long run (`engine/proposals.py`, "Coach suggests" on Today). A missed key session is never made up, so it proposes nothing; "fitness ahead or behind" is left for later (the race prediction is a lower bound without a test) | ✅ 2026-12-01, deployed (revision coach-00012; the jobs use the same build) |
| v2-3d | Check-ins close the loop: pain (3c) and now effort, soreness and tiredness feed the proposals (`ease_after_effort`: two hard easy runs in 7 days, a very hard quality session, or a tired/sore latest check-in → run the next quality/test easy) | ✅ 2026-12-01, deployed (revision coach-00013; the jobs use the same build) |
| v2-4 | **Phone notifications** (Web Push, Android) for the 05:30 brief and the 17:30 check-in, at $0. Decisions 2026-12-01: the Saturday review job becomes a daily 17:30 "evening" job (check-in notification daily, the weekly review on Saturdays at 17:30), so there are still 3 scheduled jobs; encryption and signing by `http-ece` + `py-vapid` (the parts pywebpush is built on, without its aiohttp stack), sent with `requests`; the calendar messages run alongside for a week, then stop with the user's OK | ✅ 2026-12-01 (4a–4c; calendar messages retire after the side-by-side week) |
| v2-4a | Server: signing key (`python -m coach.push_key`, which the user runs; private key in the keyring, and one new Secret Manager secret in the cloud: 4 of the 6 free versions), `push_subscriptions` table (migration 0008), `GET /api/push/key`, `POST /api/push/subscribe` / `unsubscribe` (same write protections), `services/push.py` (send; drop subscriptions the push service says are gone; endpoints never logged), the brief job sends the brief, the new `evening` job sends the check-in reminder + the Saturday review | ✅ 2026-12-01, built and tested (local); not deployed. The weekly review now posts at 17:30 |
| v2-4b | App: service-worker push handler (`importScripts` in the Workbox config), tapping a notification opens Today (the check-in one opens the check-in panel), a Notifications on/off switch that asks Android's permission only when tapped. Lock-screen text stays short (the session, no health numbers). Built: `public/push-sw.js`, `lib/push.ts`, the card on Coach, `#checkin` opens the check-in panel | ✅ 2026-12-01, built and tested (local); not deployed |
| v2-4c | Deploy (with approval): image, jobs, the review schedule `30 17 * * *` with the `evening` command, test on the phone; a week side by side with the calendar messages, then stop them (with approval) | ✅ 2026-12-01: deployed (revision coach-00014; jobs on the same build, the review job runs `evening` daily at 17:30); the test notification arrived on the phone. Side-by-side week with the calendar messages until about 2026-12-08, then stop them (with approval) |
| v2-5 | 🔒 Optional AI voice (weekly review in prose, chat), with a hard monthly cost cap. Only with explicit approval. | 💡 |
| v2-6 | Multi-user product | 💡 |

## v4: Horizon, a more striking app (direction chosen 2026-12-23)

Three directions were designed on demo data; the user chose **Horizon** plus the coloured week strip of another one. Rules: [`DESIGN.md`](../DESIGN.md) → "Horizon". Each screen stops for review.

| # | Phase | Status |
|---|---|---|
| v4-1 | **Today:** the workout as a skyline (`session_face.py` → `/api/today` `hero` → `Horizon.tsx`), the week strip (`week.days`), before/after drawing on coach suggestions, plain sections instead of cards. Also: Saturday shows a rest day once the long run was done on Friday, and "4:50-4:55 (10KP)" is now read, so those sessions get a watch file | ⏳ built and deployed 2026-12-23 (coach-00021, image `v4-1-app`); waiting for the user's check on the phone |
| v4-2 | **Plan, Progress, Coach and Run** in the same language: each screen opens with a skyline made of its own data (`Scenes.tsx`), plain sections and lines that open in place instead of cards, no all-caps labels. `/api/coach` gets `days`. The review of a past workout says "instead of the planned …", "not done" | ⏳ built and deployed 2026-12-23 (coach-00022, image `v4-2-app`), checked on demo data; waiting for the user's check on the phone |

## v3: the coach makes the plan (plan agreed 2026-12-10)

The goal: someone connects Garmin and Google Calendar, sets a goal, and the coach builds the
plan and coaches through it. Garmin's Personal API is for one person's own data, so "other
people" means each running their own copy.

**Decisions (2026-12-10):** path **A, "run your own coach"**: each person deploys their own copy
with their own Garmin key and Google Cloud (no multi-user service). Distances **10K up to the
marathon** (10K, half, marathon). The coach **generates the gym sessions too** (keeping your own
workouts stays an option).

| # | Phase | Status |
|---|---|---|
| v3-1 | **Plan generator** (pure, tested, demo data): goal + current fitness + volume → a `Program` in the current weekly shape; goal check; CLI preview and `--out` to a new file. Half marathon and marathon | ✅ 2026-12-10, deployed 2026-12-10 (coach-00015) |
| v3-2 | **Re-planning** the remaining weeks from new data (test results → paces, missed weeks → volume from what you actually run, goal re-check), always as a proposal you approve | ✅ 2026-12-10, deployed 2026-12-10 (coach-00015) |
| v3-2a | Generator upgrades: the plan records how it was made (`origin`), so it can be rebuilt from any week; 10K plans; generated gym sessions (A/B/C by phase) | ✅ 2026-12-10, local |
| v3-2b | Re-plan rules (pure) and `python -m coach.replan` (preview; `--out` writes a new file) | ✅ 2026-12-10, local |
| v3-2c | The active plan stored in the database (versions; the file stays the fallback), re-plan find / preview / apply as a service, then the usual calendar preview | ✅ 2026-12-10, deployed 2026-12-10 (coach-00015); the app keeps reading the plan file until a version is stored |
| v3-2d | In the app: "Coach suggests a plan update" with the changes week by week, approve or dismiss; the nightly job runs the check; after approving, the calendar preview for the changed weeks and Undo (7 days) | ✅ 2026-12-10, local; checked on demo data in the browser; deployed 2026-12-10 (coach-00015) |
| v3-3 | Onboarding in the app: connect, see your fitness, choose a goal and training days, generate, preview, send to the calendar | ⏳ 3a done; 3b next |
| v3-3a | "New plan" in the app: your running and fitness from the data, race / distance / date / goal form (your own numbers win), preview of the whole plan with the goal check, "Use this plan" (the old plan kept, Undo 7 days), then the usual calendar card | ✅ 2026-12-10, local; checked on demo data in the browser; deployed 2026-12-10 (coach-00015) |
| v3-3b | Choose your training days: three runs a week (quality, easy, long) and up to three gym sessions on the days you pick; the coach places them by rules. Design: [docs/designs/v3-3b/training_days.md](designs/v3-3b/training_days.md) (EGM-reviewed) | ⏳ step 1 deployed 2026-12-10 (coach-00015); step 2 and the add-on not built |
| v3-3b-1 | Change my days in a running plan: pick days and a start week, preview, "Use these days" (new plan version, Undo); the calendar card adds the new events and lists the old ones (nothing deleted) | ✅ 2026-12-10, local; checked on demo data in the browser (not the calendar card: no calendar on demo data); deployed 2026-12-10 (coach-00015) |
| v3-3b-2 | The calendar card removes the app's own old events after your click (changes CLAUDE.md rule 4; needs its own approval) | 💡 |
| v3-3b+ | The same day picker on the New plan form | 💡 later |
| v3-5 | **Coach chat** (asked 2026-12-19, while injured): a chat to change the training and think it through, for injuries *and* for a plan that is too easy. Decisions: no extra cost, so it is a Claude artifact on the user's own plan (`sample` + the Google Calendar connector), not the app's paid AI; changes only after a click on a before/after card; never deletes; deterministic checks in the page (injury mode: no added km or quality; otherwise at most +10% km a week and two quality sessions). The second exception to CLAUDE.md rule 4, approved by the user. The Coach screen links to it (`COACH_CHAT_URL`). See [coach-chat.md](coach-chat.md) | ✅ 2026-12-19: artifact created (private); the app button checked on demo data; deployed 2026-12-19 (coach-00016, image `v3-5-app`, `COACH_CHAT_URL` set; the jobs use the same build). Still to do: the user's first real use in claude.ai (consent prompts, one change and Undo) |
| v3-6 | **Cross-training sessions** (asked 2026-12-19) and the chat's security review: bike/swim/elliptical titles with minutes are a Cross-training session in the app (Today, Plan, the week's status), never running volume and never rewritten by the plan → calendar card; the chat sees only the athlete's own training events (no invitations, no app messages), sends calendar text inside `<untrusted_data>`, shows a replaced description on the card, and Undo restores only unchanged events. See [coach-chat.md](coach-chat.md) | ✅ 2026-12-19; checked on demo data in the browser; the artifact updated; deployed 2026-12-19 with v3-7 (coach-00017) |
| v3-7 | **Ideas from similar projects** (asked 2026-12-19, after comparing 14 GitHub projects; heat adjustment left for later): (1) an **injury period** with an expected return date: runs become cross-training or rest, then two easier return weeks (50% and 70%, walk-run first), and re-planning waits; (2) **"If you're tired"**: the lighter option for each session, decided in advance; (3) **after a change**: the week before and after each plan change, applied suggestion or injury period (km, HRV, resting HR, soreness, tiredness, pain days), not proof of cause; (4) **interval reps from the FIT file** (Garmin's official `garmin-fit-sdk`, approved 2026-12-19; download endpoint verified in the spec); (6) a **workout file for the watch** (FIT, copied by USB; only for sessions whose text reads exactly); (7) **simulation tests** (35 synthetic athletes through a season of re-planning; found and fixed a double growth step after a test week); (8) a **race-morning form forecast** from the athlete's own load per km | ✅ 2026-12-19; checked on demo data in the browser; deployed 2026-12-19 (coach-00017, image `v3-7-app`; the jobs use the same build). Still to do: the first real FIT files, from the next Garmin sync |
| v3-7+ | Heat adjustment of paces (idea 5); the injury period in the Streamlit dashboard (it reads the plan without it) | 💡 later |
| v3-8 | **Ideas from Tarin / Athlete AI** (asked 2026-12-22, after comparing them with this coach), in this order, each its own step | ✅ 2026-12-22, deployed (coach-00018); opened on the user's data without errors |
| v3-8a | **One run in detail:** km splits, time in the watch's own heart-rate zones, heart-rate drift with a fair-comparison check, and heart rate / pace / altitude charts, from the FIT file the sync already downloads (`#run-{id}`, opened from the Coach's take and the last 7 days) | ✅ 2026-12-22, local; checked on demo data in the browser; deployed (coach-00018). Checked against one real run file (2026-12-22, nothing stored): the zone table reads as expected; two fixes came from it (zone boundaries, auto-laps taken for intervals), not yet re-checked on a real file |
| v3-8b | **Strength by exercise:** top weight, a low-side 1RM estimate and the trend per exercise, plus real gym working sets per week, from Garmin's per-exercise summary (Progress). Decision 2026-12-22: no hand logging in the app; the athlete corrects weights in Garmin after a workout, and the app reads them on the next sync | ✅ 2026-12-22, local; checked on demo data in the browser; deployed (coach-00018). The user confirmed on 2026-12-22 that a weight corrected in Garmin Connect comes through. Older sessions were filled in with a 90-day sync on 2026-12-22 |
| v3-8c | **The last 12 months** as a day-by-day map (Progress): brighter for more minutes, a tap shows the day, a table per month. Time before the first data is "no data", never rest, and there are no streaks (rest days are part of the plan) | ✅ 2026-12-22, local; checked on demo data in the browser; deployed (coach-00018) |
| v3-9 | **Garmin key expiry** (asked 2026-12-22): a warning on Today and by notification before the key expires, a clear message when Garmin refuses it, and one command to replace it here and in the cloud | ✅ 2026-12-22, local; checked in the browser with a test date; deployed (coach-00019). The replacement itself hasn't run against the real cloud yet |
| v3-4 | Distribution: a "run your own coach" kit (path A), then path B only after checking Garmin's terms | 💡 |

**Revised order (2026-11-17):** the dashboard moved ahead of the advanced analytics so the app is visible and usable early. Phase 2 ships *basic descriptive* metrics only; the load models and readiness move to Phase 3, and their charts are added to the existing dashboard.

## Confirmed decisions (2026-11-17)
Garmin: official **Garmin Connect Personal API** (the user already has a key). AI provider: Anthropic, default model `claude-sonnet-5-5`. Environment: `venv` + `pip`. Automation: Windows Task Scheduler. Timezone: `Asia/Jerusalem`. Local git repository: approved. Deployment: local Windows machine. Google Calendar: read-only first; changes only with explicit approval.

---

### Phase 0: Architecture & plan ✅
`CLAUDE.md`, `docs/*`, `.gitignore`, `.env.example`.

### Phase 1: Skeleton (authorized 2026-11-17)
- `pyproject.toml` (deps: `pydantic`, `pydantic-settings`, `tzdata`; dev: `pytest`, `pytest-cov`, `ruff`, `mypy`), `src/coach/`, `tests/`.
- `config` (pydantic-settings), redacting `logging`, `timeutil`.
- `db`: connection (WAL, FKs), forward-only migration runner, `0001_initial.sql` (STRICT tables, CHECK constraints, append-only audit log).
- Domain models (validation boundary for untrusted input) and repositories for activities, wellness, feedback, strength, exercises, audit log.
- `coach.synthetic`: seeded generator + CLI that refuses to touch a DB containing real data.
- Local git repository.
Tests: migrations (fresh, idempotent, rollback on failure, naming), constraints, repository idempotency and round trips, redaction (incl. Garmin `ApiKey` header), model validation, generator determinism and shape, CLI. Network is blocked in tests.

### Phase 2: Streamlit dashboard (synthetic data)
- Migration `0002_planned_workouts`; the synthetic generator also writes a training plan (block + 14 days ahead). Completion status is derived (activity of the same family on the same local day), not stored.
- `db.read_models` (DataFrames), `analytics.dashboard` (weekly distance, time-weighted pace, 28-day rolling pace median, training time, strength sessions/working sets, muscle-group volume, sleep/HRV/RHR 7-day means, HRV individual baseline band, plan status and adherence, 7-day overview vs. 4-week average). Missing data stays missing.
- `services.dashboard`: resolves the DB (configured → `data/dev.sqlite`), opens it **read-only**, and builds the view model.
- `ui/app.py`: five tabs (Overview, Running, Strength, Recovery, Training Calendar), Plotly charts, a period selector, and a **DEMO DATA** banner plus per-chart tag whenever synthetic data is present. Bound to localhost; usage stats are off.
Tests: hand-computed metric fixtures, service and read-only tests, chart invariants (demo tag, fixed entity colors, single y-axis, status symbols), and a headless AppTest render of the whole app.

### Phase 3: Real data (moved up 2026-11-17 at the user's request)
- Garmin: verified against the official OpenAPI spec; key in Windows Credential Manager; first live 90-day sync done. See `garmin-api.md`.
- Google Calendar: `calendar.events.readonly`, refresh token in the keyring, minimal `fields`, training events become `planned_workouts` (source `calendar`), migration `0003_calendar_events`.
- Both syncs are manual commands for now; scheduling comes with Phase 8.

### Phase 3b: Training-load analytics & logging
- Session load with an explicit `load_method` (Garmin load → TRIMP → sRPE), ATL/CTL/TSB, EWMA ACWR, monotony: all **descriptive** (see `coaching-methodology.md`), with `ok / incomplete / insufficient_baseline` status.
- Readiness components (HRV, RHR, sleep, subjective), and RIR-based hard sets.
- Dashboard additions: a load chart, readiness card, feedback form and strength log (the first dashboard writes, via repositories).

### Phase 4: AI coach (built 2026-11-17, merges the old Phases 4 and 5)
- Goals as data (`python -m coach.goals`): half marathon 2027-02-26, marathon October 2027 (date to be set).
- `engine.safety`: deterministic readiness (HRV vs personal range, resting HR vs 60-day baseline, 7-day sleep, run-volume jump, reported pain/illness). Binding: AI suggestions are capped to easy when intensity is blocked.
- `ai.context`: numbers-only summary (no names, titles, GPS, emails); `ai.coach`: daily advice + workout feedback (JSON-schema structured output) and chat; `claude-sonnet-5-5`, server-side refusal fallback on, rules-only fallback when unavailable.
- Coach tab (first tab): goal countdowns, readiness, today's advice, last-7-days workouts with feedback, chat. Every AI call is an explicit click or message; outputs are cached in `coach_outputs`, chat in `chat_messages` (migration 0004).

### (old) Phase 4: Recommendation engine & safety rules
`engine.safety` (deterministic guardrails, separate module) + `engine.planner` (priority-ordered recommendation). Table-driven scenario tests.

### Phase 5: AI coach 🔒 (Anthropic key entered locally by the user; `anthropic` SDK install)
Context builder (minimization, `<untrusted_data>` delimiting, missing-data markers), versioned prompts, schema-validated output, guardrail validator, fallback. Mocked LLM in tests; prompt-injection fixtures. 🔒 The user reviews the Garmin T&C on third-party sharing before real Garmin data is sent.

### Phase 6: Google Calendar read-only 🔒 (user creates OAuth client; first live call)
Installed-app flow, `calendar.readonly` only, refresh token in keyring, no attendee/description storage.

### Phase 7: Garmin Connect Personal API 🔒
1. User saves the Swagger/OpenAPI spec to `docs/vendor/`; verify endpoints, schemas, units, and paging against it. Update `garmin-api.md`.
2. 🔒 Install the official client (`garmin-connect-personal-api-python`, pinned), or choose a thin `httpx` client.
3. Key storage: `set_key` command (local `getpass` → Windows Credential Manager) plus a recorded expiry date. The key never appears in chat.
4. Adapter + mappers against spec-shaped **synthetic** fixtures.
5. 🔒 One approved live call per endpoint to confirm shape; then incremental sync + 30-day-window backfill, resumable cursor, conservative pacing, clean 401 handling.

### Phase 8: Scheduled daily review 🔒 (register a Task Scheduler task)
`jobs/daily_review` with `--dry-run`, a lock file, and sanitized error reporting.

### Phase 9: Plan → Google Calendar ✅ (built 2026-11-18)
Separate write token (`calendar.events`); preview + one approving click in the Training Calendar tab; one event per training day (default 06:00–07:00), English title (*Easy run*, *Long run*, *Quality run*, *Gym – Upper/Legs/Full body*), full session in the description (gym exercises from the plan); long run Friday; existing same-kind events updated in place; etag check; never deletes; audit log. `calendar_plan.py` (pure) → `services/calendar_write.py` → `integrations/gcal/writer.py`.

### Smart feedback (built 2026-11-18, free and rule-based)
The "Coach's take" banner on Today analyses the latest workout against its planned session. The weekly review (this week + next week's suggestions) is on Today and posted to Google Calendar every Saturday at 20:00 (user's choice). It is posted automatically while the dashboard runs; for when it isn't running, `coach.review --publish --if-due` is ready for a Windows scheduled task (not set up yet: needs the user's OK).

### Phone access (built 2026-11-18, user's choice: private via Tailscale)
- Passcode gate for non-local visits (`coach/access.py`, `coach/set_passcode.py`), a phone-width layout (`ui/style.py`), and setup steps in `docs/phone-access.md`. The user installs Tailscale themselves; no cloud hosting.

### Phase 10: Hardening
Backup/export, retention, weekly review, prompt eval set, coverage targets.
