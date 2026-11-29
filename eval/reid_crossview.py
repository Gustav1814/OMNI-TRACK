"""Cross-view Re-ID on CAVIAR: calibrate the cross-camera match threshold (plan item 103).

The two CAVIAR views (corridor, shop front) see the same shoppers from very different
angles and distances, so cross-camera similarities are lower than same-camera ones and the
same-view REID_T_MATCH (calibrated on same-view pairs) rejects nearly every true handover.

Ground truth: eval/annotations/caviar_crossview.json (hand-linked corridor <-> front GT ids,
ambiguous ids excluded). No sequence used here was ever trained on.

Protocol - mirrors app.services.track_coordinator + app.ai.reid.ReIDGallery:
  * every GT identity becomes an identity with up to 8 views (L2 means of consecutive
    groups of REID_TRACKLET_TOP_K crops, spread over its life);
  * a query is a tracklet feature (L2 mean of its REID_TRACKLET_TOP_K tallest crops) from
    the other view; score against an identity = best-view cosine (similarity_matrix);
  * each query takes its best-scoring candidate in the same sequence (the assignment step)
    and is accepted when score >= t. Precision = correct accepts / accepts, TAR = correct
    accepts / queries. Both directions (front -> corridor and corridor -> front) are queried.

Threshold choice: the lowest t whose precision >= --min-precision on the CALIBRATION
sequences; it is then scored on the TEST sequences (the cross-camera demo clips).
Leave-one-sequence-out over all labelled sequences gives a second, pooled estimate.

    python eval/reid_crossview.py
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict

import numpy as np

from common import (
    BACKEND,
    EVAL_DIR,
    WEIGHTS_DIR,
    base_parser,
    cap_threads,
    log,
    ml_lock,
    model_info,
    resolve_device,
    sha256_file,
    torch_threads,
    write_result,
)

ANNOTATIONS = EVAL_DIR / "annotations" / "caviar_crossview.json"
GRID = np.round(np.arange(0.30, 0.901, 0.01), 2)
MAX_VIEWS = 8


def l2n(v: np.ndarray) -> np.ndarray:
    return v / max(float(np.linalg.norm(v)), 1e-12)


def identity_model(feats: np.ndarray, heights: np.ndarray, frames: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """(query feature, gallery views) for one GT identity, as the app would build them."""
    query = l2n(feats[np.argsort(-heights)[:k]].mean(axis=0))
    order = np.argsort(frames)
    groups = [order[i:i + k] for i in range(0, len(order), k)]
    pick = np.linspace(0, len(groups) - 1, min(MAX_VIEWS, len(groups))).round().astype(int)
    views = np.stack([l2n(feats[groups[g]].mean(axis=0)) for g in sorted(set(pick))])
    return query, views


def queries_for(seq: str, links: dict, excluded_front: set, ids: dict) -> list[dict]:
    """One record per query: best candidate score and whether it is the labelled match."""
    corridor = {k.split("/")[2]: v for k, v in ids.items() if k.startswith(f"{seq}/cam1_corridor/")}
    front = {k.split("/")[2]: v for k, v in ids.items() if k.startswith(f"{seq}/cam2_front/")}
    c2f = {c: f for c, f in links.items() if c in corridor and f in front}
    f2c = {f: c for c, f in c2f.items()}
    labelled_front = {f: front[f] for f in front if f not in excluded_front}
    out = []
    for f, c in f2c.items():            # front query -> every corridor identity
        q = front[f][0]
        cands = {cid: float((corridor[cid][1] @ q).max()) for cid in corridor}
        best = max(cands, key=cands.get)
        out.append({"seq": seq, "dir": "front->corridor", "score": cands[best], "correct": best == c,
                    "pos_score": cands[c], "neg_scores": [s for cid, s in cands.items() if cid != c]})
    for c, f in c2f.items():            # corridor query -> labelled front identities
        q = corridor[c][0]
        cands = {fid: float((labelled_front[fid][1] @ q).max()) for fid in labelled_front}
        best = max(cands, key=cands.get)
        out.append({"seq": seq, "dir": "corridor->front", "score": cands[best], "correct": best == f,
                    "pos_score": cands[f], "neg_scores": [s for fid, s in cands.items() if fid != f]})
    return out


def at(records: list[dict], t: float) -> dict:
    acc = [r for r in records if r["score"] >= t]
    ok = sum(r["correct"] for r in acc)
    return {"t": float(t), "queries": len(records), "accepted": len(acc), "correct": ok,
            "precision": round(ok / len(acc), 4) if acc else None,
            "tar": round(ok / len(records), 4) if records else None}


def choose(records: list[dict], min_precision: float, min_accepts: int) -> float | None:
    for t in GRID:  # lowest threshold that is precise enough = most handovers kept
        m = at(records, t)
        if m["accepted"] >= min_accepts and m["precision"] is not None and m["precision"] >= min_precision:
            # the precision must also hold for every higher threshold that still accepts something
            if all((at(records, u)["precision"] or 1.0) >= min_precision for u in GRID if u > t):
                return float(t)
    return None


def pair_auc(records: list[dict]) -> float | None:
    pos = np.array([r["pos_score"] for r in records])
    neg = np.array([s for r in records for s in r["neg_scores"]])
    if not len(pos) or not len(neg):
        return None
    ranks = np.concatenate([pos, neg]).argsort().argsort()[:len(pos)] + 1
    return round(float((ranks.sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 4)


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--weights", default=None, help="weight file in model_weight/ (default: REID_WEIGHTS_PATH)")
    p.add_argument("--min-precision", type=float, default=0.9)
    p.add_argument("--min-accepts", type=int, default=3)
    args = p.parse_args()
    started = time.time()
    cap_threads(args.threads)
    sys.path.insert(0, str(BACKEND / "scripts"))
    import cv2  # noqa: PLC0415
    from train_reid import caviar_crops  # noqa: PLC0415

    from app.config import settings  # noqa: PLC0415

    ann = json.loads(ANNOTATIONS.read_text())
    seqs = ann["groups"]["calibration"] + ann["groups"]["test"]
    crops = caviar_crops()
    rows = [r for s in seqs for r in crops.get(s, [])]
    if not rows:
        raise SystemExit("No CAVIAR crops for the labelled sequences (backend/storage/demo_videos/caviar)")
    weights = args.weights or settings.REID_WEIGHTS_PATH
    k = int(settings.REID_TRACKLET_TOP_K)

    with ml_lock():
        torch_threads(args.threads)
        device = resolve_device(args.device)
        from app.ai.reid import PersonReID  # noqa: PLC0415

        reid = PersonReID(settings.REID_MODEL, weights=str(WEIGHTS_DIR / weights), device=device)
        if not reid.is_loaded:
            raise SystemExit(f"Re-ID weights not loaded: {reid.error}")
        imgs = [cv2.imread(str(r[0])) for r in rows]
        feats = np.concatenate([reid.extract_batch(imgs[i:i + 256], batch_size=64) for i in range(0, len(imgs), 256)])
    heights = np.array([im.shape[0] for im in imgs])
    by_id = defaultdict(list)
    for i, r in enumerate(rows):
        by_id[r[1]].append(i)
    ids = {key: identity_model(feats[ix], heights[ix], np.array([rows[i][2] for i in ix]), k)
           for key, ix in by_id.items()}

    records = {}
    for s in seqs:
        excl = ann.get("excluded", {}).get(s, {}).get("front", [])
        records[s] = queries_for(s, ann["pairs"].get(s, {}), set(excl) if isinstance(excl, list) else set(), ids)
    calib = [r for s in ann["groups"]["calibration"] for r in records[s]]
    test = [r for s in ann["groups"]["test"] for r in records[s]]
    allr = calib + test

    t_calib = choose(calib, args.min_precision, args.min_accepts)
    # The calibration group alone is small (2 sequences); when it cannot support a threshold, fit on all
    # labelled sequences and rely on the leave-one-sequence-out run below for the out-of-sample estimate.
    t_all = choose(allr, args.min_precision, args.min_accepts)
    t_cross = t_calib if t_calib is not None else t_all
    loso = []
    for s in seqs:
        rest = [r for q, rs in records.items() if q != s for r in rs]
        t = choose(rest, args.min_precision, args.min_accepts)
        if t is not None:
            loso += [dict(r, fold_t=t) for r in records[s]]
    loso_acc = [r for r in loso if r["score"] >= r["fold_t"]]
    loso_ok = sum(r["correct"] for r in loso_acc)

    metrics = {
        "t_match_cross_recommended": t_cross,
        "t_chosen_on": "calibration sequences" if t_calib is not None else ("all labelled sequences (in-sample; see "
                                                                            "leave_one_sequence_out for the honest estimate)"
                                                                            if t_all is not None else None),
        "t_calibration_only": t_calib,
        "t_all_labelled": t_all,
        "at_recommended_all": at(allr, t_cross) if t_cross is not None else None,
        "curve_all": [at(allr, t) for t in GRID],
        "min_precision_target": args.min_precision,
        "calibration": {"sequences": ann["groups"]["calibration"], "queries": len(calib),
                        "rank1": round(float(np.mean([r["correct"] for r in calib])), 4) if calib else None,
                        "pair_auc": pair_auc(calib)},
        "test": {"sequences": ann["groups"]["test"], "queries": len(test),
                 "rank1": round(float(np.mean([r["correct"] for r in test])), 4) if test else None,
                 "pair_auc": pair_auc(test),
                 "at_recommended": at(test, t_cross) if t_cross is not None else None,
                 "at_same_view_t_match": at(test, float(settings.REID_T_MATCH))},
        "leave_one_sequence_out": {"queries": len(loso), "accepted": len(loso_acc), "correct": loso_ok,
                                   "precision": round(loso_ok / len(loso_acc), 4) if loso_acc else None,
                                   "tar": round(loso_ok / len(loso), 4) if loso else None},
        "per_sequence": {s: {"queries": len(rs), "rank1": round(float(np.mean([r["correct"] for r in rs])), 4) if rs else None,
                             "pair_auc": pair_auc(rs),
                             "wrong": [{"dir": r["dir"], "score": round(r["score"], 3), "pos_score": round(r["pos_score"], 3)}
                                       for r in rs if not r["correct"]]}
                         for s, rs in records.items()},
        "curve_test": [at(test, t) for t in GRID],
        "same_view_t_match": float(settings.REID_T_MATCH),
        "views_per_identity_max": MAX_VIEWS, "tracklet_top_k": k,
    }
    log(f"t_cross={t_cross} test={metrics['test']['at_recommended']} "
        f"same-view t={settings.REID_T_MATCH}: {metrics['test']['at_same_view_t_match']} loso={metrics['leave_one_sequence_out']}")
    write_result(
        "reid_crossview",
        value=(metrics["test"]["at_recommended"] or {}).get("tar"),
        metrics=metrics,
        dataset={"name": "CAVIAR two-view sequences, hand-linked cross-view identities",
                 "split": f"calibration {ann['groups']['calibration']}, test {ann['groups']['test']}",
                 "source": str(ANNOTATIONS.relative_to(EVAL_DIR.parent)), "annotations_sha256": sha256_file(ANNOTATIONS),
                 "n_queries": len(allr), "labelled_by": ann["provenance"]["labelled_by"]},
        model=model_info(WEIGHTS_DIR / weights, input="256x128", score="best-view cosine"),
        device=device,
        started=started,
        notes=["Labels are by eye from contact sheets; ambiguous ids excluded (see the annotation file).",
               "Precision is per query at its best candidate, as in the coordinator's assignment step."],
    )


if __name__ == "__main__":
    main()
