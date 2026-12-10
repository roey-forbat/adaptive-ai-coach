**Status: resolved** (2026-12-10). The author chose "Resolve with agent". K1–K17 and the nits are applied to training_days.md (Technical Plan §2–§9 and the Detailed Implementation Plan).

# Stage 9: Implementation Readiness: `training_days.md`

* **Target:** [training_days.md](./training_days.md), DetailedRange: from "## Detailed
  Implementation Plan" (line 721) to the end, with §1–§10 as context.
* **Date:** 2026-12-10
* **Reviewers:**
  * `egm-implementation-readiness`: 1 Blocker, 13 Major, 3 Nit.
  * `egm-codebase-details`: 1 Blocker, 15 Major, 6 Nit.
  * `egm-style`: 9 Major, 15 Nit.
* **Verdict:** not ready. The architecture is not in question. The plan leaves contracts
  undefined and makes two wrong claims about the current code.
* **Verified before accepting:**
  * the phone Plan screen labels rows "Quality / Easy / Long" (`Plan.tsx:432-440`);
  * `replan_view` hard-codes ("Mon", "Wed", "Long") (`plan_setup.py:288-291`);
  * the race-week branch of `session_for` returns early (`program.py:203-214`), while race-week gym titles come from `GYM_TITLES.get(day.weekday())` (`calendar_plan.py:176`);
  * `CalendarFake.execute()` takes no arguments (`tests/test_calendar_write.py:192`);
  * `EVENT_FIELDS` has no `recurringEventId` (`writer.py:36`);
  * `AppliedCard` already does the applied → calendar card → Undo flow (`PlanUpdates.tsx:253`).

Duplicates are merged. The reviewer IDs are in brackets.

## Blocker

| ID | Finding | Fix |
|---|---|---|
| K1 [IR1, CD5, ST3] | The `coachHash` input is undefined. A `PlannedEvent`'s start is local time and an `ExistingEvent`'s is UTC. Title and description are truncated on write. If the two sides disagree, no event step 1 writes can ever be deleted, and the hashes are already in the live calendar. | One shared pure `content_hash(title, start, description)`: `sha256("\x1f".join([title[:500], start.astimezone(UTC).isoformat(), description[:MAX_TEXT]]))`, first 16 hex characters. A round-trip test (`to_existing(event_body(p))`) and one pinned value. Update the existing `private_props()` assertion (`test_calendar_write.py:90-91`). |

## Major

| ID | Finding | Fix |
|---|---|---|
| K2 [IR3, CD1, CD2, CD17] | "Fixed weeks keep Mon/Wed" is wrong. The phone shows Quality/Easy/Long, and only `plan_setup` (`plan_view`, `replan_view`, the CLI `summary`) uses Mon/Wed. `replan_view` is not in step 1, so a re-plan on a layout plan labels a Tuesday quality run "Mon". The Streamlit headers are fixed per block. | A public `week_labels(week)` in `services/plan.py`; fixed weeks return today's labels for each screen. Add `services/plan_setup.py` to step 1. Streamlit: keep the headers and put the day in front of layout-week cells. |
| K3 [IR5, CD3] | Race week: role-keyed `GYM_TITLES` with `gym_role=None` turns race-week "Gym – Upper" into "Gym", and `strength_workout_on` drops the race-week workout lines. Every existing plan's card changes (G6). | The race-week branch sets `gym_role` from the weekday map. For any week without a layout, `strength_workout_on(day) == strength_workout(day.weekday())`. The golden check covers race week. |
| K4 [IR6, CD4] | "A gym role with no kept workout shows the generated workout": `program.py` cannot reach `plan_generator._gym_workouts()` (import cycle), and the fallback is not limited to layout weeks. | `plan_days.preview` adds the missing generated workouts to the new version's `strength_workouts` at 6/1/3. `program.py` stays a pure lookup. Layout plans only. |
| K5 [IR2, CD7, CD6] | JSON and dataclass shapes are undefined: `days_view`, `DaysPreview`, the days preview response, `Preview.leftovers`, the serialization of `reasons`, and which start weeks are offered. A bool `recurring` cannot tell two series apart. | Define each shape field by field. `ExistingEvent.recurring_id: str | None`; group by it. |
| K6 [IR4, CD16] | The "Until / From" `weekly_structure` format is undefined. `StructureDay` has only day/session/kind, and Plan.tsx uses `d.day` as its key. The days note text and the "before" set are undefined. | An exact rule: header rows `Until <date>` / `From <date>` with distinct `day` strings; "before" = the layout of the week before `from_week`; the note template; any old "Your days" note replaced. |
| K7 [IR7, CD21] | Edge cases: the same days again; the default days on a plan with no layout; which weeks count as "changed"; `from_week` at race week or past the taper; a plan not yet started. | The default days store `layout=None`. "Changed" = a different stored layout. Zero changed weeks → refused. `from_week` must be from the earliest week through the last taper week. The earliest week is the first week that starts after today and is not race week. |
| K8 [IR8, IR9, ST2] | Placement details: does a rule about a left-out session count? The R3 clause "day before quality" is not a Friday case, yet it moves `long_day`. Warning and reason texts are given only by example. R1 can never be broken (one run day is always Mon–Thu), so "each R rule broken alone" cannot be tested. P2 and P3 have no warning. | A rule about a left-out session is met. `long_day = 5` if and only if R2 is broken or leg day is on Thursday. A table of the exact texts. Test "R1 is never broken for any valid input"; test R2 and R3 alone. |
| K9 [IR10, CD8, CD9] | `plan_days.apply` lacks `file`, so it cannot use `program_store.active/replace`, and Undo can be lost if `activate` is used. No HTTP status for `DaysError`. A `dict` body does not enforce five keys or exactly two `run`; converting it later raises outside the 422 handler. `next_sunday` exists already. The calendar range must stop at the race date (`app.py:376`). | `apply(target, file, preview, today)` following `plan_updates.apply`. `DaysError` → 409. `DaysBody.days: TrainingDays` (forbid extras, all five fields required, the two-run validator). `from_week` bounded. Reuse `next_sunday`. Range end = `min(end, race.date)`. A named store `_days: _Previews[DaysPreview]`. |
| K10 [IR11] | The golden "before" outputs must be recorded before `program.py` changes. No item does it. | Item 0: record `session_for` for every day, `planned_events`/`diff` against a fixed event list, and `fingerprint()`, for a `program.json`-shaped plan and a generated plan with race week. Commit them as fixtures first. |
| K11 [IR12, CD20] | The browser check cannot exercise the calendar: there is no fake calendar in the app, and calendar apply refuses a synthetic database. No step makes a generated plan active in the demo database. `--cov-branch` is missing. | Browser check: picker, preview, "Use these days", Undo and labels, after `coach.plan_generate --out` and `coach.active_plan activate`. The calendar parts are covered by the existing fake service in tests. Add `--cov-branch`. |
| K12 [CD15, IR15] | `ChangeDays` rebuilds `AppliedCard` (applied → calendar card → Undo). The editable `CalendarCard` would also weaken step 2's exact-range grant. | Reuse `AppliedCard` with a `leftovers` prop (later `allowDelete`) and the `PlanUpdateApplied` type. The range is not editable. |
| K13 [CD14] | `weekly_review.py:416-423` says "Fit in all 3 gym sessions" whatever the number of gym days. | Use the week's planned gym count, with a test. |
| K14 [IR13, CD12, CD13, ST8] (step 2) | The `allow_delete` grant store is unspecified. A 403 contradicts §9's fallback, and 403 is already the CSRF answer. `deleted` never reaches the app. | `_delete_grants[caller] = (start, end, expires)`, set by `days_apply`, exact match within the TTL; otherwise ignored, with `"can_delete": false` in the preview. Add `deleted` to the `calendar_apply` response and to `WriteResult` in `types.ts`. |
| K15 [CD10, IR14, IR17] (step 2) | The re-read uses `EVENT_FIELDS` (no `recurringEventId`). `today` reaches neither `apply_changes` nor `preview`. Retrying `insert` can create duplicates. The error text uses `change.planned.day`. "A day's delete is skipped if its create failed" does not protect a session that moved to another day. | Add `recurringEventId` to `EVENT_FIELDS`. Pass `today`. Retry only `get`/`delete`; a 404/410 on delete counts as already removed. Use `existing.day` for delete errors. Skip every delete in a program week where any create or update failed. |
| K16 [CD11] | The step 1/2 writer tests point at `test_gcal.py` (read-only sync). The writer fake is `CalendarFake` in `test_calendar_write.py`; its `execute()` takes no arguments and it has no `delete`. | Move those tests to `test_calendar_write.py`. Extend `CalendarFake` with `execute(num_retries=0)` and a recording `delete`. |
| K17 [ST1, ST4, ST5, ST6, ST7, ST9] | Wording that misleads: the step 2 gate ("has used step 1"); the kept-workout warning text is false when the athlete marks that weekday Gym; "no file outside this list changes" overclaims; "moved" collides with hand-moved events; delete vs removed; rule 4 is too long and leaves out two conditions. | The rewrites the style reviewer proposed. |

## Nits

* **The label files in item 13:**
  * `services/today.py` and the weekly review's labels need no change; drop them, or say "no edit expected";
  * the weekly review shows a Saturday long run on Friday (`_next_week_sessions`); state that this is accepted.
* **Defaults:** `TrainingDays.from_layout(None)` versus `DEFAULT_DAYS`. Put the constant in `program.py`.
* **Docs:**
  * add `docs/security.md` to step 1 (it lists the private properties and the fetched fields);
  * add the stale captions and docstrings: the `ui/calendar_writer.py` "Saturday stays free" caption, the `calendar_plan.py` docstring, the comment at `app.py:283`, and `writer.py:19`, while keeping the existing duplicate-delete exception.
* **Types:** `Change.planned` Optional under strict mypy; list the accesses that need a None branch.
* **Tests:** `test_plan_api` for labels and `can_change_days`; Undo after a change of days; no `leftovers` key unless asked; `replan_view` labels on a layout plan.
* **Style:**
  * the "Type / Scope" line is missing from some items;
  * use one reference style;
  * "strength days" → "gym days";
  * `run_days` → `text_days`;
  * define "off-track" and "new-fitness" re-plans;
  * "all green" → "all pass".
