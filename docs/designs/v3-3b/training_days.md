# v3-3b: Choose your training days

*   **Author:** Roey Forbat
*   **Status:** Approved by the author on 2026-12-10 (EGM stages 5–9 done, fixes applied).
    Step 1 is next; step 2 (deleting calendar events) needs its own approval, because it
    changes CLAUDE.md rule 4.
*   **Date:** 2026-12-10
*   **Predecessor:** [concepts_brief.md](./concepts_brief.md) (the brainstorm and the Goldfish
    review of the concept)
*   **Review reports:** [zoom_out_report.md](./zoom_out_report.md),
    [comprehension_report.md](./comprehension_report.md), [critic_report.md](./critic_report.md),
    [goldfish_review_report.md](./goldfish_review_report.md),
    [intermediate_zoom_out_report.md](./intermediate_zoom_out_report.md),
    [implementation_readiness_report.md](./implementation_readiness_report.md)

> **Where this document supersedes the brief** (the author's decisions while drafting and
> reviewing, 2026-12-10):
> 1. Placement tries every arrangement (at most 12) and compares them rule by rule (§2),
>    instead of "a short sequence of rules, not a search". The rule order follows the
>    author's weekly sequence.
> 2. Step 2 may delete a single (not repeating) event with the app's tag that still carries
>    the app's content mark (§9). This includes a one-off event the athlete made that the
>    app later took over. The brief said "never an event the athlete created". Events
>    without the mark (written before step 1 ships) are listed, never deleted (confirmed by
>    the author, 2026-12-10).
> 3. In a test week the 5 km test stays on the easy day unless that day is Sunday or
>    Thursday (§1). Plans on the default days keep their test on Wednesday. The brief
>    proposed "the test takes the quality day".
> 4. The steps are re-cut (Stage 8 review, the author's choice). Step 1 is "change my days
>    in a running plan", with no deletes. Step 2 is only the calendar delete. The day picker
>    on the New plan form is a later add-on. The brief put the New plan picker first.

--------------------------------------------------------------------------------

## Overview

A generated training plan always uses one weekly shape: gym on Sunday, Tuesday and
Thursday, the quality run on Monday, the easy run on Wednesday, and the long run on Friday
or Saturday. v3-3b lets the athlete choose which days they run and which days they go to
the gym. The coach then places the sessions on those days by the athlete's own weekly
sequence: upper body first, leg day the day after the quality run, full body the day before
the long run.

It ships in two steps, plus a later add-on:

1.  **Step 1: change my days in a running plan.** On the Plan screen the athlete marks new
    days and the first week they apply to (next week at the earliest). The coach places the
    sessions and shows a preview. "Use these days" stores a new plan version, with Undo.
    The calendar card that follows creates the events on the new days and lists the old
    ones for the athlete to remove in Google Calendar. Nothing is deleted.
2.  **Step 2: the calendar removes the old events.** The same card can also remove the
    app's own events that no longer fit, after the athlete approves. This is the only part
    that changes CLAUDE.md rule 4.
3.  **Add-on (when wanted): choose the days for a new plan.** The New plan form gets the
    same day picker.

The plan still has exactly three runs a week (quality, easy, long) and up to three gym
sessions. The athlete's hand-written plan, and every plan stored before v3-3b, keep working
as today.

## The Problem

The weekly shape is fixed in code, not in the plan:

*   `program.session_for` maps weekdays to sessions: Sunday, Tuesday and Thursday are gym
    (`_STRENGTH_DAYS`), Monday reads the week's `monday` text, Wednesday its `wednesday`
    text, and every other day is "Long run (Fri or Sat)".
*   The generator writes its gym workouts with fixed weekdays (6, 1, 3), and the calendar
    titles the gym events by weekday (`calendar_plan.GYM_TITLES`).

Today this costs nothing. The athlete's real week matches the fixed shape, and so will the
October 2027 marathon block. The cost comes when the week changes mid-plan (a new job, a new
gym time, a season):

*   The only way to move sessions is to drag each event in Google Calendar. A generated plan
    runs up to 24 weeks, so that can be over a hundred events.
*   Dragging does not stick. The calendar preview matches events by date, so after an
    approved re-plan it creates new events on the old days next to the moved ones. The
    re-plan also rebuilds the weeks on the old days, because the plan knows nothing about
    the athlete's days.
*   The coach's spacing rules are written for the fixed week only. A dragged week is never
    checked.

**How the app "follows the calendar" today** (needed to read this design): the week view,
the morning brief and the weekly review read the athlete's calendar first. When a week has
training events, those events are that week's sessions (`week_plan.calendar_sessions`).
When it has none, the plan's fixed week is shown. Events the app writes carry private
properties: a tag (`adaptiveCoach`) and the plan date they were written for (`coachDate`).
When the preview updates an existing training event in place, including one the athlete
made, it adds the same tag.

**The solution, in short:** each week of a generated plan can carry a small **day layout**
that says which weekday holds the quality run, the easy run and each gym session. A week
with no layout is today's fixed week, so old plans are unchanged. The coach builds the
layout when the athlete changes their days, and every reader asks the week's layout what
falls on a day.

## Goals

Step 1 (ships first):

*   **G1. Change my days.** On the Plan screen of a generated plan, the athlete marks each
    day from Sunday to Thursday as **Run**, **Gym** or **Off**: exactly two Run, zero to
    three Gym. Friday and Saturday are shown as fixed (the long run on one, rest on the
    other). They pick the first week the days apply to: next week at the earliest, never
    the current week. The picker starts on the days in force next week. It cannot submit
    an invalid choice.
*   **G2. The coach places the sessions** by the rules R1–R3 and P1–P3 in Technical Plan
    §2, the same every time for the same input. When the marked days cannot follow a rule,
    the coach uses the closest fit and shows a warning that names the rule. For any valid
    choice of days, it never refuses.
*   **G3. The preview shows the week.** A seven-day strip (Sunday to Saturday) with the
    session on each day and a one-line reason ("Leg day: the day after the quality run"),
    the warnings, the changed weeks and the exact start date ("from Sun 14 Mar"), before
    the athlete taps "Use these days".
*   **G4. The days stick.** "Use these days" stores a new plan version, with Undo for 7
    days. Only weeks from the start week on change. Every later re-plan keeps each week's
    days, the plan's week summary and the days note.
*   **G5. Every screen follows the days.** Today, Plan, the week view, the morning brief,
    the weekly review, the "Coach suggests" proposals and the calendar push show each
    session on its chosen day. Gym names follow one rule (§3). One limit is stated, not
    hidden: while the athlete's own repeating gym event is still on the old days, the
    calendar wins and the week view shows it too.
*   **G6. Nothing old changes.** `data/program.json` and every plan stored before v3-3b
    load and show as today, and their stored fingerprint (the hash that guards plan
    updates) does not change. Every calendar card other than the one after "Use these
    days" looks as today. Tests check this.
*   **G7. The calendar follows, without deleting.** The calendar card that opens after "Use
    these days" covers the changed weeks. It creates the events on the new days and lists
    the training events that no longer fit, with one line per repeating series, for the
    athlete to remove in Google Calendar. Nothing changes until the athlete taps "Write N
    changes to my calendar".

Step 2 (later):

*   **G8. The calendar removes the app's own old events, with approval.** In the same card,
    the app's own single events that no longer fit, and that still hold what the app wrote,
    are listed as "Remove" and deleted after the athlete's click (§9). Every other calendar
    card never deletes. Events without the app's tag or mark, events in a repeating series,
    and events the athlete edited are never deleted; the card lists them.
*   **G9. The rule change is written down.** CLAUDE.md rule 4, `docs/architecture.md`,
    `docs/security.md`, and the docstrings of `src/coach/services/calendar_write.py` and
    `src/coach/integrations/gcal/writer.py` state the narrowed exception to "never delete
    events". The "Coach suggests" path keeps "nothing deleted" (`docs/security.md`).

Add-on (when a new plan on non-default days is wanted):

*   **G10. Choose the days for a new plan.** The New plan form gets the same day picker,
    starting on the default days. A plan made on the default days equals the plan the
    generator makes today, apart from the generator version it records.

## Non-Goals

*   **2, 4 or 5 runs a week.** Three runs is the plan's shape and its maximum.
*   **Choosing which gym workout goes on which day.** The coach places them by the
    athlete's sequence.
*   **A long run on any day other than Friday or Saturday.** Revisit before other athletes
    use the app (roadmap v3-4).
*   **Two sessions on one day** (a run and a gym session on the same day).
*   **Any automatic change to a plan**, including any change to the current week. A change
    of days is made by the athlete and approved in a preview.
*   **One-off changes** such as a week of travel. The athlete moves those events in Google
    Calendar, as today. The app shows the moved events, because it follows the calendar.
    An event moved by hand is never deleted (§9).
*   **Changing the hand-written plan** (`data/program.json`, no `origin`). It has no
    "Change my days" and keeps today's fixed week.
*   **Changing km, paces or the volume rules.** Choosing days moves sessions; it never
    changes their distance, the +10% a week limit or the down week every 4th week.
*   **Deleting** in step 1, or anywhere outside the card after "Use these days" in step 2,
    including after an Undo.
*   **AI.** Placing sessions makes no LLM call and has no API cost.
*   **The Streamlit dashboard's controls.** It is local only. It shows the right days,
    because it reads sessions through `session_for`, but it gets no day picker.
*   **A command-line `--days` option.** No journey needs it.

## Open Questions

None. Decided during drafting and review:

*   **Staging (Q-Z3):** re-cut as above (Stage 8 review, the author's choice).
*   **Repeating gym series:** the app never deletes or moves it. The calendar card names it
    once; the week view keeps following the calendar (G5).
*   **Kept gym workouts** (the athlete's own A/B/C workouts from their current plan, each
    with its own weekday): §3.
*   **Test weeks:** the test follows R1 and R2 (§1). R3 is not applied to the test, so the
    default week keeps "Tuesday leg day, Wednesday test", as in the author's own plan.
    Race week keeps today's fixed plan.
*   **Long-run day in the calendar:** Friday, unless the placement had to break a rule for a
    Friday long run; then Saturday, stored in the layout (§1, §2).
*   **Undo:** restores the plan and never deletes. The athlete pushes the calendar from the
    Plan screen as usual; to clean up the calendar, they change the days back (§8).

## Critical User Journeys (CUJs)

### CUJ 1: Change the days in a running plan (step 1)

*   **Given**: the marathon plan is running, generated on the usual days, with its events
    in Google Calendar. From next month the athlete can run Sunday and Tuesday and go to
    the gym Monday, Wednesday and Thursday.
*   **When**: they open Plan → Change my days, mark those days and the first week ("from
    Sun 14 Mar"), and tap Preview.
*   **Then**:
    *   The strip shows quality on Tuesday (Sunday would break R1) and easy on Sunday, leg
        day on Wednesday (P1), full body on Thursday (P2) and upper body on Monday (P3),
        each with its reason.
    *   The preview lists the changed weeks. "Use these days" stores a new version (Undo
        for 7 days).
    *   The calendar card for those weeks creates the new events and lists the old ones
        that no longer fit ("12 events no longer fit the plan; remove them in Google
        Calendar"). If the athlete's repeating gym event is still on Sun/Tue/Thu, the card
        says so in one line.
    *   The current week, and the weeks before the start week, stay as they are.

### CUJ 2: Fewer days, or days that don't fit (step 1)

*   **Given**: only five training days: runs Monday and Wednesday, gym Sunday and Tuesday,
    Thursday off.
*   **When**: they tap Preview.
*   **Then**: upper body on Sunday, leg day on Tuesday, and a note: "Full body left out: 2
    gym days." If the marked days break a rule (for example, run days Sunday and Thursday),
    the change is still made. A visible warning names the rule and says what the coach did
    instead ("the quality run is on Thursday; the calendar puts the long run on Saturday").

### CUJ 3: A re-plan keeps the days (step 1)

*   **Given**: a plan with changed days, and a new 5 km test that moves the paces.
*   **When**: the nightly job finds the update and the athlete approves "Coach suggests ·
    plan update".
*   **Then**: the remaining weeks get the new paces on the same days. The Plan screen's week
    summary and the days note stay. Nothing moves back to the default week, including the
    weeks before a start week that has not begun yet.

### CUJ 4: The hand-written plan is untouched (step 1)

*   **Given**: the current half-marathon plan from `data/program.json`, or stored in the
    database before v3-3b.
*   **When**: the athlete uses Today, Plan, the brief, the review and the calendar card
    after v3-3b is deployed.
*   **Then**: everything shows as before, including the week labels on every screen, the
    calendar card and the absence of "Change my days". No plan update or "Your plan changed"
    message appears because of the new code.

### CUJ 5: The calendar removes the old events (step 2)

*   **Given**: step 2 is deployed and the athlete changes their days again, as in CUJ 1.
*   **When**: the calendar card opens after "Use these days".
*   **Then**: the card lists the events to create and the app's own events to remove, and
    names the events it will leave (the repeating gym series, edited events, events without
    the app's mark). Nothing changes until the athlete taps "Write N changes to my
    calendar". The new events are written first; the old ones are then removed.

### CUJ 6: A new plan on chosen days (add-on)

*   **Given**: the half marathon is done and the athlete opens Plan → New plan.
*   **When**: they fill in the marathon and either leave the picker on the usual days or
    mark other days, and tap Preview.
*   **Then**: on the usual days the plan equals what the generator makes today and the strip
    shows Sun Upper body, Mon Quality, Tue Leg day, Wed Easy, Thu Full body. On other days
    the strip shows the coach's placement and any warning, as in CUJ 1.

## Technical Plan (Architecture)

Decided by the author: the days live **on each week**, as a layout built when the days are
chosen. Step 2's card may delete events that carry the app's tag and content mark and are
not part of a repeating series.

Weekdays use Python's numbering (Monday = 0 … Sunday = 6), as `StrengthWorkout.weekday`
does. "Earlier" and "first" always mean earlier in the **Sunday-to-Saturday** program week.

```text
STEP 1
 Change my days ──▶ POST /api/days/preview ──▶ plan_days.preview ──▶ week_layout.place(days), once
 (Run/Gym/Off,                                  weeks ≥ start week get the layout
  Sun–Thu, start)   POST /api/days/apply   ──▶ program_store (source 'replan', Undo 7 days)
                                           ──▶ calendar card for the changed weeks:
                                               create new-day events, list the old ones
                                                            │
                     Program.weeks[i].layout (None = today's fixed week)
                                                            │
      ┌───────────────────────────────┬─────────────────────┼──────────────────────────┐
      ▼                               ▼                     ▼                          ▼
 program.session_for(day)     Program.strength_       replan keeps each week's   program_store.fingerprint
 (Today, Plan, week view,     workout_on(day)         layout, the week summary   leaves out a None layout
  brief, review, proposals,   (calendar gym text,     and the days note
  calendar_plan)              morning brief)

STEP 2
 the same calendar card, opened with allow_delete ──▶ create and update first, then delete the
 app's own single, unedited events that no longer fit, only after the athlete's click

ADD-ON
 New plan form ──days──▶ POST /api/setup/preview ──▶ plan_generator.generate(days) ──▶ same layout
```

### §1. Data model: `src/coach/program.py` (step 1)

*   **`WeekLayout`** (new, frozen like the other plan models): which weekday holds each part
    of the week.
    *   `quality: int`, `easy: int`: the two run days chosen by §2.
    *   `upper: int | None`, `legs: int | None`, `full: int | None`: the gym days; None
        means that session is left out that week.
    *   `long_day: int | None`: 5 (Saturday) when §2 had to break a rule for a Friday long
        run, else None (Friday, as today).
    *   Validation: every run and gym day is Sunday to Thursday, and no day repeats.
*   **Which text goes where.** In a normal week the `monday` text goes on `quality` and
    the `wednesday` text on `easy`. In a 5 km test week the generator writes the short easy
    run into `monday` and the test into `wednesday`. The test goes on `easy`, unless
    `easy` is Sunday or Thursday (the day after or before the long run, R1/R2). Then the
    test goes on `quality` and the `monday` text on `easy`. A week is a test week when
    its `wednesday` text says so, which the app already decides (`_run_kind`). This mapping
    is part of the format, so it never changes for a stored plan.
*   **`ProgramWeek.layout: WeekLayout | None = None`.** None means today's fixed week, read
    by today's code. Every existing plan has None.
*   **`TrainingDays`** (new, an input type only, not stored): the athlete's marks, one of
    `run`, `gym`, `off` for each of Sunday to Thursday, with exactly two `run`. A week's
    marks can be read back from its layout (no layout means the default days).
*   **The field names `monday` and `wednesday` stay.** They are required in every stored
    plan and in `data/program.json`. Renaming them would make stored plans fail to load,
    and the app would fall back to a different plan.

### §2. Placing the sessions: `src/coach/engine/week_layout.py` (new, step 1)

*   **`DEFAULT_DAYS`** (defined in `program.py`, so the model can use it): Sunday gym,
    Monday run, Tuesday gym, Wednesday run, Thursday gym.
*   **Which gym sessions are kept:** 3 gym days → upper body, leg day, full body. 2 → upper
    body and leg day (full body is left out first). 1 → leg day, or full body if that one
    day is Thursday. 0 → none.
*   **The rules** (the only place they are defined; the long run is on Friday or Saturday,
    by feel, so each rule names the case it protects):
    *   **R1** The quality run is not on Sunday (the day after a Saturday long run).
    *   **R2** The quality run is not on Thursday (the day before a Friday long run).
    *   **R3** Leg day is not the day before the quality run, and not on Thursday (the day
        before a Friday long run).
    *   **P1** Leg day is on the calendar day after the quality run.
    *   **P2** Full body is on Thursday (the day before a Friday long run).
    *   **P3** Upper body is on the first gym day of the week.
    *   A rule about a session that is left out that week counts as met.
*   **How it chooses:** `place(days) -> Placement` runs once, when a change of days (or, in
    the add-on, a new plan) is built. It tries every arrangement: 2 choices of quality day
    × at most 6 ways to put the kept gym sessions on the gym days, so at most 12. It
    compares them **lexicographically**: fewer R1 breaks wins; if equal, fewer R2 breaks;
    then R3, P1, P2, P3. Remaining ties go to the earlier quality day, then to putting
    upper body, leg day and full body on the earliest gym days in that order.
*   **R1 always holds.** The two run days differ, so one of them is Monday to Thursday, and
    putting quality there meets R1. R1 still ranks first, so the quality run is never on
    Sunday.
*   **Long-run day:** `long_day` is Saturday if and only if the chosen arrangement breaks R2
    (quality on Thursday) or puts leg day on Thursday. The other R3 clause (leg day the day
    before quality) does not involve the long run.
*   **Warnings and reasons:** a broken R2, R3 or P1 gives a warning; a left-out session
    gives a note; every day of the strip gets a reason line. The exact texts are in the
    table in implementation item 2. Example warning: "Your run days are Sunday and
    Thursday, so the quality run is on Thursday and the calendar puts the long run on
    Saturday."
*   **The default days give today's week exactly:** Sunday upper body, Monday quality,
    Tuesday leg day, Wednesday easy, Thursday full body, no warning, `long_day` None. A test
    checks this. When stored, the default days are stored as **no layout** (§6), so they
    read exactly as today's fixed week.

### §3. Reading a day: `src/coach/program.py`, `src/coach/calendar_plan.py` (step 1)

*   Race week: unchanged (the race-week day plans come first, as today). Its gym days get
    `gym_role` from the weekday, like fixed weeks, so their calendar titles stay as today.
*   A week with `layout` None: today's code, unchanged.
*   A week with a layout:
    *   Friday and Saturday: the long run, "Friday or Saturday", as today.
    *   The run days show the `monday` and `wednesday` texts as §1 says. Each kind is
        found as today (quality, easy or test).
    *   The gym days show their session. Any other day from Sunday to Thursday is **rest**.
        Today every unknown day falls through to "Long run (Fri or Sat)"; a layout week
        never does.
*   **Gym names, one rule:**
    *   Code uses the roles `upper`, `legs` and `full` (`DaySession.gym_role`, new). Weeks
        without a layout (fixed weeks and race week) get the role from the weekday (Sunday
        upper, Tuesday legs, Thursday full).
    *   In the app, layout weeks show "Gym: Upper body", "Gym: Leg day" and "Gym: Full
        body". Weeks without a layout keep today's names (G6).
    *   Calendar event titles stay "Gym – Upper", "Gym – Legs" and "Gym – Full body" for
        both. `GYM_TITLES` is keyed by role, with the same three strings.
*   **Week labels:** weeks without a layout keep today's labels on every screen: "Quality"
    / "Easy" / "Long" on the phone's Plan screen; "Mon" / "Wed" / "Long" in the plan-update
    card and the New plan preview; the Streamlit column headers. Layout weeks show the day
    with the kind: "Quality · Tue" / "Easy · Thu" / "Long", and in a test week "Easy · <day>"
    for the `monday` column and "Test · <day>" for the `wednesday` column. One function,
    `services.plan.week_labels(week)`, gives them.
*   **The gym workout for a date** (`Program.strength_workout_on(day)`, new):
    *   For any week without a layout, race week included, it returns exactly
        `strength_workout(day.weekday())`, as today.
    *   On a layout week: the week's role → the workout at that role's usual weekday (upper
        6, legs 1, full 3), through `strength_workout(weekday)`. Generated workouts already
        sit on 6/1/3.
    *   **Kept workouts:** those on Sunday, Tuesday and Thursday take the upper, legs and
        full roles. A kept workout on any other weekday is not scheduled on layout weeks,
        and the preview warns about it. When a role has no kept workout, `plan_days` adds
        the generated workout for that role to the new plan version, at its usual weekday
        (§6). `program.py` stays a pure lookup.
    *   `calendar_plan` and `morning_brief` call `strength_workout_on`.
*   The week view, proposals, Today and the weekly review read `DaySession.title`, which is
    already layout-aware. Only the weekly review's gym tip changes (it counts the week's
    planned gym sessions instead of saying "all 3").

### §4. Re-planning keeps the days: `src/coach/engine/replan.py` (step 1)

*   The rebuild calls `generate()` as today, then copies each stored week's `layout` onto
    the rebuilt week with the same number. A week with no stored layout stays on the fixed
    week. Nothing is placed again: the test mapping in §1 follows the rebuilt week's own
    text.
*   It also keeps the stored plan's `weekly_structure` and its days note (the note that
    starts "Your days"), instead of the defaults `generate()` writes.
*   This holds when a change of days is pending: weeks before its start week keep their
    old layout (or none), and weeks from it keep the new one.

### §5. Storage and fingerprints: `src/coach/services/program_store.py` (step 1)

*   No database migration. Stored plans are JSON; the new field is optional.
*   `fingerprint()` leaves out `layout` when it is None, so every plan stored before v3-3b
    keeps its hash. Pending and dismissed plan updates are unaffected (G6). A test pins one
    pre-v3-3b plan's hash.

### §6. Change my days: `src/coach/services/plan_days.py` (new, step 1)

*   Only for generated plans (`origin` set). The hand-written plan has no "Change my days".
*   **Start weeks:** the earliest is the first week that starts after today and is not race
    week (this also covers a plan that has not started yet). The latest is the last taper
    week. The view offers every week in between.
*   **View:** the days in force in the earliest start week (from its layout; no layout means
    the default days), and the start weeks with their dates.
*   **Preview:**
    *   Refused (`DaysError`) when `from_week` is outside the start weeks, or when no week
        would change ("These are already your days from that week").
    *   It runs `place(days)` once. Every week from `from_week` through the last taper week
        gets the new layout, or **no layout** when the days are the default days. Race week
        keeps its fixed plan. A week "changes" when its stored layout differs from the new
        one.
    *   When a role has no kept workout, the generated workout for that role is added to
        the new version's gym workouts (§3).
    *   `weekly_structure` becomes: a header row `Until <Sun 13 Dec>`, the week before
        `from_week` described day by day, a header row `From <Sun 14 Dec>`, then the new
        days. The header rows use `kind="header"` and distinct `day` strings.
    *   Any old days note is removed, and a new one is added at the end of the notes:
        "Your days from <Sun 14 Dec>: <Sun gym, Mon run, …>." plus each warning.
*   **Apply:** follows `plan_updates.apply`. It reads the active plan with
    `program_store.active(target, file)`. It is refused (`DaysError`) if the fingerprint
    differs from the preview's, or if `from_week` has started in the meantime ("This week
    has started; choose the days again"). It saves through `program_store.replace` (source
    `replan`, note "Days changed from week N"), which keeps Undo working even when the
    active plan is still the file. It returns the version and the calendar range: the
    start of `from_week` to the race date.
*   **Undo** (7 days, existing): restores the previous version and never deletes. The
    athlete pushes the calendar from the Plan screen as usual. That card re-creates the
    old-day events. To clean up the calendar, the athlete changes the days back.

### §7. The calendar card after "Use these days": `src/coach/calendar_plan.py`, `src/coach/services/calendar_write.py`, `src/coach/integrations/gcal/writer.py` (step 1)

*   The card is the existing card that follows an applied plan update (`AppliedCard`: the
    calendar preview for a fixed range at 06:00 for 60 minutes, write, Undo), with one
    addition: a **leftovers** list. These are training events in the range that no change
    refers to, taken from `diff`'s own output. They are shown as one summary line ("N
    events no longer fit the plan; remove them in Google Calendar if you don't need them";
    N counts every leftover) plus one line per repeating series. The range is not editable.
    Other calendar cards do not ask for leftovers and look as today (G6).
*   The calendar read adds Google's `recurringEventId` to the fields it fetches, so a
    repeating series is named exactly.
*   **The content mark:** from step 1 on, every event the app creates or updates gets a
    private `coachHash`. It is computed by one shared function, `content_hash(title,
    start, description)`: the first 16 hex characters of the sha256 of `title[:500]`,
    `start` in UTC as ISO-8601, and `description[:MAX_TEXT]`, joined by the character
    U+001F. Writing and checking use the same function, and a test checks that a planned
    event and the same event read back from Google give the same value. `coachHash` is
    ignored when deciding whether an event is "up to date", so adding it causes no extra
    updates. Step 2 uses it to tell an event the athlete edited from one they did not.

### §8. Setup flow and API: `src/coach/api/app.py`, `web/` (step 1)

*   `GET /api/days`, `POST /api/days/preview` (`days`, `from_week`) and `POST
    /api/days/apply` (`{preview_id}`). Both POSTs require `X-Coach-Request: 1`. An invalid
    body gets the API's existing 422 answer (`{"error": "invalid", "fields": ["days"]}`).
    A refused preview or apply (`DaysError`) gets a 409 with `{"error": "<message>"}`, as
    the plan-update endpoints do.
*   The calendar preview request gains `leftovers: bool = False`. The app sets it only for
    the card it opens after "Use these days".
*   The "Change my days" card on the Plan screen (generated plans only): a day picker of
    five rows (Sunday to Thursday), each Run / Gym / Off, and a locked row "Fri / Sat: long
    run on one, rest on the other". A live line counts the run days, and Preview stays
    disabled until exactly two are chosen. Then the start-week choice, the preview (strip
    with reasons, start date, changed weeks, warnings), and "Use these days". Warnings use
    the caution style, not the muted grey used for notes.

### §9. Removing the app's own events (step 2)

*   **Delete is opt-in.** `calendar_plan.diff()` is unchanged. A separate pure function,
    `deletions(leftovers, *, today, first, last)`, picks the leftovers to remove.
    `calendar_write.preview(..., allow_delete=False, today=…)` calls it only when its
    caller passes `allow_delete=True`.
*   **The grant.** `POST /api/days/apply` records a delete grant for the caller: the
    returned range and an expiry 10 minutes later. A calendar preview with `allow_delete`
    uses delete only when its range equals a live grant for the same caller. Otherwise it
    ignores `allow_delete`, lists the leftovers, and says `"can_delete": false`. So after 10
    minutes or a server restart, the card still works, without delete. The plan's regular
    card, the card after a new plan or a plan update, any card after an Undo, and the
    "Coach suggests" single-day preview never delete.
*   **A leftover is removed only when all of these hold:**
    1.  it carries the app's tag (`adaptiveCoach`);
    2.  it is not part of a repeating series (`recurringEventId`, read since step 1);
    3.  its date is after today, and inside the card's range;
    4.  its `coachDate` equals the day it is on (an event moved by hand is left alone);
    5.  it carries a `coachHash`, and `content_hash` of its title, start time and
        description still equals it (an edited event is left alone; an event written
        before step 1 has no hash and is left alone).
*   Leftovers that fail any condition stay, and the card lists them.
*   **Writing:** `apply_changes` writes creates and updates first, then deletes. If any
    create or update in a program week (Sunday to Saturday) failed, it skips every delete
    in that week, because a session may have moved to another day of the same week. Each
    delete reads the event again first (the read now includes `recurringEventId`), and
    skips it as "stale" if it changed since the preview, is now repeating, or is no longer
    after today. Reads and deletes use the client's own retry (`execute(num_retries=3)`);
    creates and updates do not, so a retried timeout cannot create a duplicate. A delete
    answered 404 or 410 counts as already removed. The result reads "x new, y updated, z
    removed, n failed"; running the card again finishes the job, because the same inputs
    give the same changes.
*   **Audit:** the audit row records each deleted event's id, date and title in the
    database (not in the logs), so a mistaken removal can be found and restored from Google
    Calendar's bin.
*   The rule change is written into the places G9 lists.

### §10. New plan on chosen days (add-on)

*   `PlanRequest.days: TrainingDays | None = None`. Default or no days: no layout is
    written, and the output equals today's apart from the recorded generator version
    (G10). Other days: `place(days)` once; every week from week 1 through the taper gets
    the layout; race week keeps its fixed plan; `weekly_structure` and the days note
    describe the chosen week; the warnings join the plan's warnings.
*   The setup preview request takes an optional `days`. The setup view offers the default
    days. The plan preview adds the strip and the warnings. The New plan form reuses the
    day picker. The card after "Use this plan" asks for leftovers when the plan has
    layouts.

## Alternatives Considered

The author's decisions are recorded in
[concepts_brief.md → Author decisions after the review](./concepts_brief.md#author-decisions-after-the-review-2026-12-10),
in the supersession note at the top of this document, and in the review reports listed at
the top. "Following the review" means those reports.

### Alternative A: 2, 4 or 5 runs a week

*   **Pros**: fits athletes with less or more time; a 4th run would spread the marathon's
    50–60 km peak over more runs.
*   **Cons**: new run slots in the plan format, new volume tables and rules for each count,
    and a test matrix several times larger.
*   **Reason for Rejection**: Rejected by the author: 3 runs and 3 gym sessions is the
    shape the author wants and their maximum, so the extra format and rules would have no
    user.

### Alternative B: The athlete picks which gym workout goes on each day

*   **Pros**: no placement rules to get wrong; the athlete sees exactly what they chose.
*   **Cons**: the athlete has to know the spacing rules; a wrong pick (leg day before the
    quality run) goes unchecked.
*   **Reason for Rejection**: Rejected by the author: checked spacing matters more than
    manual control, so the coach places the sessions by the author's sequence (§2).

### Alternative C: A long-run day other than Friday or Saturday

*   **Pros**: needed by athletes whose weekend is Saturday–Sunday.
*   **Cons**: the long run's day enters the layout and the rules, and the Friday default in
    the calendar, the flexible Friday/Saturday pair and the Saturday weekly review all
    change.
*   **Reason for Rejection**: Rejected by the author for now: the cost buys nothing while
    the author is the only user. Revisit before other athletes use the app (roadmap v3-4).

### Alternative D: The days stored once on the plan (`PlanOrigin`, `weekly_structure` or `StrengthWorkout.weekday`)

*   **Pros**: the smallest change to the format.
*   **Cons**: changing the days rewrites how past weeks and the current week are read, which
    breaks "never the current week". A re-plan before a pending change would move the
    weeks in between.
*   **Reason for Rejection**: Rejected by the author, following the review: one stored value
    cannot describe a plan with two sets of days.

### Alternative E: One list of "from week N: these days" entries on the plan

*   **Pros**: the choice is stored once; the history of changes is in one place.
*   **Cons**: the placement (§2) would run every time a day is read, so improving the rules
    later would move sessions in plans the athlete already approved.
*   **Reason for Rejection**: Rejected by the author: approved plans must not change when
    the rules change, so the placement is stored on each week and built once. Only the
    fixed test mapping in §1 is applied when a day is read.

### Alternative F: Rename `monday` / `wednesday` to `quality` / `easy`

*   **Pros**: clearer names.
*   **Cons**: both are required fields; every stored plan version and `data/program.json`
    would fail to load, and the app would silently fall back to a different plan.
*   **Reason for Rejection**: Rejected while drafting, following the review: the clearer
    names are not worth breaking every stored plan. The layout says which day shows each
    text.

### Alternative G: Send the athlete's own change of days through "Coach suggests"

*   **Pros**: reuses the plan-update card, its Undo and its nightly check.
*   **Cons**: that pipeline keeps one pending update and expires the others at every check
    (nightly and on each page load); it notices only changes in text or km; and a "Dismiss"
    button on a change the athlete asked for reads as the coach refusing it.
*   **Reason for Rejection**: Rejected while drafting, following the review: the change
    would expire within hours. "Change my days" uses the v3-3a pattern instead (choose,
    preview, "Use these days", then the calendar card).

### Alternative H: Move the app's own events (patch their date) instead of deleting them

*   **Pros**: keeps the athlete's per-event edits (reminders, notes) and the event's ID;
    most of a change of days needs no rule change.
*   **Cons**: needs a pairing step between unmatched old and new events of the same kind
    in the same week; the delete path is still needed when a session disappears (3 gym
    days down to 2).
*   **Reason for Rejection**: Rejected by the author, who chose delete. Losing an event's
    edits is avoided by condition 5 in §9: an event whose title, start time or description
    changed is never deleted. Edits the hash does not cover (a reminder or colour) are
    lost; the audit row keeps the id so the event can be restored.

### Alternative I: Delete only events created by the app from v3-3b on

*   **Pros**: the athlete's own events are never deleted, even a one-off event the app later
    took over; the narrowest change to the rule.
*   **Cons**: the app cannot clean up events the athlete made and the app took over.
*   **Reason for Rejection**: Rejected by the author: any single, tagged event that still
    holds what the app wrote may be removed. In practice the content mark (§7) limits this
    to events the app wrote or updated from step 1 on. Older events are listed, not
    deleted. The hand-written plan, whose events are older, has no "Change my days".

### Alternative J: Ship the calendar delete together with "Change my days"

*   **Pros**: one release; no manual clean-up in between.
*   **Cons**: the delete and the rule change go out before the author has used the new
    days, and the events in use would not yet carry the content mark.
*   **Reason for Rejection**: Rejected by the author: the riskiest change (deleting events)
    ships separately and later, when the events in use already carry `coachHash`.

### Alternative K: A constraint solver, or a lookup table of every combination

*   **Pros**: would handle new rules or more day counts without new code paths.
*   **Cons**: more code and more tests than trying the at most 12 arrangements a week can
    have.
*   **Reason for Rejection**: Rejected while drafting: 12 arrangements are few enough to
    try them all.

### Alternative L: Store the days in the athlete profile, or work the layout out each time a day is read

*   **Pros**: no change to the plan format.
*   **Cons**: the choice is not versioned with the plan, a re-plan cannot see it, and a later
    rule change would move sessions in an approved plan without asking.
*   **Reason for Rejection**: Rejected while drafting, following the review: plan changes
    must be versioned and approved.

### Alternative M: A fixed sequence of placement rules instead of trying all arrangements

*   **Pros**: reads like the author's own description ("upper first, legs after quality,
    full before the long run").
*   **Cons**: every clash needs its own special case and fallback, and the order of those
    cases decides the outcome without being written down.
*   **Reason for Rejection**: Rejected by the author (supersession note 1): trying all
    arrangements and comparing them rule by rule gives the same answer for the normal week
    and a defined answer for every clash.

### Alternative N: The test always takes the quality day

*   **Pros**: one rule; the test always gets the best-protected day.
*   **Cons**: it moves the test from Wednesday to Monday on the default days, so those
    weeks would no longer equal today's (G6, G10).
*   **Reason for Rejection**: Rejected by the author (supersession note 3): the test stays
    on the easy day unless that day breaks R1 or R2.

### Alternative O: A new plan-version source `days`

*   **Pros**: the version history would name a change of days directly.
*   **Cons**: the `programs.source` check allows only file/generated/replan/restore, so on
    SQLite this needs a table-rebuild migration, and Undo covers only `replan`/`generated`.
*   **Reason for Rejection**: Rejected while drafting, following the review: source `replan`
    with the note "Days changed from week N" gives the same history with no migration.
    Nothing needs to tell the two kinds of version apart, because Undo never deletes.

### Alternative P: Make sessions easier when a rule breaks (quality → easy with strides, leg day → upper)

*   **Pros**: the week stays inside the spacing rules every time.
*   **Cons**: the change of days would change session content, which is the job of "Coach
    suggests", and the athlete would get a weaker plan without asking.
*   **Reason for Rejection**: Rejected by the author: the coach warns and does its best
    with the athlete's days, and never refuses.

### Alternative Q: Store which text goes on which day ("slots") instead of the run days

*   **Pros**: nothing is worked out when a day is read.
*   **Cons**: a re-plan that turns a normal week into a test week (or back) would have to
    run the placement again or store a test flag. A flag would duplicate the week's text,
    and the two could disagree.
*   **Reason for Rejection**: Rejected following the Stage 8 review: the layout stores the
    run days, and the fixed test mapping in §1 reads the week's own text.

### Alternative R: The New plan day picker first, "Change my days" later (the original staging)

*   **Pros**: the smallest first release; the picker sits on a form that already exists.
*   **Cons**: the author's next plan uses the default days, which write no layout. The new
    code would first run mid-plan, at the first change of days, which is the problem v3-3b
    exists to solve.
*   **Reason for Rejection**: Rejected by the author, following the Stage 8 review: step 1
    is "Change my days" without deletes; the picker is an add-on.

## Risks & Mitigations

| Risk | Mitigation |
|---|---|
| An approved card deletes an event the athlete still wants | Step 2 only, only in the card after "Use these days". Five conditions, including an unchanged content mark. A re-read before each delete. The audit row keeps id, date and title so the event can be restored from Google Calendar's bin |
| A partial write leaves a day without its session | Creates and updates run before deletes. All deletes in a week are skipped if any create or update in that week failed. Running the card again finishes the job |
| Delete leaks into another calendar path ("Coach suggests", the regular card, Undo) | `diff()` is unchanged. Delete is opt-in (`allow_delete`), granted only after "Use these days", and tested to stay off on every other path |
| A re-plan moves days, or drops the week summary | Re-plans copy each week's layout, the week summary and the days note (§4); tested, including with a pending change |
| A test lands the day before or after the long run | The test follows R1 and R2 (§1); tested for every pair of run days |
| The coach's warning and the calendar disagree about the long-run day | `long_day` is stored and used by the calendar (§1, §2) |
| Old plans or other calendar cards change after the deploy | A missing layout runs today's code. Fingerprints exclude a None layout. Leftovers are listed only when asked. Tests (G6) |
| A code rollback while a layout plan is active | Old code ignores the layouts and shows the default days. A plan version written by old code (restore, a plan update) drops the layouts for good. Avoid approving plan changes during a rollback, and change the days again afterwards |
| A preview taken just before midnight deletes "today's" event the next day | Each delete re-checks "after today" |
| The athlete's repeating gym series shows next to the new days | Stated in G5; the card names the series once |

## Non-Functional Requirements

*   **Security & privacy**
    *   Step 1 adds no write beyond today's (create and update after the athlete's click).
    *   Step 2 adds no new Google grant. Deleting uses the existing `calendar.events` write
        grant, only inside `services/calendar_write.apply`, only for a card opened with
        `allow_delete`, and only after the athlete's click (rule 4, narrowed). The LLM, the
        jobs and the sync never delete.
    *   Calendar data stays untrusted. `recurringEventId` is read only as "present or not".
        The tag, coach date and hash are compared as strings, never executed. Titles reach
        only the audit table, not `coach.logging`.
*   **Performance**: `place()` tries at most 12 arrangements once per change of days. A
    layout adds an estimated 100 bytes per week to each stored version. Step 2 adds one
    read per deleted event.
*   **Rollout**
    *   Each step ships as one build, the API and the PWA together in the same image. The
        request bodies reject unknown fields, so the PWA must never reach an older API.
    *   No database migration.
    *   The athlete's current plan is unaffected (no layout, same fingerprint, same
        calendar card), so deploying step 1 changes nothing the athlete sees until they
        change their days.
*   **Rollback**: see Risks & Mitigations. Revision rollback follows
    [docs/cloud-deployment.md](../../cloud-deployment.md).

## Additional Resources

*   [concepts_brief.md](./concepts_brief.md): the brainstorm, the Goldfish review and the
    author's decisions.
*   [CLAUDE.md](../../../CLAUDE.md), [docs/architecture.md](../../architecture.md) (the v2
    and v3 sections), [docs/coaching-methodology.md](../../coaching-methodology.md) ("Plan
    generator", "Re-planning"), [docs/roadmap.md](../../roadmap.md) (v3),
    [docs/security.md](../../security.md).

## Future Improvements

*   **Other long-run days** (for athletes whose weekend is Saturday–Sunday): make the
    long-run pair part of the layout before v3-4.
*   **A 4th run** for marathon peaks, if the 3-run peak proves too heavy.
*   **"Your calendar keeps moving"**: when the athlete moves the same session by hand
    several weeks in a row, offer "Change my days" (a suggestion, never a change).
*   **Two sessions on one day** (a run and gym), which needs a second session per
    `DaySession`.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Step 1 ships first and on its own. Step 2 starts after the author has applied at least
one change of days with step 1, so the events in use carry `coachHash` (Alternative J).
The add-on ships when a new plan on non-default days is wanted. Every file this plan
changes is listed below; files that only gain a docstring line are listed too. Weekdays
are Python's (Monday = 0 … Sunday = 6) in code; the API uses `sun`…`thu` keys. "Layout
week" means a week whose `layout` is set; "fixed week" means one without.

### Step 1: change my days in a running plan

#### 0. Golden fixtures (Create, first commit, before any code change)

*   **Type / Scope**: test fixtures and one test module.
*   **Proposed Changes**:
    *   `tests/fixtures/golden_v3_3a/` with three JSON files, recorded from today's code by
        a one-off script kept in the test module as a helper (not run in CI):
        *   `sessions.json`: `session_for` (kind, title, detail, flexible) for every day of
            two synthetic plans: one shaped like `data/program.json` (20 weeks, no
            `origin`) and one from `plan_generator.generate` for a half marathon, race week
            included.
        *   `calendar.json`: `planned_events` and the `diff` actions for both plans against
            a fixed list of synthetic `ExistingEvent`s (including race-week gym days).
        *   `fingerprints.json`: `program_store.fingerprint` of both plans.
    *   `tests/test_golden_v3_3b.py`: compares the current code's output with the three
        files. The calendar comparison ignores the new `coachHash` property only.
*   **Why**: G6 needs a "before" that survives the change (CUJ 4).

#### 1. `src/coach/program.py` (Modify)

*   **Type / Scope**: plan model and day lookup (pure).
*   **Proposed Changes**:
    *   `WeekLayout(_M)`: `quality: int`, `easy: int`, `upper: int | None = None`,
        `legs: int | None = None`, `full: int | None = None`, `long_day: Literal[5] |
        None = None`. A model validator checks that every run and gym day is in
        {6, 0, 1, 2, 3} and that no day repeats.
    *   `TrainingDays(BaseModel)` with `model_config = ConfigDict(frozen=True,
        extra="forbid")` and required fields `sun`, `mon`, `tue`, `wed`, `thu`, each
        `Literal["run", "gym", "off"]`; a validator for exactly two `run`;
        `weekday_marks() -> dict[int, str]`; `from_layout(layout | None) -> TrainingDays`
        (None gives `DEFAULT_DAYS`).
    *   `DEFAULT_DAYS = TrainingDays(sun="gym", mon="run", tue="gym", wed="run",
        thu="gym")`.
    *   `ProgramWeek.layout: WeekLayout | None = None`.
    *   `DaySession.gym_role: Literal["upper", "legs", "full"] | None = None`.
    *   `is_test_week(week) -> bool`: `_run_kind(week.wednesday, "easy") == "test"`.
    *   `text_days(week) -> tuple[int, int]`: the weekdays that show the `monday` and
        `wednesday` texts (§1).
    *   `session_for`:
        *   the race-week branch sets `gym_role` from `{6: "upper", 1: "legs", 3: "full"}`
            when its kind is `strength`;
        *   fixed weeks: today's body, plus `gym_role` from the same map on gym days
            (titles unchanged);
        *   layout weeks: the branch from §3 (titles "Gym: Upper body" / "Gym: Leg day" /
            "Gym: Full body"; rest days `kind="rest"`, title "Rest day").
    *   `Program.strength_workout_on(day: date) -> StrengthWorkout | None` (§3).
*   **Why**: the plan format carries the days, and one function answers "what is on this
    day" for every reader.

#### 2. `src/coach/engine/week_layout.py` (Create)

*   **Type / Scope**: pure engine module, no I/O.
*   **Proposed Changes**:
    *   `Placement`: a frozen dataclass with `layout: WeekLayout`, `left_out:
        tuple[str, ...]`, `reasons: tuple[str, ...]` (seven lines, Sunday to Saturday)
        and `warnings: tuple[str, ...]`.
    *   `place(days: TrainingDays) -> Placement`: the rules from §2 as named constants,
        the lexicographic comparison and the tie-breaks. It returns `layout.long_day = 5`
        exactly when R2 is broken or leg day is on Thursday.
    *   `describe(layout: WeekLayout | None) -> list[StructureDay]`: six rows, Sunday to
        Thursday plus "Friday / Saturday", for `weekly_structure`.
    *   Texts (the tests assert them):

        | Case | Text |
        |---|---|
        | R2 broken (warning) | "Your run days are <A> and <B>, so the quality run is on Thursday. The calendar puts the long run on Saturday." |
        | R3: leg day before quality (warning) | "Leg day is the day before the quality run: your gym days leave no other place for it." |
        | R3: leg day on Thursday (warning) | "Leg day is on Thursday. The calendar puts the long run on Saturday." |
        | P1 broken (warning) | "Leg day isn't the day after the quality run: that day isn't a gym day." |
        | Left out (note) | "<Full body / Leg day / Upper body> left out: <n> gym days." |
        | Reason: quality | "Quality run: not the day after or before the long run." |
        | Reason: easy | "Easy run: your other run day." |
        | Reason: upper | "Upper body: your first gym day." |
        | Reason: legs | "Leg day: the day after the quality run." (or "Leg day: the best day left.") |
        | Reason: full | "Full body: the day before a Friday long run." (or "Full body: your last gym day.") |
        | Reason: off | "Rest day." |
        | Reason: Fri/Sat | "Long run on Friday or Saturday; rest on the other." |

*   **Why**: one module defines the rules and the placement; "Change my days" and the
    add-on both use it.

#### 3. `src/coach/engine/replan.py` (Modify)

*   **Type / Scope**: re-planning rules (pure).
*   **Proposed Changes**: in the final `model_copy` (today `{"weeks": weeks, "notes":
    [...]}`):
    *   each rebuilt week gets the stored week's `layout` (same `week` number);
    *   `weekly_structure` is the stored plan's;
    *   `notes` keeps the stored plan's days note (the note that starts "Your days") before
        the new re-plan note.
*   **Why**: re-plans keep each week's layout, the week summary and the days note (G4,
    CUJ 3). "Off-track" and "new fitness" are the two re-plan triggers in
    `docs/coaching-methodology.md` → "Re-planning".

#### 4. `src/coach/services/program_store.py` (Modify)

*   **Type / Scope**: plan versions service.
*   **Proposed Changes**: `fingerprint()` dumps the plan, removes `"layout"` from each week
    where it is None, then hashes as today.
*   **Why**: plans stored before v3-3b keep their hash (G6).

#### 5. `src/coach/calendar_plan.py` (Modify)

*   **Type / Scope**: plan → calendar events (pure).
*   **Proposed Changes**:
    *   `GYM_TITLES: dict[str, str]` keyed by role, with today's strings;
        `plan_for_day` uses `GYM_TITLES[s.gym_role]` and falls back to "Gym" only when
        `gym_role` is None.
    *   `_gym_description` and `plan_for_day` call `program.strength_workout_on(s.date)`.
    *   `planned_events` passes `long_run_weekday = week.layout.long_day` when the week has
        a layout and `long_day` is set, else 4 (Friday).
    *   `content_hash(title: str, start: datetime, description: str) -> str` (§7).
        `PlannedEvent.private_props()` adds `"coachHash"`. `_same()` skips `coachHash`
        when it compares private properties.
    *   `ExistingEvent.recurring_id: str | None = None` (truncated like `event_id`).
    *   `Leftovers`: a frozen dataclass with `events: tuple[ExistingEvent, ...]` and
        `series: tuple[SeriesLine, ...]`, where `SeriesLine(title, weekday, count)` groups
        the events with the same `recurring_id`.
    *   `leftovers(changes, existing) -> Leftovers`: training events in `existing` that no
        change refers to.
    *   The module docstring's "the long run is on Friday" line also mentions `long_day`.
*   **Why**: event titles, descriptions and the long-run day follow the layout; the card
    after "Use these days" lists leftovers; step 2 gets its content mark.

#### 6. `src/coach/integrations/gcal/writer.py` (Modify)

*   **Type / Scope**: Google Calendar writer.
*   **Proposed Changes**: add `recurringEventId` to `EXISTING_FIELDS`; `to_existing` sets
    `recurring_id`.
*   **Why**: name a repeating series exactly (§7).

#### 7. `src/coach/services/calendar_write.py` (Modify)

*   **Type / Scope**: calendar preview / apply service.
*   **Proposed Changes**: `preview(..., leftovers: bool = False)`; when True,
    `Preview.leftovers: Leftovers | None` is set from `calendar_plan.leftovers`, else None.
*   **Why**: §7; other cards are unchanged (G6).

#### 8. `src/coach/morning_brief.py` (Modify)

*   **Type / Scope**: morning brief text (pure).
*   **Proposed Changes**: `program.strength_workout_on(s.date)` instead of
    `strength_workout(s.date.weekday())`.
*   **Why**: the brief names the gym workout for the day's role on a layout week.

#### 9. `src/coach/services/plan_days.py` (Create)

*   **Type / Scope**: service.
*   **Proposed Changes**:
    *   `DaysError(Exception)`: raised when a preview or apply is refused (§6); the API maps
        it to 409.
    *   `days_view(program, today) -> dict`:
        `{"can_change": bool, "days": {"sun": …, "thu": …}, "start_weeks": [{"week": int,
        "start": "YYYY-MM-DD"}]}`. `can_change` is False for a hand-written plan or when
        there is no start week; the earliest start week uses `services.plan.next_sunday`.
    *   `DaysPreview`: a frozen dataclass with `program: Program` (the new version),
        `base_hash: str`, `from_week: int`, `placement: Placement`, `changed_weeks:
        tuple[int, ...]`.
    *   `preview(program, days, from_week, today) -> DaysPreview`: §6, including the added
        generated workouts and the kept-workout warning "Your workout '<name>' is set for
        <day>. With chosen days, only workouts set for Sunday, Tuesday or Thursday are
        scheduled, so this one is not."
    *   `preview_view(p: DaysPreview) -> dict`: `{"from": {"week", "start"}, "strip":
        [{"day": "Sun", "kind": "strength"|"quality"|"easy"|"long"|"rest", "title": str,
        "reason": str}] × 7, "warnings": [str], "notes": [str], "weeks": [{"week",
        "start"}]}`.
    *   `apply(target, file, preview, today) -> tuple[int, dict[str, str]]`: §6, following
        `plan_updates.apply` (`program_store.active`, the fingerprint check,
        `program_store.replace`). It returns the version and `{"start": …, "end": …}`.
*   **Why**: G1–G4, using the v3-3a and plan-update patterns.

#### 10. `src/coach/services/plan.py` (Modify)

*   **Type / Scope**: Plan screen view model.
*   **Proposed Changes**:
    *   `week_labels(week, *, style: Literal["plan", "short"]) -> tuple[str, str, str]`:
        for a fixed week, `("Quality", "Easy", "Long")` for `"plan"` and `("Mon", "Wed",
        "Long")` for `"short"`; for a layout week, the §3 day labels in both styles.
    *   Each week row adds `"labels": [str, str, str]` (`style="plan"`).
    *   The view adds `"can_change_days": bool`.
*   **Why**: G5 on the Plan screen; weeks without a layout keep today's labels (G6).

#### 11. `src/coach/services/plan_setup.py` (Modify)

*   **Type / Scope**: plan setup and plan-update views.
*   **Proposed Changes**: `replan_view` takes each change's labels from
    `week_labels(week, style="short")`, looking up the week in `result.program` by
    number, instead of the fixed `("Mon", "Wed", "Long")`. `plan_view` and `summary`
    use the same helper (no visible change until the add-on writes layouts).
*   **Why**: the plan-update card on a layout plan labels a Tuesday quality run "Quality
    · Tue", not "Mon" (G5, CUJ 3).

#### 12. `src/coach/api/app.py` (Modify)

*   **Type / Scope**: Starlette API.
*   **Proposed Changes**:
    *   `DaysBody(BaseModel)`, `extra="forbid"`, strict: `days: TrainingDays`, `from_week:
        int = Field(ge=1, le=60)`. `_write_body` then returns the existing 422 with
        `fields: ["days"]` for any invalid choice, with no new code.
    *   `_days: _Previews[DaysPreview] = _Previews()`, next to `_plans`.
    *   `GET /api/days` → `plan_days.days_view`.
    *   `POST /api/days/preview` → `{"id": str, **preview_view(...)}`; `DaysError` → 409
        `{"error": str}`.
    *   `POST /api/days/apply` (`ApplyBody`) → `{"version": int, "calendar": {"start",
        "end"}}`, the `PlanUpdateApplied` shape; `DaysError` → 409.
    *   Both POSTs require `X-Coach-Request: 1`, as every POST does.
    *   `PreviewBody.leftovers: bool = False`, passed to `calendar_write.preview`.
        `_preview_json` adds `"leftovers": {"count": int, "series": [{"title",
        "weekday", "count"}]}` only when it was asked for.
*   **Why**: G1, G3, G7.

#### 13. `src/coach/ui/today_tab.py` (Modify)

*   **Type / Scope**: Streamlit (local only).
*   **Proposed Changes**: the column headers stay as today. For a layout week, each run
    cell starts with its `week_labels(week, style="short")` label ("Quality · Tue: …").
    `weekly_structure` header rows (`kind="header"`) render as bold lines.
*   **Why**: the local dashboard reads the same plan; it gets no day picker (non-goal).

#### 14. `src/coach/weekly_review.py` (Modify)

*   **Type / Scope**: weekly review rules (pure).
*   **Proposed Changes**: the gym tip (today "Fit in all 3 gym sessions…") uses the number
    of gym sessions planned that week. `_next_week_sessions` keeps showing a flexible long
    run on Friday; on a `long_day` 5 week it shows "Long run (Saturday)".
*   **Why**: CUJ 2 (2 gym days) and the Saturday long run.

#### 15. `src/coach/ui/calendar_writer.py` (Modify)

*   **Type / Scope**: Streamlit calendar card (local).
*   **Proposed Changes**: the caption "Saturday stays free (the long run is on Friday)"
    adds "unless the plan says Saturday that week".
*   **Why**: the caption would be wrong on a `long_day` 5 week.

#### 16. `web/src/components/DayPicker.tsx`, `web/src/components/ChangeDays.tsx` (Create)

*   **Type / Scope**: React components.
*   **Proposed Changes**:
    *   `DayPicker`: five rows (Sun–Thu), each a three-button segmented control Run / Gym /
        Off with `aria-pressed` and 48 px targets, using the DESIGN.md colour and type
        tokens; the locked row "Fri / Sat: long run on one, rest on the other"; a live line
        "Choose 2 run days (1 chosen)"; `onChange(days)`; `valid` when exactly two days are
        Run.
    *   `ChangeDays`: the §8 card (picker, start-week select from `start_weeks`, preview
        with strip, start date, changed weeks and warnings in the caution style, "Use these
        days"). On apply it renders `AppliedCard` with the returned `PlanUpdateApplied` and
        `leftovers`.
*   **Why**: G1, G3, G7; the picker is reused by the add-on.

#### 17. `web/src/components/PlanUpdates.tsx`, `web/src/components/PreviewList.tsx`, `web/src/screens/Plan.tsx`, `web/src/lib/types.ts`, `web/src/lib/api.ts` (Modify)

*   **Type / Scope**: React and the hand-mirrored types.
*   **Proposed Changes**:
    *   `AppliedCard` is exported and gains `leftovers?: boolean`, passed to the calendar
        preview.
    *   `PreviewList`: when `preview.leftovers` is set, the §7 summary line and one line
        per series.
    *   `Plan`: week rows show `labels`; the `ChangeDays` card when `can_change_days`;
        `weekly_structure` rows with `kind === "header"` render as headings, keyed by
        index.
    *   Types: `TrainingDays`, `DaysView`, `DaysPreview` (the item 9 and 12 shapes),
        `CalendarPreview.leftovers?`, `PlanWeek.labels`, `PlanView.can_change_days`. API:
        `getDays`, `previewDays`, `applyDays`, and `leftovers` on `previewCalendar`.
*   **Why**: the hand-mirrored types change together with the services and the API
    (CLAUDE.md).

#### 18. Tests, step 1 (Create / Modify)

*   `tests/engine/test_week_layout.py` (Create):
    *   the default days give today's placement, with no warning;
    *   CUJ 1 and CUJ 2;
    *   R1 is never broken, for every valid choice of days (all 10 run pairs × every gym
        mark);
    *   R2 alone (runs Sun + Thu, no gym): quality Thursday, `long_day` 5, the R2 text;
    *   R3 alone (runs Sun + Wed, gym Tue + Thu): the R3 texts and `long_day` as §2 says;
    *   the lexicographic comparison: an arrangement with one R2 and one P1 break wins
        over one with a single R1 break;
    *   a rule about a left-out session counts as met;
    *   2 / 1 / 0 gym days, including one gym day on Thursday → full body;
    *   the same input always gives the same output.
*   `tests/test_program.py` (Modify):
    *   `session_for` on a layout week: each run day, each gym role, an Off day is rest,
        Friday and Saturday show the long run "Friday or Saturday";
    *   the test mapping (§1) for every pair of run days;
    *   a fixed week gives today's output plus `gym_role` from the weekday; race-week gym
        days get `gym_role`;
    *   `strength_workout_on` for generated and kept workouts, on layout weeks, fixed
        weeks and race week;
    *   `TrainingDays` rejects missing keys, extra keys and a run count other than 2.
*   `tests/test_golden_v3_3b.py` (item 0).
*   `tests/engine/test_replan.py` (Modify): layouts, `weekly_structure` and the days note
    are kept after an off-track and a new-fitness re-plan; with a pending change, weeks
    before its start week keep the old layout; a week that turns into a test week maps
    the test by §1.
*   `tests/services/test_program_store.py` (Modify): the pinned pre-v3-3b hash is
    unchanged; a plan with layouts hashes differently from the same plan without them.
*   `tests/services/test_plan_days.py` (Create):
    *   refused for a hand-written plan, for `from_week` outside the start weeks, and when
        nothing would change;
    *   only weeks from `from_week` change; race week keeps its fixed plan; the default
        days store no layout;
    *   `weekly_structure` header rows and the days note;
    *   the generated workout is added for a role with no kept workout;
    *   apply is refused after a plan change or once `from_week` has started; apply on a
        plan that is still the file keeps Undo working; the calendar range ends on the
        race date.
*   `tests/services/test_plan_setup.py` (Modify): `replan_view` labels on a layout plan.
*   `tests/api/test_days_api.py` (Create): the three endpoints; the header requirement;
    the one-time id and its 10-minute expiry; 422 with `fields: ["days"]`; 409 for a
    `DaysError`.
*   `tests/api/test_plan_api.py` (Modify): `labels` for a fixed week are "Quality", "Easy",
    "Long"; `can_change_days` is False for a hand-written plan; Undo after a change of days
    restores the plan.
*   `tests/test_calendar_write.py` (Modify):
    *   gym titles and descriptions by role on a layout week; today's titles on fixed weeks
        and race week;
    *   `long_day` puts the long-run event on Saturday;
    *   `content_hash`: a pinned value, and the same value for a planned event and the
        event read back through `to_existing(event_body(...))`;
    *   the `private_props()` assertion gains `coachHash`; `_same` ignores it (an
        up-to-date event without it gives no update);
    *   `recurringEventId` is read into `recurring_id`;
    *   `leftovers` only when asked; two series are listed apart; the preview JSON has no
        `leftovers` key when not asked.
*   `tests/test_daily.py` (Modify): the morning brief names the gym workout on a layout
    week.
*   `tests/test_coach_feedback.py` (Modify): the weekly review's gym tip with 2 gym days.
*   `web/src/lib/api.test.ts` (Modify): the `/api/days*` calls and `leftovers`.

#### 19. Docs, step 1 (Modify)

*   `docs/coaching-methodology.md`: a section "Your training days (v3-3b)": "Change my
    days", R1–R3 and P1–P3, what is left out first, and test weeks. The "Not yet" line
    about training days and the number of runs is removed.
*   `docs/architecture.md`: `WeekLayout`, `engine/week_layout.py`, `services/plan_days.py`,
    and the rule that readers use `session_for` / `strength_workout_on`, never the weekday.
*   `docs/data-model.md`: the plan JSON's optional `layout` per week, the fingerprint rule,
    and the `coachHash` event property.
*   `docs/security.md`: the private properties (adds `coachHash`) and the fetched fields
    (adds `recurringEventId`).
*   `docs/roadmap.md`: the v3-3b row becomes "Choose your training days (3 runs + up to 3
    gym)", split into v3-3b-1 (step 1: change my days), v3-3b-2 (step 2: calendar delete)
    and the add-on.
*   `CLAUDE.md`: the v3 bullet names `engine/week_layout.py`, `services/plan_days.py` and
    the layout; "falls back to the program's weekdays" becomes "falls back to the plan's
    days".

### Step 2: the calendar removes the old events

#### 20. `src/coach/calendar_plan.py` (Modify)

*   **Type / Scope**: plan → calendar events (pure).
*   **Proposed Changes**: `Action` gains `"delete"`; `Change.planned: PlannedEvent | None`.
    `deletions(leftovers: Leftovers, *, today, first, last) -> list[Change]` with the five
    conditions from §9. `diff()` itself is unchanged.
*   **Why**: G8, without touching other callers of `diff()` (`services/proposals.py`).

#### 21. `src/coach/integrations/gcal/writer.py` (Modify)

*   **Type / Scope**: Google Calendar writer.
*   **Proposed Changes**:
    *   `EVENT_FIELDS` adds `recurringEventId`, so the re-read can see a series.
    *   `apply_changes(service, calendar_id, changes, tz_name, *, today)`: creates and
        updates first, then deletes, skipping every delete in a program week where a create
        or update failed (§9).
    *   Before each delete, `events.get` reads the event again; the delete is skipped as
        stale when §9 says so.
    *   `events.get` and `events.delete` use `execute(num_retries=3)`; insert and patch do
        not. A 404 or 410 on delete counts as deleted.
    *   The error text for a delete uses `change.existing.day`.
    *   `WriteResult.deleted: int` and `deleted_events: list[tuple[str, date, str]]` (id,
        date, title) for the audit.
    *   The module docstring states the narrowed rule and keeps the existing note that
        `upsert_tagged_event` removes its own duplicates.
*   **Why**: the only place that writes to Google.

#### 22. `src/coach/services/calendar_write.py` (Modify)

*   **Type / Scope**: calendar preview / apply service.
*   **Proposed Changes**: `preview(..., allow_delete: bool = False, today: date | None =
    None)` adds `deletions(...)` only when `allow_delete` is True (`today` is then
    required). `apply` passes `today` to `apply_changes`. The audit details add
    `"deleted"` and `"deleted_events"`. The docstring states the narrowed rule.
*   **Why**: G8, and the audit.

#### 23. `src/coach/api/app.py` (Modify)

*   **Type / Scope**: Starlette API.
*   **Proposed Changes**:
    *   `_delete_grants: dict[str, tuple[date, date, float]]` keyed by caller, set by
        `days_apply` (range and expiry, `PREVIEW_TTL_S`).
    *   `PreviewBody.allow_delete: bool = False`. `calendar_preview` passes it on only when
        the range equals a live grant for the caller; the preview JSON adds `"can_delete":
        bool`.
    *   `_change` and `_preview_json` handle `delete` (title and date from the existing
        event) and count it; `calendar_apply` adds `"deleted"` to its response.
    *   The comment "Nothing is ever deleted" becomes the narrowed rule.
*   **Why**: G8, and the fallback in §9.

#### 24. `src/coach/ui/calendar_writer.py` (Modify)

*   **Type / Scope**: Streamlit calendar card (local).
*   **Proposed Changes**: every `c.planned.…` access gets a None branch; a `delete` shows
    as "Remove: <day> · <title>". The Streamlit card never passes `allow_delete`; the branch
    satisfies the strict type check.
*   **Why**: `Change.planned` becomes Optional.

#### 25. `web/src/components/PlanUpdates.tsx`, `web/src/components/ChangeDays.tsx`, `web/src/components/PreviewList.tsx`, `web/src/lib/types.ts`, `web/src/lib/api.ts` (Modify)

*   **Type / Scope**: React and types.
*   **Proposed Changes**: `AppliedCard` gains `allowDelete?: boolean`; `ChangeDays` sets it.
    `PreviewList` labels `delete` as "Remove", counts it, lists the events it will leave,
    and keys rows by action, date and title. `WriteResult.deleted`, `CalendarPreview.
    can_delete`, and the `delete` action in the types.
*   **Why**: G8.

#### 26. Tests, step 2 (Modify)

*   `tests/test_calendar_write.py`:
    *   `CalendarFake.execute(self, num_retries: int = 0)` and a recording `delete`;
    *   `deletions` only when all five conditions hold, and each failing condition alone
        keeps the event: a tagged event in a repeating series, a hand-moved event, an
        edited event, an event without `coachHash`, an event dated today;
    *   no deletes without `allow_delete`, including the proposal path;
    *   the write order; all deletes of a week are skipped after a create in that week
        failed; the re-read skips a changed event; `num_retries` only on get and delete;
        404 counts as deleted; `deleted` is counted.
*   `tests/api/test_days_api.py`: `allow_delete` is ignored (`can_delete` false) without
    a grant, after 10 minutes, for another caller, and for a different range;
    `calendar_apply` returns `deleted`.

#### 27. Docs, step 2 (Modify)

*   `CLAUDE.md` rule 4: "Never delete events, with one exception (v3-3b): the calendar card
    opened after "Use these days" may delete a training event after the athlete's click,
    only when it has the app's tag, is not part of a repeating series, is dated after today
    and inside the card's range, its `coachDate` equals its date, its `coachHash` still
    matches, and it no longer fits the plan." The existing sentence on the tagged weekly
    events removing their own duplicates stays.
*   `docs/architecture.md`: the narrowed delete rule in the approval flow.
*   `docs/security.md`: the delete scope, the grant and the audit; the proposal path keeps
    "nothing deleted".
*   `docs/coaching-methodology.md`: the card after "Use these days" removes the app's old
    events.
*   `docs/roadmap.md`: the v3-3b-2 row.

### Add-on: choose the days for a new plan (sketch)

To be detailed when the add-on starts. Expected files:

*   `src/coach/engine/plan_generator.py`: `PlanRequest.days`, §10; `GENERATOR_VERSION =
    "v3-3b"`.
*   `src/coach/services/plan_setup.py`: `build(..., days)`, `setup_view` `default_days`,
    `plan_view` strip and warnings.
*   `src/coach/api/app.py`: `SetupBody.days: TrainingDays | None` (422 on invalid);
    `setup_create` unchanged.
*   `web/src/components/NewPlan.tsx`: the `DayPicker`, the strip, and `AppliedCard`-style
    leftovers when the plan has layouts; `types.ts`, `api.ts`.
*   Tests: default days equal `days=None` except `origin.version` (G10); other days put a
    layout on every training and taper week and none on race week; the setup API.

### Verification Plan

*   **Unit tests**: `.venv/Scripts/python.exe -m pytest`, all pass, with synthetic data
    only and no network.
*   **Coverage**: `.venv/Scripts/python.exe -m pytest -m "not slow" --cov=coach
    --cov-branch`. `engine/week_layout.py` and `services/plan_days.py` reach at least 95%
    branch coverage.
*   **Static analysis**: `.venv/Scripts/python.exe -m ruff check .`,
    `.venv/Scripts/python.exe -m ruff format --check .`, `.venv/Scripts/python.exe -m mypy`.
*   **Web**: `cd web && npm run lint && npm test && npm run build`.
*   **Golden checks (G6)**: `tests/test_golden_v3_3b.py` (item 0) passes after every step.
*   **In the browser, on demo data**: a synthetic database (`coach.synthetic`), a generated
    plan made active (`coach.plan_generate --out …` then `coach.active_plan activate …`),
    `coach.api` and `npm run dev`. Check CUJ 1–3 up to the calendar card: the picker, the
    preview, "Use these days", the labels on Plan and Today, and Undo; and CUJ 4 with the
    hand-written plan. The calendar card itself refuses demo data, so its create, list and
    delete behaviour (CUJ 1, CUJ 5) is covered by the fake Google service in
    `tests/test_calendar_write.py`. No live Google call without the author's approval.

--------------------------------------------------------------------------------

*Drafted with EGM*
