# Stage 7: Critic Review: `training_days.md` (round 1)

* **Target:** [training_days.md](./training_days.md), FeatureRange lines 1–584
* **Date:** 2026-12-10
* **Reviewers:**
  * `egm-design` (feature-spec standard): completed. 9 Major, 9 Nit.
  * `egm-structural` (feature-spec standard): completed. 4 Major, 8 Nit.
  * `egm-style` (persona rules): completed. 3 Major, 11 Nit.
* **No Blockers.** Before the findings were accepted, these code claims were checked:
  * `replan.py:231` (rebuilds every week after today);
  * `services/proposals.py:121-130` (a single-day `diff` over every event that day);
  * `docs/security.md:83` ("nothing deleted" on the proposal path);
  * `api/app.py:244-246` (an invalid body gets a 422, not a 400);
  * `plan_generator.py:118` (`max_weeks=24`);
  * `plan_generator.py:866` (the leg-work note);
  * `writer.py:172` (`singleEvents=True`).

Findings are consolidated below. Each has an ID and the reviewers that raised it. Duplicates
of Stage 5 (`Z…`) and Stage 6 (`C…`) findings are marked. Proposed resolutions are in
[goldfish_review_report.md](./goldfish_review_report.md).

| ID | Severity | Reviewers | Finding | Also raised in |
|---|---|---|---|---|
| R1 | Major | design | Step 2 days leak into earlier weeks through re-plan (`origin.days`) | Z1, C1 |
| R2 | Major | design | Test week: the test can land the day before the long run; R2/R3 ignore the test; step 2 cannot tell which weeks are test weeks | Z5 |
| R3 | Major | design | The warning says "long run Saturday", the calendar keeps Friday | Z4, C3 |
| R4 | Major | design | The delete rule does not protect events the athlete edited (retitled, retimed, notes) | — |
| R5 | Major | design | Delete inside the shared `diff()` reaches every preview, including "Coach suggests"; `docs/security.md:83` not in G9 | Z2 |
| R6 | Major | design | Write order and partial failure on the first destructive path; no rate-limit handling | Z N1 |
| R7 | Major | design | Step 1 does not deliver G5 / CUJ 2 while the athlete's repeating gym series exists (the calendar is the truth) | — |
| R8 | Major | design, structural | Alternatives: rejections restate the choice, give no trade-off, and attribute to the author with no link | — |
| R9 | Major | design, structural | No Risks & Mitigations section | — |
| R10 | Major | structural | Decisions that supersede the brief have no Alternatives entries (rule sequence, test on the quality day, `programs.source='days'`, downgrading content) | — |
| R11 | Major | structural | The step-1 "leftover note" requirement sits under a step-2 heading, and no step-1 goal or CUJ mentions it | — |
| R12 | Major | style | Three naming schemes for the gym sessions; G5's names do not reach default-day plans | Z N5, C6 |
| R13 | Major | style, design | Placement rules worded differently in three places; "fewest rules" against a lexicographic example; no tie-break among gym permutations; week order not stated | Z N6, C2, C9 |
| R14 | Major | style, structural | Q2 and Q3 called "Proposed" but used as decided | — |
| R15 | Nit | design | Rollback loses the layouts for good once any version is written under old code | C12 |
| R16 | Nit | design | One gym day on Thursday forces leg day onto a broken R3 | — |
| R17 | Nit | design | Kept workouts on other weekdays, and gym roles with no kept workout | Z N2, C5 |
| R18 | Nit | design | An invalid `days` gets a 422 (existing contract), not a 400 | — |
| R19 | Nit | design | Step 2 and the plan-wide `weekly_structure`; "up to the taper" is ambiguous | — |
| R20 | Nit | design | Audit: keep the deleted event's id and title (in the database) for recovery; re-check "after today" at apply | — |
| R21 | Nit | design | "20–30 week plan": generated plans are at most 24 weeks | — |
| R22 | Nit | structural | Additional Resources and Future Improvements should be H2 | — |
| R23 | Nit | structural, style | Path style and step tags are inconsistent in headings; G9 says "the calendar writer" for two modules | — |
| R24 | Nit | structural | The diagram's dangling "│ step 2" connector | — |
| R25 | Nit | structural | Docs named as code spans, not links | — |
| R26 | Nit | structural | Alternatives H, K, L each combine two options | — |
| R27 | Nit | structural | The "supersedes" box comes before the Overview; the Problem section ends with the solution | — |
| R28 | Nit | structural | CUJ 3 holds a second scenario; horizontal rules are used inconsistently | — |
| R29 | Nit | style | "Both are negligible", "about 100 bytes" | — |
| R30 | Nit | style | "It never refuses" against a 4xx for invalid input | — |
| R31 | Nit | style | "Over a hundred events" vs "dozens of events" | — |
| R32 | Nit | style | Stray line break in §2 | — |
| R33 | Nit | style | "Rule-based and free": state "no LLM call, no API cost" | — |
| R34 | Nit | style | Alternative K "Pros: general." | — |
| R35 | Nit | style | "Following the review" never names the review | — |
| R36 | Nit | style | Alternative A: rationale sits in Cons; "they" vs "the author" | — |
| R37 | Nit | style | "tapping approve": quote the real button label | — |
