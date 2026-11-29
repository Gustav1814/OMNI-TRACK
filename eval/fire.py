"""Fire / smoke detection precision and false-alarm rate.

Proposal criterion: fire detection precision > 90% with false-positive rate < 5%.

Two parts, one model (the shipped fire-smoke.pt via the app's FireDetector
class map, imgsz 640 as in the pipeline):

1. D-Fire test split (frozen 1-in-3 subset, fire + smoke + negative images),
   image level: an image is predicted positive when the model returns any
   fire/smoke box at the operating confidence; it is truly positive when its
   label has any box. Precision, recall and FPR (on the negative images) are
   reported at the shipped confidence (FireDetector default 0.4) - the primary
   number - and at 0.5 / 0.6 for reference. Box-level AP@0.5 per class too.
2. CAVIAR shopping-centre clips (no fire anywhere = pure negatives), EVAL HALF only
   (odd-indexed sequences; the even half may be used as training negatives by
   backend/scripts/prepare_fire_data.py), scanned every --scan-s seconds:
   false alarms per hour for the instant rule (any box) and for the app's own alarm
   rule (app.analytics.definitions.fire_hit + fire_step: conf and area gate, 3 of 5,
   30 s clear, cooldown).
3. Store clips (backend/storage/demo_videos/store/, never trained on), same app rule:
   alarms on the fire clip (should be >= 1) and false alarms on the fire-free clips.

    python eval/fetch_datasets.py dfire
    python eval/fire.py                                         # shipped FIRE_MODEL_PATH
    python eval/fire.py --weight fire-smoke.pt                  # the old model, same protocol
"""

from __future__ import annotations

import json
import time
from collections import deque

import numpy as np

import caviar
import fetch_datasets
from common import (
    DATASETS_DIR,
    WEIGHTS_DIR,
    average_precision,
    base_parser,
    box_iou,
    cap_threads,
    load_or_freeze_manifest,
    log,
    manifest_ref,
    ml_lock,
    model_info,
    resolve_device,
    torch_threads,
    write_result,
)

MANIFEST = "dfire_test"
DFIRE_DIR = DATASETS_DIR / "dfire" / "test"
DFIRE_NAMES = {0: "smoke", 1: "fire"}
SHIPPED_CONF = 0.4  # app.ai.fire_detector.FireDetector default (pipeline does not override it)
CAVIAR_FPS = 25.0
STORE_DIR = DATASETS_DIR.parent / "demo_videos" / "store"
STORE_CLIPS = {"fire-room.mp4": True, "product-detection.mp4": False, "queue-1.mp4": False,
               "queue-2.mp4": False, "in-out-traffic.mp4": False}  # clip -> contains real fire


def caviar_eval_sequences() -> list[str]:
    """The CAVIAR half reserved for evaluation (same split as backend/scripts/prepare_fire_data.py)."""
    return caviar.sequences()[1::2]


def app_rule_alarms(scans: list[tuple[float, list, tuple[int, int]]], min_conf: float) -> dict:
    """Run the app's own alarm logic over (ts, detections, frame_wh) scans; count raised incidents."""
    from app.analytics import definitions as d  # noqa: PLC0415

    st, starts, reopens = d.FireState(), [], 0
    for ts, dets, wh in scans:
        ev = d.fire_step(st, ts, d.fire_hit(dets, wh, min_conf=min_conf))
        if ev == "start":
            starts.append(round(ts, 1))
        elif ev == "reopen":
            reopens += 1
    return {"alarms": len(starts), "alarm_times_s": starts, "reopens": reopens}


def scan_video(model, path, every_s: float, imgsz: int, device, names: dict, frames=None):
    """[(ts, [(xyxy, conf, cls)], (w, h))] at one scan per every_s seconds of video."""
    import cv2  # noqa: PLC0415

    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or CAVIAR_FPS
    step = max(1, round(every_s * fps))
    out, i = [], -1
    while True:
        ok = cap.grab()
        i += 1
        if not ok:
            break
        if i % step:
            continue
        ok, frame = cap.retrieve()
        if not ok:
            continue
        h, w = frame.shape[:2]
        r = model.predict(frame, imgsz=imgsz, conf=0.05, device=device, verbose=False)[0]
        dets = [(tuple(float(v) for v in b), float(c), names[int(k)])
                for b, c, k in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy())]
        out.append((i / fps, dets, (w, h)))
    cap.release()
    return out


def build_manifest() -> dict:
    index = json.loads((DFIRE_DIR / "index.json").read_text())
    items = [{"row": int(k), **v} for k, v in sorted(index.items(), key=lambda kv: int(kv[0]))]
    return {
        "dataset": "D-Fire test split (de Venancio et al. 2022), 1-in-3 subset",
        "source": f"https://huggingface.co/datasets/{fetch_datasets.DFIRE['repo']} @ {fetch_datasets.DFIRE['revision']}",
        "license": "D-Fire: CC0 1.0 (github.com/gaiasd/DFireDataset)",
        "split": f"test rows with row_idx % {fetch_datasets.DFIRE['every']} == 0",
        "items": items,
    }


def parse_label(text: str, w: int, h: int) -> list[tuple[str, list[float]]]:
    out = []
    for line in text.splitlines():
        p = line.split()
        if len(p) >= 5:
            c, xc, yc, bw, bh = int(float(p[0])), *(float(v) for v in p[1:5])
            out.append((DFIRE_NAMES[c], [(xc - bw / 2) * w, (yc - bh / 2) * h, (xc + bw / 2) * w, (yc + bh / 2) * h]))
    return out


def image_metrics(pred_max: np.ndarray, truth: np.ndarray, thr: float) -> dict:
    pos = pred_max >= thr
    tp, fp = int((pos & truth).sum()), int((pos & ~truth).sum())
    fn, tn = int((~pos & truth).sum()), int((~pos & ~truth).sum())
    return {
        "conf": thr,
        "precision": round(tp / max(tp + fp, 1), 4),
        "recall": round(tp / max(tp + fn, 1), 4),
        "fpr": round(fp / max(fp + tn, 1), 4),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
    }


def k_of_n_events(flags: list[bool], k: int, n: int, cooldown: int) -> int:
    """Count alarms: fire when >= k of the last n scans are positive, then stay silent `cooldown` scans."""
    window: deque[bool] = deque(maxlen=n)
    events, quiet = 0, 0
    for f in flags:
        window.append(f)
        if quiet:
            quiet -= 1
            continue
        if sum(window) >= k:
            events += 1
            quiet = cooldown
            window.clear()
    return events


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--weight", default=None, help="weight in model_weight/ (default: FIRE_MODEL_PATH)")
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--conf", type=float, default=None,
                   help="image-level operating confidence (default: FIRE_MIN_CONF, the app's alarm gate)")
    p.add_argument("--scan-s", type=float, default=0.5, help="seconds between fire scans (FIRE_INTERVAL_S)")
    p.add_argument("--skip-caviar", action="store_true")
    p.add_argument("--skip-store", action="store_true")
    args = p.parse_args()
    started = time.time()
    cap_threads(args.threads)
    from pathlib import Path  # noqa: PLC0415

    from app.analytics import definitions as d  # noqa: PLC0415
    from app.config import settings  # noqa: PLC0415

    args.weight = args.weight or Path(settings.FIRE_MODEL_PATH).name
    alarm_conf = float(getattr(settings, "FIRE_MIN_CONF", d.FIRE_MIN_CONF))
    op_conf = args.conf if args.conf is not None else alarm_conf
    if not (DFIRE_DIR / "index.json").is_file():
        raise SystemExit("D-Fire subset missing: run python eval/fetch_datasets.py dfire")
    have, want = len(json.loads((DFIRE_DIR / "index.json").read_text())), fetch_datasets.dfire_expected()
    if have != want:
        raise SystemExit(f"D-Fire subset incomplete ({have}/{want} images): re-run "
                         "python eval/fetch_datasets.py dfire (it resumes)")
    manifest = load_or_freeze_manifest(MANIFEST, build_manifest, refreeze=args.refreeze)
    weight = WEIGHTS_DIR / args.weight
    if not weight.is_file():
        raise SystemExit(f"{weight} missing - see scripts/download_default_weights.py (custom weight)")

    import cv2  # noqa: PLC0415

    with ml_lock():
        from ultralytics import YOLO  # noqa: PLC0415

        torch_threads(args.threads)
        device = resolve_device(args.device)
        model = YOLO(str(weight))
        names = {i: n.lower() for i, n in model.names.items()}
        log(f"fire model classes: {names}")

        # ---- part 1: D-Fire image level + box AP
        pred_max, truth, per_type = [], [], []
        box_scores = {"fire": [], "smoke": []}
        box_tp = {"fire": [], "smoke": []}
        n_gt = {"fire": 0, "smoke": 0}
        t_inf = 0.0
        for it in manifest["items"]:
            img = cv2.imread(str(DFIRE_DIR / "images" / it["file"]))
            if img is None:
                raise SystemExit(f"unreadable image {it['file']}")
            h, w = img.shape[:2]
            gt = parse_label(it["label"], w, h)
            t = time.perf_counter()
            r = model.predict(img, imgsz=args.imgsz, conf=0.05, device=device, verbose=False)[0]
            t_inf += time.perf_counter() - t
            cls = [names[int(c)] for c in r.boxes.cls.cpu().numpy()]
            conf = r.boxes.conf.cpu().numpy()
            xyxy = r.boxes.xyxy.cpu().numpy()
            pred_max.append(float(conf.max()) if len(conf) else 0.0)
            truth.append(bool(gt))
            types = {c for c, _ in gt}
            per_type.append("fire" if "fire" in types else "smoke" if "smoke" in types else "none")
            for c in ("fire", "smoke"):
                g = np.array([b for cc, b in gt if cc == c]).reshape(-1, 4)
                n_gt[c] += len(g)
                sel = [i for i, cc in enumerate(cls) if cc == c]
                used = np.zeros(len(g), bool)
                ious = box_iou(xyxy[sel], g) if sel and len(g) else np.zeros((len(sel), len(g)))
                for j in np.argsort(-conf[sel]) if sel else []:
                    box_scores[c].append(float(conf[sel][j]))
                    cand = np.where(~used & (ious[j] >= 0.5))[0] if len(g) else []
                    if len(cand):
                        used[cand[np.argmax(ious[j][cand])]] = True
                        box_tp[c].append(True)
                    else:
                        box_tp[c].append(False)
        pm, tr = np.asarray(pred_max), np.asarray(truth)
        pt = np.asarray(per_type)
        ops = [image_metrics(pm, tr, c) for c in sorted({op_conf, SHIPPED_CONF, 0.5, 0.6})]
        shipped = next(o for o in ops if o["conf"] == op_conf)
        dfire = {
            "operating_conf": op_conf,
            "operating_points": ops,
            "recall_fire_images": round(float((pm[pt == "fire"] >= op_conf).mean()), 4),
            "recall_smoke_only_images": round(float((pm[pt == "smoke"] >= op_conf).mean()), 4),
            "ap50_fire": round(average_precision(box_scores["fire"], box_tp["fire"], n_gt["fire"])["ap"], 4),
            "ap50_smoke": round(average_precision(box_scores["smoke"], box_tp["smoke"], n_gt["smoke"])["ap"], 4),
            "n_images": len(pm),
            "n_positive": int(tr.sum()),
            "n_negative": int((~tr).sum()),
            "ms_per_image": round(1000 * t_inf / max(len(pm), 1), 1),
        }
        log(f"D-Fire: {dfire}")

        # ---- part 2: CAVIAR negatives, event level
        rule = (f"app rule: hit = box conf >= {alarm_conf} and area >= {d.FIRE_MIN_AREA_FRAC:.2%} of frame; "
                f"{d.FIRE_HITS_REQUIRED} of {d.FIRE_WINDOW} scans; clear after {d.FIRE_CLEAR_S:g} s; "
                f"scan every {args.scan_s:g} s")
        cav = None
        if not args.skip_caviar:
            seqs = caviar_eval_sequences()
            n_scans, instant, alarms, seconds, with_alarm = 0, 0, 0, 0.0, []
            for seq in seqs:
                for view in caviar.VIEWS:
                    sc = scan_video(model, caviar.video_path(seq, view), args.scan_s, args.imgsz, device, names)
                    n_scans += len(sc)
                    seconds += (sc[-1][0] + args.scan_s) if sc else 0.0
                    instant += sum(any(c >= op_conf for _, c, _ in dets) for _, dets, _ in sc)
                    a = app_rule_alarms(sc, alarm_conf)
                    alarms += a["alarms"]
                    if a["alarms"]:
                        with_alarm.append(f"{seq}/{view}")
            hours = seconds / 3600
            cav = {
                "sequences": seqs,
                "video_hours": round(hours, 3),
                "n_scans": n_scans,
                "positive_scans": instant,
                "scan_fpr": round(instant / max(n_scans, 1), 5),
                "false_alarms_app_rule": alarms,
                "false_alarms_app_rule_per_hour": round(alarms / max(hours, 1e-9), 2),
                "rule": rule,
                "clips_with_alarm": with_alarm,
            }
            log(f"CAVIAR (eval half): {cav}")

        store = None
        if not args.skip_store and STORE_DIR.is_dir():
            store = {"rule": rule, "clips": {}}
            for clip, has_fire in STORE_CLIPS.items():
                path = STORE_DIR / clip
                if not path.is_file():
                    continue
                sc = scan_video(model, path, args.scan_s, args.imgsz, device, names)
                a = app_rule_alarms(sc, alarm_conf)
                store["clips"][clip] = {"contains_fire": has_fire, "seconds": round(sc[-1][0], 1) if sc else 0,
                                        **a}
            fire_clips = [v for v in store["clips"].values() if v["contains_fire"]]
            clean = [v for v in store["clips"].values() if not v["contains_fire"]]
            store["fire_clips_alarmed"] = sum(v["alarms"] > 0 for v in fire_clips)
            store["fire_clips"] = len(fire_clips)
            store["false_alarms_on_clean_clips"] = sum(v["alarms"] for v in clean)
            store["clean_minutes"] = round(sum(v["seconds"] for v in clean) / 60, 2)
            log(f"store clips: {store}")

    write_result(
        "fire",
        value=shipped["precision"],
        secondary_value=shipped["fpr"],
        metrics={"dfire": dfire, "caviar_negatives": cav, "store_clips": store},
        dataset=manifest_ref(MANIFEST, manifest),
        model=model_info(weight, imgsz=args.imgsz, conf=op_conf, classes=names),
        device=device,
        started=started,
        notes=[
            f"Primary = image-level precision on D-Fire at confidence {op_conf} (the app's alarm gate); "
            "secondary = FPR on D-Fire negative images at the same threshold.",
            "fire-smoke.pt is a team-trained YOLOv8n (Roboflow data, never D-Fire); fire-smoke-omnitrack.pt is "
            "fine-tuned on a D-Fire TRAIN subset + SKU-110K shelves + the CAVIAR train half "
            "(backend/scripts/train_fire.py). Neither saw D-Fire test, the CAVIAR eval half or the store clips.",
            "Alarm counts use the app's own logic (app.analytics.definitions.fire_hit / fire_step).",
        ],
    )


if __name__ == "__main__":
    main()
