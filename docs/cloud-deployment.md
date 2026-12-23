# Cloud deployment (Google Cloud, free tier)

## Live setup (2026-11-19; the v2 phone app since 2026-12-01)

| What | Value |
|---|---|
| App | Cloud Run service `coach`, europe-west1, **gen2** (gen1 hung at start), max 1 instance, request-based billing. URL: `https://coach-<PROJECT_NUMBER>.europe-west1.run.app`. **Since 2026-12-01 (v2-2e) it runs the v2 phone app**: the command is `python -m coach.api --host 0.0.0.0`, and the API refuses a non-loopback bind unless `COACH_AUTH_MODE=iap`. The Streamlit dashboard is no longer served in the cloud, and its image was deleted. |
| Login | IAP directly on Cloud Run with the custom OAuth client `coach-iap`; only the user's account is allowed. The app also verifies the IAP JWT (aud `/projects/<PROJECT_NUMBER>/locations/europe-west1/services/coach`). |
| Identity | Service account `coach-runner`: reads only its secrets, writes only the backup bucket, and has **no project-wide roles**. The user shared their Google Calendar with it ("make changes to events"). Unsharing cuts its access. |
| Calendar | `COACH_GOOGLE_CALENDAR_AUTH=service_account`, `COACH_GOOGLE_CALENDAR_OWNER=<user's calendar>`. No refresh tokens, so nothing expires. The consent screen can stay in Testing. |
| Secrets (3) | `coach-database-url`, `coach-garmin-key`, `coach-program`. The refresh-token and OAuth-client secrets were deleted on 2026-11-19 (service-account mode doesn't need them). |
| Jobs | Cloud Run jobs `coach-morning-brief`, `coach-weekly-review`, `coach-nightly` (same image; the nightly job mounts the bucket at `/backups`) |
| Schedules | Cloud Scheduler (europe-west1, Asia/Jerusalem), run by the `coach-scheduler` service account, which has only `run.invoker` on the 3 jobs: 05:25 daily, Saturday 20:05, 03:00 daily |
| Backups | `gs://<BACKUP_BUCKET>` (us-central1, public access prevention, 40-day delete rule) |
| Cost guards | A ₪3/month **hard cap** on Cloud Run (it pauses rather than charges), and a ₪4/month all-services email alert that counts real cost, credits excluded |
| PC | The Windows tasks are **disabled** (re-enable with `Enable-ScheduledTask`), and the local dashboard is stopped. The local SQLite file and OneDrive backups stay as a fallback. |

**Redeploy** (one image for the service and the jobs):
1. Build: `gcloud builds submit . --region europe-west1 --tag europe-west1-docker.pkg.dev/<PROJECT>/cloud-run-source-deploy/coach:<tag>` (`v3-app` since 2026-12-10). The Dockerfile's Node stage builds `web/`; `web/node_modules` and `web/dist` are never uploaded.
2. Deploy: `gcloud run deploy coach --image <that image@digest> --region europe-west1`. The command (`python -m coach.api --host 0.0.0.0`), env, secrets and IAP are kept from the existing service.
3. Point the 3 jobs at the same digest: `gcloud run jobs update <job> --image <image@digest>`. Each job keeps its own `python -m coach.jobs …` command.

**Phone notifications (v2-4c, live since 2026-12-01, revision coach-00014):** the user ran `python -m coach.push_key --create` and `--to-cloud` (secret `coach-push-key`: 4 of the 6 free active versions). The service and the brief/review jobs get `COACH_SECRET_PUSH_VAPID_PRIVATE_KEY` from that secret and `COACH_PUSH_CONTACT` (the app's URL) as an env var. The review job's command becomes `python -m coach.jobs evening` and its schedule `30 17 * * *` (still 3 scheduler jobs, the free limit). The secret is readable only by `coach-runner`.

**v3 (2026-12-10, revision coach-00015, image tag `v3-app`):** plan versions, plan updates, New plan and Change my days. Migration 0009 (`programs`, `plan_updates`) is applied by the app on first use. The previous image (coach-00014, `v2-app`) is kept for rollback; the older one was deleted before the build.

**v3-5 coach chat (2026-12-19, revision coach-00016, image tag `v3-5-app`):** the service gets `COACH_CHAT_URL` (the chat artifact link, an env var) and the Coach screen shows **Open the coach chat**. The 3 jobs use the same digest. Image `v2-app` was deleted before the build; `v3-app` (coach-00015) is kept for rollback.

**v3-6 + v3-7 (2026-12-19, revision coach-00017, image tag `v3-7-app`):** cross-training sessions, the injury period, "If you're tired", before/after a change, interval reps, the watch workout file and the race-morning forecast. The image adds `garmin-fit-sdk` (from `pyproject.toml`). Migrations 0010 (`injury_periods`) and 0011 (`activity_intervals`) are applied by the app on first use. From the next sync on, each Garmin sync (the nightly job and the app's Sync) also downloads the original file of up to 3 recent runs (verified endpoint, each file once). The 3 jobs use the same digest. Image `v3-app` was deleted before the build (the user's OK); `v3-5-app` (coach-00016) is kept for rollback. Checked live on the user's data the same day: every screen answers. At start-up two connections applied the migrations at once; one succeeded, the other failed and rolled back, so one calendar sync failed. Fixed after the deploy (not yet in the image): on Postgres `migrate` now holds one advisory lock for the whole run.

**v3-8 (2026-12-22, revision coach-00018, image tag `v3-8-app`):** one run in detail, strength by exercise and the last 12 months; also the first image with the migration lock from v3-7. Migrations 0012 (`activity_details`) and 0013 (`strength_exercises`) are applied by the app on first use; the 4 opt-in Postgres tests passed before the build. The 3 jobs use the same digest. Image `v3-5-app` was deleted before the build (the user's OK); `v3-7-app` (coach-00017) is kept for rollback. The user opened it the same day: both migrations were applied once, without a clash, the first sync finished without a logged error, and Today, Progress and one run's detail answered (from the logs; the numbers themselves weren't checked). Older gym sessions: a one-time 90-day sync ran in the cloud the same day (the user's OK; `gcloud run jobs execute coach-nightly --args="-m,coach.integrations.garmin.sync,--days,90"`, which overrides that one run only): 73 activities, 37 of them strength.

**v3-9 (2026-12-22, revision coach-00019, image tag `v3-9-app`):** the warning before the Garmin key expires. Built from a `git archive` of the commit, because the working folder held another task's uncommitted changes. The 3 jobs use the same digest; no migration. Image `v3-7-app` was deleted before the build (the user's OK); `v3-8-app` (coach-00018) is kept for rollback. `COACH_GARMIN_KEY_EXPIRES` is set by the user with `set_key --expires YYYY-MM-DD --cloud`; until then only a refused key is reported.

**v4-1 (2026-12-23, revision coach-00021, image tag `v4-1-app`):** the new Today screen (Horizon). No migration and no new packages; all 5 opt-in Postgres tests passed before the build. Built from the working folder before the change was committed. The 3 jobs use the same digest. Image `v3-8-app` was deleted before the build (the user's OK); `v3-9-app` (coach-00020) is kept for rollback.

**v4-2 (2026-12-23, revision coach-00022, image tag `v4-2-app`):** Horizon on Plan, Progress, Coach and Run. No migration and no new packages; all 5 opt-in Postgres tests passed before the build. Built from the working folder before the change was committed. The 3 jobs use the same digest. Image `v3-9-app` was deleted before the build (the user's OK); `v4-1-app` (coach-00021) is kept for rollback.

**Rollback:** `gcloud run services update-traffic coach --to-revisions <previous revision>=100 --region europe-west1` (and point the 3 jobs back at its image), using the previous revision whose image is still stored (keep one image for this after each deploy). The Streamlit dashboard can no longer be restored in the cloud: its image was deleted on 2026-12-01 at the user's request, and the code still runs locally.

**Image storage (the user pays nothing, ever):** keep **at most 2 images**, the current build and the previous one for rollback. That is about 465 MB, inside the 0.5 GB free tier. **Before building a new image, delete the oldest**, so there are never 3. There is no cleanup rule on the repository. History: on 2026-12-01 the test service `coach-app`, the unused images and the Streamlit image were deleted.

**Free-tier check (2026-12-01):**
- Within the free limits: Secret Manager 3 active versions (6 free); Cloud Scheduler 3 jobs (3 free); Cloud Run min 0 / max 1 instance; about 3 Cloud Build minutes per build.
- Paid extras: no container scanning, no minimum instances.
- Buckets: the backups bucket is in a free-tier region. The two build-upload buckets (`*_cloudbuild`, US; `run-sources-*`, europe-west1) hold about 2 MB, which is below billing rounding. An auto-delete rule for them awaits the user's OK.
- **Free trial:** it started around 2026-11-18. After 90 days Google requires upgrading to a paid account to keep running. The Free Tier then continues at $0, with the hard cap and the alert as guards.
**One posting path:** in the cloud only the jobs post the brief, review and backup; the dashboard doesn't. `upsert_tagged_event` removes duplicates of the app's own events, and the calendar reader ignores those events.

## Original plan

Decided 2026-11-18. The user chose Google Cloud over a no-card setup and wants it to cost **$0**. Everything below fits the free tiers, verified on Google's pricing pages on 2026-11-18. Free tiers can change with 30 days' notice, so re-check before relying on them.

## Architecture

| Piece | Service | Free tier used |
|---|---|---|
| Dashboard | **Cloud Run** service `coach` (europe-west1), max 1 instance, request-based billing | 180k vCPU-s, 360k GiB-s, 2M requests/month |
| Login | **IAP enabled directly on Cloud Run** (no load balancer), Google sign-in, allow-list of the user's email | IAP itself: no charge |
| Secrets | **Secret Manager** → injected as env vars / one file | 6 active secret versions, 10k accesses/month |
| Jobs | **Cloud Run jobs** `morning-brief`, `weekly-review`, `nightly` started by **Cloud Scheduler** | exactly 3 free scheduler jobs per billing account |
| Database | **Neon** Postgres, free plan, Frankfurt (not Google) | 1 GB storage (we use < 1 MB), no card |
| Backups | **Cloud Storage** bucket in us-central1, mounted at `/backups` in the nightly job | 5 GB-months (US regions only) |
| Image | **Cloud Build** + **Artifact Registry** | 2,500 build-min; 0.5 GB storage (the image may exceed this by a little: cents/month; keep 1 version) |

## Secrets (original plan: 6 = the free limit; only 3 remain live, see the table at the top)

| Secret Manager name | Becomes | Content |
|---|---|---|
| `coach-database-url` | `COACH_DATABASE_URL` | Neon connection URL (TLS) |
| `coach-garmin-key` | `COACH_SECRET_GARMIN_PERSONAL_API_KEY` | Garmin Personal API key. Replaced with `scripts/replace_garmin_key.cmd`, which also sets `COACH_GARMIN_KEY_EXPIRES` on the service and `coach-weekly-review` |
| `coach-gcal-read` | `COACH_SECRET_GOOGLE_CALENDAR_READONLY_TOKEN` | Google refresh token, read-only |
| `coach-gcal-write` | `COACH_SECRET_GOOGLE_CALENDAR_WRITE_TOKEN` | Google refresh token, calendar.events |
| `coach-oauth-client` | file `/secrets/oauth/client_secret.json` (`GOOGLE_OAUTH_CLIENT_FILE`) | Desktop OAuth client |
| `coach-program` | file `/secrets/program/program.json` (`COACH_PROGRAM_FILE`) | the training program (personal) |

The values are copied from the local keyring and files by the user's own terminal session. They are never pasted into chat, logs or command lines.

## Other environment (not secret)

`COACH_AUTH_MODE=iap` (set in the image) · `COACH_IAP_AUDIENCE=<the service's IAP audience>` · `COACH_ALLOWED_EMAILS=<the user's Google email>` · `COACH_TIMEZONE=Asia/Jerusalem` (image) · `COACH_BACKUP_DIR=/backups` (nightly job).

## Security

- **Two locks on the door.** IAP blocks everyone except the allowed account before a request reaches the container. The app *also* verifies IAP's signed header on every session (signature against Google's IAP keys, issuer, audience, expiry, allow-listed email) and fails closed.
- **Nothing personal in the image** (`.dockerignore`): no `data/`, `secrets/`, `.env`, program file or tests. The container runs as a non-root user.
- **Streamlit hardened via env:** XSRF protection on, error details hidden, no file watcher, 1 MB upload cap, telemetry off.
- **Least-privilege service account** for the service and jobs: read only the secrets it needs, write only to the backup bucket.
- **TLS everywhere:** Cloud Run HTTPS, Neon `sslmode=require` (enforced in code). The dashboard's database session is read-only.
- **Redaction:** logs mask bearer and API keys, Google tokens, emails, Postgres URL passwords and `password=` pairs.
- **Cost guard:** max 1 instance, $1 budget alert, an Artifact Registry cleanup policy keeping 1 image.
- Calendar writes keep their existing limits: read-only sync; writes only of the app's tagged events or after an explicit click.

## Restoring a backup

The nightly backup (`coach-YYYY-MM-DD_HHMM/coach-export.json` in the bucket) holds **every** table. Restore it into a **new, empty** database:

- To check a backup, into a new local file: `python -m coach.db.copy --from-export coach-export.json --to restored.sqlite`.
- For real, into a new Postgres database: the same with `--to-env` (`COACH_DATABASE_URL`) or `--to-keyring`.

What to expect:

- All tables come back with their original ids: training data, the plan versions and plan updates, "Coach suggests" proposals, injury periods, interval reps, run details, strength by exercise, and the phones' notification subscriptions. Only `schema_migrations` is left out, because the new database's own migrations fill it.
- A target that already holds any data is refused, and a failed copy leaves no rows behind.
- An older backup, from before some of the tables existed, restores normally.
- A backup with a table this version of the code does not know is refused, naming the table. Use the code version that made the backup, or add `--skip-unknown` to restore the rest.
- Credentials are not in a backup. `program.json` is a separate file in the same folder.

Fixed on 2026-12-22: until then the copy tool silently skipped the tables added since migration 0006 (the backups themselves were complete).

## Phase 1: code (done, local)

Postgres support behind the same API (`coach/db/pg.py`, `connection.py`; SQLite stays for local runs and tests). Secrets from the environment (`coach/secrets.py`). IAP login check (`coach/access.py`). Jobs (`coach/jobs.py`). Cloud backups as a JSON export (`coach/backup.py`). Copy tool (`python -m coach.db.copy`). `Dockerfile`, `.dockerignore`.

## Phase 2: accounts (the user, with guidance)

1. Google Cloud: add a billing account (card; 90-day trial, no automatic charging) and link it to the project. Then create a **$1 budget alert**.
2. Neon: free account → project `coach` in **AWS Frankfurt (eu-central-1)** → copy the connection string into a local, git-ignored place only, never into chat. Create a second, disposable database `coach_test` for the Postgres tests.
3. Run the Postgres tests locally against `coach_test`, with `COACH_TEST_DATABASE_URL` set in your own terminal.

## Phase 3: deploy (each step with the user's OK)

1. Install the Google Cloud CLI (official installer).
2. Enable the APIs: Cloud Run, Cloud Build, Artifact Registry, Secret Manager, Cloud Scheduler, IAP.
3. Create the 6 secrets from the local values.
4. Copy the data: `python -m coach.db.copy --from data/coach.sqlite --to-env`.
5. Deploy the service (`gcloud run deploy --source .`), max 1 instance, IAP on, allow the user's email, and set `COACH_IAP_AUDIENCE`.
6. Create the 3 jobs and their schedules (Asia/Jerusalem: 05:25 daily, Sat 20:05, 03:00 daily). The nightly job gets the backup bucket mounted.
7. Test from the phone. Then disable the Windows tasks; local OneDrive backups stay until the cloud ones are proven.
