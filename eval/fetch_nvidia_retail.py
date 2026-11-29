"""Fetch one synthetic retail-store scene of NVIDIA PhysicalAI-SmartSpaces (MTMC_Tracking_2024).

    python eval/fetch_nvidia_retail.py                 # scene_071, all cameras
    python eval/fetch_nvidia_retail.py --cameras 4     # first 4 cameras only

Scenes 071-080 are the retail store (with a storage room). Every scene has synchronised videos,
per-camera calibration (camera matrix + floor homography) and MOTChallenge-style ground truth with
one person id across all cameras and world (floor) coordinates. Licence: CC-BY-4.0
(https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces). Synthetic (Omniverse), not real CCTV.
"""

from __future__ import annotations

import argparse
import json
import urllib.request

from common import DATASETS_DIR, download, log

REPO = "nvidia/PhysicalAI-SmartSpaces"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/main"
RESOLVE = f"https://huggingface.co/datasets/{REPO}/resolve/main"
CORRUPT = {"scene_071/camera_0649"}  # flagged in the dataset README


def listing(path: str) -> list[dict]:
    req = urllib.request.Request(f"{API}/{path}", headers={"User-Agent": "omnitrack-eval/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", default="scene_071")
    ap.add_argument("--split", default="test")
    ap.add_argument("--cameras", type=int, default=0, help="0 = all")
    args = ap.parse_args()
    base = f"MTMC_Tracking_2024/{args.split}/{args.scene}"
    root = DATASETS_DIR / "nvidia_retail" / args.scene
    entries = listing(base)
    files = [e for e in entries if e["type"] == "file"]
    cams = sorted(e["path"].split("/")[-1] for e in entries if e["type"] == "directory")
    cams = [c for c in cams if f"{args.scene}/{c}" not in CORRUPT]
    if args.cameras:
        cams = cams[:args.cameras]
    for f in files:
        download(f"{RESOLVE}/{f['path']}", root / f["path"].split("/")[-1], f.get("lfs", {}).get("oid"))
    for cam in cams:
        for f in listing(f"{base}/{cam}"):
            if f["type"] == "file":
                download(f"{RESOLVE}/{f['path']}", root / cam / f["path"].split("/")[-1], f.get("lfs", {}).get("oid"))
        log(f"{args.scene}/{cam} ready")
    (root / "SOURCE.md").write_text(
        f"NVIDIA PhysicalAI-SmartSpaces, {base} (CC-BY-4.0, synthetic retail store).\n"
        f"https://huggingface.co/datasets/{REPO}\nCameras: {', '.join(cams)}\n")
    log(f"{args.scene}: {len(cams)} cameras in {root}")


if __name__ == "__main__":
    main()
