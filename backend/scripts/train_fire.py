"""
Fine-tune the fire/smoke detector with hard negatives (run prepare_fire_data.py first).

  * Model: COCO-pretrained yolo11s (the old fire-smoke.pt is a YOLOv8n trained on a different
    Roboflow set and never saw D-Fire, store shelves or CCTV corridors).
  * Data: storage/datasets/fire_train (D-Fire train subset + SKU-110K shelves + CAVIAR train half
    as background images). Store demo clips, D-Fire TEST and the CAVIAR eval half are never used.
  * Alert threshold: chosen on the VALIDATION split only - the lowest confidence whose image-level
    precision (any qualifying box => "fire/smoke present") is >= --min-precision. Written to
    eval/results/fire_finetune.json; set FIRE_MIN_CONF from it only after eval/fire.py confirms.
  * Resource limits: batch 16, 4 dataloader workers, below-normal CPU priority.

    .venv/Scripts/python scripts/train_fire.py --epochs 40
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
DATA = BACKEND / "storage/datasets/fire_train"
RUNS = BACKEND / "storage/runs/fire"
GRID = np.round(np.arange(0.20, 0.951, 0.01), 2)
MIN_AREA_FRAC = 0.0005  # app.analytics.definitions.FIRE_MIN_AREA_FRAC


def image_scores(model, split: str, imgsz: int, device) -> tuple[np.ndarray, np.ndarray]:
    """Per image: max qualifying-box confidence, and whether the label has any box."""
    imgs = sorted((DATA / "images" / split).glob("*.jpg"))
    scores, truth = [], []
    for i in range(0, len(imgs), 64):
        batch = imgs[i:i + 64]
        for p, r in zip(batch, model.predict([str(x) for x in batch], imgsz=imgsz, conf=0.05, device=device,
                                             verbose=False, half=True)):
            h, w = r.orig_shape
            best = 0.0
            for (x1, y1, x2, y2), c in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy()):
                if (x2 - x1) * (y2 - y1) >= MIN_AREA_FRAC * w * h:
                    best = max(best, float(c))
            scores.append(best)
            lab = DATA / "labels" / split / f"{p.stem}.txt"
            truth.append(lab.is_file() and bool(lab.read_text().strip()))
    return np.array(scores), np.array(truth)


def pick_threshold(scores: np.ndarray, truth: np.ndarray, min_precision: float) -> dict:
    rows = []
    for t in GRID:
        pred = scores >= t
        tp, fp = int((pred & truth).sum()), int((pred & ~truth).sum())
        prec = tp / (tp + fp) if tp + fp else None
        rows.append({"t": float(t), "precision": None if prec is None else round(prec, 4),
                     "recall": round(tp / max(1, truth.sum()), 4), "fpr": round(fp / max(1, (~truth).sum()), 4)})
    ok = [r for r in rows if r["precision"] is not None and r["precision"] >= min_precision]
    return {"chosen": ok[0] if ok else None, "curve": rows}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="model_weight/yolo11s.pt")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--min-precision", type=float, default=0.9)
    ap.add_argument("--out", default="model_weight/fire-smoke-omnitrack.pt")
    args = ap.parse_args()
    try:
        import psutil

        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:  # noqa: BLE001
        pass
    from ultralytics import YOLO

    started = time.time()
    model = YOLO(str(BACKEND / args.base))
    model.train(data=str(DATA / "data.yaml"), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
                workers=args.workers, device=0, amp=True, cos_lr=True, patience=15, seed=0, deterministic=False,
                project=str(RUNS), name="train", exist_ok=True, plots=True, verbose=False)
    best = RUNS / "train" / "weights" / "best.pt"
    shutil.copy2(best, BACKEND / args.out)

    tuned = YOLO(str(BACKEND / args.out))
    s, t = image_scores(tuned, "val", args.imgsz, 0)
    pick = pick_threshold(s, t, args.min_precision)
    val = tuned.val(data=str(DATA / "data.yaml"), imgsz=args.imgsz, batch=args.batch, device=0, verbose=False,
                    project=str(RUNS), name="val", exist_ok=True, plots=False)
    report = {
        "base": args.base, "weights": args.out, "epochs": args.epochs, "imgsz": args.imgsz, "batch": args.batch,
        "data_manifest": json.loads((DATA / "manifest.json").read_text()),
        "val_box_map50": {"all": round(float(val.box.map50), 4),
                          **{tuned.names[i]: round(float(v), 4) for i, v in enumerate(val.box.ap50)}},
        "val_image_level": {"n_images": int(len(t)), "n_positive": int(t.sum()), "threshold": pick["chosen"],
                            "min_precision": args.min_precision, "curve": pick["curve"]},
        "train_minutes": round((time.time() - started) / 60, 1),
        "notes": ["Threshold chosen on the validation split only.",
                  "Never trained on: D-Fire test, the CAVIAR eval half (eval/fire.py), any store demo clip."],
    }
    (REPO / "eval/results/fire_finetune.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("val_box_map50", "train_minutes")}), report["val_image_level"]["threshold"])


if __name__ == "__main__":
    main()
