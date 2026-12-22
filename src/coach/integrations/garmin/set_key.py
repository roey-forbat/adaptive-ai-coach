"""Store or replace your Garmin Connect Personal API key.

    python -m coach.integrations.garmin.set_key --cloud        # replace it here and in the cloud
    python -m coach.integrations.garmin.set_key                # this PC only
    python -m coach.integrations.garmin.set_key --retry-cloud  # copy the stored key to the cloud
    python -m coach.integrations.garmin.set_key --expires 2027-12-22 [--cloud]
                                                               # only the date of the current key
    python -m coach.integrations.garmin.set_key --status       # is a key stored? (never shows it)
    python -m coach.integrations.garmin.set_key --delete       # remove the stored key

Run it in your own terminal. The key is typed at a hidden prompt, checked with Garmin (one
sign-in request), and only then stored in Windows Credential Manager. With --cloud it goes to
`gcloud secrets` on standard input, and the app is restarted with the new key and its expiry
date. Never paste the key into chat, files, or command arguments.
Create or revoke keys at https://connect.garmin.com/app/settings/personalApiToken
(choose 365 days, and delete the old key only after the new one works).
"""

from __future__ import annotations

import argparse
import getpass
import subprocess
import sys
from collections.abc import Callable
from datetime import date, datetime, timedelta

from coach import gcloud, secrets
from coach.config import get_settings
from coach.integrations.garmin.client import GarminAuthError, GarminClient, GarminError

ITEM = secrets.GARMIN_API_KEY
LIFETIMES = (30, 90, 180, 365)  # what Garmin offers
CLOUD_SECRET = "coach-garmin-key"  # noqa: S105 - the secret's name, not a value
REGION = "europe-west1"
SERVICE = "coach"
NOTIFY_JOB = "coach-weekly-review"  # the evening job: sends the expiry notification
EXPIRES_ENV = "COACH_GARMIN_KEY_EXPIRES"


def _check(key: str) -> None:
    with GarminClient(lambda: key, base_url=get_settings().garmin_base_url) as client:
        client.check_key()


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError("use YYYY-MM-DD") from None


def _to_cloud(runner: gcloud.Runner, *, with_key: bool) -> int:
    if with_key:
        added = gcloud.run(
            ["secrets", "versions", "add", CLOUD_SECRET, "--data-file=-"],
            runner,
            stdin=secrets.get_secret(ITEM),
        )
        if not added:
            print(
                "Could not add the key to Secret Manager (are you signed in to gcloud?). The "
                "cloud still uses the old key. Try again with --retry-cloud."
            )
            return 1
    env = f"--update-env-vars={EXPIRES_ENV}={secrets.get_secret(secrets.GARMIN_KEY_EXPIRES)}"
    where = [f"--region={REGION}", "--quiet"]
    app = gcloud.run(["run", "services", "update", SERVICE, env, *where], runner)
    job = gcloud.run(["run", "jobs", "update", NOTIFY_JOB, env, *where], runner)
    if not (app and job):
        what = " and ".join(n for n, ok in (("the app", app), ("the evening job", job)) if not ok)
        print(f"Could not update {what} in the cloud. Try again with --retry-cloud.")
        return 1
    print("The cloud is updated. Open the app and sync once to check.")
    if with_key:
        print("When that works, delete the old key on Garmin Connect.")
    return 0


def main(
    argv: list[str] | None = None,
    *,
    prompt: Callable[[str], str] = getpass.getpass,
    ask: Callable[[str], str] = input,
    check: Callable[[str], None] = _check,
    runner: gcloud.Runner = subprocess.run,
) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m coach.integrations.garmin.set_key",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true")
    group.add_argument("--delete", action="store_true")
    group.add_argument("--retry-cloud", action="store_true")
    group.add_argument("--expires", type=_day, metavar="YYYY-MM-DD")
    parser.add_argument("--cloud", action="store_true", help="also update the cloud app")
    args = parser.parse_args(argv)

    where = f"Windows Credential Manager (service '{secrets.SERVICE}', item '{ITEM}')"
    if args.status:
        print(f"Garmin key {'IS' if secrets.has_secret(ITEM) else 'is NOT'} stored in {where}.")
        known = secrets.has_secret(secrets.GARMIN_KEY_EXPIRES)
        until = secrets.get_secret(secrets.GARMIN_KEY_EXPIRES) if known else "not recorded"
        print(f"Expiry date: {until}.")
        return 0
    if args.delete:
        removed = secrets.delete_secret(ITEM)
        secrets.delete_secret(secrets.GARMIN_KEY_EXPIRES)
        print("Garmin key removed." if removed else "No Garmin key was stored.")
        return 0
    if args.retry_cloud:
        if not (secrets.has_secret(ITEM) and secrets.has_secret(secrets.GARMIN_KEY_EXPIRES)):
            print("No key with an expiry date is stored here. Run --cloud instead.")
            return 2
        return _to_cloud(runner, with_key=True)
    if args.expires:
        secrets.set_secret(secrets.GARMIN_KEY_EXPIRES, args.expires.isoformat())
        print(f"Expiry date saved: {args.expires.isoformat()}. The key itself didn't change.")
        return _to_cloud(runner, with_key=False) if args.cloud else 0

    if not sys.stdin.isatty():
        print("Refusing to read the key from a non-interactive input. Run this in a terminal.")
        return 2
    key = prompt("Garmin Personal API key (input hidden): ").strip()
    if len(key) < 16 or any(c.isspace() for c in key):
        print(
            "That does not look like a Personal API key (too short or contains spaces). "
            "Nothing stored."
        )
        return 2
    answer = ask("How many days did you choose for it? 30, 90, 180 or 365 [365]: ").strip()
    if answer and answer not in {str(n) for n in LIFETIMES}:
        print("Choose 30, 90, 180 or 365. Nothing stored.")
        return 2
    try:
        check(key)
    except GarminAuthError:
        print("Garmin refused this key. Nothing stored; the old key is still in use.")
        return 1
    except GarminError:
        print("Could not reach Garmin to check the key. Nothing stored; try again later.")
        return 1
    ends = datetime.now(get_settings().tz).date() + timedelta(days=int(answer or 365))
    secrets.set_secret(ITEM, key)
    secrets.set_secret(secrets.GARMIN_KEY_EXPIRES, ends.isoformat())
    print(f"Garmin accepted the key. Stored in {where}. It expires on {ends.isoformat()}.")
    return _to_cloud(runner, with_key=True) if args.cloud else 0


if __name__ == "__main__":
    sys.exit(main())
