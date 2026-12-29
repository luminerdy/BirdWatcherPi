"""Generate a few evenly spaced detections within the enabled feeder regions."""

import math
import tomllib
from types import SimpleNamespace


def load_regions(path):
    with path.open("rb") as f:
        data = tomllib.load(f)
    regions = []
    for r in data["motion"]["regions"]:
        if not r.get("enabled", True):
            continue
        x, y, w, h = [float(r[k]) for k in ("x", "y", "width", "height")]
        if (
            not all(math.isfinite(v) for v in [x, y, w, h])
            or min(x, y) < 0
            or min(w, h) <= 0
            or x + w > 1
            or y + h > 1
        ):
            raise ValueError("Invalid region")
        top = max(0, y - 0.15 * h)
        regions.append(
            SimpleNamespace(
                name=r["name"],
                x=x,
                y=top,
                width=w,
                height=min(1, y + h * 1.15) - top,
                enabled=True,
            )
        )
    if not regions:
        raise ValueError("No enabled feeder regions")
    return regions


def samples(files):
    n = len(files)
    k = min(n, max(5, min(9, (n + 4) // 5)))
    return [files[i * (n - 1) // (k - 1)] for i in range(k)] if k > 1 else files[:]


def analyze(detector, image, regions):
    h, w = image.shape[:2]

    def inside(d):
        x, y, r, b = d["box"]
        return any(
            a.x <= (x + r) / (2 * w) <= a.x + a.width and a.y <= (y + b) / (2 * h) <= a.y + a.height
            for a in regions
        )

    hits = (
        detector.analyze(image)["detections"]
        + detector.analyze(image, regions=regions)["detections"]
    )
    return {"detections": [d for d in hits if inside(d)]}
