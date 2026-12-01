"""Run the phone app's backend: `python -m coach.api [--host H] [--port P]`.

Locally it binds 127.0.0.1 (port 8600). In the cloud the container runs
`python -m coach.api --host 0.0.0.0` (port from $PORT) with COACH_AUTH_MODE=iap; listening
beyond this machine is refused in any other auth mode, so a misconfigured deploy fails
closed instead of serving without Google's sign-in check.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

import uvicorn

from coach.api.app import create_app
from coach.config import get_settings
from coach.logging import setup_logging

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
log = logging.getLogger("coach.api")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m coach.api", description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8600")))
    args = parser.parse_args(argv)
    settings = get_settings()
    setup_logging(settings.log_level)
    if args.host not in LOOPBACK and settings.auth_mode != "iap":
        log.error("refusing to listen on %s without COACH_AUTH_MODE=iap", args.host)
        return 2
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
