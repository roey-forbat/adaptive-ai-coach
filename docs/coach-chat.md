# Coach chat (v3-5, built 2026-12-19)

A chat with the coach for changing the training while injured, tired, or when the plan feels
too easy. It is a **Claude artifact** on claude.ai, not part of the app's code path, so it runs on
the athlete's own Claude plan: **no API key and no extra cost**. The app's paid AI stays off.

- Source: [`artifacts/coach-chat/index.html`](../artifacts/coach-chat/index.html). One HTML file, no build.
- The owner's copy: a private artifact (title "שיחה עם המאמן"). Its link goes in `COACH_CHAT_URL`
  (it must start with `https://claude.ai/`); the Coach screen then shows **Open the coach chat**.
  Without the setting the button is hidden.
- Declared capabilities: `sample` (asking Claude) and `mcp` with the **Google Calendar** connector's
  `list_events`, `update_event` and `create_event` only. **`delete_event` is not declared**, so the
  page cannot delete an event.

## How it works

1. The page reads the next 28 days of the primary calendar and keeps **only the athlete's own
   training events**: titles that match the rules of `integrations/gcal/classify.py` (copied by
   hand; see "Keeping it in step" below), organised by the athlete, with no other guests, and not
   one of the app's own messages (morning brief, weekly review, check-in: by their private tag or
   their ☀️ / 📋 / ✅ title, as `sync.py` skips them). Invitations and every other event never
   reach Claude and can never be changed.
2. The athlete chats in Hebrew. Claude has three tools, which are page functions:
   - `get_schedule`: the training events, each with a short `ref`, date, title, km, family (run,
     gym, cross) and kind, inside an `<untrusted_data>` block. Calendar text and the pasted
     summary are stripped of any `untrusted_data` tag first, so they cannot close the block.
   - `propose_changes`: shows a **before → after card**. It never writes. A change either renames
     an existing training event (and may replace its description) or adds a new 06:00–07:00 event.
     A new description is shown on the card ("התיאור יוחלף") before the click.
   - `set_injury_mode`: turns injury mode on (only the athlete's button turns it off).
3. **Only the athlete's click on the card writes.** Before writing, the page re-reads the calendar
   and skips any event whose title or date changed since the proposal (like the app's etag
   check). Each changed event gets a line in its description saying it was changed in the chat,
   when, and why. **Undo** writes the old title and description back, only to events still as the chat left
   them (events the chat added are not deleted by Undo; the athlete deletes them in Google
   Calendar if needed).
4. The app follows the calendar (`week_plan.calendar_sessions`), so Today and Plan show the change
   after the next sync. The program in the database is not changed.

## Safety checks (deterministic, in the page; they win over Claude)

Run on every proposal before a card is shown. A rejected proposal goes back to Claude with the
reasons, and Claude proposes again.

- Never a past date, never further than 56 days ahead, never an event that is not a training event.
- At most two quality sessions in a week (unless the week already had more).
- **Injury mode:** no more running km in a week, no new quality session, no run added on a day
  that had none.
- **Not in injury mode:** a week's running km may grow at most **10%** (+0.5 km rounding) over
  the week as it is in the calendar. A week with no runs gets a "start low" warning.
- Only the sessions that change are compared, so an unchanged session with an unknown distance
  does not distort the check. The distance comes from the title, else from the `Distance: N km`
  line the app writes in its own events. When a changed run has no distance, the card warns that
  the volume was not checked.

Claude's instructions add the coaching rules that cannot be checked in code: never diagnose; see a
physiotherapist or doctor for sharp pain, swelling, pain that changes the gait, pain at rest, or
pain lasting more than 3 days or getting worse; low-impact cross-training at easy effort instead of
runs; return to running only when walking is pain-free, with walk-run and short easy runs; make it
harder only when the athlete asks, one step at a time.

## Titles (so the app reads them right)

- A run contains "ריצה" or "run" and its distance (`ריצה- 5 קל`, `Easy run 5 km`); a quality
  session contains "איכות" or "Quality run"; gym titles contain "Gym" or "מכון".
- Cross-training (v3-6) names the activity and its minutes and avoids those words
  (`אופניים 40 דק' קל`, `שחייה 30 דק'`, `אליפטיקל 30 דק' קל`). The app shows it as
  **Cross-training** (kind `cross`, family `other`): not running volume, done when a non-run,
  non-gym activity (a ride, a swim) is logged that day. The chat still sees it, so it can turn it
  back into a run. Without a number (`לתקן אופניים`) it stays a normal event.
- A rest day is `מנוחה – פציעה`: the app shows a rest day, and the chat no longer sees it.

## Limits

- The chat sees the calendar and what the athlete tells it. For Garmin numbers, check-ins and
  the goal, the athlete copies the summary on the Coach screen and pastes it in the chat's
  "context" box (kept only in that browser, sent to Claude inside `<untrusted_data>`).
- While injured, don't use **Send plan to calendar** in the app: it could put the planned runs back.
  It never rewrites a cross-training event (`ExistingEvent.category` is None for it), but it can
  add the planned run beside it or rewrite a run the chat shortened.
- Events of a repeating series are changed one occurrence at a time (the instance id).
- It works where claude.ai serves the artifact (the browser or the Claude app), signed in as the owner.

## Keeping it in step

The page copies three things from the Python code: the title rules (`classify.py`, cross-training
included), the app-message tags (`sync.APP_MESSAGE_TAGS`) and the `Distance:` line
(`calendar_plan._run_description`). Change them together. The copy was checked title by title
against `classify()` on 2026-12-19.

## Security review (2026-12-19)

Fixed: invitations and events with guests were treated as training if their title had a run
word; the app's morning-brief and review events were counted as training (double km, and
editable); calendar text reached Claude without `<untrusted_data>` (CLAUDE.md rule 7); a replaced
description was not shown on the card; Undo could overwrite a later edit. The app itself was
checked live: IAP on, an anonymous request is redirected to Google sign-in, one allowed account,
max 1 instance, `COACH_AUTH_MODE=iap` set in the image.
