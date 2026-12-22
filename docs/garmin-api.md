# Garmin Connect Personal API: integration plan

Status: **implemented and live (2026-11-17).** First approved sync: 90 days, 11 requests, 71 activities, 90 wellness days. Code: `src/coach/integrations/garmin/`.

## Sources reviewed
- Program page: https://developer.garmin.com/gc-developer-program/personal/personal-api/
- FAQ: https://developer.garmin.com/gc-developer-program/personal/personal-faq
- Swagger page: https://developer.garmin.com/gc-developer-program/personal/swagger-docs (OpenAPI 3.0.1, "Garmin Connect Personal API" 1.0.0; 26 GET endpoints, 109 schemas). It renders client-side; the embedded spec was read in a browser on 2026-11-17 and is **not** copied into the repo.
- Official client: https://github.com/garmin/connect-personal-api-python (README, `pyproject.toml`, `client.py`, `auth.py`, `constants.py`)

## What is confirmed

| Topic | Finding | Source |
|---|---|---|
| Purpose | For individual users accessing **their own** data; not for commercial multi-user apps. Fits this project. | FAQ |
| Access model | **Pull only** (GET on demand). No webhook/callback is documented, so **no public HTTPS endpoint is needed**. | FAQ, client |
| Key creation | Created by the user on Connect web (`connect.garmin.com/app/settings/personalApiToken`) after accepting T&C; expiry 30/90/180/365 days; shown **once**. Garmin emails about a week before expiry. | Program page, FAQ |
| Auth | The key is **not** used on data calls. It is exchanged for an OAuth2 access token: `POST https://personal.connectapi.garmin.com/personalapitoken-service/personal-api/personal-api-key/token` with header `Authorization: ApiKey <key>`. The response body is the raw JWT (text, not JSON). | FAQ, `auth.py` |
| Token lifetime | Valid **24 h** or until the key expires, whichever is first. **No refresh tokens**: request a new token with the key. | FAQ |
| Data calls | `Authorization: Bearer <token>`, `Accept: application/json`; base URL `https://personal.connectapi.garmin.com`. | `client.py`, `constants.py` |
| Revocation | Deleting the key on Connect web invalidates the key and all its tokens. | FAQ |
| Writes | **None documented.** The client is read-only (no workout/calendar push). | client |
| Official client | PyPI `garmin-connect-personal-api-python`, import `garmin_personal_api`, Apache-2.0, Python ≥ 3.12, depends only on `requests`. | `pyproject.toml` |

## Endpoints relevant to the coach (from the official client's wrappers; to be re-verified against the Swagger spec)

| Need | Method & path | Notes |
|---|---|---|
| Activity list | `GET /activitylist-service/activities/search/activities?start=&limit=&startDate=&endDate=&activityType=` | paginate with `start`/`limit` (client defaults 0/20) |
| Activity detail | `GET /activity-service/activity/{activityId}` | laps/splits/strength sets: **not documented**, verify in spec |
| Original file | `GET /download-service/files/activity/{activityId}` | ZIP (FIT); possible source for laps & strength sets |
| Sleep | `GET /sleep-service/sleep/dailySleepSummariesByDate?startDate=&endDate=` | |
| HRV | `GET /hrv-service/hrv/daily/{start}/{end}` | |
| Heart rate / RHR | `GET /wellness-service/wellness/dailyHeartRate?date=` | per-day |
| Daily summaries | `GET /usersummary-service/v2/dailysummaries?startDate=&endDate=` | steps, stress, body battery likely here, verify |
| Body Battery | `GET /wellness-service/wellness/bodyBattery/reports/daily?startDate=&endDate=` | |
| Stress | `GET /usersummary-service/stats/stress/daily/{start}/{end}` | |
| VO2 max | `GET /metrics-service/metrics/maxmet/daily/{start}/{end}` | useful for running performance trend |
| HR zones | `GET /biometric-service/heartRateZones/v2` | athlete profile (max HR / LTHR) |

Dates are `YYYY-MM-DD`, inclusive ranges.

## Verified from the official OpenAPI spec (2026-11-17)
| Endpoint | Limits / params | Fields used |
|---|---|---|
| `GET /activitylist-service/activities/search/activities` | `startDate`/`endDate` (inclusive, **local** start date), `start` + `limit` (default 99), `sortOrder` | `activityId`, `activityName`, `activityType.typeKey`, `startTimeGMT` ("yyyy-MM-dd HH:mm:ss", UTC; fallback `beginTimestamp` ms), `duration` s, `distance` m, `elevationGain` m, `averageHR`, `maxHR`, `activityTrainingLoad`, `aerobicTrainingEffect`, `anaerobicTrainingEffect` |
| `GET /sleep-service/sleep/dailySleepSummariesByDate` | `startDate`/`endDate`, **max 31 days** | `calendarDate`, `sleepTimeSeconds`, `sleepScores.overall.value` (map keys are not enumerated in the spec; read only if present) |
| `GET /hrv-service/hrv/daily/{fromDate}/{toDate}` | range limit undocumented, so 31-day chunks; **204 = no data** | `hrvSummaries[].calendarDate`, `.lastNightAvg` (ms) |
| `GET /usersummary-service/v2/dailysummaries` | `startDate`/`endDate`, max 1 year (we chunk 31 days) | `data[].calendarDate`, `heartRate.restingValue`, `bodyBattery.maxValue/minValue`, `stress.avgLevel` (negative = no data, stored as missing), `movement.steps.value` |

Errors per spec: 400, 401 ("authentication missing or invalid"), 403, 500. Rate limits remain undocumented; the client paces requests at least 1 s apart and retries 429/5xx with backoff (honouring `Retry-After`). `activityType.typeKey` values are not enumerated; unknown keys map to `other` and are reported by the sync (first sync: `indoor_cardio`, `jump_rope`). Skipped records are reported by reason.

Personal data in payloads (owner names, GPS coordinates, comments, notes) is **never read or stored**: the mapper picks only the fields above.

### Activity files (verified in the spec on 2026-12-19, v3-7)
| Endpoint | Response | Use |
|---|---|---|
| `GET /download-service/files/activity/{activityId}` | 200 `application/x-zip-compressed`: the activity file "in its original format" (FIT for watch activities) | lap time, distance, average/max HR and the intensity mark, for interval reps; since v3-8a also each record's time, distance, heart rate and altitude, the timer's stops, and the session's heart-rate zone table |

- The ZIP and the FIT inside are untrusted: at most 25 MB downloaded, exactly one `.fit`
  member of at most 40 MB, the FIT file's CRC checked, then decoded with Garmin's official
  **FIT SDK** (`garmin-fit-sdk==21.223.0`, pure Python, no dependencies; Garmin's FIT
  Protocol License). Laps are validated by `domain.Lap`, records by `domain.TrackPoint`; GPS, names and everything else in
  the file are never read.
- Rate limits are undocumented, so at most 3 files per sync, only runs from the last 14
  days, and each activity at most once (`activity_intervals` and
  `activity_details` keep the outcome, also `error`; runs read before v3-8a are read once more).
- **Seen in a real file (2026-12-22, one run):** `time_in_zone` has 6 zone tops (below zone 1,
  zones 1-5) and 7 times (the last one above zone 5). The totals fit when a heart rate equal
  to a boundary counts in the zone above (inferred from the totals, not documented). Any
  other layout shows no zones, never wrong ones. A failed file never fails the sync; a 401/403 still stops it.
- The Personal API has no write endpoints: workouts reach the watch as a FIT file the
  athlete copies (`coach/workout_file.py`), never through the API.

## Still open
1. Strength sets (seen live 2026-12-22, 24 gym sessions, all with sets): the list gives `summarizedExerciseSets` per exercise (`category`, `subCategory`, `sets`, `reps`, `volume`, `maxWeight` in grams, `duration` in ms). The FIT file has every set (`set_mesgs`: `set_type`, `category`, `category_subtype`, `repetitions`, `weight` in kg, `duration`). Many sets have no reps or last about a second (skipped on the watch) but still carry a weight, so a weight without reps is not a lifted set. The app stores the list's summary (`strength_exercises`), not the file: a file keeps the watch's original values, while the summary follows edits made in Garmin Connect (confirmed by the user 2026-12-22: a corrected weight showed in the app after a sync). The app's sync covers 7 days and the nightly job 3, so later edits need a longer sync. Mapping Garmin categories to muscle groups is still pending.
2. Terms on sending Garmin data to third parties (Anthropic): review the Personal API T&C before the AI-coach phase.

## Credential handling (stricter than the client's defaults)
The official client can read the key from `--api-key`, a plaintext key file (`~/.config/garmin/connect-personal-api-key`), or `GARMIN_PERSONAL_API_KEY`, and caches the bearer token in a plaintext JSON file. **This project uses none of those defaults.**
- The key is stored in **Windows Credential Manager** via `keyring` (service `adaptive-ai-coach`, item `garmin-personal-api-key`), entered by the user through a local prompt (`python -m coach.integrations.garmin.set_key`, using `getpass`, so nothing is echoed). It is **never** pasted into chat, `.env`, shell history, or files.
- The 24 h bearer token is held **in memory only** (re-exchanged per sync run) and is never written to disk.
- `Authorization: ApiKey …` and `Bearer …` values are masked by `coach.logging.redact` (tested).
- On 401: no retry loop; mark `sync_state` as failed with "key expired or revoked" and show the user how to create a new key. The phone app warns before the key expires (next section).

## Replacing the key (2026-12-22)

A key lasts at most 365 days and can't be extended. The API doesn't give the expiry date, so the athlete enters the lifetime when storing the key.
- **Replace:** open `scripts/replace_garmin_key.cmd` (= `set_key --cloud`). It asks for the key (hidden) and its lifetime, checks the key with one sign-in request, stores it in Credential Manager, adds a version to the secret `coach-garmin-key` (on stdin), and sets `COACH_GARMIN_KEY_EXPIRES` on the service `coach` and the evening job. Updating the service also restarts it, which is what makes it read the new key. A key Garmin refuses replaces nothing. `--retry-cloud` repeats the cloud part.
- **Record the date of the current key:** `set_key --expires YYYY-MM-DD --cloud`.
- **Warnings** (`services/garmin_key.py`): a card on Today from 14 days before, and a notification from the evening job 14 days before, 3 days before, and once it no longer works. "Refused" needs two 401/403 failures in a row. Without a recorded date only the refusal is reported.
- Delete the old key on Garmin Connect only after the new one works. Whether two keys can exist at once is not verified.

## Implementation (own minimal client, approved 2026-11-17)
`client.py` is a small `httpx` client for the two documented calls (key to token, GET). It only allows `https://personal.connectapi.garmin.com` (or `.cn`), never follows redirects (they could leak the Authorization header), and treats 401/403 as fatal with guidance to create a new key. `mapping.py` validates payloads into domain models. `sync.py` fetches first, then writes, and records `sync_state` plus an audit entry.

```bash
.venv/Scripts/python.exe -m coach.integrations.garmin.set_key            # store key (hidden prompt)
.venv/Scripts/python.exe -m coach.integrations.garmin.set_key --status   # yes/no only
.venv/Scripts/python.exe -m coach.integrations.garmin.sync --days 30     # LIVE read-only sync
```
