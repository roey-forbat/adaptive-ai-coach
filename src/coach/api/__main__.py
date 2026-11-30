"""Run the phone app's backend locally: `python -m coach.api [--port 8600]`.

Binds to 127.0.0.1 only. In the cloud, the container runs uvicorn with COACH_AUTH_MODE=iap.
"""

from __future__ import annotations

import argparse

import uvicorn

from coach.api.app import create_app
from coach.config import get_settings
from coach.logging import setup_logging


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m coach.api", description=__doc__)
    parser.add_argument("--port", type=int, default=8600)
    args = parser.parse_args(argv)
    settings = get_settings()
    setup_logging(settings.log_level)
    uvicorn.run(create_app(settings), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
