"""Self-supervised Re-ID threshold on any footage (no labels): does it track the GT-calibrated one?

On every camera, two tracks visible at the same moment are different people. Their tracklet
features give a guaranteed-negative similarity distribution for THAT footage; the 99th percentile
is the 1%-false-accept point - the same statistic train_reid.py / REID_TRAINING.md use to set
REID_T_MATCH from CAVIAR ground truth. Same-track features >= 3 s apart are reported as a
(noisier, ID-switch-prone) positive reference.

Runs the app's own detector, PersonTracker, crop quality gate and Re-ID embedder per clip.

    python eval/reid_selfcal.py demo_videos/epfl/4p-c0.avi demo_videos/epfl/4p-c1.avi
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from common import BACKEND, base_parser, cap_threads, log, ml_lock, resolve_device, torch_threads

STORAGE = BACKEND / "storage"


def l2n(v):
    return v / max(float(np.linalg.norm(v)), 1e-12)


def clip_features(path: Path, det, tracker_factory, reid, gate_cfg, fps_proc: float, k: int):
    """[(track_id, t_mid, start, end, feature)] - chunks of k gate-passing crops per track."""
    import cv2  # noqa: PLC0415

    from app.ai.reid import box_iou_matrix, crop_quality  # noqa: PLC0415

    cap = cv2.VideoCapture(str(path))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, round(src_fps / fps_proc))
    tracker = tracker_factory(src_fps / step)
    crops = defaultdict(list)   # tid -> [(ts, crop)]
    together = defaultdict(int)  # (tid_a, tid_b) -> processed frames where both were confirmed
    i = -1
    while True:
        ok = cap.grab()
        i += 1
        if not ok:
            break
        if i % step:
            continue
        ok, frame = cap.retrieve()
        if not ok:
            break
        ts = i / src_fps
        d = det.predict_batch([frame])[0]
        out = tracker.update(d.xyxy, d.conf, ts)
        ids = sorted(t.track_id for t in out.confirmed)
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                together[(ids[a], ids[b])] += 1
        boxes = np.array([t.xyxy for t in out.confirmed], np.float32).reshape(-1, 4)
        iou = box_iou_matrix(boxes, boxes)
        np.fill_diagonal(iou, 0)
        h, w = frame.shape[:2]
        for j, t in enumerate(out.confirmed):
            ok_q, _, _ = crop_quality(t.xyxy, t.confidence, (w, h), float(iou[j].max()) if len(iou) else 0.0, gate_cfg)
            if ok_q:
                x1, y1, x2, y2 = (int(v) for v in t.xyxy)
                crops[t.track_id].append((ts, frame[max(0, y1):y2, max(0, x1):x2].copy()))
    cap.release()
    feats = []
    for tid, items in crops.items():
        for c in range(0, len(items) - k + 1, k):
            chunk = items[c:c + k]
            e = reid.extract_batch([im for _, im in chunk])
            if e is None:
                continue
            feats.append((tid, float(np.mean([t for t, _ in chunk])), chunk[0][0], chunk[-1][0], l2n(e.mean(axis=0))))
    return feats, together


MIN_TOGETHER = 6  # processed frames (1 s at 6 fps) both tracks confirmed at once => certainly two people


def pair_stats(feats, together):
    pos, neg = [], []
    for a in range(len(feats)):
        for b in range(a + 1, len(feats)):
            ta, tb = feats[a], feats[b]
            s = float(ta[4] @ tb[4])
            if ta[0] == tb[0]:
                if abs(ta[1] - tb[1]) >= 3.0:
                    pos.append(s)
            elif together.get((min(ta[0], tb[0]), max(ta[0], tb[0])), 0) >= MIN_TOGETHER:
                neg.append(s)  # confirmed in the same frames for >= 1 s: two different people
    pos, neg = np.array(pos), np.array(neg)
    out = {"neg_pairs": int(len(neg)), "pos_pairs": int(len(pos))}
    if len(neg):
        out.update(neg_q99=round(float(np.quantile(neg, 0.99)), 4), neg_median=round(float(np.median(neg)), 4))
    if len(pos):
        out.update(pos_median=round(float(np.median(pos)), 4),
                   pos_above_neg_q99=round(float((pos >= out.get("neg_q99", 1)).mean()), 4))
    if len(pos) and len(neg):
        ranks = np.concatenate([pos, neg]).argsort().argsort()[:len(pos)] + 1
        out["auc"] = round(float((ranks.sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 4)
    return out


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("clips", nargs="+", help="paths under backend/storage/")
    p.add_argument("--weights", default=None, help="Re-ID weight file in model_weight/ (default: REID_WEIGHTS_PATH)")
    args = p.parse_args()
    cap_threads(args.threads)
    from app.config import settings  # noqa: PLC0415

    started = time.time()
    with ml_lock():
        torch_threads(args.threads)
        device = resolve_device(args.device)
        from app.ai.detector import PersonDetector  # noqa: PLC0415
        from app.ai.reid import PersonReID, QualityConfig  # noqa: PLC0415
        from app.ai.tracker import PersonTracker  # noqa: PLC0415

        path, imgsz = settings.person_model_for(device)
        det = PersonDetector(path, device=device, imgsz=imgsz, conf=settings.PERSON_CONF)
        weights = str(BACKEND / "model_weight" / args.weights) if args.weights else settings.REID_WEIGHTS_PATH
        reid = PersonReID(settings.REID_MODEL, weights=weights, device=device)

        def tracker_factory(fps):
            return PersonTracker(fps=fps, track_high_thresh=settings.TRACK_HIGH_THRESH,
                                 track_low_thresh=settings.TRACK_LOW_THRESH, new_track_thresh=settings.TRACK_NEW_THRESH,
                                 match_thresh=settings.TRACK_MATCH_THRESH, buffer_s=settings.TRACK_BUFFER_S,
                                 min_hits=settings.TRACK_MIN_HITS)

        res = {}
        for clip in args.clips:
            feats, together = clip_features(STORAGE / clip, det, tracker_factory, reid, QualityConfig.from_settings(),
                                            float(settings.PROCESSING_FPS), int(settings.REID_TRACKLET_TOP_K))
            res[clip] = {"tracks": len({f[0] for f in feats}), "features": len(feats), **pair_stats(feats, together)}
            log(f"{clip}: {res[clip]}")
    print(json.dumps({"t_match": settings.REID_T_MATCH, "clips": res, "seconds": round(time.time() - started)}, indent=1))


if __name__ == "__main__":
    main()
