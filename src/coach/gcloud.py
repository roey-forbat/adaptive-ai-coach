"""Run `gcloud` for the athlete's own key tools. A secret only ever goes in on stdin."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from typing import Any

Runner = Callable[..., Any]


def run(args: list[str], runner: Runner = subprocess.run, stdin: str | None = None) -> bool:
    """True if the command succeeded. Its output is captured, never shown."""
    exe = shutil.which("gcloud") or "gcloud"
    try:
        done = runner(
            [exe, *args], input=stdin, capture_output=True, text=True, check=False, timeout=300
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bool(done.returncode == 0)
