# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

An installable PWA (progressive web app, added to the home screen). The primary device is an **Android** phone (Chrome). The desktop browser is secondary and is used for deeper analysis.

## Stack

Decided 2026-11-30:
- **Front end:** a new React + Vite + TypeScript + Tailwind PWA, the same stack as the owner's baby-tracker project.
- **API:** a small JSON API over the existing Python layers (`services`, `analytics`, `engine`). The coaching logic is not rewritten.
- **Hosting:** the same Cloud Run service and the same Google sign-in (IAP).
- **Migration:** the Streamlit dashboard stays live until the new app does everything it does, then it is retired.

## Users

**One athlete**, who is also the owner. They are a recreational runner who lifts. The block has 6 sessions a week at 06:00 (3 runs and 3 gym sessions), aiming at a half marathon (goal 1:50:00) and then a marathon.

The app is used at four moments, in this order of importance:

1. **05:30, before the run.** In the dark, half awake, phone in one hand. They need: what is today's session, what paces, and am I OK to push or should I hold back. One glance.
2. **Right after the run.** Sweaty, standing. They need: how did it go against the plan, plus the 10-second check-in (effort, soreness, sleep, pain or illness).
3. **Evening or weekend planning.** Seated, with more time. They look at the week, move sessions, read the Saturday review, and approve proposed changes.
4. **Digging into progress.** Often on the computer. They look at the pace trend, fitness and fatigue, and whether they're on track for the goal time.

The multi-user product (anyone connects their Garmin) is a later goal. Design for one person now, and don't block more later.

## Product Purpose

A personal coach that **adapts the plan to the athlete**: what they actually did (Garmin), how they feel (check-ins) and how they are recovering (HRV, resting HR, sleep). It is not a static plan with charts attached.

Success means:
- The athlete trusts the morning answer.
- They reach the start line healthy.
- The plan they follow is the plan the app shows.

## Positioning

- **Adaptive, but never on its own.** The coach *proposes* changes with a reason, and the athlete approves them with one click. Calendar writes happen only after that click.
- **Deterministic safety rules always win** over any suggestion.
- **Free and rule-based.** No paid AI; an optional AI voice may come later, behind a hard monthly cap.
- **Honest numbers.** Training-load metrics are descriptive trends, never injury predictions. Missing data stays missing.

## Operating Context

- **Garmin** watch → Garmin Connect Personal API (official, read-only) → nightly and on-demand sync.
- **Google Calendar** is where the plan lives. Sessions are 06:00–07:00 events titled with the session ("ריצה" / "מכון" in the athlete's own events; English in app-written events). The app posts three things of its own: the 05:30 morning brief, the 17:30 check-in reminder and the Saturday 20:00 weekly review.
- The training program is a private JSON file (the English translation of the athlete's Hebrew plan). It is never committed.
- Time zone: Asia/Jerusalem. Units: km, min/km, kg.

## Capabilities and Constraints

- **Today:** the session with its full workout, target paces, a readiness verdict from the safety rules, the Coach's take on the latest workout, and the check-in.
- **Plan:** the week, the full program, and the plan → calendar flow (preview, then one click).
- **Progress:** running, strength and recovery trends.
- **Weekly review:** this week against the plan, and next week's suggestions.
- **Constraints:**
  - Read-only syncs.
  - The app writes to the calendar only after a click, or for its own tagged messages.
  - No credentials in the UI.
  - Costs must stay $0.
  - Data must work when a source is missing (Garmin or Calendar not connected).
- **Still undecided:**
  - The notification channel: Web Push in addition to calendar events, or instead of them. To be decided in Phase 4.
  - Whether to add an AI voice. To be decided in Phase 5.

## Evidence on Hand

- **Real data:** about 3 months of Garmin activities and wellness (private, in Neon), the athlete's program, and calendar sessions.
- **Demo data:** `python -m coach.synthetic` builds a demo database. README screenshots use only synthetic data and a made-up race (`docs/screenshots/`).
- **Don't fabricate:** no testimonials, users, race results or medical claims.

## Product Principles

1. **One glance at 05:30.** The first screen answers "what, how fast, and am I OK" before anything else.
2. **Propose, don't impose.** Every change to the plan comes with its reason and waits for approval.
3. **Safety beats ambition.** Pain, illness or poor recovery always overrides the plan, and the app says why.
4. **Show the truth, including gaps.** Say "no data" rather than guess, and use descriptive language for load metrics.
5. **Calm by default, loud only when it matters.** Most days are routine; warnings must stand out because they are rare.

## Accessibility & Inclusion

- **Readable half-awake in the dark:** body text at least 16px, and key numbers large.
- **Contrast:** WCAG AA at least (4.5:1 for text, 3:1 for UI boundaries).
- **Touch:** targets of at least 48px (Android), and primary actions in the bottom half of the screen.
- **Status:** shown with an icon and a label, never by color alone.
- **Motion:** respect `prefers-reduced-motion`.
