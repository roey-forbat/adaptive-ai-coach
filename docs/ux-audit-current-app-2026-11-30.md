# UX audit — current coach dashboard (Streamlit), phone-first

_Audited 2026-11-30 against a demo instance (synthetic data) at Android phone width, plus the source in `src/coach/ui` and the coaching logic it renders. This is the baseline for the Phase 2 rebuild._

## 1. Scope & evidence base

**Audited:**
- The whole current dashboard, judged on a phone first.
- Most closely: the **Today** tab and the four moments in `PRODUCT.md` (05:30 before the run, right after it, evening planning, digging into progress).
- Navigation, the check-in form, and the Training Calendar tab at phone width.

**Platform:** web app (mobile web). The target device is an Android phone.

**Audience:** the single owner, who is an informed runner. Terms like RPE, intervals and HRV are fine. Density is a cost at 05:30 and fine on a desktop.

**Stakes:** health-adjacent. The app's verdicts steer training intensity and react to reported pain and illness. So correctness of a verdict and honesty about missing input are graded harder than visual polish.

**Evidence:**
- **Rendered:** a local demo instance (`localhost:8502`). It had a synthetic database (120 days), a made-up 19-week program and an empty keyring, so no real data and no live sync.
- **Viewport:** 412×915, dark mode, in-app Chromium. This is not a real Android device.
- **Measurements:** element positions and computed font sizes. They are recorded in [`ux-audit-current-app-2026-11-30-evidence/measurements.json`](ux-audit-current-app-2026-11-30-evidence/measurements.json), with two screenshots beside it.
- **Code:** `src/coach/ui/*.py`, `workout_analysis.py`, `insights.py`.

**Data state:** Monday of week 5. A gym session was logged at 18:00 on a day the program plans an interval run.

**Not audited, and why:**
- **The live cloud app** (Cloud Run + Google sign-in): cold-start time, real data, and the sign-in step. I didn't use your account for this audit.
- **A real Android device:** the keyboard, system back, the font-size setting, and Chrome's own UI are not covered.
- **A screen reader pass and a keyboard pass.**
- **The Overview, Running, Strength and Recovery tabs** were only skimmed. They were seen at desktop width on 2026-11-19 (README screenshots), not audited at 412px.
- **The 05:30 state:** I opened the app in the afternoon, so the before-the-run state was inferred from the code and the block order. It wasn't seen at 05:30.

No accessibility conformance claim is made; this is a sampled review.

## 2. Executive summary

The coaching content is strong and specific: concrete numbers, sober safety language, honest "no data" handling. But three problems undercut it on the phone.

1. **The Coach's take can be wrong in a way that matters.** A gym workout on a planned interval day is graded "On target", with a green ✓ next to the run that never happened. Meanwhile the same screen's suggestions still list that run as "still to run". An adaptive coach is only as good as its read of what you actually did.
2. **The check-in records answers you didn't give.** It opens pre-filled with effort 5, soreness 0 and tiredness 0, and one tap on Save stores them as real. Those numbers feed the safety rules and the weekly review.
3. **The 05:30 question isn't answered on the first screen.** The first phone screen shows a greeting, a badge, the tabs and a race countdown. Today's session and its paces start about 1,650px down, under a review of the *last* workout and the check-in form.

Navigation is also fighting the phone: three of the six tabs are off-screen, and the sidebar, with its sync button and chart range, is collapsed out of sight.

The first two problems live in Python logic that the new app will reuse, so they should be fixed now. Most of the rest is absorbed by the Phase 2 rebuild.

## 3. Quick wins

| ID | Finding | Dimension | Severity | Effort |
|---|---|---|---|---|
| FLOW-01 | A gym workout on a run day is graded "On target", with the missed run shown as ✓ | Core task flows | High | S |
| FORM-01 | The check-in pre-fills effort, soreness and tiredness, so Save records made-up values | Input & forms | High | S |
| COPY-01 | The planned workout text appears three times in one card | Content & microcopy | Medium | S |
| COPY-02 | Filler and doubled words: "(Gym session from your plan.).", "Strength: Upper body (strength)" | Content & microcopy | Low | S |

## 4. Findings

### 4.1 Core task flows

#### FLOW-01 · A gym workout on a planned run day is graded "On target", and the missed run gets a green ✓

| | |
|---|---|
| **Dimension** | Core task flows · also Content, Trust |
| **Severity** | High |
| **Confidence** | Observed (rendered, synthetic data) + Observed (code) |
| **Effort** | S |
| **Location** | Today → Coach's take and the "TODAY" card; `workout_analysis.py:260–286`, `insights.py:40–47` |

**Evidence.** Monday's program session is a "Quality run" ("8 km: 2 km warm-up, 6x800 m at 5:00-5:10 /km…"). The only workout that day is a 47-minute gym session. The Coach's take shows:
- the tag **"On target"**;
- the title "Gym · 47 min — Planned: 8 km: 2 km warm-up, 6x800 m…";
- two green ✓ lines: "Planned: 8 km: 2 km warm-up, 6x800 m at 5:00-5:10 /km, 90 s jog, cool-down." and "Done as planned: Gym session, 47 min active."

The "TODAY · MONDAY · DONE ✓" card repeats "Planned: Quality run." and "✓ Done as planned". Further down, "SUGGESTIONS FOR THIS WEEK" says "Still to run this week: Mon 8 km: 2 km warm-up, 6x800 m…".

In the code:
- for a strength workout, the planned *run* is inserted as a `good` point (`workout_analysis.py:278–279`);
- with no run-specific tag, the tag falls through to "On target" (`:285–286`).

The "Done as planned" line comes from matching a planned *strength* row in the database. The demo's synthetic plan and its program disagree on this day, so this exact text is partly a demo artifact. The ✓ on the planned run is not: it fires whenever a gym workout lands on a non-gym planned day.

**Why it matters.** Swapping a session is common: you feel flat, so you lift instead of doing intervals. In that moment the app tells you that you did the intervals, while another block on the same screen says you didn't. You lose trust in the verdict on exactly the days it matters. The planned run also silently drops out of anything that reasons about missed work.

**Recommendation.** When the workout's family differs from the planned session's kind:
- tag it **"Swapped session"** in a neutral tone;
- replace the ✓ line with a neutral line: **"Not done yet: Quality run (8 km, 6×800 m). Move it or skip it?"**;
- never mark the planned run done.

Add a unit test for strength-on-a-run-day. The same "not done yet" fact is what the Phase 3 adaptive engine needs in order to propose moving the session.

---

### 4.2 Input & forms

#### FORM-01 · The check-in pre-fills effort 5, soreness 0 and tiredness 0, and one tap on Save stores them

| | |
|---|---|
| **Dimension** | Input & forms · also Trust (health data) |
| **Severity** | High |
| **Confidence** | Observed (code + rendered) |
| **Effort** | S |
| **Location** | Today → "✅ Daily check-in · 10 seconds"; `today_tab.py:532–549` |

**Evidence.** The form opens with:
- "How hard did today's workout feel?" set to **5**;
- "Muscle soreness (0 = none)" at **0**;
- "How tired are you? (0 = fresh)" at **0**;
- "Any pain?" on "No pain" and "Feeling ill" off.

These are hard-coded defaults (`value=… or 5`, `… or 0`). Pressing **Save check-in** without touching anything saved all of them: the expander re-rendered as "✏️ Update today's check-in".

**Why it matters.** "10 seconds" invites a quick tap on Save. The values saved are then indistinguishable from real answers, and they feed the workout feedback, the weekly review and the safety rules. A tired runner who saves without moving the sliders is recorded as fresh and pain-free, which is the opposite of the project's "never invent missing data" rule.

**Recommendation.**
- Start every scale unanswered: a row of 0–10 chips with none selected.
- Save only what was answered, and store `None` for the rest.
- Keep "No pain" and "Not ill" as explicit one-tap answers, so "nothing to report" is still a single tap that *you* chose.

---

### 4.3 Information architecture & navigation

#### NAV-01 · Half the tabs are off-screen at phone width

| | |
|---|---|
| **Dimension** | Navigation & IA · also Responsive |
| **Severity** | Medium |
| **Confidence** | Observed (measured) |
| **Effort** | L (structural; absorbed by the rebuild) |
| **Location** | The tab strip on every screen |

**Evidence.** At 412px the strip holds 682px of tabs in 388px of width. "Today", "Overview" and "Running" are fully visible. "Strength", "Recovery" and "Training Calendar" are off-screen, behind a small chevron ([screenshot](ux-audit-current-app-2026-11-30-evidence/today-first-screen-412.jpg)). The tabs start 304px from the top and are 40px tall.

**Why it matters.** Half the app is hidden behind a sideways scroll that most people never try. The plan (Training Calendar) is one of the hidden ones, and planning is one of your four moments.

**Recommendation.** Use a bottom bar with four destinations (**Today · Plan · Progress · Coach**), as decided in `PRODUCT.md`. Fold Overview, Running, Strength and Recovery into Progress.

#### NAV-02 · On a phone, Sync now, sync status and the chart range are hidden in a collapsed sidebar

| | |
|---|---|
| **Dimension** | Navigation & IA · also System status |
| **Severity** | Medium |
| **Confidence** | Observed (measured) |
| **Effort** | M |
| **Location** | The sidebar (`app.py`) |

**Evidence.** The sidebar loads collapsed (1px wide) at 412px. It holds:
- "🔄 Sync now";
- the "LIVE DATA" status (Calendar, Garmin, Backup, Weekly review);
- "CHART RANGE" (4 / 8 / 12 weeks / All), which drives four tabs, each of which only says "change the range in the sidebar".

**Why it matters.** On the phone you can't tell whether this morning's data has synced, and the main data controls are behind an unlabelled "»" icon.

**Recommendation.**
- Show sync freshness inline on Today, for example "Garmin · synced 05:12" next to the readiness verdict.
- Put the chart range on Progress itself, as segmented chips above the charts.

---

### 4.4 Visual hierarchy & layout

#### HIER-01 · The 05:30 answer (what, how fast, am I OK) is on the second screen

| | |
|---|---|
| **Dimension** | Visual hierarchy · also Core task flows |
| **Severity** | High |
| **Confidence** | Observed (measured, afternoon state) · the 05:30 order Inferred (code: block order is fixed) |
| **Effort** | M (fix in the rebuild) |
| **Location** | Today tab |

**Evidence.** The first 915px screen is:
- the greeting "Good afternoon 👋", the date, "✦ Free · rule-based", the demo banner, the tab strip (top 304px);
- a race-countdown hero ("104 days", chips, "Ready to train", "22% OF PLAN");
- the start of the Coach's take about the *latest workout*.

The "TODAY ·" session card with the planned workout starts at **~1,647px**, tomorrow at ~1,859px, recovery at ~2,062px. In between sits the check-in form, which starts expanded after 12:00. Before the run, the latest workout is yesterday's, so the second block is about yesterday.

**Why it matters.** At 05:30 you have to scroll past yesterday and a countdown to find today's session and paces. The readiness verdict is a small pill inside the countdown card, not next to the session it applies to.

**Recommendation.** The first screen of Today should be today's session: name, distance, target paces, with the readiness verdict beside it ("Ready to push" / "Keep it easy, here's why"). After the run, the same slot becomes the Coach's take plus the check-in. Move the countdown to a small line or to Progress.

#### HIER-02 · Today is about 9 phone screens long, with 11 equally weighted blocks

| | |
|---|---|
| **Dimension** | Visual hierarchy · also Content |
| **Severity** | Medium |
| **Confidence** | Observed (measured) |
| **Effort** | M (rebuild) |
| **Location** | Today tab |

**Evidence.** The Today panel is **8,431px** tall at 412px. It holds, in order: the hero, the Coach's take, the check-in, today, tomorrow, recovery, the week program, "SUGGESTIONS FOR THIS WEEK", "📄 Full training program", goals, "Last week's review" (with its own "NEXT WEEK" list repeating the week's sessions) and "Recent workouts". Every block is the same card style at the same weight.

**Why it matters.** When everything looks equally important, the one warning that matters (pain, a missed key session) has no way to stand out. The planning and review content belongs to the evening moment, not the morning one.

**Recommendation.** Keep Today to the moment: the session, readiness, the Coach's take and the check-in. Move the week, the suggestions and the full program to **Plan**, the review to **Coach**, and goals and recent workouts to **Progress**.

---

### 4.5 Content & microcopy

#### COPY-01 · The planned workout text is repeated three times in one card

| | |
|---|---|
| **Dimension** | Content & microcopy |
| **Severity** | Medium (seen daily) |
| **Confidence** | Observed (rendered) |
| **Effort** | S |
| **Location** | Coach's take; `workout_analysis.py:261–279` |

**Evidence.** "Planned: 8 km: 2 km warm-up, 6x800 m at 5:00-5:10 /km, 90 s jog, cool-down" appears in the title (after "Gym · 47 min — "), again as the subtitle, and a third time as a ✓ line ending in "cool-down.".

**Why it matters.** It's the longest string on the screen, three times over, and it pushes the real verdict out of view on a phone.

**Recommendation.** The title is the workout ("Gym · 47 min"). One line carries the plan ("Planned: Intervals · 8 km"). The details live in the Plan view.

#### COPY-02 · Filler, doubled words and doubled punctuation

| | |
|---|---|
| **Dimension** | Content & microcopy |
| **Severity** | Low |
| **Confidence** | Observed (rendered) |
| **Effort** | S |
| **Location** | Today and the weekly review |

**Evidence.**
- "NEXT Tuesday: Strength: Lower body (Gym session from your plan.)." has two colons and ".)." at the end.
- "Strength: Upper body (strength)" says strength twice.
- "Gym session from your plan." is used as a description in four places.
- "Long run (or rest)" is shown on both Friday and Saturday as if it were two sessions.

**Recommendation.**
- Drop the filler sentence when there is no detail.
- Title gym sessions "Gym · Upper body".
- Show the Friday/Saturday choice as one item: "Long run · Fri or Sat (rest the other day)".

---

### 4.6 Accessibility

#### A11Y-01 · Most text is below 16px; labels go down to 10.9px

| | |
|---|---|
| **Dimension** | Accessibility · also Visual hierarchy |
| **Severity** | Medium |
| **Confidence** | Observed (measured, computed font-size) |
| **Effort** | M (rebuild) |
| **Location** | Global |

**Evidence.**
- 1,202 visible text elements are set at **14px**.
- The labels are smaller: "of plan" 10.88px, "Time" and "Avg HR" 11.52px, "usual 116" 12px, "On target" 12.48px.
- The hero chips ("Week 5/19 · Build") are 13.6px.

**Why it matters.** At 05:30, half-awake on a phone, 11–14px text is hard to read. The small labels are exactly the ones that give a number its meaning (the verdict tag, the units).

**Recommendation.** Use a 16px body as the floor, with key numbers in the large condensed display face (`DESIGN.md` → The 16px Floor Rule and The Number Leads Rule).

#### A11Y-02 · Touch targets under 48px on the core path

| | |
|---|---|
| **Dimension** | Accessibility · also Responsive |
| **Severity** | Medium |
| **Confidence** | Observed (measured) |
| **Effort** | S–M |
| **Location** | The tabs; the check-in; the chart-range buttons |

**Evidence.**
- Tabs are 40px tall.
- "Save check-in" is 105×40px.
- The "Feeling ill" and "Any pain?" labels are 21–24px tall.
- The sidebar chart-range buttons are 32px tall.

**Why it matters.** Android expects 48dp targets. With one hand and a sweaty thumb after a run, small targets mean mis-taps on the one form the app depends on.

**Recommendation.** Make targets at least 48px, and the primary action 56px, placed in the bottom half of the screen.

#### A11Y-03 · Emoji used as icons

| | |
|---|---|
| **Dimension** | Accessibility · also Design-system consistency |
| **Severity** | Low |
| **Confidence** | Observed (code: 57 emoji-like characters across 8 UI files) + Observed (rendered) |
| **Effort** | M (rebuild) |
| **Location** | Tabs ("🏠 Today", "🏋️ Strength"), card headers (⚡ 🗓️ 💚 🎯 📋), expanders ("✅", "✏️", "📄") |

**Why it matters.**
- Screen readers read them aloud ("house building, Today").
- They look different on every Android vendor's emoji set.
- The ✅ on "Daily check-in" reads as *done* when it isn't.

**Recommendation.** Use SVG line icons (Lucide) with labels, as in `DESIGN.md`.

---

### 4.7 Data display & responsive

#### DATA-01 · At phone width, KPI tiles stack one per row and the chart toolbar covers a title

| | |
|---|---|
| **Dimension** | Data display · also Responsive |
| **Severity** | Low |
| **Confidence** | Observed (rendered) |
| **Effort** | S |
| **Location** | Training Calendar tab ([screenshot](ux-audit-current-app-2026-11-30-evidence/training-calendar-412.jpg)) |

**Evidence.**
- "Completed 55", "Missed 2", "Adherence 96 %" and "Unplanned workouts 0" each take a full-width tile of about 100px. That is a full screen for four numbers.
- The Plotly toolbar icons sit on top of the chart title "Planned vs. completed".
- The four charts are 330–470px tall, with 12px tick labels.

**Recommendation.**
- Show the four numbers as a 2×2 grid, or as one sentence ("55 done · 2 missed · 96%").
- Hide the chart toolbar on touch devices.

---

### 4.8 System status, performance & state coverage

#### PERF-01 · Every interaction re-runs the whole page, and nothing works offline

| | |
|---|---|
| **Dimension** | Perceived performance · also State coverage |
| **Severity** | Medium |
| **Confidence** | Observed (code) + Observed (measured locally) · cloud timing not measured |
| **Effort** | L (architecture; the rebuild) |
| **Location** | `today_tab.py:569–570` and the Streamlit model in general |

**Evidence.**
- Saving the check-in clears the data cache and re-runs the whole script (`st.cache_data.clear()`, `st.rerun()`).
- Locally, the tabs took **~2.8s** to render after navigation.
- Streamlit needs a live websocket, so with no signal (a basement gym, a run route) the app shows a connection screen. *Inferred from the architecture; not triggered.*
- The live cloud app adds Cloud Run cold start and the sign-in redirect. Not measured.

**Recommendation.** This is a structural reason for the Phase 2 PWA:
- cache the last-synced Today offline;
- save the check-in optimistically and sync it after.

#### Not found in these dimensions

- **Error prevention & recovery:** the only destructive-adjacent action, the calendar write, already uses preview-then-click with an etag check.
- **Onboarding:** single user; not applicable.
- **Dark patterns:** none.
- **Trust:** the safety copy is sober. For example: "You reported pain…: no hard sessions until it's gone; if it persists or gets worse, see a professional."

## 5. Prioritized backlog

> **Status 2026-11-30 (v2-1b):** FLOW-01, FORM-01, COPY-01 and COPY-02 are fixed in the shared Python logic, with tests. COPY-02's Friday/Saturday item is now titled "Long run (Fri or Sat)" rather than merged into one row; merging it belongs to the new Plan screen. The rest is for the Phase 2 rebuild.

| # | ID | What to do | Severity | Effort | Why it's here |
|---|---|---|---|---|---|
| 1 | FLOW-01 | Grade a swapped session as "Swapped", show the planned one as "Not done yet", and add a test | High | S | Wrong verdicts break trust, and Phase 3 needs this fact. The logic is shared, so fix it now. |
| 2 | FORM-01 | Check-in scales start unanswered; store `None` for skipped | High | S | Invented answers feed the safety rules. Shared logic, so fix it now. |
| 3 | COPY-01 | One title, one "Planned:" line | Medium | S | Daily screen. Shared text, so fix it now. |
| 4 | COPY-02 | Remove filler and doubled words | Low | S | Ride along with #3. |
| 5 | HIER-01 | Today opens on the session, paces and readiness | High | M | The #1 moment in PRODUCT.md. Build into the new Today screen. |
| 6 | NAV-01 | Bottom bar: Today · Plan · Progress · Coach | Medium | L | Rebuild. |
| 7 | HIER-02 | Split Today's 11 blocks across Plan, Coach and Progress | Medium | M | Rebuild. |
| 8 | NAV-02 | Inline sync freshness; chart range on Progress | Medium | M | Rebuild. |
| 9 | A11Y-01 | 16px floor, big condensed numbers | Medium | M | Rebuild (DESIGN.md). |
| 10 | A11Y-02 | Targets of 48px or more, primary 56px, bottom half | Medium | S–M | Rebuild. |
| 11 | PERF-01 | Offline cache, optimistic check-in | Medium | L | Rebuild (PWA). |
| 12 | A11Y-03 | Lucide icons instead of emoji | Low | M | Rebuild. |
| 13 | DATA-01 | Compact KPIs; no chart toolbar on touch | Low | S | Rebuild. |

Items 1–4 are ordered first even though #5 is High. They live in the Python coaching logic that the new app reuses, they are small, and they are wrong today on the live app. Items 5–13 are UI and are fixed by building the new front end rather than by patching Streamlit.

## 6. What's working, and what I left alone

**What's working.**
- **The coaching text is specific and actionable:** "Make this week's long run ~12.9 km instead of 13 km"; "Your easy runs average 5:48/km, faster than the plan's easy range (6:00/km to 6:30/km)".
- **Missing data is honest:** the "No data" and "insufficient baseline" paths exist.
- **Demo data is labelled** on the page and on every chart.
- **Health language is sober** and points to a professional for persistent pain.
- **The calendar write flow** (preview, one click, etag check, never delete) is a good pattern to carry into the new Plan screen.

**What I left alone, and why.**
- **The gradient hero, the dark theme and the Plotly look:** those are taste, and they are being replaced by the Pre-dawn direction anyway.
- **Contrast:** spot checks of the dark palette looked fine, but I didn't measure it systematically. The new palette in `DESIGN.md` is fully checked instead.
- **The Overview, Running, Strength and Recovery charts:** not audited at phone width (see §1). They will be redesigned as Progress.

## 7. Open questions

- **How long does the live app take to open at 05:30 after a night idle** (Cloud Run cold start plus the sign-in)? This decides how much the PWA's offline cache matters. Measure it once on your phone.
- **Do you swap sessions often** (gym instead of a run, or the reverse)? If you do, FLOW-01 is the most visible bug in the app, and "move it to another day" is the first adaptive proposal Phase 3 should build.
- **Hypothesis (unverified):** does Chrome on your phone show the sidebar's "»" toggle at all on the live app? If not, Sync now is unreachable on the phone. Checking needs the real device.

## Appendix — evidence log

**Seen:**
- Today, Training Calendar: live, 412×915, dark, demo DB, Monday 30 Nov, afternoon (after a 18:00 gym session).
- The check-in: opened, saved with the defaults untouched; it re-rendered as "Update today's check-in".
- Code: `src/coach/ui/today_tab.py:513–570`, `workout_analysis.py:244–309`, `insights.py:33–59`, emoji count across `src/coach/ui/*.py`.

**Not seen:**
- The 05:30 state (inferred from the block order).
- The live cloud app, a real Android device, a screen reader, and the keyboard.
- The Overview, Running, Strength and Recovery tabs at 412px.
