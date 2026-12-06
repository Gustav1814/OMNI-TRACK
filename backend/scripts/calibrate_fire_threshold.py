"""Choose the fire alarm confidence on held-out D-Fire TRAIN images (never the test split).

The proposal asks for fire precision > 90 % with a false-positive rate < 5 %. Both depend on the
confidence gate of the alarm. This script fixes that gate on D-Fire training shards that were
used neither for fine-tuning (``prepare_fire_data.py`` used shards 4, 6 and 8) nor for testing:

    rule: the smallest confidence on a 0.05 grid at which, on these images, the precision is
          above 90 % and the false-positive rate is below 5 % with 95 % confidence (Wilson
          upper bound), so that the gate still holds on images it was not chosen on.

The result goes to ``model_weight/<weights>.threshold.json``.

Status (Dec 2026): experimental. The app's gate is still the constant ``FIRE_MIN_CONF = 0.5`` in
``app/analytics/definitions.py``; nothing reads the JSON yet, and docs/EVALUATION.md reports the
fire numbers at 0.5.

    python scripts/calibrate_fire_threshold.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
HF = "https://huggingface.co/datasets"
REPO, REVISION = "badsaarow/d-fire", "27f81e6f7d32fe3b29d366da9573b6150a3d148f"
SHARDS = {
    "data/train-00002-of-00009.parquet": "f5cafe962000587cea1fc312f476fa43c74e6b0192a22b38018e9b337586eccc",
    "data/train-00003-of-00009.parquet": "12e46f87637be9891a23507b15c80ee8a986523e12bf8b0be012e3f6c002d3c3",
    "data/train-00005-of-00009.parquet": "ff112ee42428c1c2426fae83d7442946d60dcccbd98218dee1772b7125ace49b",
    "data/train-00007-of-00009.parquet": "cc4037e490a05cdb299e7fd99f9dcbb72362752c3764112080d5bc0634567929",
}
GRID = [round(0.30 + 0.05 * i, 2) for i in range(11)]  # 0.30 ... 0.80
MAX_FPR, MIN_PRECISION = 0.05, 0.90


def wilson_upper(k: int, n: int, z: float = 1.96) -> float:
    """Upper end of the 95 % Wilson interval for a rate of k in n."""
    if n == 0:
        return 1.0
    p = k / n
    return (p + z * z / (2 * n) + z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / (1 + z * z / n)


def fetch(shard: str, digest: str, dest: Path) -> Path:
    if not dest.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        url = f"{HF}/{REPO}/resolve/{REVISION}/{shard}"
        print(f"downloading {url}", flush=True)
        req = urllib.request.Request(url, headers={"User-Agent": "omnitrack-fire-prep/1.0"})
        part = dest.with_name(dest.name + ".part")
        with urllib.request.urlopen(req, timeout=300) as r, part.open("wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        part.replace(dest)
    h = hashlib.sha256()
    with dest.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    if h.hexdigest() != digest:
        raise SystemExit(f"sha256 mismatch for {dest}")
    return dest


def main() -> None:
    import cv2  # noqa: PLC0415
    import polars as pl  # noqa: PLC0415
    from ultralytics import YOLO  # noqa: PLC0415

    from app.config import settings  # noqa: PLC0415

    weight = Path(settings.FIRE_MODEL_PATH)
    model = YOLO(str(weight))
    scores, positive = [], []
    for shard, digest in SHARDS.items():
        path = fetch(shard, digest, BACKEND / "storage/datasets/dfire/calibration" / Path(shard).name)
        df = pl.read_parquet(path, columns=["image", "label"])
        for row in df.iter_rows(named=True):
            img = cv2.imdecode(np.frombuffer(row["image"]["bytes"], np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            r = model.predict(img, imgsz=640, conf=0.05, verbose=False)[0]
            scores.append(float(r.boxes.conf.max()) if len(r.boxes) else 0.0)
            positive.append(bool((row["label"] or "").strip()))
        print(f"{shard}: {len(df)} images ({sum(positive)} with fire or smoke so far)", flush=True)
        del df
    s, pos = np.array(scores), np.array(positive)
    points = []
    for thr in GRID:
        hit = s >= thr
        tp, fp = int((hit & pos).sum()), int((hit & ~pos).sum())
        n_neg = int((~pos).sum())
        points.append({"conf": thr, "precision": round(tp / max(tp + fp, 1), 4), "recall": round(tp / max(int(pos.sum()), 1), 4),
                       "fpr": round(fp / max(n_neg, 1), 4), "fpr_upper_95": round(wilson_upper(fp, n_neg), 4)})
        print(points[-1], flush=True)
    ok = [p for p in points if p["fpr_upper_95"] < MAX_FPR and p["precision"] > MIN_PRECISION]
    if not ok:
        raise SystemExit("no confidence on the grid meets the rule on the calibration images")
    chosen = ok[0]
    out = {"weights": weight.name,
           "calibration_set": f"{REPO} @ {REVISION} / {sorted(SHARDS)} (not used for training or testing)",
           "n_images": int(len(s)), "n_positive": int(pos.sum()), "n_negative": int((~pos).sum()),
           "rule": f"smallest confidence on a 0.05 grid with precision > {MIN_PRECISION} and FPR < {MAX_FPR} "
                   "at 95 % confidence (Wilson upper bound)",
           "points": points, "fire_min_conf": chosen["conf"]}
    dest = weight.with_name(weight.stem + ".threshold.json")
    dest.write_text(json.dumps(out, indent=1))
    print(f"FIRE_MIN_CONF = {chosen['conf']}  (written to {dest.name})")


if __name__ == "__main__":
    main()
