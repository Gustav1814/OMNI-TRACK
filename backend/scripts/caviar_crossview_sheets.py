"""
Contact sheets for labelling CAVIAR cross-view identities (corridor view <-> front view).

CAVIAR's ground truth numbers people separately in each view, so which corridor id is which
front id has to be labelled by eye. For every sequence this draws one sheet: each GT identity
of each view as a row of its 5 largest crops plus its frame range (the two views are
synchronised, so overlapping frame ranges are a strong cue). The labels go to
eval/annotations/caviar_crossview.json and are used by eval/reid_crossview.py.

    .venv/Scripts/python scripts/caviar_crossview_sheets.py SEQ [SEQ ...] --out DIR
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

BACKEND = Path(__file__).resolve().parent.parent
CACHE = BACKEND / "storage/datasets/caviar_reid_crops"
TILE_H, TILE_W = 128, 64


def identities(seq: str) -> dict[str, list[tuple[Path, int]]]:
    raw = json.loads((CACHE / "index.json").read_text())
    out: dict[str, list[tuple[Path, int]]] = defaultdict(list)
    for f, ident, frame in raw.get(seq, []):
        out[ident].append((CACHE / f, frame))
    return out


def sheet(seq: str) -> np.ndarray:
    ids = identities(seq)
    rows = []
    for view in ("cam1_corridor", "cam2_front"):
        keys = sorted((k for k in ids if f"/{view}/" in k), key=lambda k: int(k.rsplit("/", 1)[1]))
        head = np.full((26, 6 * TILE_W + 200, 3), 40, np.uint8)
        cv2.putText(head, f"{seq}  {view}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        rows.append(head)
        for k in keys:
            crops = ids[k]
            frames = [fr for _, fr in crops]
            best = sorted(crops, key=lambda c: cv2.imread(str(c[0])).shape[0], reverse=True)[:5]
            best = sorted(best, key=lambda c: c[1])
            tiles = [cv2.resize(cv2.imread(str(p)), (TILE_W, TILE_H)) for p, _ in best]
            tiles += [np.zeros((TILE_H, TILE_W, 3), np.uint8)] * (5 - len(tiles))
            label = np.full((TILE_H, TILE_W + 200, 3), 255, np.uint8)
            pid = k.rsplit("/", 1)[1]
            tag = "C" if view == "cam1_corridor" else "F"
            cv2.putText(label, f"{tag}{pid}", (6, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 200), 2)
            cv2.putText(label, f"fr {min(frames)}-{max(frames)}", (6, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1)
            cv2.putText(label, f"n={len(crops)}", (6, 108), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 90, 90), 1)
            rows.append(np.hstack([label] + tiles))
    return np.vstack(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("seqs", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for s in args.seqs:
        cv2.imwrite(str(args.out / f"{s}.png"), sheet(s))
        print(args.out / f"{s}.png")


if __name__ == "__main__":
    main()
