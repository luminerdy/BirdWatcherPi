"""Rank a bounded shortlist for each species without changing any originals."""

import json
import os
import tempfile
from collections import defaultdict

import activity
import frames
from settings import BASE, CAPTURE, STATE


def rank(image, box):
    import cv2
    import numpy as np

    x, y, r, b = map(round, box)
    patch = image[y + (b - y) // 10 : y + 3 * (b - y) // 5, x + (r - x) // 6 : r - (r - x) // 6]
    if not patch.size:
        return -1
    a = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY).astype(np.float32)
    detail = np.percentile(abs(a - cv2.GaussianBlur(a, (5, 5), 1.2)), 95)
    clip = np.mean((a < 27) | (a > 241))
    return round(
        float(
            min(20, detail) * (1 - clip) ** 2 * min(1, (r - x) / 270) * min(1, np.median(a) / 80)
        ),
        3,
    )


def main():
    import cv2

    cv2.setNumThreads(1)
    days, _, _ = activity.index()
    groups = defaultdict(list)
    for visits in days.values():
        for v in visits:
            for name, photos in v["photos"].items():
                if name != "Unknown":
                    groups[name].extend((k, r) for k, r in photos if r.get("pred"))
    archives = frames.roots(STATE)
    target = BASE / "portraits.json"
    scores = activity.load(target, {})
    for name, photos in groups.items():
        for k, r in sorted(photos, key=lambda i: i[1]["score"] + i[1]["pred"][0][1], reverse=True)[
            :36
        ]:
            if k in scores:
                continue
            path = frames.locate(k, r, CAPTURE, archives)
            if not path:
                continue
            im = cv2.imread(str(path))
            if im is not None:
                scores[k] = rank(im, r["box"])
    with tempfile.NamedTemporaryFile(dir=BASE, mode="w", delete=False) as f:
        json.dump(scores, f)
    os.replace(f.name, target)
    print(len(scores), "ranked frames")


if __name__ == "__main__":
    main()
