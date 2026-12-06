"""Fetch the public evaluation datasets into backend/storage/datasets/<name>/ (gitignored).

    python eval/fetch_datasets.py fer2013      # FER-2013 public test split, 4 shards, ~39 MB
    python eval/fetch_datasets.py market1501   # Market-1501 v15.09.15, ~110 MB
    python eval/fetch_datasets.py dfire        # D-Fire test split, frozen 1-in-3 subset, ~200 MB
    python eval/fetch_datasets.py caviar       # 26 two-view CAVIAR shopping-centre sequences + GT, ~600 MB
    python eval/fetch_datasets.py mall         # Mall crowd dataset, ~92 MB
    python eval/fetch_datasets.py fairface     # FairFace validation parquet, ~63 MB
    python eval/fetch_datasets.py epfl         # EPFL multi-camera 'laboratory', 2 cameras, ~200 MB
    python eval/fetch_datasets.py all
    python eval/fetch_datasets.py firesense    # demo fire clip only (downloads 594 MB, keeps 2.6 MB)
    python eval/fetch_datasets.py ucf_store    # 7 real store-CCTV demo clips from UCF-Crime, ~96 MB
    (the NVIDIA supermarket scene has its own script: python eval/fetch_nvidia_retail.py)

Hugging Face sources are pinned to a revision and sha256-checked. CAVIAR and Mall come from
the authors' sites, which publish no checksums: CAVIAR hashes are recorded in its index.json on
first download, and Mall is size-checked.
Licences: FER-2013 (ICML 2013 challenge, research use), Market-1501 (research
only, do not redistribute), D-Fire (CC0 per the authors' GitHub repository), CAVIAR
(EC Funded CAVIAR project/IST 2001 37540, research use with acknowledgement), Mall
(research use with citation), FairFace (CC BY 4.0), FIRESENSE (CC BY 4.0), UCF-Crime (research use, cite Sultani et al. 2018).
"""

from __future__ import annotations

import json
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

from common import DATASETS_DIR, download, log, sha256_file

HF = "https://huggingface.co/datasets"

FER = {
    "repo": "clip-benchmark/wds_fer2013",
    "revision": "9399b94167523fe5c40b3a857e24ef931ee4395b",
    "shards": {
        "test/0.tar": "93ad8bd1ee8d7c931ab1a1372ac56dd5b4ea65dbaac19acd42ef149bfbdccbb8",
        "test/1.tar": "f3f57b2079c42d1c94da4688fd8313e150f146f704f73798c1d57880c4fd2006",
        "test/2.tar": "17ee8ee8c2721fa95deb24c04045592f76f1d8337e4812ff11301986ab47372c",
        "test/3.tar": "3df05541304fbdb05baefcac6782762e95da58dbdefdce328b28ef8ca25ecde7",
    },
    # Training split (28,709 faces): used only by backend/scripts/train_emotion.py, never by an eval.
    "train_shards": {
        "train/0.tar": "2fc629c5823a77e81548fade683222de996e3cde49fff0f3a4948cca6c335a4e",
        "train/1.tar": "9c48fe85963c0761a2bfcde17e2a3db89f293c871974ab860b7f1653c6633967",
        "train/2.tar": "b31f11ff320eab1899f1759e3187d661b39ba6dbbfb1f4993c14641445dd8c30",
        "train/3.tar": "637b7e1c066615c1ab5e47034ebf1e36499f8c7989137e7e8b1b5e76b2984040",
    },
    # wds_fer2013 class index -> name (classnames.txt of the same revision)
    "classes": ["angry", "disgusted", "fearful", "happy", "neutral", "sad", "surprised"],
}

MARKET = {
    "repo": "Lekim89/market1501",
    "revision": "c9782d6d810364cd0d344a6bfe01d459713eeb51",
    "file": "Market-1501-v15.09.15.tar.gz",
    "sha256": "e6604a8a0f9663e5ac366387d481b201b614c66d29229c76cde6afa357742b96",
}

DFIRE = {
    "repo": "badsaarow/d-fire",
    "revision": "27f81e6f7d32fe3b29d366da9573b6150a3d148f",
    "rows_api": "https://datasets-server.huggingface.co/rows",
    "every": 3,  # frozen 1-in-3 subset of the 4,306-image test split (keeps the download ~200 MB)
    "total": 4306,
}


def dfire_expected() -> int:
    """Images in the complete frozen D-Fire subset (fire.py refuses a partial download)."""
    return len(range(0, DFIRE["total"], DFIRE["every"]))


def fer2013() -> Path:
    root = DATASETS_DIR / "fer2013"
    for shard, digest in FER["shards"].items():
        download(f"{HF}/{FER['repo']}/resolve/{FER['revision']}/{shard}", root / shard, digest)
    log(f"FER-2013 test shards ready in {root}")
    return root


def fer2013_train() -> Path:
    """FER-2013 training split (4 shards, ~156 MB) for fine-tuning the emotion model."""
    root = DATASETS_DIR / "fer2013"
    for shard, digest in FER["train_shards"].items():
        download(f"{HF}/{FER['repo']}/resolve/{FER['revision']}/{shard}", root / shard, digest)
    log(f"FER-2013 train shards ready in {root}")
    return root


def market1501() -> Path:
    root = DATASETS_DIR / "market1501"
    final = root / "Market-1501-v15.09.15"
    # query + bounding_box_test for eval/reid.py, bounding_box_train for backend/scripts/train_reid.py
    splits = ("query", "bounding_box_test", "bounding_box_train")
    if all((final / d).is_dir() for d in splits):
        return final
    archive = download(f"{HF}/{MARKET['repo']}/resolve/{MARKET['revision']}/{MARKET['file']}",
                       root / MARKET["file"], MARKET["sha256"])
    log(f"extracting Market-1501 ({', '.join(splits)})")
    with tarfile.open(archive, "r:gz") as tf:
        members = [m for m in tf.getmembers()
                   if m.isfile() and any(f"/{d}/" in f"/{m.name}" for d in splits)]
        tf.extractall(root, members=members, filter="data")
    hits = list(root.rglob("query"))
    if hits and hits[0].parent != final:
        hits[0].parent.rename(final)
    archive.unlink()
    return final


def _rows(offset: int, length: int) -> list[dict]:
    url = (f"{DFIRE['rows_api']}?dataset={DFIRE['repo']}&config=default&split=test"
           f"&offset={offset}&length={length}")
    for attempt in range(10):  # the datasets-server returns bursts of 5xx
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "omnitrack-eval/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)["rows"]
        except Exception as exc:  # noqa: BLE001 - transient API errors
            log(f"rows API retry {attempt + 1}: {exc}")
            time.sleep(min(60, 5 * (attempt + 1)))
    raise SystemExit("datasets-server rows API unavailable")


def dfire() -> Path:
    """Download every DFIRE['every']-th test image with its YOLO label (0 = smoke, 1 = fire)."""
    root = DATASETS_DIR / "dfire" / "test"
    (root / "images").mkdir(parents=True, exist_ok=True)
    (root / "labels").mkdir(parents=True, exist_ok=True)
    index_path = root / "index.json"
    index = json.loads(index_path.read_text()) if index_path.is_file() else {}
    total, page = DFIRE["total"], 100
    for off in range(0, total, page):
        wanted = [i for i in range(off, min(off + page, total)) if i % DFIRE["every"] == 0]
        if all(str(i) in index for i in wanted):
            continue
        for row in _rows(off, page):
            i = row["row_idx"]
            if i % DFIRE["every"] or str(i) in index:
                continue
            r = row["row"]
            name = r["filename"]
            img = root / "images" / name
            download(r["image"]["src"], img)
            (root / "labels" / Path(name).with_suffix(".txt")).write_text(r["label"] or "")
            index[str(i)] = {"file": name, "sha256": sha256_file(img), "label": r["label"] or ""}
        index_path.write_text(json.dumps(index, indent=0))
        log(f"D-Fire: {len(index)} images")
    return root


# --------------------------------------------------------------------------- CAVIAR
# Second CAVIAR set (Lisbon shopping centre): every sequence was filmed by two synchronised
# cameras, a corridor view and a shop-front view, each with hand-labelled GT XML.
# Sequence -> GT file stem (the site names GT as "c<stem>gt.xml" / "f<stem>gt.xml").
CAVIAR_URL = "https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA2"
CAVIAR_SEQS = {
    "EnterExitCrossingPaths1": "eecp1", "EnterExitCrossingPaths2": "eecp2",
    "OneLeaveShop1": "ols1", "OneLeaveShop2": "ols2",
    "OneLeaveShopReenter1": "olsr1", "OneLeaveShopReenter2": "olsr2",
    "OneShopOneWait1": "osow1", "OneShopOneWait2": "osow2",
    "OneStopEnter1": "ose1", "OneStopEnter2": "ose2",
    "OneStopMoveEnter1": "osme1", "OneStopMoveEnter2": "osme2",
    "OneStopMoveNoEnter1": "osmne1", "OneStopMoveNoEnter2": "osmne2",
    "OneStopNoEnter1": "osne1", "OneStopNoEnter2": "osne2",
    "ShopAssistant1": "sa1", "ShopAssistant2": "sa2",
    "ThreePastShop1": "3ps1", "ThreePastShop2": "3ps2",
    "TwoEnterShop1": "2es1", "TwoEnterShop2": "2es2", "TwoEnterShop3": "2es3",
    "TwoLeaveShop1": "2ls1", "TwoLeaveShop2": "2ls2",
    "WalkByShop1": "wbs1",
}
# local view name -> (site folder suffix, GT prefix)
CAVIAR_VIEWS = {"cam1_corridor": ("cor", "c"), "cam2_front": ("front", "f")}


def caviar() -> Path:
    """All 26 two-view CAVIAR shopping-centre sequences, laid out the way eval/caviar.py reads them:
    datasets/caviar/<seq>/<seq>_cam1_corridor.mpg + gt_cam1_corridor.xml (and cam2_front).

    The site publishes no checksums, so the sha256 of every file is recorded in index.json on
    first download; a later run re-checks against it and refuses a changed file.
    """
    from common import BACKEND  # noqa: PLC0415

    root = BACKEND / "storage" / "datasets" / "caviar"
    index_path = root / "index.json"
    index = json.loads(index_path.read_text()) if index_path.is_file() else {}
    for seq, stem in CAVIAR_SEQS.items():
        for view, (suffix, prefix) in CAVIAR_VIEWS.items():
            site = f"{CAVIAR_URL}/{seq}{suffix}"
            for url, dest in ((f"{site}/{seq}{suffix}.mpg", root / seq / f"{seq}_{view}.mpg"),
                              (f"{site}/{prefix}{stem}gt.xml", root / seq / f"gt_{view}.xml")):
                rel = dest.relative_to(root).as_posix()
                download(url, dest, index.get(rel))
                index.setdefault(rel, sha256_file(dest))
        index_path.write_text(json.dumps(index, indent=1, sort_keys=True))
        log(f"CAVIAR {seq}: both views ready")
    log(f"CAVIAR: {len(CAVIAR_SEQS)} sequences in {root}")
    return root


# --------------------------------------------------------------------------- Mall
MALL = {
    "url": "https://personal.ie.cuhk.edu.hk/~ccloy/files/datasets/mall_dataset.zip",
    "size": 91833998,
}


def mall() -> Path:
    """Mall dataset (Chen et al. BMVC 2012): 2,000 frames, mall_gt.mat, perspective_roi.mat."""
    import zipfile  # noqa: PLC0415

    from common import BACKEND  # noqa: PLC0415

    root = BACKEND / "storage" / "datasets" / "mall"
    final = root / "mall_dataset"
    if (final / "mall_gt.mat").is_file() and (final / "frames").is_dir():
        return final
    archive = download(MALL["url"], root / "mall_dataset.zip")
    if archive.stat().st_size != MALL["size"]:
        raise SystemExit(f"{archive} has an unexpected size; refusing to use it")
    log(f"Mall zip sha256 {sha256_file(archive)}")
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(root)
    if not (final / "mall_gt.mat").is_file():
        raise SystemExit(f"mall_gt.mat not found under {final} after extracting")
    archive.unlink()
    return final


# --------------------------------------------------------------------------- FairFace
FAIRFACE = {
    "repo": "HuggingFaceM4/FairFace",
    "revision": "54d573cdb8b5af490ba8da9da2799628f6e5c496",  # same pin as eval/demographics.py
    "file": "0.25/validation-00000-of-00001-951dbd63c8724ee1.parquet",
    "sha256": "d0cfac2888356b3d3fa3d837bc30961d8c860934e4c5df862e8cb87812bfa137",
}


def fairface() -> Path:
    """FairFace validation split (padding 0.25), the parquet eval/demographics.py pins."""
    dest = DATASETS_DIR / "fairface" / "validation-0.25.parquet"
    return download(f"{HF}/{FAIRFACE['repo']}/resolve/{FAIRFACE['revision']}/{FAIRFACE['file']}",
                    dest, FAIRFACE["sha256"], timeout=300)


# --------------------------------------------------------------------------- EPFL
EPFL_URL = "https://documents.epfl.ch/groups/c/cv/cvlab-pom-video1/www"
EPFL_CLIPS = {"4p-c0.avi": 103322644, "4p-c1.avi": 103353490}  # 'laboratory', 4 people, 2 of 4 cameras


def epfl() -> Path:
    """EPFL multi-camera 'laboratory' sequence, 2 cameras (CVLab-EPFL, research use): Re-ID on unseen video."""
    root = DATASETS_DIR / "epfl"
    for name, size in EPFL_CLIPS.items():
        p = download(f"{EPFL_URL}/{name}", root / name, None, timeout=600)
        if p.stat().st_size != size:
            raise SystemExit(f"{p} has an unexpected size; refusing to use it")
    log(f"EPFL laboratory clips ready in {root}")
    return root


# --------------------------------------------------------------------------- FIRESENSE (demo fire clip)
FIRESENSE_URL = "https://zenodo.org/api/records/836749/files/fire_videos.1406.zip/content"
FIRESENSE_ZIP_SIZE = 622676845
FIRESENSE_CLIP = {"member": "pos/posVideo6.875.avi", "name": "yard_cctv_fire.avi",
                  "sha256": "94bd37ea4a952fab0d76028c199607d0f42c2b58df312ab53bea5954599e7912"}


def firesense() -> Path:
    """The demo fire clip: FIRESENSE posVideo6 (fixed surveillance camera, CC BY 4.0, Zenodo 836749).

    Downloads the 594 MB archive, keeps only that clip in demo_videos/fire/ and deletes the archive.
    Not part of 'all': it is demo footage, not an evaluation set.
    """
    import zipfile
    out = DATASETS_DIR.parent / "demo_videos" / "fire" / FIRESENSE_CLIP["name"]
    if out.exists() and sha256_file(out) == FIRESENSE_CLIP["sha256"]:
        return out
    z = download(FIRESENSE_URL, DATASETS_DIR / "firesense" / "fire_videos.1406.zip", None, timeout=1800)
    if z.stat().st_size != FIRESENSE_ZIP_SIZE:
        raise SystemExit(f"{z} has an unexpected size; refusing to use it")
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(z) as zf:
        out.write_bytes(zf.read(FIRESENSE_CLIP["member"]))
    if sha256_file(out) != FIRESENSE_CLIP["sha256"]:
        out.unlink()
        raise SystemExit("FIRESENSE clip checksum mismatch")
    z.unlink()
    z.parent.rmdir()
    log(f"FIRESENSE fire clip ready at {out}")
    return out


# --------------------------------------------------------------------------- UCF-Crime store cameras (demo)
# Real in-store CCTV from the UCF-Crime "Shoplifting" class (Sultani et al., CVPR 2018, research use).
# The official UCF_Crimes.zip (103 GB) is mirrored on Hugging Face as byte-split parts; only the 7 clips
# below are read out of it with HTTP range requests (about 96 MB in total).
UCF_PARTS = "https://huggingface.co/datasets/backseollgi/UCF-Crime/resolve/main/UCF_Crimes.zip.part_0{}"
UCF_STORE = {  # demo name: (member in UCF_Crimes.zip, sha256)
    "phone_store_counter_crowd.mp4": ("Shoplifting050_x264.mp4", "68d03001f4b8b66fa847485426e50595f8234ee4bcca71a3630097cfa0758d40"),
    "clothing_store_aisle.mp4": ("Shoplifting029_x264.mp4", "44cf225cd1c75c8840e015277b76f73eb448fddee2524cf9cafeed3e9b6170ee"),
    "grocery_aisle_shelves.mp4": ("Shoplifting022_x264.mp4", "e274320d6a97349ada9bde6b614892a0ffbc767057d6908edc246a9a3ef56374"),
    "store_entrance_doors.mp4": ("Shoplifting045_x264.mp4", "9307454d136a642e3133deadb223d8e88a41eef4c0d2445b2a484a4360cf1cf0"),
    "store_floor_entrance.mp4": ("Shoplifting005_x264.mp4", "b752e28446de1559726faf7ba41e1b8425e51554fb13640dccfc9906a6bd1193"),
    "clothing_store_counter.mp4": ("Shoplifting033_x264.mp4", "d686f807c4bc0622fb89fdae881d6cb21292bca9ae49fa15fdfa4bb1198c260b"),
    "electronics_store_counter.mp4": ("Shoplifting015_x264.mp4", "6da5c049175da913380978247dfd975bcc167293d6bd14530f4fc244778fd772"),
}


def ucf_store() -> Path:
    """Seven real store-CCTV clips from UCF-Crime into demo_videos/real_store/ (not part of 'all')."""
    import bisect
    import io
    import zipfile

    out_dir = DATASETS_DIR.parent / "demo_videos" / "real_store"
    todo = {n: v for n, v in UCF_STORE.items()
            if not ((out_dir / n).exists() and sha256_file(out_dir / n) == v[1])}
    if not todo:
        return out_dir

    class Parts(io.RawIOBase):  # the byte-split parts, seen as one seekable file
        def __init__(self) -> None:
            self.urls, self.starts, total = [], [], 0
            for i in range(5):
                with urllib.request.urlopen(urllib.request.Request(UCF_PARTS.format(i), method="HEAD"), timeout=60) as r:
                    self.urls.append(r.url); self.starts.append(total); total += int(r.headers["Content-Length"])
            self.size, self.pos = total, 0

        def seekable(self) -> bool: return True
        def readable(self) -> bool: return True
        def tell(self) -> int: return self.pos

        def seek(self, off: int, whence: int = 0) -> int:
            self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
            return self.pos

        def readinto(self, b) -> int:
            n = min(len(b), self.size - self.pos)
            if n <= 0:
                return 0
            k = bisect.bisect_right(self.starts, self.pos) - 1
            end = self.starts[k + 1] if k + 1 < len(self.starts) else self.size
            n = min(n, end - self.pos); a = self.pos - self.starts[k]
            req = urllib.request.Request(self.urls[k], headers={"Range": f"bytes={a}-{a + n - 1}"})
            with urllib.request.urlopen(req, timeout=600) as r:
                data = r.read()
            b[:len(data)] = data; self.pos += len(data)
            return len(data)

    zf = zipfile.ZipFile(io.BufferedReader(Parts(), buffer_size=1 << 20))
    members = {i.filename.rsplit("/", 1)[-1]: i for i in zf.infolist()}
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (member, sha) in todo.items():
        dest = out_dir / name
        dest.write_bytes(zf.read(members[member]))
        if sha256_file(dest) != sha:
            dest.unlink()
            raise SystemExit(f"{member}: checksum mismatch")
        log(f"{name} <- {member}")
    return out_dir


ALL = ["caviar", "mall", "fairface", "fer2013", "market1501", "dfire", "epfl"]

if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    for name in (ALL if "all" in which else which):
        print(globals()[name]())
