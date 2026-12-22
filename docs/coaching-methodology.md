# Coaching methodology

How the coach turns data into recommendations, which metrics it uses, and what they can and cannot tell us. Implemented in Phases 2 (analytics), 4 (engine), and 5 (LLM).

## Priorities
1. **Improve running performance.**
2. **Maintain or improve strength and muscle mass.**
3. **Optimize recovery and manage training load.**

Deterministic **safety rules sit above all three**: a priority can never override a safety rule. When priorities conflict (e.g., a heavy lower-body day vs. a key run), the engine keeps the key run and moves or modifies the strength session, while still protecting the weekly strength floor.

## Two separate layers

| | Deterministic layer (`analytics`, `engine`) | AI layer (`coach`) |
|---|---|---|
| Does | Computes metrics, applies safety rules, produces a baseline recommendation and **guardrails** | Explains, personalizes wording, answers questions, may *propose* alternatives |
| Can | Forbid intensity, cap duration, require rest | Only choose *within* guardrails |
| Tested by | Table-driven unit tests | Mocked-LLM tests + guardrail validator |

The LLM output is validated against the guardrails after generation; anything that violates them is discarded and logged. If the LLM fails, the deterministic recommendation is shown alone.

## Never invent missing data
- Missing values stay `None` end to end (DB → analytics → UI → LLM context). There is no interpolation and no "typical value" filling.
- **Load on a day with no activity is 0 only if we know the athlete had no session** (wellness data synced for that day, so the device was in use). Otherwise the day is *unknown*, and metrics that depend on it are flagged `incomplete`.
- Every derived metric carries a data-sufficiency status: `ok`, `incomplete`, or `insufficient_baseline`. The UI and the LLM context show this status, and the LLM is instructed to state uncertainty rather than guess.

## Session load
Used in this order of preference, recorded per session as `load_method`:
1. **Garmin `training_load`** when present (a device-computed, EPOC-based value).
2. **HR-based TRIMP** (Banister, 1991), using the athlete's resting/max HR from the profile.
3. **Session RPE** (Foster et al., 2001): RPE (1-10) × duration (min).

The methods are on different scales, so a series must not silently mix them: trends use one method consistently, and a method change is shown on charts. If none is available, load is *unknown* (not 0).

## Load indicators: descriptive, not predictive
These describe *how training has changed*. They are **not** injury predictors, fitness measurements, or absolute safety thresholds, and the coach never presents them as such.

| Indicator | Definition | Read as |
|---|---|---|
| **ATL** (acute load, "fatigue") | EWMA of daily load, time constant τ = 7 d: `ATL_t = ATL_{t-1} + λ(L_t − ATL_{t-1})`, `λ = 1 − e^{−1/τ}` | recent load |
| **CTL** (chronic load, "fitness") | Same with τ = 42 d | longer-term habitual load |
| **TSB** (balance, "form") | `CTL_{t-1} − ATL_{t-1}` | recent load relative to habitual load |
| **ACWR** | EWMA acute (7 d) / EWMA chronic (28 d) (Williams et al., 2017) | how fast load is changing vs. what the athlete is used to |
| Monotony | 7-day mean daily load / SD | lack of day-to-day variation |

### As built (v2-3a, `analytics/load.py`; Progress → "Training load")
- **Session load:** only Garmin's `training_load` so far. A session without it makes its day *unknown*: TRIMP and sRPE are on other scales, and they are never mixed silently. They can be added later as separate, labelled series.
- **Rest days:** a day with no session counts as 0 only when there is a wellness row that day (the watch was worn). Otherwise it is unknown.
- **Unknown days** are left out: the averages carry over unchanged, and the summary is `incomplete`, saying how many such days there were in the last 42.
- **Starting point:** the averages start at 0, so nothing is assumed. CTL is flagged `insufficient_baseline` for the first 42 days of history. ACWR is not shown before **84 days**, because its 28-day side needs about 3 time constants to settle; shown earlier, steady training would read as a rise.
- **Completed days only:** today is left out until it is over.
- **In the app:**
  - "Form" is TSB, described against your usual: "fresher than your usual", or "carrying more fatigue than usual".
  - "Load change" is ACWR, shown as "this week vs. the last 4".
  - A "Fitness and fatigue" chart shows CTL and ATL.
  - The caveat is on screen: the numbers are not injury predictions or targets, and they don't tell a hard gym day from an easy run of the same load.

## Fitness estimate and race prediction (v2-3b, `analytics/fitness.py`; Progress → "Race prediction")
- **Model:** Daniels & Gilbert's VDOT equations:
  - `%VO2max(t) = 0.8 + 0.1894393 e^(−0.012778 t) + 0.2989558 e^(−0.1932605 t)` (t in minutes);
  - `VO2(v) = −4.60 + 0.182258 v + 0.000104 v²` (v in m/min);
  - `VDOT = VO2(v) / %VO2max(t)`.
  
  They are checked in tests against the published tables, e.g. VDOT 50 ≈ a 19:57 5 km, a 1:31:35 half and a 3:10:49 marathon.
- **Input:** only whole-run averages are available (no splits). The estimate is the **best VDOT among runs of at least 3 km and 12 minutes in the last 6 weeks**. Implausible values (VDOT outside 20–85, usually GPS errors) are dropped.
- **Labels:**
  - From a run whose own name says test or race (also טסט, מבחן, מרוץ, parkrun, time trial), it is an **estimate**.
  - From ordinary training, it is a **lower bound** (you weren't racing): the app shows "≤ time, this or faster", and asks you to name test runs in Garmin.
  - With no qualifying run, there is no number, and the app says why.
- **Outputs:**
  - the predicted time for the plan's race distance against the goal time (and the VDOT the goal needs);
  - equivalent 10 km, half and marathon times;
  - Daniels' pace zones from the estimate: Easy 59–74%, Marathon 75–84%, Threshold 83–88% and Interval 95–100% of VDOT;
  - a weekly trend, the estimate as it stood at each week's end.
- **Caveat on screen:** an estimate for a good day, not a promise. Heat, hills, pacing and the long-run base all change the real result. Whole-run averages underrate interval sessions (they include the recoveries).

### Limitations (documented in the UI too)
- **ACWR** has contested validity as an injury-risk measure. The ratio is mathematically coupled when acute load is part of chronic load, it is unstable when chronic load is low (e.g., returning from a break), and published "sweet spot" thresholds do not generalize to individuals (Lolli et al., 2019; Impellizzeri et al., 2020). We use the EWMA form, display it as a trend, and use thresholds only as *prompts to look closer*, combined with other signals. On its own it never blocks a session.
- **ATL/CTL/TSB** come from an impulse-response model (Banister). The time constants are population defaults, not fitted to the individual. They are only as good as the load input, and they ignore load type (a hard strength day and an easy run of equal "load" are not equivalent).
- CTL needs about 6 weeks of data before it means much; until then it is flagged `insufficient_baseline`.
- Strength training is poorly captured by HR-based load. Strength is therefore *also* tracked separately as weekly hard sets per muscle group.

## Individualized baselines
- **HRV:** Use ln(rMSSD). Compare the 7-day rolling mean against the athlete's own 60-day mean ± 1 SD (the smallest-worthwhile-change band) (Plews et al., 2013). One low night is noise; a 7-day mean below the band is a signal.
- **Resting HR:** deviation from the 60-day personal median.
- **Sleep:** duration vs. the athlete's own 30-day median, plus a sleep score if present.
- A baseline needs at least 14 valid days in its window; otherwise it is `insufficient_baseline` and that component is excluded (not guessed).

## Readiness (green / amber / red)
A transparent rule set, not a black-box score. Each component is shown with its reason:
- **Objective:** HRV trend vs. band, RHR deviation, sleep.
- **Subjective:** fatigue, soreness, mood, sleep quality (feedback form). Subjective measures often respond to training stress more consistently than objective ones (Saw, Main & Gastin, 2016), so they carry real weight. A strongly negative self-report can make the day amber even when the device data looks fine.
- **History:** recent hard sessions (last 48 h), load trend (ACWR/TSB as context), and missed sessions.

## Deterministic safety rules (`engine.safety`, Phase 4)
These rules are separate from, and run before, any AI step. They emit guardrails:

| Trigger | Guardrail |
|---|---|
| `pain_flag` reported | `no_intensity`, avoid loading the reported area; if pain persists more than 3 days or worsens → recommend seeing a qualified professional |
| `illness_flag` | `rest_day` (or easy walk only) |
| Readiness red | `no_intensity`, `max_duration` cap |
| Weekly run volume increase > configured cap (default 10%) | cap the remaining week's volume |
| Hard run within 48 h, plus heavy lower-body lifting planned | `avoid_lower_body` (move it, don't drop it) |
| Data insufficient for a judgement | recommendation marked low-confidence; no intensity escalation |

The thresholds live in `athlete_profile.settings_json` and can be edited. The coach is not medical advice.

## Strength preservation
- Track weekly hard sets (RIR ≤ 3) per muscle group against a maintenance floor (default ≥ 6/week for major groups) and the athlete's own recent average.
- Concurrent-training scheduling: keep heavy lower-body work ≥ 24-48 h from key runs where possible. During taper, keep intensity (load) but cut volume (sets).

## Rule-based insights (free mode, `coach/insights.py`)
All coaching on the Today tab comes from these fixed rules; no AI is involved.

**Per workout** (compared with the same kind of session in the previous 28 days; needs >= 3):
- Plan match: within 90-115% of the calendar slot = on plan. Gym sessions count as done at >= 50% of the slot, because calendar blocks include changing time and Garmin counts active time only.
- Runs: pace within +/-10 s/km and HR within +/-3 bpm = steady. Faster at the same HR = a fitness sign. Slower with a higher HR = a fatigue warning. A planned easy run with anaerobic training effect >= 2.0 or HR 8+ bpm above usual = "harder than easy".
- Quality sessions (intervals, tempo, tests) are recognised from the athlete's own activity names (for example `6*400`, איכות, טסט, tempo). They are compared only with other quality sessions, never with easy runs. The name itself is used locally only.
- A new longest run in 4 weeks (>= 8 km) is highlighted. The morning's HRV below range or < 6 h of sleep is noted.

**Per week** (last complete week vs. the up to 4 complete weeks before):
- Running km: > +30% warns, +10-30% is building, +/-10% is steady, < -10% is a lighter week (only when the recent average is >= 5 km).
- A new longest long run; gym sessions (>= 3 good, 2 note, < 2 warn); plan adherence (>= 90% good, >= 70% note); average sleep < 6.5 h noted.

**Goal progress** (long-run progression):
- Peak long run: half marathon ~18 km (2-week taper, safe increase ~1.5 km/week); marathon ~32 km (3-week taper, ~2 km/week); 10 km ~12 km (1-week taper).
- Needed increase = (peak - longest run in the last 4 weeks) / weeks until the peak. At <= 75% of the safe increase = comfortable; at <= 100% = on track; above = behind (suggest a lower peak or start extending now). Goals without a date ask for one.

**Training program** (`data/program.json`, the athlete's own plan translated to English; personal, git-ignored): weeks run Sunday to Saturday. Gym is on Sun/Tue/Thu, the quality run on Monday, the easy run on Wednesday (the test in calibration weeks), and the long run on Friday or Saturday. When a goal matches the program's race date, goal progress uses the program's own peak long run (19 km, week 17) instead of the generic peak.

**Calendar-driven week:** when Google Calendar has training events for the program week, they define the days. Each event's title (for example "ריצה- 6 קל" or "מכון- רגליים") is translated to English and classified: quality (איכות or intervals), easy, or the week's longest easy run of 8 km or more as the long run, and gym upper, legs or full body. Days without events are rest days. Moving, editing, adding or deleting an event therefore changes the app after the next sync. The program still supplies the weekly target, the pace guidance, and quality-session distances that titles don't state.

**Weekly suggestions** (`coach/week_plan.py`, current program week). These are advice only and never change the calendar:
- Safety first: low recovery means keep the remaining runs easy and swap a pending quality session; red readiness means an extra rest day before the long run; short sleep means a Saturday long run.
- Quality session done or missed. A missed one is not squeezed in later.
- Long run: if last week's long run was within 0.5 km of the plan, follow the plan. Otherwise cap this week at last week's actual + 1.5 km.
- Volume: under 80% of last week's plan means don't add the missing km; over 115% means stick to the plan.
- Easy-run discipline: the median pace of non-quality runs in the last 14 days, compared with the plan's easy range (more than 10 s/km faster is flagged).
- Gym sessions done so far, and the runs still to do with the km left to the weekly target.

These are general training-progression heuristics, not a personalised plan or medical advice.

## Workout analysis: "Coach's take" (`coach/workout_analysis.py`, Today tab)

The latest workout of the last 3 days, compared with **the session your calendar planned that day**. All rules are fixed and free; missing data gives no sentence.
- **Distance vs plan:** 95–110% of the planned km is on plan; 80–95% a bit short; under 80% well short (a note for quality sessions, whose planned km include jog recoveries; a warning for other runs); over 110% longer than planned.
- **Pace vs zone (easy and long runs):** compared with the program's easy range. More than 5 s/km faster is flagged ("Faster than planned"); more than 15 s/km slower is a neutral note. Mixed sessions (HMP segments, strides, "+" structures) are not judged on average pace.
- **Effort:** Garmin's Training Effect with Garmin's published scale (0 none, 1 minor, 2 maintaining, 3 improving, 4 highly improving, 5 overreaching). Aerobic TE ≥ 3.5 on an easy run is noted as high; anaerobic TE ≥ 2 on a quality session confirms the fast work.
- **History:** the existing per-workout rules (pace and heart rate against your own runs of the same kind over the last 28 days, recovery that morning).
- **Next:** the next session in your calendar. If the safety rules forbid intensity, the next run should be easy/shorter. After a long or quality run, the next run stays easy, and leg day keeps reps in reserve (the plan's own leg-fatigue rule).
- **Same family only:** a workout is judged only against a planned session of its own family (run or gym). A gym workout on a run day, or a run on a gym day, with no plan of its own family that day is a **swapped session**. The planned session is reported as "not done yet" and never shown as done. If the calendar had a session of both families that day, the workout counts as planned, and the other session stays open.
- **The plan is said once:** a single "Planned:" line, not repeated in the title or as a ✓ point.
- **Tag:** Extra session (not planned) / Swapped session (a different family than planned) / Shorter than planned / Faster than planned / Harder than planned / Check recovery (a warning) / On target.

## Weekly review (`coach/weekly_review.py`, every Saturday)

The program week (Sunday–Saturday) against the calendar-driven plan. It is shown on the Today tab (Saturday: at the top; other days: last week's review), and it is **posted to Google Calendar every Saturday at 17:30** as one event, "📋 Weekly review · Week N of M" (see `docs/security.md`). The same review is printed by `python -m coach.review`.
- **This week:** sessions done of due, km against the plan (90–115% is on plan), long run against plan (≥ 90% counts as done), quality sessions, gym sessions, easy-run pace against the easy range, sleep average, days with HRV below your normal range, resting HR against your baseline.
- **Next week:** the sessions from your calendar (or the program), and suggestions, in this order. (1) Low recovery markers: start easy, and do the quality session only once they recover. (2) Long run: do next week's planned long run if this week's was done; otherwise cap it at this week's + 1.5 km, or repeat this week's distance if it was missed. (3) If next week's plan is more than 20% above what you ran, don't add extra. (4) A missed quality session is not made up. (5) Slow down easy runs that are too fast. (6) Do all three gym sessions. (7) Sleep 7+ h if the average was under 6.5 h. (8) Notes for the week's purpose: down week, test, peak, taper, race.
- Mid-week ("your week so far"), later sessions count as upcoming, not missed.

## Plan-change proposals: "Coach suggests" (v2-3c, `engine/proposals.py`)

The adaptive part of the coach. The rules only **propose** a change to one session; nothing
changes until the athlete opens the calendar preview and presses Apply (or Dismiss, which
hides that suggestion for good). Each rule is one already used by the weekly review or the
safety rules, so a suggestion never contradicts them, and **no rule ever adds intensity or
distance**.

- **Run it easy** (`ease_quality`): the safety rules forbid intensity (low HRV, resting HR
  well above baseline, pain or illness in a recent check-in) and a quality session or test
  is today or tomorrow → an easy run of the same distance, no fast reps. The reason quotes
  the safety rule. Further away than tomorrow, nothing is proposed yet: recovery can change.
- **Cap the long run** (`cap_long_run`): last week's long run fell short (more than 0.5 km
  under plan) → this week's at last week's + 1.5 km; missed entirely → repeat last week's
  planned distance. Proposed only if it changes the run by at least 1 km.
- **Pain → short long run** (`pain_long_run`): pain reported in today's or yesterday's
  check-in and the long run is today or tomorrow → a short easy run of about half (at least
  3 km), "or rest", and see a professional if it persists. It replaces the cap suggestion.
- **Effort says not yet** (`ease_after_effort`, v2-3d): recovery markers allow
  intensity, but the check-ins don't, and a quality session or test is today or tomorrow
  → an easy run of the same distance. The signals, each quoted in the reason:
  - two or more easy or long runs rated effort 7+ in the last 7 days (one is noise: heat,
    a bad night; two is a pattern). The same 7 the Coach's take flags as "felt hard";
  - a quality session rated 9+ in the two days before (the Coach's take: "keep the next
    two days easy");
  - the latest check-in (today's, else yesterday's) tired 7+ or sore 6+ (the weekly
    review's "worn down" thresholds). A fresh check-in today outweighs yesterday's.
  When recovery markers already forbid intensity, the first rule applies instead, so
  the same session never gets two suggestions.
- **Lifecycle:** each suggestion has a key (rule, day, proposed session and distance). The
  same situation keeps the same suggestion; changed numbers make a new one. Suggestions that
  no longer apply, or whose day has passed, expire. Applied and dismissed ones never return.
- **Applying** updates that day's run event in place (keeping its time; 06:00–07:00 if there
  is none), through the normal preview → click → write path, with an audit entry.

## Plan generator (v3-1, v3-2a, `engine/plan_generator.py`)

A race goal and the athlete's current fitness become a full training program, in the same
`Program` model as the hand-written plan file, so the Plan screen, calendar export,
proposals, weekly review and morning brief use it unchanged. Rule-based and free; the
generator only **writes a new file when asked** (`python -m coach.plan_generate --out`) and
never replaces the athlete's current program. v3-1 keeps the current weekly shape: gym
Sun/Tue/Thu, quality run Monday, easy run Wednesday, long run Friday or Saturday.

- **Starting point** (`analytics/baseline.py`): the average weekly running km over the last
  4 rolling weeks (a week without runs counts as 0 km, which keeps the start conservative),
  the longest run in that period, and the VDOT estimate (`analytics/fitness.py`). Runs in
  fewer than 3 of the 4 weeks, or no fitness estimate → **no numbers**: the athlete enters
  them (`--weekly-km`, `--long-km`, `--recent-result 5k=27:30`), or there is no plan. What
  the athlete enters wins over the data.
- **Distances:** 10K (v3-2a), half marathon and marathon (the athlete's choice: 10K up to
  the marathon).
- **Growth is measured from the biggest week so far** (fixed 2026-12-19, found by the
  simulation tests): after a smaller test or down week the next week grows at most +10% over
  the biggest week so far, not two steps at once.

  | | 10K | Half | Marathon |
  |---|---|---|---|
  | Plan length (incl. race week) | 6–14 weeks | 8–20 weeks | 12–24 weeks |
  | Minimum current volume | 15 km/week | 15 km/week | 25 km/week |
  | Usual peak volume (3 runs a week) | 25–40 km | 30–42 km | 50–60 km |
  | Peak long run / step | 14 km / +1 km | 18 km / +1.5 km | 32 km / +2 km |
  | Long run, at most | 45% of the week | 50% of the week | 60% of the week |
  | Taper | 1 week at 80% | 1 week at 75% | 2 weeks at 75%, 60% |

  A closer race is refused (a later race is suggested); a farther one starts the plan later,
  with a note to keep running as now until then.
- **Volume:** week 1 is the current average. Each week rises **at most 10% over the highest
  week so far**, up to a peak target of 1.5× the current volume inside the usual range
  (never below the current volume). Every 4th week is a **down week at 80%**. If the time
  is too short to reach the usual peak, the plan says so.
- **Long run:** starts from the longest recent run and grows by the step; it is capped by the
  share above and by "the week minus 10 km for the two other runs". When it stops growing
  (at its peak, or held by the volume), the next one is 15% shorter, so the longest runs come
  every other week. The last race-specific week (the peak) has the full one.
- **Blocks:** base ~35% of the training weeks, build ~35%, race-specific the rest, then
  taper and race week. A **5 km test** ends a base of 3+ weeks (a lighter week; its
  Monday is a short easy run), so the next block can start from a fresh estimate.
- **Sessions:** base: strides and short threshold pickups; build: threshold reps
  alternating with 800 m intervals; race-specific: race-pace work alternating with
  threshold, long runs with a steady or race-pace finish (half) or a marathon-pace finish
  and fuelling practice (marathon); taper: a short race-pace sharpener. Every session
  includes its warm-up and cool-down in its distance. Rep counts follow the session's
  distance.
- **Paces:** training paces from **current** fitness (Daniels zones; the half's "Steady" is
  the slower half of the marathon zone, so it never overlaps race pace); race pace from the
  **goal** (or from current fitness when there is no goal). The race strategy splits the
  race around that pace.
- **Goal check** (a rough guide, not a prediction): the VDOT the goal needs against
  today's. At or below today's → *within reach*; up to 1 VDOT per 8 training weeks above →
  *realistic*; up to 1 per 4 weeks → *ambitious*; more → *very ambitious*, with today's
  prediction offered instead. The suggested goal is today's prediction rounded up to the
  minute: it **never assumes improvement**. From training runs the fitness is a lower
  bound, and the text says so.
- **Gym (v3-2a):** three generated sessions on the gym days. A: upper-body strength (bench,
  pull-ups, overhead press, row, face pull, plank). B: legs and hips for runners (squat,
  Romanian deadlift, split squat, calf raises, hip thrust, anti-rotation core), heavy and low
  reps, never to failure. C: upper-body volume plus single-leg and calf work. Main lifts at
  RIR 2 with double progression; no heavy leg work the day before the long run or a quality
  session. The volume per block follows strength preservation (full in base, lower body
  reduced from the build, light in the taper, activation only in race week). The athlete can
  keep their own workouts instead (`--keep-gym`).
- **Origin (v3-2a):** a generated plan records how it was made (distance, goal, starting
  volume, fitness, date, generated or kept gym), so the remaining weeks can be rebuilt with
  the same rules. A hand-written plan has none and is never rebuilt.
- **Not yet (later phases):** the number of runs (always three: quality, easy, long), and
  5K plans. Choosing your days: see "Your training days".

## Your training days (v3-3b, `engine/week_layout.py`, `services/plan_days.py`)

"Change my days" on the Plan screen, for a plan the coach made (a hand-written plan keeps
its days). You mark Sunday to Thursday as run, gym or off, with exactly two run days, and
the first week the change starts (next week at the earliest, the taper at the latest).
Friday and Saturday stay the long run on one and rest on the other. The coach places the
sessions once and shows each day with its reason before anything is stored.

- **What is placed:** the quality run, the easy run, and up to three gym sessions: upper
  body, leg day, full body. With two gym days full body is left out; with one, leg day
  (full body if that day is Thursday). Each left-out session is named.
- **The rules, in order** (the long run is Friday or Saturday by feel, so each rule names
  the case it protects; the coach tries every arrangement, at most 12, and keeps the one
  that breaks the fewest, compared rule by rule):
  - R1 the quality run is not on Sunday (the day after a Saturday long run);
  - R2 the quality run is not on Thursday (the day before a Friday long run);
  - R3 leg day is not the day before the quality run, and not on Thursday;
  - P1 leg day is the day after the quality run (hard days together, easy days easy);
  - P2 full body is on Thursday; P3 upper body is on the first gym day.
  R1 always holds. When R2 or leg-day-on-Thursday breaks, the calendar puts that week's
  long run on Saturday and the preview says so. Broken rules are warnings, never refusals:
  the athlete decides. Sessions are never made easier to fit a rule.
- **Test weeks:** the 5 km test goes on the easy day, unless that day is Sunday or
  Thursday (next to the long run); then it takes the quality day. Leg day the day before
  the test is allowed (the author's choice: a slightly tired test only gives slightly
  easier paces, the safe direction).
- **The default days** (gym Sun/Tue/Thu, runs Mon/Wed) give today's week exactly and are
  stored as no layout.
- **What changes:** only the days, from the chosen week to the taper; distances, paces and
  volume stay. It is stored as a new plan version (Undo for 7 days). Re-plans keep each
  week's days. The calendar card then adds the new events and lists the old ones for you to
  remove in Google Calendar; the app deletes nothing.

## Re-planning (v3-2b, `engine/replan.py`)

A generated plan is checked against what actually happened. The engine only **proposes** a
new plan; the athlete approves it (`python -m coach.active_plan check`, then `apply` or
`dismiss`, or the "Coach suggests · plan update" card on Today and Plan, v3-2d). The nightly
job runs the check after syncing. Like the session proposals, nothing changes by itself, and
every earlier plan version is kept (`restore` goes back; the app offers Undo for 7 days).
Undoing counts as declining: the same update is not offered again, but a new situation (a
new test, or two more weeks off plan) makes a new one.

- **New fitness** (`new_fitness`): a test or race run (named so in Garmin) newer than the
  plan's fitness moves VDOT by **0.5 or more, either way** → the remaining weeks get paces
  from the new VDOT. A training run counts only when it shows **1.0 or more above** the
  plan's: a lower bound is still proof you're at least that fit. A slow training run never
  lowers the paces (you weren't racing).
- **Off track** (`off_track`): the last **2 completed training weeks** averaged **under 75%**
  of the planned km (illness, travel, life) → the remaining training weeks start again from
  what you actually ran (the average of those 2 weeks, and your longest run in the last 4
  weeks), and build up by the generator's rules: +10% a week at most, a down week every 4th,
  the long-run caps. The taper follows the rebuilt peak. Running **more** than planned never
  adds volume.
- **Too little to rebuild:** if what you ran is below the distance's minimum starting volume,
  there is **no new plan**, only advice: build back up gently, and consider a later or
  shorter race.
- **What never changes:** past weeks and the current week; the taper and race week's volume
  (their paces can change); the race and the goal. The goal check is re-run on the new
  fitness and the remaining weeks and reported, so the athlete decides about the goal.
- **Settles:** an applied update records the new fitness in the plan's origin, so the same
  test doesn't propose it again. Each update has a key (rules, week, fitness, first week's
  km, and the plan it was made from) so a dismissed update never returns; applying is
  refused if the plan changed after the update was made.
- **Calendar:** an approved update changes the plan, not the calendar. The changed weeks
  reach the calendar through the usual preview → apply.
- **Not yet:** illness from check-ins as a direct trigger (it shows up through the volume
  rule), and moving the race.

## Daily check-in (`coach/checkins.py`, `services/checkin.py`, Today tab)

A 10-second form, with a reminder from a daily 17:30 calendar event. It records how hard the workout felt (effort/RPE 1–10, only on days with a workout), muscle soreness 0–10, tiredness 0–10, any pain (area), and illness. There is one check-in per day; saving again updates it. It is stored in the `feedback` table, which the safety rules already read: **pain means no intensity, illness means rest**.
- **No invented answers:** every 0–10 scale starts unanswered. A question you skip is stored as missing (`NULL`), never as a default like 0 or 5. Pain and illness are "report if present" flags. A check-in with nothing answered and nothing reported is not saved.
- **Coach's take:** effort ≥ 7 on an easy or long run is a warning ("felt hard for an easy run"). Effort ≤ 4 there is good. A quality session at ≥ 9 means keep the next two days easy; at ≤ 5 the paces may be conservative. Soreness ≥ 6, pain, or illness add their own notes.
- **Weekly review:** number of check-ins, average effort on easy and long days (≥ 6 is flagged), average soreness (≥ 6) and tiredness (≥ 7), and pain days with their areas. Suggestions: pain means no quality sessions; worn down means easy until Wednesday.

## Morning brief (`coach/morning_brief.py`, 05:30 calendar event + Today tab)

Built for training days only (no brief on rest days). It covers:
- **The plan:** the session text, distance, pace zone and warm-up.
  - **Quality:** the target pace from the session, or effort-based guidance for hill sprints.
  - **Gym:** the A/B/C workout with sets, reps and RIR, plus the current volume note.
  - **Long ≥ 14 km:** fuelling.
- **Recovery:** last night's sleep, HRV status and resting HR. If today isn't synced yet, it uses the night before and says so.
- **Adjustments, in order:**
  1. The safety rules: a quality session becomes an easy run; red readiness suggests rest.
  2. Yesterday's check-in: pain avoids the painful load; soreness ≥ 6 trims leg work or starts very easy; tiredness ≥ 7 means controlled effort.
- **Focus:** one line. If your easy runs over the last 14 days averaged more than 10 s/km faster than the easy range, it reminds you to stay in range.

It is posted as one event, "☀️ Today: …", at 05:30–05:45, by the 05:25 scheduled task (which wakes the PC from sleep) or by the dashboard, between 04:30 and 09:00, once per day.

## Injury period (v3-7, `engine/injury.py`, `services/injury.py`; Plan → "Injury")

The athlete sets the dates: injured since, and the expected return (at most 120 days; the
start at most 60 days back). Nothing is guessed from the data.
- **While injured:** every run (easy, long, quality, test) becomes **Cross-training**: 30-40
  min bike, swim or elliptical, easy and pain-free, or rest. Gym stays, with "pain-free
  exercises only". Rest days, races and planned cross-training don't change.
- **Return weeks:** two weeks after the return date. Runs are easy only, at **50%** then
  **70%** of the planned km (rounded to 0.5 km, at least 1 km); the first week is walk-run
  (4 min run, 1 min walk). A quality session becomes an easy run.
- **"I'm back today"** ends the period yesterday, so the return weeks start now. It is
  offered only once the period started before today; otherwise "Remove".
- **Re-planning waits:** the "two weeks under 75%" rebuild doesn't fire until two weeks
  after the return weeks end (the injury weeks would trigger it). New paces from a test
  still apply.
- The week view says how many runs were replaced. The app always says to see a
  physiotherapist for sharp pain, swelling, pain at rest, or pain that changes how you walk.
- The Streamlit dashboard doesn't apply the period yet (the phone app, brief, review,
  proposals and the forecast do).

## "If you're tired" (v3-7, `coach/if_tired.py`; Today, morning brief)

The lighter option, decided in advance so it isn't decided while tired: quality or test →
skip the reps and run 30-40 min easy, or rest (don't squeeze them into tomorrow); long →
about two thirds of the distance, easy; easy → 20-30 min very easy, or rest; gym → the first
two exercises only, 2 sets each, or skip it; cross-training → rest.

## After a change (v3-7, `analytics/before_after.py`, `services/changes.py`; Coach)

Each plan change (a new or rebuilt plan, a restore), applied suggestion and injury period
from the last 42 days (at most 4) is shown with the **7 days before and the 7 days after**:
running km per week, HRV, resting HR, soreness, tiredness and pain days. Under 3 days after
the change: "too early"; under 7: "so far". Values missing on either side stay missing. It
always says it is before and after, **not proof of cause**.

## Interval reps (v3-7, `analytics/intervals.py`, `integrations/garmin/fit_file.py`; Coach's take)

The Garmin sync downloads the original file of up to 3 recent runs per sync (last 14 days,
each at most once, the result stored even when there was nothing to read). Only lap numbers
are read: time, distance, heart rate and the watch's intensity mark.
- **A structured workout** (the watch marks warm-up, active, rest, cool-down): the reps are
  the active laps.
- **Manual laps** (everything "active"): the reps are the fastest laps up to the first jump
  of at least 10% in pace, and only with at least 3 usable laps. Auto-laps of an easy run
  have no such jump, so there is **no structure** and nothing is shown.
- Shown: "6 x 400 m" (same length within 6%) or "5 x 3:00" (same time) or "5 reps", the
  average pace and range, the recoveries, and the **fade** (last rep against the first,
  mentioned from 3 s/km).

## One run in detail (v3-8a, `analytics/run_detail.py`; "See the run in detail")

From the records of the run's FIT file (time, distance, heart rate, altitude). Pauses are
left out using the watch's timer events. Missing values stay missing.
- **Splits:** each km, and the last part from 200 m; the height is end minus start.
- **Zones:** the zones set on the watch, never invented ones. Shown only when our count of the
  seconds agrees with the watch's own totals (within 5% of the run); otherwise left out.
- **Heart-rate drift:** speed per heartbeat in the first against the second half, after a 10
  minute warm-up. Positive means the heart rate rose against the pace. Only for a fair
  comparison: at least 50 minutes, not an interval session (reps with recoveries between them), heart rate for 90% of the time,
  an even pace (5-minute speeds vary by at most 8%) and at most 15 m of climb per km. When one
  fails, the app says why and shows **no number**.
- **Reading it:** under 5% is a common rule of thumb for "held steady", not a limit. Heat,
  water, tiredness and a quick start all raise it, so it is shown next to the athlete's own
  earlier runs. It changes no session and no safety rule, and is never an injury signal.

## Strength by exercise (v3-8b, `analytics/strength_progress.py`; Progress → "Strength by exercise")

From Garmin's summary of each gym session: sets, reps, top weight and volume per exercise.
- **Done or skipped:** a set skipped on the watch keeps its planned weight. An exercise counts
  only with reps, or with at least 10 seconds a set (a plank); warm-ups are left out. When only
  some sets of an exercise were skipped, the summary can't tell, so its set count may be high.
- **1RM estimate, on the low side:** only when every rep was at the same weight. Then at least
  one set had the average number of reps (rounded up), and Epley's formula
  (weight x (1 + reps / 30)) is used on it. Over 10 reps a set: no estimate.
- **Bodyweight exercises:** total reps per session.
- **Same weight 4 sessions in a row:** the app says so and asks to correct it in Garmin
  Connect if it was different. It never suggests lifting more.
- Descriptive only: it changes no session and no safety rule.

## Workout file for the watch (v3-7, `coach/workout_file.py`; Today → "Workout for your watch")

A planned run as a FIT workout (Garmin's SDK encoder), for today or tomorrow (the API
allows the next 7 days). The Personal API is read-only, so the athlete copies the file to
the watch by USB (GARMIN → NewFiles). Only texts that read exactly become a file: distances,
"K x D m|km|min at PACE with R min|m jog", "+" and "," parts, strides, "Ns sprint / Ns
walk", a test; the pace targets come from the text or the plan's own zone (a single pace
gets ±5 s/km). A cool-down with no distance ends with the lap button. Races, hill sprints
and anything else get **no file**. While recovery is low a quality session gets no file
(the app says to run it easy), and in an injury period the run is already replaced.

## Race-morning form (v3-7, `analytics/forecast.py`; Progress → "Race morning")

Runs the load model forward over the planned days to race morning, with the athlete's own
**median load per km** (last 42 days, at least 5 runs), per quality km (at least 3 quality
runs, else counted like easy) and per gym session (at least 3). Days with no typical load
are left out and counted in a note. It shows form (TSB) and fitness (CTL) on race morning
against today: descriptive, not a race-time prediction, and never a reason to change the
plan. Not shown when the race is past or more than 26 weeks away.

## References
- Banister, E. W. (1991). Modeling elite athletic performance.
- Foster, C. et al. (2001). A new approach to monitoring exercise training. *J Strength Cond Res*.
- Williams, S. et al. (2017). Better way to determine the acute:chronic workload ratio? *Br J Sports Med*.
- Lolli, L. et al. (2019). Mathematical coupling causes spurious correlation within the conventional acute-to-chronic workload ratio calculations. *Br J Sports Med*.
- Impellizzeri, F. M. et al. (2020). Acute:chronic workload ratio: conceptual issues and fundamental pitfalls. *Int J Sports Physiol Perform*.
- Plews, D. J. et al. (2013). Training adaptation and heart rate variability in elite endurance athletes. *Sports Med*.
- Saw, A. E., Main, L. C., & Gastin, P. B. (2016). Monitoring the athlete training response: subjective self-reported measures trump commonly used objective measures. *Br J Sports Med*.
