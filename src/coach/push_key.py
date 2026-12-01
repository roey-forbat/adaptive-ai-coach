"""The signing key for phone notifications (Web Push, VAPID). Run it in your own terminal.

    python -m coach.push_key --status     # is a key stored? shows the PUBLIC key only
    python -m coach.push_key --create     # make a new key and store it in Credential Manager
    python -m coach.push_key --to-cloud   # copy the stored key into Google Secret Manager
    python -m coach.push_key --delete     # remove the stored key (phones must subscribe again)

The private key is generated here, stored in Windows Credential Manager, and never shown.
`--to-cloud` hands it to `gcloud secrets` on standard input (never as an argument), as a new
version of the secret `coach-push-key`; Cloud Run reads it as COACH_SECRET_PUSH_VAPID_PRIVATE_KEY.
Replacing the key means every phone has to turn notifications on again.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from collections.abc import Callable
from typing import Any

from coach import secrets
from coach.integrations.webpush import keys

CLOUD_SECRET = "coach-push-key"  # noqa: S105 - the secret's name, not a value
Runner = Callable[..., Any]


def _gcloud(args: list[str], runner: Runner, stdin: str | None = None) -> Any:
    exe = shutil.which("gcloud") or "gcloud"
    return runner(
        [exe, *args], input=stdin, capture_output=True, text=True, check=False, timeout=120
    )


def to_cloud(runner: Runner = subprocess.run) -> int:
    if not secrets.has_secret(keys.ITEM):
        print("No key stored. Run --create first.")
        return 2
    exists = _gcloud(["secrets", "describe", CLOUD_SECRET, "--format=value(name)"], runner)
    if exists.returncode != 0:
        made = _gcloud(
            ["secrets", "create", CLOUD_SECRET, "--replication-policy=automatic"], runner
        )
        if made.returncode != 0:
            print("Could not create the secret (are you signed in to gcloud?). Nothing stored.")
            return 1
    added = _gcloud(
        ["secrets", "versions", "add", CLOUD_SECRET, "--data-file=-"],
        runner,
        stdin=secrets.get_secret(keys.ITEM),
    )
    if added.returncode != 0:
        print("Could not add the key to Secret Manager. Nothing stored.")
        return 1
    print(
        f"Stored as a new version of '{CLOUD_SECRET}'. Disable older versions so only one "
        "counts against the free tier."
    )
    return 0


def main(argv: list[str] | None = None, *, runner: Runner = subprocess.run) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m coach.push_key",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--status", action="store_true")
    group.add_argument("--create", action="store_true")
    group.add_argument("--to-cloud", action="store_true")
    group.add_argument("--delete", action="store_true")
    parser.add_argument("--replace", action="store_true", help="with --create: replace a key")
    args = parser.parse_args(argv)

    where = f"Windows Credential Manager (service '{secrets.SERVICE}', item '{keys.ITEM}')"
    if args.status:
        public = keys.stored_public_key()
        if public is None:
            print(f"No valid notification key is stored in {where}.")
        else:
            print(f"A notification key IS stored in {where}.\nPublic key: {public}")
        return 0
    if args.delete:
        removed = secrets.delete_secret(keys.ITEM)
        print("Notification key removed." if removed else "No notification key was stored.")
        return 0
    if args.to_cloud:
        return to_cloud(runner)
    if secrets.has_secret(keys.ITEM) and not args.replace:
        print("A key is already stored. Use --create --replace to make a new one.")
        return 2
    secrets.set_secret(keys.ITEM, keys.new_private_key())
    print(f"New key stored in {where}. Public key: {keys.stored_public_key()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
