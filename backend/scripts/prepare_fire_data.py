"""
Build the fire/smoke fine-tuning set (YOLO format) under storage/datasets/fire_train/.

Sources (every file sha256-recorded in fire_train/manifest.json):
  * D-Fire TRAIN split (Venancio et al. 2022, CC0), a pinned subset of its parquet shards:
    fire, smoke, both and none images with YOLO labels (0 = smoke, 1 = fire in D-Fire;
    remapped here to the app's order 0 = Fire, 1 = Smoke).
  * SKU-110K train images (retail shelves, research use): hard negatives for the red/yellow
    packaging that set off the old model. No labels = background images.
  * CAVIAR fire-negative TRAIN half: every Nth frame of the even-indexed sequences (both views).
    The odd-indexed half is reserved for eval/fire.py, so the eval never sees training frames.

Never used for training: D-Fire TEST (eval), the CAVIAR eval half, and every store demo clip.

    .venv/Scripts/python scripts/prepare_fire_data.py            # ~0.9 GB downloaded, ~0.4 GB kept
"""

from __future__ import annotations

import hashlib
import io
import json
import random
import sys
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(REPO / "eval"))
OUT = BACKEND / "storage/datasets/fire_train"
TMP = OUT / "_download"

HF = "https://huggingface.co/datasets"
DFIRE = {"repo": "badsaarow/d-fire", "revision": "27f81e6f7d32fe3b29d366da9573b6150a3d148f",
         "shards": ["data/train-00004-of-00009.parquet", "data/train-00006-of-00009.parquet",
                    "data/train-00008-of-00009.parquet"]}
SKU = {"repo": "benjamintli/sku110k", "revision": "main", "shards": ["data/train-00000-of-00019.parquet"],
       "max_images": 400}
CAVIAR_EVERY = 50          # frames (2 s at 25 fps)
VAL_FRAC = 0.1
MAX_SIDE = 960             # keep files small; training runs at 640
DFIRE_TO_APP = {0: 1, 1: 0}  # D-Fire: 0 smoke, 1 fire  ->  app: 0 Fire, 1 Smoke


def caviar_fire_split() -> tuple[list[str], list[str]]:
    """(train, eval) halves of the CAVIAR sequences for fire negatives. Shared with eval/fire.py."""
    import caviar  # noqa: PLC0415

    seqs = caviar.sequences()
    return seqs[0::2], seqs[1::2]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file():
        return dest
    part = dest.with_name(dest.name + ".part")
    print(f"downloading {url}", flush=True)
    req = urllib.request.Request(url, headers={"User-Agent": "omnitrack-fire-prep/1.0"})
    with urllib.request.urlopen(req, timeout=300) as r, part.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    part.replace(dest)
    return dest


def save_image(data: bytes, dest: Path) -> tuple[int, int]:
    import cv2  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415

    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("undecodable image")
    h, w = img.shape[:2]
    s = min(1.0, MAX_SIDE / max(h, w))
    if s < 1.0:
        img = cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return img.shape[1], img.shape[0]


def split_of(name: str) -> str:
    return "val" if int(hashlib.md5(name.encode()).hexdigest(), 16) % 1000 < VAL_FRAC * 1000 else "train"


def write_item(name: str, data: bytes, label: str, stats: dict, source: str) -> None:
    sp = split_of(name)
    save_image(data, OUT / "images" / sp / f"{name}.jpg")
    (OUT / "labels" / sp).mkdir(parents=True, exist_ok=True)
    (OUT / "labels" / sp / f"{name}.txt").write_text(label)
    key = f"{source}:{sp}:{'positive' if label.strip() else 'background'}"
    stats[key] = stats.get(key, 0) + 1


def remap_dfire(label: str) -> str:
    rows = []
    for line in (label or "").splitlines():
        parts = line.split()
        if len(parts) == 5:
            rows.append(" ".join([str(DFIRE_TO_APP[int(parts[0])])] + parts[1:]))
    return "\n".join(rows) + ("\n" if rows else "")


def main() -> None:
    import polars as pl  # noqa: PLC0415

    OUT.mkdir(parents=True, exist_ok=True)
    stats: dict[str, int] = {}
    manifest = {"classes": ["Fire", "Smoke"], "sources": []}

    for shard in DFIRE["shards"]:
        p = fetch(f"{HF}/{DFIRE['repo']}/resolve/{DFIRE['revision']}/{shard}", TMP / Path(shard).name)
        manifest["sources"].append({"dataset": "D-Fire train", "file": shard, "sha256": sha256(p),
                                    "repo": DFIRE["repo"], "revision": DFIRE["revision"]})
        df = pl.read_parquet(p, columns=["image", "label", "filename"])
        for row in df.iter_rows(named=True):
            name = "dfire_" + Path(row["filename"]).stem
            write_item(name, row["image"]["bytes"], remap_dfire(row["label"]), stats, "dfire")
        print(f"{shard}: {len(df)} images", flush=True)
        p.unlink()

    rng = random.Random(0)
    for shard in SKU["shards"]:
        p = fetch(f"{HF}/{SKU['repo']}/resolve/{SKU['revision']}/{shard}", TMP / Path(shard).name)
        manifest["sources"].append({"dataset": "SKU-110K train (hard negatives)", "file": shard,
                                    "sha256": sha256(p), "repo": SKU["repo"]})
        df = pl.read_parquet(p, columns=["image"])
        idx = sorted(rng.sample(range(len(df)), min(SKU["max_images"], len(df))))
        for i in idx:
            write_item(f"sku_{Path(shard).stem}_{i:05d}", df["image"][i]["bytes"], "", stats, "sku110k")
        print(f"{shard}: {len(idx)} of {len(df)} images", flush=True)
        p.unlink()

    import cv2  # noqa: PLC0415

    import caviar  # noqa: PLC0415

    train_seqs, eval_seqs = caviar_fire_split()
    for seq in train_seqs:
        for view in caviar.VIEWS:
            for i, frame in caviar.iter_frames(caviar.video_path(seq, view)):
                if i % CAVIAR_EVERY == 0:
                    ok, buf = cv2.imencode(".jpg", frame)
                    if ok:
                        write_item(f"caviar_{seq}_{view}_{i:05d}", buf.tobytes(), "", stats, "caviar")
    manifest["caviar"] = {"train_sequences": train_seqs, "eval_sequences_reserved": eval_seqs,
                          "every_n_frames": CAVIAR_EVERY}
    try:
        TMP.rmdir()
    except OSError:
        pass

    (OUT / "data.yaml").write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: Fire\n  1: Smoke\n")
    manifest["counts"] = dict(sorted(stats.items()))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest["counts"], indent=1))


if __name__ == "__main__":
    main()
