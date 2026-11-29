"""Accuracy gate for the GPU preprocessing path of app.ai.detector.PersonDetector.

Scores the frozen CAVIAR detection frames (eval/manifests/caviar_detect.json, same GT and
matching as eval/detect.py) through the APP's PersonDetector.predict_batch twice - GPU
preprocessing on and off - and reports AP@0.5 and the per-batch latency for each.
The GPU path is kept only if its AP stays within --tolerance of the CPU-letterbox path.

    python eval/detect_gpu_gate.py
"""

from __future__ import annotations

import time

import numpy as np

import caviar
from common import base_parser, cap_threads, load_or_freeze_manifest, log, ml_lock, resolve_device, torch_threads
from detect import MANIFEST, match_frame
from common import average_precision


def frames(manifest):
    by_clip: dict[tuple[str, str], set[int]] = {}
    for it in manifest["items"]:
        by_clip.setdefault((it["seq"], it["view"]), set()).add(it["frame"])
    for (seq, view), wanted in sorted(by_clip.items()):
        gt = caviar.load_gt(seq, view)
        for idx, frame in caviar.iter_frames(caviar.video_path(seq, view), wanted):
            yield frame, gt.get(idx, np.zeros((0, 5)))[:, 1:5]


def run(det, data, min_h: float, batch: int) -> dict:
    scores, tps, n_gt, t_inf, n_b = [], [], 0, 0.0, 0
    for i in range(0, len(data), batch):
        chunk = data[i:i + batch]
        t = time.perf_counter()
        res = det.predict_batch([f for f, _ in chunk])
        t_inf += time.perf_counter() - t
        n_b += 1
        for (_, gt), d in zip(chunk, res):
            s, tp, ng = match_frame(d.xyxy, d.conf, gt, min_h)
            scores += s
            tps += tp
            n_gt += ng
    ap = average_precision(scores, tps, n_gt)
    return {"ap50": round(ap["ap"], 4), "max_recall": round(ap["max_recall"], 4),
            "ms_per_batch": round(1000 * t_inf / max(n_b, 1), 1), "preprocess": det.info().get("preprocess")}


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--batch", type=int, default=4)
    p.add_argument("--tolerance", type=float, default=0.002)
    args = p.parse_args()
    cap_threads(args.threads)
    manifest = load_or_freeze_manifest(MANIFEST, None)
    min_h = manifest["params"]["min_height_px"]
    data = list(frames(manifest))
    from app.config import settings  # noqa: PLC0415

    out = {}
    with ml_lock():
        torch_threads(args.threads)
        device = resolve_device(args.device)
        from app.ai.detector import PersonDetector  # noqa: PLC0415

        path, imgsz = settings.person_model_for(device)
        for mode in (False, True):
            settings.PERSON_GPU_PREPROCESS = mode
            det = PersonDetector(path, conf=0.001, iou=0.6, imgsz=imgsz, device=device, max_det=100)
            det.predict_batch([data[0][0]])  # first call creates the ultralytics predictor (warm-up)
            run(det, data[:8], min_h, args.batch)  # warm kernels and resize tables
            out["gpu" if mode else "cpu_letterbox"] = run(det, data, min_h, args.batch)
            log(f"GPU preprocess {mode}: {out['gpu' if mode else 'cpu_letterbox']}")
    diff = out["gpu"]["ap50"] - out["cpu_letterbox"]["ap50"]
    log(f"AP difference gpu - cpu = {diff:+.4f} (tolerance {args.tolerance}) -> "
        f"{'PASS' if abs(diff) <= args.tolerance else 'FAIL'}; frames={len(data)}")


if __name__ == "__main__":
    main()
