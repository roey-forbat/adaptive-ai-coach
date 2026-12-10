# Stage 6: Comprehension Test: `training_days.md`

* **Target:** [training_days.md](./training_days.md). FeatureRange lines 1–584, DetailedRange
  lines 585–940.
* **Date:** 2026-12-10
* **Reviewer:** `egm-comprehension` (Naive Reader): completed. It read only the target, with
  no code and no linked documents, and no document standard.
* **Result:** no Blockers (every section could be paraphrased), 7 Majors, 6 Nits.

## What this proposes

*(The reviewer's paraphrase, as written.)*

Today every generated plan uses one fixed week: gym on Sunday, Tuesday and Thursday,
quality run on Monday, easy run on Wednesday, long run on Friday or Saturday. The design
lets the athlete mark each day from Sunday to Thursday as Run, Gym or Off. A
deterministic rule-based placer (`place()`) tries at most 12 arrangements and puts the
quality run, the easy run and up to three gym sessions (upper, legs, full) on those
days, with a warning whenever it breaks a spacing rule. The result is stored as an
optional `WeekLayout` on each week. `WeekLayout` maps the existing `monday`/`wednesday`
text slots and the gym roles to weekdays. Every reader (`session_for`,
`strength_workout_on`) asks the layout what falls on a day. A missing layout means the old
fixed week, so old plans and their fingerprints do not change. Step 2 adds "Change my days"
from a future week, using the preview, apply and Undo flow. The calendar preview may then
delete the app's tagged, non-repeating, future events that no longer fit, after the
athlete approves. This narrows the current "never delete events" rule.

## How the existing system works, per this document

*(The reviewer's paraphrase, as written.)*

`program.session_for` hard-codes the weekdays. Gym days come from `_STRENGTH_DAYS`, and
calendar gym titles are keyed by weekday. Plans are JSON stored as versions in a database.
There is a hand-written plan (`data/program.json`, no `origin`) and generated plans (with
`origin`). A fingerprint hash guards plan updates. A nightly "Coach suggests" pipeline
proposes re-plans: past weeks and the current week are kept, the rest is rebuilt by the
generator, and the athlete approves with a 7-day Undo. Pushing to the calendar is a
preview and approve step. It matches existing events by date, only creates and updates,
and never deletes. Its events carry a private `adaptiveCoach` tag. Because matching is by
date, hand-dragged events get duplicated on the next approved re-plan.

**Elephant's note on the paraphrase:** it matches the intent.

## Findings

### Majors

* **C1. One `origin.days` value cannot represent a plan with two sets of days.** §8,
  §5, G7. Example: today is week 5 and the athlete picks a start of week 8. Weeks 6–7 keep
  the old layout, but `origin.days` already holds the new days. Any re-plan before week 8
  would rebuild weeks 6–7 on the new days, against G7 and G4. *(Same as Stage 5 Z1.)*
* **C2. "Fewest rules, compared rule by rule" supports two algorithms.** §2. A total count
  and a lexicographic comparison can choose differently. For example, an arrangement that
  breaks only R1 against one that breaks R2 and P1. State the comparison exactly.
  *(Same as Stage 5 N6, upgraded to Major.)*
* **C3. The calendar's Friday long run contradicts the coach's "Saturday" warning.** Q4 and
  the §2 warning example. *(Same as Stage 5 Z4.)*
* **C4. Dragging is both the problem and the answer.** "The Problem" says dragged events
  are duplicated on the next re-plan. The non-goals rely on dragging for one-off changes.
  The design does not say whether duplication stays for one-off moves. It also never
  explains how "the app follows the calendar", or what an event's "stored coach date"
  (used in §9) is.
* **C5. Kept gym workouts are assumed knowledge, and their edge cases are open.** Q2, §3,
  §4. The document never explains what a kept workout is. One on Monday, Wednesday,
  Friday or Saturday is never shown in a layout week. It is not said what happens with 3
  kept workouts and 2 gym days, or with a role that has no kept workout.
  *(Overlaps Stage 5 N2.)*
* **C6. The label change breaks "exactly as before", and mislabels test weeks.** CUJ 5 and
  G6 against items 9, 13 and 17. "Mon"/"Wed" becomes "Quality"/"Easy" for every plan,
  including the hand-written one. In a test week the `monday` slot holds the short easy
  run, so a "Quality" label is wrong.
* **C7. The body calls tagged events "the app's own".** Only the supersession box and
  Alternative I say that the app tags events the athlete created when it updates them.
  §9, where the delete rule is defined, should say so.

### Nits

* **C8.** "No file outside this list changes" is contradicted by "readers … need no change
  beyond labels": those label files are not listed. `category` ("training events") is not
  defined.
* **C9.** "First gym day" and "earlier quality day" assume a week that starts on Sunday,
  while the code numbers Monday = 0 and Sunday = 6. State the order.
* **C10.** "R1–R3 are checked for both a Friday and a Saturday long run" is redundant, since
  each rule already names its case, or it hints at checks that are not described.
* **C11.** G6 says the plan is "the same" as today, but the test excludes `origin.version`.
  Word the goal as the test does.
* **C12.** Rollback: an old-code re-plan approved during a rollback would drop the layouts
  for good, not only "until the new code returns".
* **C13.** Terms defined only elsewhere: "B3"/"M8 in the brief", "the v3-3a pattern",
  source `replan`, `weekly_structure`, `StructureDay`, `WeekChange`, `_texts`, `_run_kind`,
  `_M`, DESIGN.md tokens, `TagPill`, "the usual calendar card". `weekly_structure` matters
  most.
