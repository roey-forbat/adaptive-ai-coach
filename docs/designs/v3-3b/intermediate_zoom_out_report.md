**Status: resolved** (2026-12-10). The author chose "re-cut the steps and fix all". I1–I9 and Q-Z3 are applied to training_days.md. One deviation: I3 uses the first option offered (an event without the content mark is never deleted) instead of a weaker fallback; see supersession note 2 in training_days.md.

# Stage 8: Intermediate Zoom Out: `training_days.md`

* **Target:** [training_days.md](./training_days.md) (the whole file, after the Stage 6/7 fixes)
* **Date:** 2026-12-10
* **Reviewer:** `egm-zoom-out` (zoom-out standard), with [zoom_out_report.md](./zoom_out_report.md) as context
* **Verdict:** Revise. 0 Blockers, 5 Majors, 4 Nits.
* **Verified before accepting:**
  * `replan.py:259-264`: the re-plan copies only `weeks` and `notes`, so it takes
    `weekly_structure` from a days-less `generate()`.
  * `calendar_plan.py:171-172`: the other flexible day gives no event.
  * `writer.py`: plain `.execute()` with no `num_retries`.
  * `program_store.undo`: a generic restore of the previous row.

## Stage 5 findings status

| ID | Status | Note |
|---|---|---|
| Z1 | Resolved, new gaps | Weeks keep their layouts. See I1 and I2. |
| Z2 | Resolved | `diff()` unchanged; delete is opt-in. |
| Z3 | Open | Q-Z3; see the recommendation below. |
| Z4 | Resolved | `long_day` → `long_run_weekday`. |
| Z5 | Resolved | The test follows R1/R2 (author decision). |
| Z6 | Resolved (decision recorded) | Alternative H's "an edited event is never deleted" is overstated for events written before step 2 (I3). |
| N1 | Resolved | Write order. |
| N2 | Resolved | Kept workouts. |
| N3 | Partially | §9a fires on every card (I5). |
| N4 | Resolved | `days` is sent with the preview only. |
| N5 | Resolved | One naming rule. |
| N6 | Resolved | Lexicographic order with tie-breaks. |
| N7 | Partially | CLI `--days`; step 2 specified down to signatures (I9). |

## Findings

| ID | Severity | Location | Problem | Simpler alternative |
|---|---|---|---|---|
| I1 | Major | §5, item 4 | A re-plan replaces `weekly_structure` and the day notes with the default week's text, because `replan()` copies only `weeks` and `notes` from a `generate()` that was given no days. The Plan screen then shows the default week. | Keep `weekly_structure` and the day notes from the stored plan in the same `model_copy`. |
| I2 | Major | §1 `ProgramWeek.test`, §5, item 4 | Rebuilt weeks never carry `test=True`. The flag duplicates the existing text classifier `_run_kind(week.wednesday) == "test"`. Item 4 re-runs `place()` on an approved plan. | Drop `ProgramWeek.test`. Detect a test week with `_run_kind`. Do the swap with a small pure function of the stored slots and the R1/R2 test rule, not `place()`. |
| I3 | Major | §9 condition 6, Alternative H, Risks | `coachHash` is written only from step 2 on. The author's marathon plan (pushed under step 1) has no hash, so the weaker fallback (title plus footer) decides, and it does not check the time or the description body. | Write `coachHash` from step 1. Treat an event with no hash as "never delete, list it", or narrow the wording to what the fallback checks. |
| I4 | Major | §8 Undo, §9, items 23, 24, 29 | Delete after Undo needs to know whether the undone version was a change of days. A change of days and a plan update are both stored with source `replan`; Undo is a generic restore. | No delete after Undo. The regular card re-creates the old-day events and lists leftovers. To clean up, the athlete uses "Change my days" back to the old days. |
| I5 | Major | §9a, items 6, 7, 12, 17; CUJ 5 | The leftover line fires on every card, including the hand-written plan's. A long run dragged to Saturday would be called "no longer fits". Step 1 groups repeating series by title and weekday instead of reading `recurringEventId`. | Show it only on the card after a new plan or a change of days, for weeks with a layout. Read `recurringEventId` in step 1. Or drop §9a from step 1. |
| I6 | Nit | §9 Writing, item 26 | A custom rate-limit retry repeats what the Google client already does. | `.execute(num_retries=3)`, or no retry. |
| I7 | Nit | §5, item 4 | `WeekChange` old/new days and the layout comparison have no case to report, because layouts are kept and a test toggle already changes `wednesday`. | Drop both. |
| I8 | Nit | item 23 | The `allow_delete` grant lives in memory for 10 minutes. After that, or after a restart, delete is no longer possible, and this is not stated. | State it, or allow delete while the active version is a change of days still inside its Undo window. |
| I9 | Nit | §7, §9, item 10 | Field-level detail; CLI `--days` has no CUJ; step 2 is specified down to signatures. | Drop `--days`; reduce step 2 to a sketch. |

## Q-Z3 recommendation (reviewer)

**Re-cut the steps.**

* **New step 1:** the layout model, re-plans keeping layouts, `coachHash` written, and
  "Change my days" with a calendar card that creates the new-day events and lists the old
  ones (no delete, rule 4 untouched).
* **New step 2:** only the calendar delete and the rule-4 change.
* **The New-plan day picker** becomes a small add-on that reuses `DayPicker`, `place()` and
  `layout_for_week`.

Reasons:

1. As written, step 1 has no production user. Default days write no layout, so the
   author's marathon plan never exercises the new read paths, and bugs like I1 and I2 would
   first appear mid-plan.
2. The stated problem is a change of days in a running plan.
3. The risky delete stays isolated, and it ships when the events in use already carry
   `coachHash`.

If the steps are not re-cut, state that step 1 is preparation, and reduce items 22–31 to a
sketch.
