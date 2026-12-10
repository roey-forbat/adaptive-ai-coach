**Status: resolved** (2026-12-10). The author accepted every PROPOSE FIX, with R2 as proposed: the test follows R1 and R2, not R3. The fixes are applied to training_days.md.

# Goldfish Annotated Review Report

**Target:** [`training_days.md`](./training_days.md) (lines 1–584, FeatureRange; Stage 7,
round 1)

Raw findings: [critic_report.md](./critic_report.md). Where a fix also closes a Stage 5 (`Z…`) or
Stage 6 (`C…`) finding, that is noted. Categories:

* **PROPOSE FIX**: valid, with an edit.
* **ESCALATE**: needs the author's knowledge or choice.
* **CONTEST**: inaccurate, with evidence.
* **DECLINE**: a Nit, recorded and not fixed.

Summary: 1 ESCALATE, 13 PROPOSE FIX (Majors), 15 PROPOSE FIX (Nits), 8 DECLINE, 0 CONTEST.

## Prioritized Findings & AI Suggestions

### [R2] [`egm-design`] - Severity: Major
*   **Affected Scope:** Q3, §2 `layout_for_week`, R2/R3
*   **Discrepancy Description:** In a test week the test stays on the easy day. R2/R3 look
    only at the quality day. With runs on Mon + Thu, the 5 km test lands on Thursday, the
    day before a Friday long run, with no warning. Leg day (Tuesday) is also the day before
    the test on Wednesday, even with the default days, which goes against the generator's
    own note "No heavy leg work the day before the long run or a quality session". Step 2
    has no stored test-week flag.
*   ***AI Suggestion:*** **ESCALATE** for the coaching part, **PROPOSE FIX** for the rest.
*   ***Justification:*** "Test on the easy day" was the author's choice, made so that
    default-day plans stay as they are today. Applying R1/R2 to the test changes nothing for
    the default days (Wednesday passes both). The author's own week does put leg day before
    the test, so applying R3 to the test would move the default test week. That is a
    coaching choice, not a document fix.
*   ***Proposed Edit:***
    *   Location: §2, Q3, supersession note 3.
    *   Change: "The test goes on the easy day unless that day breaks R1 or R2; then it
        takes the quality day; if both break, the same R1-before-R2 order and warning
        apply." R3 is **not** applied to the test, so the default week keeps "Tuesday leg
        day, Wednesday test", as in the author's plan (needs the author's confirmation).
        For step 2, the generator stores the test flag: add `ProgramWeek.test: bool = False`
        (written only on layout weeks, left out of the fingerprint when False).

### [R1] [`egm-design`] - Severity: Major
*   **Affected Scope:** §1 `PlanOrigin.days`, §5, §8, G7
*   **Discrepancy Description:** Step 2 sets `origin.days` at once. A re-plan before
    `from_week` rebuilds the weeks in between on the new days, and the update card does not
    show it.
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z1, C1)
*   ***Justification:*** One plan-wide value cannot describe a plan with two sets of days.
*   ***Proposed Edit:***
    *   Location: §1, §5, §8, items 1, 4, 21.
    *   Change: remove `PlanOrigin.days`. Each week's days are its stored layout. A re-plan
        keeps the stored layout of each rebuilt week (by week number) and recomputes only
        the test-week slot swap from it. A rebuilt week with no stored layout stays on the
        default week. `days_view` reads next week's layout. Add the test "a re-plan between
        apply and `from_week` leaves the weeks in between unchanged". `WeekChange` gains the
        old and new quality and easy days, so the card can show a change of days.

### [R5] [`egm-design`] - Severity: Major
*   **Affected Scope:** §9, G8, G9, NFR Security
*   **Discrepancy Description:** Delete inside the shared `diff()` reaches every preview,
    including the "Coach suggests" single-day preview (`services/proposals.py:121-130`).
    `docs/security.md:83` promises "nothing deleted" on that path.
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z2)
*   ***Proposed Edit:*** `diff()` is unchanged. A separate pure function
    `deletions(changes, existing, *, today, first, last)` returns the events to delete.
    `calendar_write.preview(..., allow_delete=False)` calls it only when the caller asks:
    the calendar card opened right after "Use these days", or after an Undo of a change of
    days. Every other preview never deletes, the proposal path included, so
    `docs/security.md:83` stays true. G9 says so.

### [R4] [`egm-design`] - Severity: Major
*   **Affected Scope:** §9 delete conditions
*   **Discrepancy Description:** The five conditions catch moved events but not edited ones.
    A tagged event the athlete retitled, retimed or added notes to can still be deleted.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** The author chose "tagged and not repeating". An event that no longer
    looks like the app's (title, time or description changed) is the athlete's own again. Deleting it
    would lose their edits, which the choice did not ask for.
*   ***Proposed Edit:*** Add a sixth condition: the event's title, start time and
    description still equal what the app last wrote. Store a short hash of
    title + start time + description as a new private property `coachHash` whenever the app
    creates or updates an event. Events written before v3-3b have no hash; for those, the
    title must be one of the app's titles and the description must end with the app's
    footer. Any other event is listed as a leftover, not deleted.

### [R3] [`egm-design`] - Severity: Major
*   **Affected Scope:** §1, §2 warning, Q4
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z4, C3)
*   ***Proposed Edit:*** `WeekLayout.long_day: int | None` (4 or 5). `place()` sets 5
    (Saturday) when R2 or R3 is broken for a Friday long run, and None otherwise. None means
    Friday, as today. It is left out of the fingerprint when None. `plan_for_day` passes it
    to the existing `long_run_weekday` parameter. The week view keeps "Friday or Saturday".

### [R6] [`egm-design`] - Severity: Major
*   **Affected Scope:** §9 `apply_changes`, NFR
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z N1)
*   ***Proposed Edit:*** Creates and updates run before deletes. A delete is skipped for any
    day whose create failed. A 403 or 429 rate-limit answer is retried with backoff (3
    tries) and then counted as failed. The result line shows "x new, y updated, z removed,
    n failed"; running the preview again finishes the job, because the diff gives the same
    result each time.

### [R7] [`egm-design`] - Severity: Major
*   **Affected Scope:** G5, CUJ 2, Q1
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** This is a real limit of "the calendar is the truth". Hiding it in
    G5 would mislead.
*   ***Proposed Edit:*** G5 and CUJ 2 add: "While the athlete's own repeating gym event is
    still on the old days, the week view shows it too (the calendar wins). The calendar
    preview says so once and names the series." The step-1 preview shows that note too
    (see R11).

### [R11] [`egm-structural`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX (with Z N3)
*   ***Proposed Edit:*** Move "Step 1 has no delete" out of §9 into a new §9a "Calendar
    leftovers (step 1)". Leftovers are one summary line taken from `diff`'s own output
    (existing training events no change refers to), plus one line per repeating series.
    No Streamlit change. CUJ 2's "Then" mentions it.

### [R8] [`egm-design`, `egm-structural`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Every "Reason for Rejection" names the deciding trade-off and links
    the record: [concepts_brief.md → Author decisions after the review](./concepts_brief.md#author-decisions-after-the-review-2026-12-10)
    or this document's supersession note. Specifically:
    *   H (move): "Moving keeps the athlete's own edits to an event and needs no rule
        change. It was rejected because …". The author gave no reason beyond choosing
        delete; record that as "author's choice; the edit-protection condition (R4) covers
        the edits".
    *   I: size the accepted risk: "only single, tagged events whose content the app wrote
        last (R4)".

### [R10] [`egm-structural`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Add Alternatives entries:
    *   "A fixed sequence of placement rules instead of trying all arrangements" (supersession 1);
    *   "The test always takes the quality day" (supersession 3);
    *   "A new `programs.source = 'days'`" (rejected: needs a table-rebuild migration on
        SQLite and loses Undo; `replan` plus a note does the job);
    *   "Downgrade the content (quality → easy with strides) when a rule breaks" (rejected:
        the author's rule is "warn and do its best", and changing session content belongs to
        "Coach suggests").

    Each entry gets Pros, Cons and a reason.

### [R9] [`egm-design`, `egm-structural`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** New H2 "Risks & Mitigations" after Alternatives, one row per risk:
    *   deleting an edited event (R4);
    *   a partial write (R6);
    *   deleting through another path (R5);
    *   re-plan versus step 2 (R1);
    *   a test-week hard-day collision (R2);
    *   a lossy rollback (R15);
    *   a stale preview at midnight (R20);
    *   the repeating series shown twice (R7).

### [R12] [`egm-style`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z N5, C6)
*   ***Proposed Edit:*** One stated rule.
    *   In code the roles are `upper`, `legs` and `full`.
    *   In the app, layout weeks show "Gym: Upper body", "Gym: Leg day" and "Gym: Full body".
    *   Fixed weeks (the hand-written plan and default-day plans) keep today's names (G6).
    *   Calendar event titles stay "Gym – Upper", "Gym – Legs" and "Gym – Full body" for both.

    G5 is narrowed to match. Labels: per-week rows keep "Mon"/"Wed" for fixed weeks; layout
    weeks show "Quality · Tue" / "Easy · Thu", and in a test week "Test · <day>" / "Easy ·
    <day>".

### [R13] [`egm-style`, `egm-design`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX (also closes Z N6, C2, C9)
*   ***Proposed Edit:***
    *   The rules are defined once, in §2. The Overview and G2 refer to them by ID.
    *   The comparison is stated: "lexicographic: the arrangement with fewer R1 breaks wins;
        if equal, fewer R2 breaks; … through P3".
    *   Tie-breaks in order: the earlier quality day in the Sunday-to-Saturday week, then
        upper, legs, full on the earliest gym days in that order.
    *   P2 is reworded as "full body on Thursday (the day before a Friday long run)".
    *   P1 is reworded as "leg day on the calendar day after the quality run".

### [R14] [`egm-style`, `egm-structural`] - Severity: Major
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Proposed Edit:*** Q1–Q4 move to a "Decided during drafting" list with their answers.
    Open Questions keeps only what is open (none, or Z3 staging if the author leaves it
    open).

### Nits: PROPOSE FIX
*   **R15** Rollback wording: "until the new code is back, provided no plan version is
    written meanwhile; a version written by old code drops the layouts".
*   **R16** One gym day on Thursday → keep full body there, not leg day.
*   **R17** Kept workouts (also Z N2, C5):
    *   Kept workouts on Sun / Tue / Thu take upper / legs / full.
    *   Kept workouts on other weekdays are "not scheduled in this plan", with a warning.
    *   A gym role with no kept workout shows the generated workout for that role.
*   **R18** 422 `{"error":"invalid","fields":["days"]}`, as the existing contract does.
*   **R19** Step 2 rewrites `weekly_structure` as "Until <date>: … / From <date>: …".
    "Through the taper" (inclusive) everywhere.
*   **R20** The audit row stores each deleted event's id, date and title (in the database
    only, not in the logs). `apply` re-checks "after today".
*   **R21** "For a generated plan of up to 24 weeks".
*   **R22** Additional Resources and Future Improvements become H2.
*   **R23** Full repository paths and a step tag in every Technical Plan heading. G9 names both
    modules.
*   **R24** Split the diagram into a step-1 block and a step-2 block.
*   **R25** Docs become relative links.
*   **R30** "For any valid choice of days, it never refuses."
*   **R35** "Following the review" becomes "following the Goldfish review in
    [concepts_brief.md](./concepts_brief.md)".
*   **R37** Quote the real button: "Write N changes to my calendar".

### Nits: DECLINE (recorded, not fixed)
*   **R26** Split H, K and L: the combined options share one reason; splitting adds length
    without adding a decision.
*   **R27** Move the supersession box after the Overview: kept first on purpose, so a reader
    of the brief sees at once what changed. The Problem's one-paragraph "Proposed solution,
    in short" stays as orientation.
*   **R28** Split CUJ 3: kept as one journey ("days that don't fit"). Horizontal rules:
    template layout.
*   **R29** "Negligible": kept; the numbers are given.
*   **R31** Event counts: the two numbers describe different scopes (a whole plan vs the
    changed weeks); a clause will say so in passing with R21.
*   **R32** Line break: fixed in passing.
*   **R33** "Free": becomes "no LLM call, no API cost" in passing.
*   **R34, R36** Alternative K and A wording: fixed in passing with R8.
