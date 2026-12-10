# v3-3b: Choose your training days

* **Author:** Roey Forbat
* **Date:** 2026-12-10

## Reviewer Status

| Reviewer | Lens used in this brainstorm | Status |
| --- | --- | --- |
| `egm-design` | Architecture, data-model shape, cost | completed |
| `egm-codebase-details` | Code accuracy, hard-coded weekday inventory, reuse | completed |
| `egm-zoom-out` | Contrarian / YAGNI, smallest useful version | completed |
| `egm-comprehension` | UX and plain-reader clarity (athlete on a phone at 05:30) | completed |
| `egm-implementation-readiness` | Migration, compatibility, rollout, tests | completed |
| `egm-structural` | Maintainability, single owner for "which day is what" | completed |
| `egm-inventive-catalyst` | Contradictions, inventive transforms, Ideal Final Result | completed |

Severity labels: **Blocker** (the concept as written does not work against the current code or rules), **Major** (must be decided before `/egm-draft`), **Nit** (minor).

## Overview

> **Updated after the review (2026-12-10).** The author's answers to the review are in
> "Author decisions after the review" below. They replace the A/B/C placement wording in this
> overview: the gym sessions are placed by the author's own sequence (upper body first, leg
> day the day after the quality run, full body the day before the long run).

When the athlete generates a new training plan, they choose which days from Sunday to Thursday they can train and mark each one "run" or "gym". The plan keeps exactly three runs a week: a quality run, an easy run, and a long run on Friday or Saturday (the athlete picks which by feel, and the other day is rest). It has up to three gym sessions. The coach decides which run day gets the quality run and which gets the easy run. It also decides which generated gym workout goes on which gym day: A (upper strength), B (legs and hips, heavy) or C (upper volume plus single-leg). It follows two spacing rules: no hard run the day after the long run, and no heavy legs the day before the long run or a quality run. With too few days, a gym session is dropped first. If no arrangement meets every rule, the coach warns and builds the best plan it can. It never refuses.

Nothing changes a plan by itself. The hand-written plan (`data/program.json`, `origin` None) stays exactly as written. In a generated plan, a later change of days applies from next week on, never the current week, and only after the athlete approves it. The usual calendar preview and approval follow. A one-off change, such as travel, works as it does today: the athlete moves events in Google Calendar and the app follows the calendar.

**Who it is for:** one athlete, the author. The plan is a marathon plan for October 2027, generated after the current half-marathon. Other athletes come later (roadmap v3-4, distribution path A).

**Value:** a generated plan that matches the athlete's real week, so they don't have to move 30+ weeks of events one by one in Google Calendar. Re-plans and calendar pushes then keep that week instead of resetting it.

## Analysis

The reviewers agree on the goal. All seven say the concept, as written, collides with four existing mechanisms. Each one would make the app show a wrong week or quietly undo the athlete's choice. The findings below are merged across lenses. The lenses that raised each one are in brackets.

### Blockers

**B1. A change of days leaves the old calendar events in place, and the app then counts them as sessions.** [all seven lenses]
- `calendar_plan.Action` has only `create | update | unchanged` (`src/coach/calendar_plan.py:27`).
- `diff` matches a planned event only with an existing event on the *same date* and of the *same kind* (`calendar_plan.py:249-274`).
- `integrations/gcal/writer.py:19` and `services/calendar_write.py:7` both say nothing is ever deleted, as does CLAUDE.md rule 4.
- What happens: if the quality run moves from Monday to Tuesday, the preview creates a Tuesday event and the Monday event stays. `week_plan.calendar_sessions` (`week_plan.py:81-161`) treats the calendar as the truth, so the week shows four runs, and the weekly review marks the old Monday run "missed".
- Swapping a run day and a gym day gives two events on each day ("+ 1 more", `week_plan.py:128-159`). A day that becomes rest keeps its old app-written event, which the app still shows as planned.
- The athlete's own gym series repeats on Sun/Tue/Thu (`writer.py:17-18`). So the same problem appears on the *first* generation with non-default days, not only on later changes.
- Only a quality/easy swap between two existing run days updates in place correctly.
- This is the most important open risk. It must be settled before choosing a data model.

**B2. The program states days once for the whole plan, so "from next week on" cannot be expressed. Applying a change would rewrite past weeks and the current week.** [design, codebase-details, implementation-readiness, structural, inventive-catalyst]
- Days are fixed in several places:
  - `_STRENGTH_DAYS` (`program.py:186-190`)
  - the `wd == 0` / `wd == 2` branches in `session_for` (`program.py:218-231`)
  - `StrengthWorkout.weekday` (`program.py:91`)
  - `weekly_structure` text (`engine/plan_generator.py:834-845`)
  - the generated A/B/C weekdays 6/1/3 (`plan_generator.py:898, 911, 924`)
- Changing any of them also changes how past weeks and the current week are read. That affects the week view fallback, the weekly review (`weekly_review.py:150`), the gym descriptions (`calendar_plan.py:143`), the morning brief (`morning_brief.py:65`) and `proposals._kind_on` (`engine/proposals.py:75`). This breaks "never the current week".
- `session_for` also has a fall-through. Any weekday that is not gym, Monday or Wednesday becomes "Long run (Fri or Sat)" (`program.py:231`). So an unticked or dropped day would show as a long run, not rest.

**B3. A later re-plan would quietly reset the days to Sun/Tue/Thu plus Mon/Wed.** [design, codebase-details, zoom-out, implementation-readiness, structural, inventive-catalyst]
- `engine/replan.py:206-226` rebuilds a `PlanRequest` from `origin` and calls `generate()` with no day information.
- `replan.py:259` then takes every field except weeks and notes from the regenerated program.
- `PlanOrigin` (`program.py:101-116`) records nothing about days.
- So the first re-plan for fitness or for being off-track undoes the athlete's days without any approval for that.

**B4. Sending an athlete-started change through "Coach suggests" does not work. That pipeline would expire it, and it cannot even see a change of days.** [design, codebase-details, implementation-readiness, structural, inventive-catalyst]
- `plan_updates.refresh` keeps one pending update and expires all other keys (`services/plan_updates.py:65`, `db/repositories.py:495-499`). It runs nightly (`jobs.py:86`) and on every `GET /api/plan-updates` (`api/app.py:524-536`), so a days update would be expired within hours.
- `replan` reports a change only when session text, total km or long-run km differ (`replan.py:247`, returning None at line 255). Moving a session changes none of these.
- The update key (`replan.py:76-83`) would be the same for two different layouts.
- `calendar_range` builds its dates from `changes[].start` (`plan_updates.py:108-115`). It would return None, so no calendar preview would be offered.
- Comprehension adds a UX objection: the card is titled "Coach suggests" and has a Dismiss button. For a change the athlete asked for, "Dismiss" reads as the coach turning it down, and the athlete ends up approving twice.

### Major findings

**M1. The concept contradicts itself on who decides run versus gym.** [comprehension, zoom-out, inventive-catalyst, design]
- The athlete "marks each day run or gym", yet "with too few days, a gym session drops first". If the athlete sets the count, nothing needs dropping.
- Because the long run is fixed on Friday or Saturday, the Sunday-to-Thursday picker needs exactly **two** run days, not three. A reader who sees "3 runs a week" will tick three.
- Undefined inputs: three or more run days ticked, a day ticked as both run and gym, zero gym days, fewer than two run days. `DaySession` holds one session per day, so a double day has no data shape today.
- Two possible models:
  - (a) The athlete ticks available days only. The coach places two runs, then gym, and says which workout it left out.
  - (b) The athlete marks Off / Run / Gym per day and must pick exactly two run days. The form enforces this, so the coach never has to refuse.

**M2. The spacing rules cross the week boundary, and "long run by feel" means both Friday and Saturday must be checked.** [all lenses except comprehension, which raised it as a UX point]
- Program weeks run Sunday to Saturday. A Saturday long run makes the *next* week's Sunday "the day after the long run". A Friday long run makes Thursday "the day before".
- The calendar writer always puts the long run on Friday (`calendar_plan.py:166`), so "by feel" is not what the calendar shows.
- Every lens that worked this through reached the same answer: check both cases, which reduces to fixed checks:
  - no quality run (or 5 km test) on Sunday;
  - no workout B on Thursday;
  - no B the day before the quality run.
- The rule set is also incomplete:
  - Nothing forbids a quality run the day before the long run. Ticking Sunday and Thursday as run days allows a Thursday quality run and then a Friday long run.
  - "Heavy legs" is not defined. Does C, with its single-leg work and calves, count?

**M3. Test weeks swap roles.** [inventive-catalyst, codebase-details]
- In a test week, the Monday slot holds an easy run and the Wednesday slot holds the 5 km test (`plan_generator.py:491-499`). The test is a hard run.
- So "which day is quality" must be decided per week, not once per plan. Otherwise the test can land on Sunday, right after a Saturday long run.

**M4. Kept gym workouts.** [all lenses except comprehension and zoom-out]
- With `origin.gym == "kept"` (`SetupBody.keep_gym`, the "Keep my current gym workouts" checkbox at `NewPlan.tsx:192`), the athlete's own workouts carry their own weekdays and any number of sessions, and no "heavy legs" label.
- Assuming one of them is the heavy-legs workout would invent data (CLAUDE.md rule 6).
- Either keep their stored weekdays and warn that leg spacing was not checked, or have the athlete label each workout.

**M5. Race week ignores the chosen days.** [all lenses except comprehension and zoom-out]
- `_race_week` places strength 6 days before the race and leg activation 3 days before (`plan_generator.py:575-597`), whatever days were chosen.
- Either make it follow the layout or state that race week is fixed.

**M6. Weekday lookups are spread across about nine modules, and the web app adds more.** [codebase-details, structural, design, zoom-out]
Full inventory from codebase-details:
- **Must change:**
  - `program.py:186-190, 218-231`
  - `plan_generator.py:5-6, 830, 834-845, 884, 898/911/924`
  - `calendar_plan.py:35` (`GYM_TITLES` by weekday: workout B on a Sunday would be titled "Gym - Upper"), `143`, `176-177`
  - `morning_brief.py:65`
  - `plan_setup.py:220-221, 249, 253, 290` (the "Mon"/"Wed" labels)
  - `replan.py:61, 149`
- **Can stay** (Friday/Saturday is unchanged):
  - `calendar_plan.py:8, 166, 171`
  - `week_plan.py:198, 282, 412`
  - `weekly_review.py:151-152`
  - `Plan.tsx:211`
  - `program.py:182`
- **Streamlit, local only:** `ui/today_tab.py:143, 264` and `ui/calendar_writer.py:57`. Decide whether to touch them.
- **Synthetic data:** `synthetic/generator.py:126, 152, 290-292` uses a fixed weekly template, so it cannot exercise other layouts. Tests need their own fixtures.
- **Docs that become wrong:**
  - `coaching-methodology.md:130, 204-205, 265-266`
  - `roadmap.md:71`, which still says "and the number of runs", although 2, 4 and 5 runs were rejected
  - CLAUDE.md "falls back to the program's weekdays"

**M7. Compatibility of stored plans.** [implementation-readiness, design; verified by the synthesizer]
- `_M` uses `extra="ignore"` (`program.py:26`), not `extra="forbid"`. Only the input models forbid unknown fields: `PlanRequest` (`plan_generator.py:155`) and `SetupBody` (`api/app.py:591-602`). This has three effects:
  - A new *optional* field loads fine in old versions.
  - Rolling back the code silently drops the days and shows Sun/Tue/Thu again.
  - *Renaming* the required `monday`/`wednesday` fields makes every stored version fail validation. `program_store._from_db` then returns None (`program_store.py:73-77`), and the app silently falls back to `data/program.json`, which is a different plan.
- `fingerprint` hashes `model_dump` (`program_store.py:53-56`). Any new field with a default changes the hash of every stored plan. Open updates then fail on apply ("Your plan changed"), and dismissed updates come back under new keys (`plan_updates.py:62`). The dismiss-once rule breaks.
- `programs.source` has a CHECK constraint allowing only file/generated/replan/restore (`0009_programs.sql:15`). A new `days` source needs migration 0010, which on SQLite means rebuilding the table. Undo also only covers `replan`/`generated` (`plan_updates.py:121`).
- Rollout order: `SetupBody` rejects unknown fields, so the API must deploy before the PWA.

**M8. Undo and late approval.** [implementation-readiness]
- `plan_update_undo` returns only a version, with no calendar range (`app.py:571-582`). After the days have been pushed to the calendar, undo reverts the plan but not the calendar, and the calendar wins.
- `apply` checks only the fingerprint (`plan_updates.py:96-99`). A "from next week" change approved after that week has started would change the week already under way.

**M9. The athlete cannot see where A/B/C landed, or why, and warnings are easy to miss.** [comprehension]
- The preview says "Gym: 3 workouts a week" with no days (`NewPlan.tsx:394`).
- Warnings are grey muted lines (`NewPlan.tsx:350`).
- A dropped workout or a broken rule needs a visible caution next to the day picker. It should say which rule broke, what the coach did about it, and give a one-tap fix. A seven-day strip should show each placement with a one-line reason.
- "From next week" needs an exact date, such as "Starts Sun 14 Jan". If the athlete approves on Saturday night, does "next week" mean tomorrow?

**M10. Is it needed now?** [zoom-out]
- The generated plan's fixed shape is the same as the author's hand-written week (`coaching-methodology.md:130, 204-205`; `plan_generator.py:834-845`).
- With one user, the feature only pays off if the marathon-block week really differs.
- Before drafting, the author should write down the actual days they will train from the start of the marathon plan. If they match today's shape, defer v3-3b.
- Counter-point from the same lens: once a generated plan has been pushed to the calendar, moving events by hand is not a fix. Each later re-plan push recreates events on the old days (B1), so the plan itself does need to know the days.

**M11. Two years out (v3-4, other athletes).** [structural]
- Friday and Saturday are built in through `DaySession.flexible`, the hard-coded `4`, and copy that says "Fri or Sat".
- Making the set of long-run days part of the layout now means v3-4 only changes data.
- The Saturday weekly review (`services/weekly_review.py:49-57`) would fall on a long-run day for some layouts. Record this and leave it for v3-4.

### Nits

- Keep the warning and the old and new days in the program notes and `programs.note`. Today the generator's warnings appear only in the preview (`plan_view`), so later nobody can see why B landed before a quality run. [codebase-details]
- Labels should name the role (Quality / Easy / Long), as `Plan.tsx:433-439` already does, and come from the server, so the web app never hard-codes weekdays. [codebase-details, structural]
- Use one JSON shape for the layout across `SetupBody`, `NewPlan`, `PlanUpdate` and the plan view, so the hand-mirrored types in `types.ts` don't multiply. Consider a contract test. [structural]
- The week starts on Monday in `analytics/dashboard.py:8` and `ai/context.py:44` but on Sunday in program weeks. This does not block the feature, but the layout module should state that weeks start on Sunday. [structural]
- Explain the Israeli week once in the UI: "Fri/Sat are for the long run and rest". Show the Friday and Saturday cells as locked, not missing. [comprehension]
- Today should name the workout and its focus ("Gym B - legs & hips"), so the spacing logic is visible without opening the plan. [comprehension]
- Storage cost is about 100 bytes per week per stored version, which is negligible for one athlete. [design]

### Contradictions and how to resolve them (inventive catalyst, with support from design and structural)

1. **The long run is "by feel" on Friday or Saturday, but the spacing rules need its day at plan time.** Resolution: check the plan against *both* cases in advance and require both to pass. This reduces to fixed rules (Thursday is never B, Sunday is never quality or test), plus the missing rule that the day before the long run is never quality. The cost is slight conservatism: Thursday B is banned even in weeks with a Saturday long run. The calendar's Friday default stays valid.
2. **"The coach decides" versus "the athlete approves every change".** No real conflict. The coach decides when the plan is built, and the athlete approves the result. The preview only has to show *why* each session is where it is.
3. **A plan fixed in weekdays versus a calendar that is the real source of "when".** This is the root cause of B1-B3. Resolution: plan in **roles** (Q, E or test, L, gym A/B/C) and bind them to weekdays late, through a layout stored per week. One pure function binds roles to dated sessions for every consumer.
   - Stronger variant: calendar events carry a role and week tag, so `diff` matches on (week, role) rather than (date, kind). A new layout then *moves* the existing event (patches its date) instead of adding a second one, and nothing is deleted.
   - An event whose stored coach date differs from its actual day was moved by hand, for example for travel. It is left alone.
4. **"Never refuse" versus "never break a safety rule".** Resolution: split the rules into hard rules and soft preferences.
   - Hard rules: no hard run the day after the long run, +10% per week at most, a down week every 4th.
   - Soft preferences: the spacing rules.
   - When a hard rule cannot be met, keep the schedule and *downgrade the content* instead of refusing: quality becomes easy plus strides, B becomes A, or a gym session drops. Each downgrade gets a specific warning.
   - The form enforces "at least two run days", so this is checked input, not a refusal.

**Ideal Final Result:**
- The program stores *what* to do each week (roles) and the days live in a small per-week layout. Missing means today's exact shape, so the hand-written plan is unchanged.
- One pure binder turns roles into dated sessions for every reader.
- Re-plans keep the layout. A change of days writes new layouts for future weeks only, through the existing preview and approval.
- The calendar diff moves its own tagged events instead of duplicating them, and never deletes.
- Spacing rules live as data in one pure engine module that checks both long-run days.
- Travel stays calendar-only.

**Remaining costs of the Ideal Final Result:**
- Touching most weekday lookups (M6).
- A new event-property key and move logic in `diff`.
- Untagged, hand-made events still fall back to same-day matching.

**The solver is small.** [zoom-out, design, inventive-catalyst]
- With run and gym days fixed, the coach chooses from at most 12 arrangements: 2 ways to place quality and easy, times at most 6 ways to place A/B/C.
- Try them all and keep the one with the fewest broken rules. Break ties with today's default order, and warn about any rule still broken.
- This is a few dozen lines of pure code. Neither a constraint solver nor a lookup table is needed.
- The design lens adds: run it once, when the plan is built, and store the result. Never re-solve when reading, or a later rule change would quietly move sessions in an approved plan.

## Goals vs. Non-Goals

**In-Scope Goals:**
- On the New plan form, choose the training days from Sunday to Thursday and mark each as run or gym, with exactly two weekday run days plus the Friday/Saturday long run, and up to three gym days. The exact input model is open (Decision D1).
- The coach places quality and easy on the run days and A/B/C on the gym days. It follows the spacing rules, checked for both a Friday and a Saturday long run and across the week boundary.
- A gym session drops first when there are too few days, in a fixed, stated order. If no arrangement meets every rule, the coach warns and builds the best plan it can.
- The chosen days are stored with the plan, so re-plans keep them.
- The hand-written plan, and every stored plan with no layout, behave exactly as today. A golden test checks this.
- The preview shows which session is on which day and why, plus any warnings.
- A later lasting change of days, from next week on, approved by the athlete and followed by the calendar preview. Staging is open (D7).

**Out-of-Scope Non-Goals:**
- 2, 4 or 5 runs a week.
- The athlete choosing A, B or C for a given day.
- A long run on any day other than Friday or Saturday (revisit for v3-4).
- Any automatic change to a plan, including the current week.
- One-off changes such as travel (handled by moving events in Google Calendar, as today).
- Changing the hand-written `data/program.json`.
- Deleting calendar events the athlete created.
- Any AI or LLM involvement in placing days.
- Changing the +10% per week or down-week rules. A change of days must touch only the layout, never km.

## Alternatives Weighed

**Rejected by the author during clarification:**
- **2, 4 or 5 runs a week.** Rejected by author: 3 runs plus 3 gym is the shape they want and "the maximum". The generator's current 3-run shape, modelled on the author's own hand-written plan, is the template.
- **Athlete picks gym workout A/B/C for each day.** Rejected by author: the coach decides, by the spacing rules.
- **Long run on a day other than Friday or Saturday ("the last two days of your training week").** Rejected by author for now: only the author uses the app. Revisit before sharing (distribution path A, roadmap v3-4).
- **Automatic changes to the current plan when days change.** Rejected by author: only approved changes, never the current week.

**Rejected by the author after the review:**
- **Move the app's own events (patch their date) instead of deleting them.** Rejected by author: the author chose delete, limited to the app's own tagged events and approved in the preview.
- **List leftover events in the preview for the athlete to remove by hand.** Rejected by author: the author chose delete.
- **Brute-force search over the A/B/C placements with "no C on Thursday".** Rejected by author: the gym follows a fixed sequence. Upper body first, leg day the day after the quality run, full body the day before the long run. Full body is not counted as heavy legs.
- **Ship the later change of days together with the day picker.** Rejected by author: in steps, the picker at generation first.

**Raised by reviewers, recommended against (the author has not decided these yet):**
- **Store the days in the athlete profile.** The choice would not be versioned in `programs`, a re-plan could not see it, and reading it live would change the plan without approval. [design]
- **Store the days once per program, for example on `PlanOrigin` only, or by reusing `StrengthWorkout.weekday`.** This would rewrite past weeks and the current week on apply (B2), and it cannot express a test week's swapped roles (M3). [design, structural, implementation-readiness, inventive-catalyst]
- **Rename `monday`/`wednesday` to `quality`/`easy`.** These are required fields, so every stored version and the hand-written plan would fail to load and silently fall back to a different plan (M7). Keep the names and add role accessors. `week_plan.py:148` and `services/plan.py:103-104` already treat them as role slots. [design, codebase-details, implementation-readiness, zoom-out]
- **A general constraint solver, or a 2^5 / 3^5 lookup table.** More code and more tests than trying all 12 arrangements. [zoom-out]
- **Send the athlete's own change of days through the "Coach suggests" plan-update pipeline unchanged.** It expires within hours, cannot detect a layout-only change, and asks for approval twice (B4). [five lenses]
- **Re-solve the layout every time the plan is read.** A later rule change would move sessions in an approved plan. [design]
- **A new `programs.source = 'days'` value.** It needs a table-rebuild migration on SQLite and loses Undo. Reusing `'replan'` with a `kind` in `summary_json` or `note` avoids both. [implementation-readiness, design]

## Author decisions after the review (2026-12-10)

The author answered the blocking questions. These answers win over the recommendations
above wherever they differ.

1. **Need (M10, D7).** The marathon-block week will be the same as today's: gym Sunday,
   Tuesday and Thursday, quality Monday, easy Wednesday, long run Friday or Saturday. The
   author still wants to be able to change the days later. So the **default layout is
   today's week**, and the feature is the ability to choose other days, now or mid-plan.
2. **Staging (D7): yes, in steps.** Ship first "choose your days when you generate a
   plan". "Change my days mid-plan" comes in a later step.
3. **Input model (D1): (b).** The athlete marks each day from Sunday to Thursday as run,
   gym or off, with exactly two run days. The form enforces this. A "dropped" gym session
   is simply a day the athlete did not mark as gym.
4. **Old calendar events (D2): delete.** When the days change, the app deletes **its own**
   events (those carrying its private tag) that no longer match the plan. It does this only
   as part of the calendar preview the athlete approves.
   - This changes a non-negotiable rule. CLAUDE.md rule 4, `docs/architecture.md`,
     `docs/security.md`, `services/calendar_write.py` and `integrations/gcal/writer.py` all
     say "never delete events". The draft must state the new rule exactly: delete only events
     with the app's private tag, only events dated after today, only after the athlete's
     click in the preview, and never an event the athlete created (including their repeating
     Sun/Tue/Thu gym series), with an audit entry for each.
   - The delete only matters when an existing plan's days change (step 2). A new plan's
     first calendar push finds no app events on its future dates, apart from those of the
     plan it replaces.
   - Still open for the draft: what happens to the athlete's own repeating gym series when
     the gym days move. It cannot be deleted under the rule above. The preview can say
     "your repeating gym event on Sundays is still there; change it in Google Calendar".
5. **Gym sequence (D3, replaces the A/B/C placement search).** The author's rule, in their
   words:
   - the first gym session of the week is **upper body**;
   - the second is **leg day**, on the day **after the quality run**;
   - the third is **full body**, on the day **before the long run**.

   This is today's week: Sunday upper, Monday quality, Tuesday legs, Wednesday easy,
   Thursday full body, Friday long run. It means:
   - **Full body is not "heavy legs".** It may sit the day before the long run, so the
     reviewers' "no workout C on Thursday" rule is dropped. Leg day (B) is the only heavy-legs
     session.
   - **Leg day is tied to the quality run**: legs the day after quality, never the day before
     quality or the long run.
   - **Placement becomes a short sequence of rules, not a search**: put quality on a run day
     that is not Sunday, leg day on the gym day right after it, full body on the gym day
     right before Friday, and upper body on the remaining gym day. Easy goes on the other run
     day. When the marked days cannot follow the sequence, the coach uses the closest fit
     and warns, naming the rule it could not keep.
   - **The athlete-facing names** are Upper body, Leg day and Full body, not A/B/C.
6. **Still the draft's to propose (the author can change them):**
   - With only two gym days, which session goes? The proposal is full body first, then upper
     body. Leg day stays.
   - Kept gym workouts (`keep_gym`): the athlete's own workouts take the role of the weekday
     they sit on today (Sunday upper, Tuesday legs, Thursday full body).
   - Race week and test weeks: race week stays as today. In a test week, the test takes the
     quality day, and the quality day is never Sunday.
   - Undo after a change of days (D6) belongs to step 2.

## Key Decisions & Staging for Next Steps

**Decisions settled during ideation (carry into `/egm-draft`):**
- Exactly 3 runs a week: quality, easy, and a long run on Friday or Saturday by feel. Up to 3 gym sessions. Training days are Sunday to Thursday.
- The coach places quality/easy and A/B/C. The athlete does not.
- A gym session drops first when there are too few days. The coach warns and does its best, and never refuses.
- The hand-written plan is unchanged. Nothing changes a plan by itself, and the current week is never changed.
- One-off changes stay calendar-only.
- Working assumption for the unresolved question: a lasting change applies from next week to the end of the plan, after approval. Every lens that addressed it said a per-week layout makes this a choice of which weeks get the new layout, not a schema question. "Current block only" would mean the days revert automatically at the block boundary, which is itself an automatic change.

**Decisions the reviewers converged on (recommended, to confirm with the author):**
1. Store an optional **day layout per `ProgramWeek`** that maps each weekday to quality / easy-or-test / gym key / rest, with the long-run day set as data (today {Fri, Sat}, calendar default Fri).
   - When the layout is missing, today's exact shape applies.
   - Also record the latest chosen days in `PlanOrigin` and `PlanRequest`, so `generate()` and `replan` keep them.
2. One pure module (for example `engine/week_layout.py`) owns three things:
   - the spacing rules as named data, checked for both long-run days and across the week wrap;
   - the brute-force placement and its warnings;
   - the generated notes text.

   It runs once when the plan is built, and the result is stored.
3. All weekday lookups go through the week's layout: `session_for`, `strength_workout`, `GYM_TITLES` by workout key, labels, and `weekly_structure`. Keep the `monday`/`wednesday` field names.
4. A change of days started by the athlete uses the **v3-3a pattern**, not "Coach suggests":
   - choose days, preview the changed weeks with an exact start date, then "Use these days";
   - this calls `program_store.replace`, which reuses the "only weeks after today" merge, the fingerprint guard and Undo;
   - then the calendar preview follows.
5. Leave the new field out of `fingerprint` when it is unset, and add a test that a pre-v3-3b plan keeps its exact hash.

**Open decisions as the reviewers listed them.** These are now settled by "Author decisions after the review": D1 (b), D2 delete, D3 the gym sequence, D7 in steps. D4 and D5 have proposals for the draft. D6 moves to step 2.
- **D1. Input model.** Either (a) the athlete ticks available days and the coach decides run versus gym, or (b) the athlete marks Off / Run / Gym per day with exactly two run days, enforced on the form. Also decide what happens with a double day, zero gym days, or fewer than two run days.
- **D2. Calendar on a change of days (B1).** Options:
  - a "move" action that patches the date of an event the app tagged itself in the same week and of the same kind;
  - or a delete action limited to the app's own tagged events, approved in the preview, which needs an explicit exception to the "never delete" rule;
  - or list the leftover events in the preview as "remove this yourself".

  Also decide what happens to the athlete's recurring Sun/Tue/Thu gym series on the first generation.
- **D3. Complete rule list and fallback order.** Add "no quality the day before the long run". Define "heavy legs" (does C count?). Fix the order in which workouts drop (for example C, then A, keeping B). Decide whether downgrading content (quality becomes easy plus strides, B becomes A) is allowed.
- **D4. Kept gym workouts.** Keep their weekdays and warn that spacing was not checked, or have the athlete label each workout.
- **D5. Race week and test weeks.** Does race week follow the layout? Test weeks place the test per week, never on Sunday.
- **D6. Undo and late approval.** Should Undo offer the calendar preview again? Should an apply be refused, or shifted by a week, once `from_week` has started?
- **D7. Staging.** Zoom-out recommends shipping v1 as "days chosen at generation only" and cutting the later change of days until it is actually needed. Then D2, D6 and the unresolved question mostly go away for v1, though D2 still applies to the recurring gym series. The other lenses treat the later change as in scope. First check whether the marathon-block week actually differs from today's shape (M10).

**Staging (confirmed by the author: in steps):**
- **Stage 1:** per-week layout with a legacy default, the pure placement module, the New plan picker and preview strip, and layout kept through re-plans. Tests:
  - golden output for a plan with no layout;
  - a re-plan keeps the layout;
  - week-wrap rule cases;
  - fingerprint stability;
  - rollback drops the field without crashing.
- **Stage 2 (later):** a change of days mid-plan through the v3-3a preview pattern, from next week on, with Undo and a calendar range. The calendar preview then deletes the app's own events that no longer fit, after the athlete's click (D2, the rule change above).

Update the docs listed in M6 as each stage ships.
