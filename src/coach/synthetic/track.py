"""Made-up second-by-second records for a synthetic run (v3-8a), so the run detail can be seen
on demo data. Seeded by the activity itself, so it never changes the rest of the dataset."""

from __future__ import annotations

import math
import random
from typing import Any

from coach.analytics.run_detail import analyze, zone_seconds
from coach.domain.models import Activity, TrackPoint

BOUNDS = [115, 134, 148, 160, 172, 190]  # made-up zones
STEP_S = 5


def demo_detail(activity: Activity) -> dict[str, Any] | None:
    if not activity.distance_m or not activity.avg_hr:
        return None
    rng = random.Random(activity.source_id)
    total = float(activity.duration_s)
    speed = activity.distance_m / total
    drift = rng.uniform(0.0, 0.09)
    points: list[TrackPoint] = []
    distance = 0.0
    for t in range(0, int(total) + 1, STEP_S):
        share = t / total
        warm = 1 - math.exp(-t / 150)
        hr = 95 + (activity.avg_hr - 95) * warm * (1 + drift * (share - 0.5)) + rng.gauss(0, 1.2)
        points.append(
            TrackPoint(
                t_s=t,
                distance_m=round(distance, 1),
                hr=round(hr),
                altitude_m=round(40 + 9 * math.sin(distance / 900) + rng.gauss(0, 0.2), 1),
            )
        )
        distance += STEP_S * speed * (1 + 0.03 * math.sin(t / 170) + rng.gauss(0, 0.015))
    return analyze(
        points,
        bounds=BOUNDS,
        watch_zone_s=zone_seconds(points, BOUNDS),
        intervals="intervals" in (activity.name or ""),
    )
