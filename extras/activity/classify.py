import json

import cv2
import numpy as np
import onnxruntime as ort
from birdwatcher.bird_detector import BirdDetector

import region as scan
from settings import BASE, CONFIG

cv2.setNumThreads(1)
detector = BirdDetector(BASE / "nanodet.onnx", threshold=0.25)
regions = scan.load_regions(CONFIG)
cfg = ort.SessionOptions()
cfg.intra_op_num_threads = 1
cfg.inter_op_num_threads = 1
session = ort.InferenceSession(str(BASE / "model.onnx"), cfg, providers=["CPUExecutionProvider"])
labels = json.loads((BASE / "classes.json").read_text())
assert len(labels) == session.get_outputs()[0].shape[-1] and all(
    x["index"] == i for i, x in enumerate(labels)
)


def classify(im, box):
    x, y, r, b = box
    size = round(max(r - x, b - y) * 1.2)
    h, w = im.shape[:2]
    size = min(size, h, w)
    left = min(w - size, max(0, round((x + r - size) / 2)))
    top = min(h - size, max(0, round((y + b - size) / 2)))
    crop = im[top : top + size, left : left + size]
    rgb = cv2.resize(
        crop,
        (384, 384),
        interpolation=cv2.INTER_AREA if size > 384 else cv2.INTER_LINEAR,
    )[:, :, ::-1]
    data = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32) / 255
    z = session.run(None, {"image": data})[0][0]
    p = np.exp(z - z.max())
    p /= p.sum()
    return [
        (labels[i]["species_name"].replace("_", " "), round(float(p[i]), 4))
        for i in p.argsort()[-1:-4:-1]
    ]
