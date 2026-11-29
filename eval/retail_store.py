"""Store-scene evaluation on NVIDIA PhysicalAI-SmartSpaces retail scene (synthetic, multi-camera, full GT).

Fetch first: python eval/fetch_nvidia_retail.py   (scene_071: 15 usable 1080p cameras, 31 shoppers,
one person id across every camera, MOTChallenge GT). Uses the APP's detector, tracker and Re-ID
model on the first --seconds of every camera at --fps (the live default is 6 fps):

1. Detection AP@0.5 (GT boxes under --min-height px are ignore regions, as in eval/detect.py).
2. Tracker A/B on identical detections: ByteTrack (shipped) vs BoT-SORT vs BoT-SORT + the app's Re-ID
   features. TrackEval HOTA / CLEAR / Identity per camera, combined.
3. Cross-camera Re-ID with TRUE identities: for each (person, camera) a tracklet-style query (L2 mean of
   its 5 tallest crops) is matched against the gallery identities (up to 8 views each) of the other
   cameras; best-scoring candidate accepted at score >= t. Precision / TAR / Rank-1 / pair AUC, plus the
   values at REID_T_MATCH.

    python eval/retail_store.py --seconds 120
"""

from __future__ import annotations

import time
from collections import defaultdict

import numpy as np

from common import DATASETS_DIR, average_precision, base_parser, cap_threads, log, ml_lock, resolve_device, \
    torch_threads, write_result
from detect import match_frame
from track import sequence_data, summarise, trackeval_modules

SCENE = DATASETS_DIR / "nvidia_retail" / "scene_071"
GRID = np.round(np.arange(0.30, 0.951, 0.01), 2)


def load_gt(path):
    gt = defaultdict(lambda: defaultdict(list))  # cam -> frame -> [(pid, x1, y1, x2, y2)]
    for line in open(path):
        p = line.split()
        cam, pid, fr = int(p[0]), int(p[1]), int(p[2])
        x, y, w, h = (float(v) for v in p[3:7])
        gt[cam][fr].append((pid, x, y, x + w, y + h))
    return gt


def l2n(v):
    return v / max(float(np.linalg.norm(v)), 1e-12)


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--seconds", type=float, default=120.0)
    p.add_argument("--fps", type=float, default=6.0)
    p.add_argument("--min-height", type=float, default=24.0)
    p.add_argument("--reid-every-s", type=float, default=1.0)
    args = p.parse_args()
    cap_threads(args.threads)
    started = time.time()
    import cv2  # noqa: PLC0415

    from app.config import settings  # noqa: PLC0415

    cams = sorted(int(d.name.split("_")[1]) for d in SCENE.glob("camera_*") if (d / "video.mp4").is_file())
    if not cams:
        raise SystemExit(f"No cameras in {SCENE}: run python eval/fetch_nvidia_retail.py")
    gt = load_gt(SCENE / "ground_truth.txt")
    det_cache, crops = {}, defaultdict(list)  # cam -> [(frame, xyxy, conf, frame_img_shape)]; (pid, cam) -> [(h, crop)]
    with ml_lock():
        torch_threads(args.threads)
        device = resolve_device(args.device)
        from app.ai.detector import PersonDetector  # noqa: PLC0415
        from app.ai.reid import PersonReID  # noqa: PLC0415

        path, imgsz = settings.person_model_for(device)
        det = PersonDetector(path, conf=0.001, iou=0.6, imgsz=imgsz, device=device, max_det=100)
        reid = PersonReID(settings.REID_MODEL, weights=settings.REID_WEIGHTS_PATH, device=device)
        min_crop_h = min(float(settings.REID_MIN_CROP_HEIGHT), float(settings.REID_MIN_CROP_HEIGHT_FRAC) * 1080)
        scores, tps, n_gt = [], [], 0
        t_det = 0.0
        for cam in cams:
            cap = cv2.VideoCapture(str(SCENE / f"camera_{cam:04d}" / "video.mp4"))
            src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            step, last = max(1, round(src_fps / args.fps)), int(args.seconds * src_fps)
            reid_step = max(step, round(args.reid_every_s * src_fps))
            rows, i = [], -1
            while True:
                ok = cap.grab()
                i += 1
                if not ok or i > last:
                    break
                if i % step:
                    continue
                ok, frame = cap.retrieve()
                t = time.perf_counter()
                d = det.predict_batch([frame])[0]
                t_det += time.perf_counter() - t
                g = gt[cam].get(i, [])
                gxy = np.array([r[1:] for r in g], np.float64).reshape(-1, 4)
                s, tp, ng = match_frame(d.xyxy, d.conf, gxy, args.min_height)
                scores += s
                tps += tp
                n_gt += ng
                keep = d.conf >= settings.PERSON_CONF
                xyxy, conf = d.xyxy[keep], d.conf[keep]
                feats = None
                if len(xyxy):
                    h, w = frame.shape[:2]
                    cs = [frame[max(0, int(y1)):min(h, int(y2)), max(0, int(x1)):min(w, int(x2))] for x1, y1, x2, y2 in xyxy]
                    feats = reid.extract_batch([c if c.size else frame[:2, :2] for c in cs])
                rows.append((i, xyxy, conf, feats))
                if i % reid_step == 0:  # GT crops for the cross-camera Re-ID study (app crop-height gate)
                    keep_g = [(pid, x1, y1, x2, y2) for pid, x1, y1, x2, y2 in g
                              if y2 - y1 >= min_crop_h and x1 > 2 and y1 > 2
                              and x2 < frame.shape[1] - 3 and y2 < frame.shape[0] - 3]
                    if keep_g:  # embed now, keep only (height, embedding): no frames held in memory
                        e = reid.extract_batch([frame[int(y1):int(y2), int(x1):int(x2)] for _, x1, y1, x2, y2 in keep_g])
                        for (pid, _x1, y1, _x2, y2), emb in zip(keep_g, e):
                            crops[(pid, cam)].append((y2 - y1, emb))
            cap.release()
            det_cache[cam] = (src_fps, rows)
            log(f"camera {cam}: {len(rows)} frames")
        ap = average_precision(scores, tps, n_gt)
        detection = {"ap50": round(ap["ap"], 4), "max_recall": round(ap["max_recall"], 4), "n_gt_boxes": n_gt,
                     "ms_per_frame": round(1000 * t_det / max(1, sum(len(r[1]) for r in det_cache.values())), 1)}
        log(f"detection: {detection}")

        # ---- tracker A/B on the cached detections
        from app.ai.tracker import PersonTracker  # noqa: PLC0415

        hota, clear, ident = trackeval_modules()
        tracking = {}
        for name, mode, use_reid in (("bytetrack", "bytetrack", False), ("botsort", "botsort", False),
                                     ("botsort_reid", "botsort", True)):
            per_cam = {}
            for cam, (src_fps, rows) in det_cache.items():
                tr = PersonTracker(fps=args.fps, mode=mode, with_reid=use_reid,
                                   track_high_thresh=settings.TRACK_HIGH_THRESH, track_low_thresh=settings.TRACK_LOW_THRESH,
                                   new_track_thresh=settings.TRACK_NEW_THRESH, match_thresh=settings.TRACK_MATCH_THRESH,
                                   buffer_s=settings.TRACK_BUFFER_S, min_hits=settings.TRACK_MIN_HITS)
                gt_frames, trk_frames = [], []
                for i, xyxy, conf, feats in rows:
                    out = tr.update(xyxy, conf, i / src_fps, img=None, feats=feats if use_reid else None)
                    c = out.confirmed
                    trk_frames.append((np.array([t.track_id for t in c], int),
                                       np.array([t.xyxy for t in c], float).reshape(-1, 4)))
                    g = gt[cam].get(i, [])
                    gt_frames.append((np.array([r[0] for r in g], int), np.array([r[1:] for r in g], float).reshape(-1, 4)))
                data = sequence_data(gt_frames, trk_frames, args.min_height)
                per_cam[cam] = {"HOTA": hota.eval_sequence(data), "CLEAR": clear.eval_sequence(data),
                                "Identity": ident.eval_sequence(data)}
            combined = {k: m.combine_sequences({c: v[k] for c, v in per_cam.items()})
                        for k, m in (("HOTA", hota), ("CLEAR", clear), ("Identity", ident))}
            tracking[name] = summarise(combined)
            log(f"tracker {name}: {tracking[name]}")

        # ---- cross-camera Re-ID with true identities
        k = int(settings.REID_TRACKLET_TOP_K)
        model = {}
        for key, items in crops.items():
            if len(items) < 2:
                continue
            e = np.stack([emb for _, emb in items])
            hts = np.array([h for h, _ in items])
            q = l2n(e[np.argsort(-hts)[:k]].mean(axis=0))
            groups = [list(range(j, min(j + k, len(items)))) for j in range(0, len(items), k)]
            pick = sorted(set(np.linspace(0, len(groups) - 1, min(8, len(groups))).round().astype(int)))
            views = np.stack([l2n(e[groups[g]].mean(axis=0)) for g in pick])
            model[key] = (q, views)
    recs = []
    by_cam = defaultdict(dict)
    for (pid, cam), v in model.items():
        by_cam[cam][pid] = v
    for (pid, cam), (q, _) in model.items():
        for other, gal in by_cam.items():
            if other == cam or pid not in gal:
                continue
            sc = {cand: float((views @ q).max()) for cand, (_, views) in gal.items()}
            best = max(sc, key=sc.get)
            recs.append({"score": sc[best], "correct": best == pid, "pos": sc[pid],
                         "neg": [s for c, s in sc.items() if c != pid]})
    pos = np.array([r["pos"] for r in recs])
    neg = np.array([s for r in recs for s in r["neg"]])
    ranks = np.concatenate([pos, neg]).argsort().argsort()[:len(pos)] + 1
    auc = (ranks.sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)) if len(pos) and len(neg) else None

    def at(t):
        acc = [r for r in recs if r["score"] >= t]
        ok = sum(r["correct"] for r in acc)
        return {"t": float(t), "accepted": len(acc), "correct": ok,
                "precision": round(ok / len(acc), 4) if acc else None, "tar": round(ok / len(recs), 4) if recs else None}

    curve = [at(t) for t in GRID]
    ok90 = [c for c in curve if c["precision"] is not None and c["precision"] >= 0.9]
    reid_metrics = {
        "queries": len(recs), "people": len({pid for pid, _ in model}), "cameras": len(by_cam),
        "rank1": round(float(np.mean([r["correct"] for r in recs])), 4) if recs else None,
        "pair_auc": round(float(auc), 4) if auc is not None else None,
        "at_t_match": at(float(settings.REID_T_MATCH)),
        "lowest_t_with_precision_0.9": ok90[0] if ok90 else None,
        "curve": curve, "min_crop_height_px": min_crop_h,
    }
    log(f"cross-camera Re-ID: { {k: v for k, v in reid_metrics.items() if k != 'curve'} }")
    write_result(
        "retail_store",
        value=reid_metrics["rank1"],
        metrics={"detection": detection, "tracking": tracking, "cross_camera_reid": reid_metrics,
                 "seconds_per_camera": args.seconds, "fps": args.fps, "cameras": cams},
        dataset={"name": "NVIDIA PhysicalAI-SmartSpaces MTMC_Tracking_2024 test/scene_071 (synthetic retail store)",
                 "split": f"first {args.seconds:g} s of {len(cams)} cameras at {args.fps:g} fps",
                 "source": "https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces", "license": "CC-BY-4.0"},
        model={"name": "app pipeline components", "person": path, "imgsz": imgsz, "reid": settings.REID_WEIGHTS_PATH},
        device=device,
        started=started,
        notes=["Synthetic (Omniverse) store: measures the method with exact multi-camera GT; not real CCTV.",
               "Tracker A/B uses one cached set of detections, so only the association differs."],
    )


if __name__ == "__main__":
    main()
