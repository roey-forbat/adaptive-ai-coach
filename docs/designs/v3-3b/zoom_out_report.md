# Stage 5: Initial Zoom Out Review: `training_days.md`

* **Target:** [training_days.md](./training_days.md) (full file, 940 lines)
* **Date:** 2026-12-10
* **Reviewers:** `egm-zoom-out` (Skeptical Architect, zoom-out standard): completed.
  `egm-inventive-catalyst` (Mode: REVIEW): completed.
* **Context given to both:** the brief, CLAUDE.md, `docs/architecture.md`,
  `docs/coaching-methodology.md`, `docs/roadmap.md`, and the source files the design changes.
* **Checked by the Elephant against the code:** `replan.py:231` rebuilds every week after
  today; `services/proposals.py:130` is a second caller of `calendar_plan.diff()`;
  `setup_create` takes only the preview id (`app.py:658-677`). All three hold.

**Totals:** no Blockers. 6 Majors after merging duplicates (one raised by both reviewers).
7 Nits. No false compromise in the core choices: the per-week layout, the 12-arrangement
search, the fingerprint exclusion, and the v3-3a pattern for step 2.

## Majors

### Z1. `origin.days` is a second source of truth; a re-plan can move the days early (both reviewers)

* **Where:** Technical Plan §5 ("The rebuild passes `days=origin.days` to `generate()`"),
  §8 ("`origin.days` becomes the new days"), G7 ("only weeks from the start week on
  change").
* **Problem:** `replan()` rebuilds every week that starts after today (`replan.py:231`).
  Suppose the athlete changes their days starting a month out. A re-plan for fitness or
  for being off track that runs before that week rebuilds the weeks in between with the
  *new* days. The athlete approved a pace update, not a change of days. `days_view` ("the
  days in force next week") reads the same two sources. Copying the old layouts onto the
  rebuilt weeks is not enough either: a rebuild can turn a test week into a normal week
  (`plan_generator.py:471-472`), and the slot layout depends on that.
* **Fixes proposed:**
  * Zoom-out: drop the stored `PlanOrigin.days`. Work out the marks from each week's layout
    (run days are the two slot days, gym days are the roles that are set, `None` means the
    default). The re-plan keeps each rebuilt week's own days and recomputes only the
    test-week slot swap.
  * Inventive catalyst: store the marks per week (or as "from week N" entries) and run
    `place()` plus `layout_for_week(test_week=w.test)` for each rebuilt week from that
    week's marks.
  * Both give one source of truth and a test: "a re-plan before `from_week` keeps the old
    days on the weeks in between".

### Z2. Putting delete inside the shared `diff()` makes every caller able to delete (zoom-out)

* **Where:** Technical Plan §9 ("After the usual matching, `diff()` marks an existing event
  for deletion"), item 24, and "No file outside this list changes".
* **Problem:** `services/proposals.py:130` runs `diff([planned], existing)` for one day. With
  the §9 rule, the app's own tagged gym event on that day meets all five conditions, so
  approving a "Coach suggests" run change would also delete that day's gym session.
  `proposals.py` is not in the file list. Delete would also run on every plan calendar push,
  not only after a change of days.
* **Fix proposed:** keep `diff()` unchanged. In step 2, turn the qualifying leftover events
  into `delete` changes inside `calendar_write.preview`, only on the plan-push path, and
  ideally only for the range that `/api/days/apply` returns.

### Z3. Staging versus the root problem (zoom-out)

* **Where:** "The Problem" ("The cost comes when the week changes"), Overview, Detailed
  Implementation Plan ("Step 2 starts only after the author has used step 1"), items 21–30.
* **Problem:** the stated cost is a change of days in a running plan, and only step 2 fixes
  that. Step 1 helps only when a new plan is generated, and the author's next plan uses
  today's days. So step 1 changes about 20 files with no expected use before the plan
  after October 2027. Meanwhile step 2 is designed down to signatures, including a change
  to a non-negotiable rule, and that detail will go stale before it is built.
* **Fixes proposed:**
  * (a) Re-cut the steps. Step 1: the layout model, `place()`, re-plans keeping the days,
    and "Change my days" for the plan only, plus a one-line calendar note. Step 2: only the
    calendar delete and the rule 4 change. The New-plan picker is a small add-on that
    reuses `DayPicker`.
  * (b) Keep the order, but say plainly that step 1 is preparation and shrink items 21–30
    to a sketch.

### Z4. The warning says "long run on Saturday", but the calendar puts it on Friday (inventive catalyst)

* **Where:** §1 ("Friday and Saturday are not stored"), §2 warning text, Q4.
* **Problem:** when R2 or R3 is broken, the coach's fix is a specific day (Saturday), but
  the plan cannot store it. The calendar uses `long_run_weekday=4` (Friday), the day after
  the Thursday quality run that the warning names.
* **Fix proposed:** `place()` picks a calendar default for the long run once: Friday, or
  Saturday when R2 or R3 is broken for Friday. Store it as an optional
  `WeekLayout.long_day`, left out of the fingerprint when None, and pass it to
  `plan_for_day`'s existing `long_run_weekday`. The week view keeps "Friday or Saturday".

### Z5. The test is held to "not Sunday" only, not to the hard-run rules (inventive catalyst)

* **Where:** supersession note 3; §2 `layout_for_week`.
* **Problem:** take run days Monday and Thursday. Quality goes on Monday, because R2 rules
  out Thursday, and easy goes on Thursday. In a test week the 5 km test then lands on
  Thursday, the day before a Friday long run, with no warning.
* **Fix proposed:** the test goes on the easy day unless that day breaks R1 or R2. Then it
  takes the quality day. If both days break, the R1-before-R2 order and its warning apply.
  The default days are unaffected (Wednesday passes both), so G6 holds.

### Z6. Delete was chosen over move for a reason step 2 removes anyway (inventive catalyst, advisory)

* **Where:** Alternative H ("moving needs a match … the current diff does not have"),
  §9, G9.
* **Problem:** step 2 already finds the tagged, unmatched events. Pairing each with an
  unmatched planned event of the same kind in the same week gives a move that uses the
  existing patch path. The event keeps its ID and any reminders the athlete added, and
  Undo becomes a patch back. Only events with no counterpart (for example, 3 gym days down
  to 2) would still need deleting.
* **Fix proposed:** move the pairs first, then delete only the rest, inside the same
  approved preview. This shrinks the rule change but does not remove it. The author has
  already decided "delete"; this challenges only the reason written in Alternative H.

## Nits

* **N1. Order of writes on a partial failure (inventive catalyst).** State that creates and
  updates run before deletes, and that deletes are skipped in any week where a create
  failed.
* **N2. Kept workouts on other weekdays (both).** `session_for` never shows strength on
  weekdays other than Sun/Tue/Thu, so "keeps its own day" is not true: such a workout is
  never shown. Either give it a free role or say "not scheduled in this plan". Zoom-out
  adds that one table, role → {upper: 6, legs: 1, full: 3}, plus the existing
  `strength_workout(weekday)` covers generated, kept and fixed weeks, so the lookup by key
  (A/B/C) is redundant.
* **N3. Step 1's leftovers plumbing is mostly throwaway (zoom-out).** It touches six files for
  a case the author will not hit, and lists one line per instance of a repeating series.
  `leftovers()` repeats `diff`'s matching. Use one summary line derived from `diff`'s
  output, with no Streamlit change.
* **N4. `days` on create is redundant (zoom-out).** `setup_create` stores the program held
  from the preview (`ApplyBody{preview_id}`), so send `days` with preview only (items 12,
  18, 19).
* **N5. Three names for the same gym sessions (zoom-out).** Fixed weeks keep "Gym: Lower
  body" and "Gym: Upper hypertrophy + leg strengthening"; layout weeks say "Leg day" and
  "Full body"; the calendar says "Gym – Legs". A default-days plan has no layout, so G5's
  names do not reach the author's own marathon plan. Pick one rule.
* **N6. "Fewest rules, compared rule by rule" is ambiguous (zoom-out).** Say
  "lexicographic over R1…P3".
* **N7. CLI `--days` and Technical Plan detail (zoom-out).** No CUJ needs `--days`; drop it.
  Technical Plan §7–§9 repeats field-level detail from the Implementation Plan and has
  already drifted (N4). Keep the Technical Plan at interface level.
