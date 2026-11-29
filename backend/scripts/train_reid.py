"""
Fine-tune the Re-ID model (OSNet-AIN, MSMT17 init) for OmniTrack's store cameras.

Training data
  * Market-1501 bounding_box_train (751 identities, 6 cameras), and
  * CAVIAR shopping-centre GT crops from the TRAIN sequences only. An identity is
    (sequence, view, person_id), because CAVIAR ids are not shared across the two views.
CAVIAR sequences used in the cross-camera demo are held out (HOLDOUT) and used only
for evaluation, so demo behaviour is never trained on. A few other CAVIAR sequences
(--val-seqs) are held out as a validation split for checkpoint selection, so the
hold-out numbers are never used to pick a model.

Loss: label-smoothed cross-entropy + batch-hard triplet (P identities x K images per batch).
Evaluation: Market-1501 query/gallery Rank-1/mAP (standard protocol) and, on held-out
CAVIAR, same-person vs different-person similarity (AUC, TAR at 1% FAR, threshold).

Training and optimisation methods (each can be switched off for an ablation):
  * mixed precision (fp16 autocast + GradScaler), channels_last, cuDNN autotune   --no-amp
  * threaded, prefetched augmentation so the GPU never waits on the CPU          --workers
  * head warm-up: only the new classifier trains first, backbone + BN frozen      --head-warmup-epochs
  * domain-balanced P x K batches: a fixed share of identities from CAVIAR       --caviar-frac
  * exponential moving average (EMA) of the weights, used for eval and saving    --ema
  * gradient-norm clipping                                                       --clip-grad
  * per-group warm-up + cosine LR with a floor; head LR x10                       --lr
  * best checkpoint chosen on the validation split (TAR@1%FAR, then AUC)          --val-seqs / --val-every

Device is chosen at run time (CUDA if present). Examples:
  .venv/bin/python scripts/train_reid.py --epochs 30                 # GPU (RTX 3060 Ti)
  .venv/bin/python scripts/train_reid.py --epochs 6 --p 8 --k 4      # CPU, memory-light
  .venv/bin/python scripts/train_reid.py --eval-only model_weight/osnet_ain_x1_0_omnitrack.pth

Output: model_weight/osnet_ain_x1_0_omnitrack.pth (backbone only, loads with
torchreid.utils.load_pretrained_weights) + eval/results/reid_finetune.json.
Point REID_WEIGHTS_PATH at it to use it in the live pipeline.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from torch.optim.swa_utils import AveragedModel, get_ema_multi_avg_fn

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
MARKET = BACKEND / "storage/datasets/market1501/Market-1501-v15.09.15"
CAVIAR = BACKEND / "storage/demo_videos/caviar"
CACHE = BACKEND / "storage/datasets/caviar_reid_crops"
HOLDOUT = {
    "OneLeaveShopReenter1", "OneLeaveShopReenter2", "TwoEnterShop1", "TwoEnterShop2",
    "TwoEnterShop3", "EnterExitCrossingPaths1", "EnterExitCrossingPaths2",
}
# validation split for checkpoint selection: multi-person train-set sequences, never in HOLDOUT
VAL_SEQS = "ShopAssistant2,TwoLeaveShop2,OneShopOneWait2"
H, W = 256, 128
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
_MARKET_RE = re.compile(r"^(-?\d+)_c(\d)")


# ----------------------------------------------------------------------------- data
def market_split(name: str) -> list[tuple[Path, int, int]]:
    out = []
    for p in sorted((MARKET / name).glob("*.jpg")):
        m = _MARKET_RE.match(p.name)
        if m and int(m.group(1)) > 0:  # -1 = junk, 0 = distractor
            out.append((p, int(m.group(1)), int(m.group(2))))
    return out


def caviar_crops(min_h: int = 48, step: int = 5) -> dict[str, list[tuple[Path, str, int]]]:
    """GT person crops per sequence, cached as small jpgs: {seq: [(path, identity, frame)]}."""
    index = CACHE / "index.json"
    if index.is_file():
        raw = json.loads(index.read_text())
        return {s: [(CACHE / f, i, n) for f, i, n in rows] for s, rows in raw.items()}
    CACHE.mkdir(parents=True, exist_ok=True)
    raw: dict[str, list] = defaultdict(list)
    for xml in sorted(CAVIAR.glob("*/gt_*.xml")):
        seq, view = xml.parent.name, xml.stem[3:]
        vids = list(xml.parent.glob(f"*_{view}.mpg"))
        if not vids:
            continue
        gt = {}
        for fr in ET.parse(xml).getroot().iter("frame"):
            n = int(fr.get("number"))
            if n % step == 0:
                gt[n] = [(int(o.get("id")), *(float(o.find("box").get(k)) for k in ("xc", "yc", "w", "h")))
                         for o in fr.iter("object")]
        cap, i = cv2.VideoCapture(str(vids[0])), -1
        while True:
            ok, frame = cap.read()
            i += 1
            if not ok:
                break
            for pid, xc, yc, w, h in gt.get(i, []):
                if h < min_h:
                    continue
                x1, y1 = int(max(0, xc - w / 2)), int(max(0, yc - h / 2))
                crop = frame[y1:int(yc + h / 2), x1:int(xc + w / 2)]
                if crop.size:
                    f = f"{seq}_{view}_{pid}_{i:05d}.jpg"
                    cv2.imwrite(str(CACHE / f), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    raw[seq].append((f, f"{seq}/{view}/{pid}", i))
        cap.release()
    index.write_text(json.dumps(raw))
    return {s: [(CACHE / f, i, n) for f, i, n in rows] for s, rows in raw.items()}


def load(path: Path) -> np.ndarray:
    img = cv2.imread(str(path))
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def to_tensor(rgb: np.ndarray) -> np.ndarray:
    x = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    return ((x - MEAN) / STD).transpose(2, 0, 1)


def augment(rgb: np.ndarray, rng: random.Random, nrng: np.random.Generator) -> np.ndarray:
    """One training view. Both RNGs are per-sample, so worker threads never share state."""
    x = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_LINEAR)
    if rng.random() < 0.5:
        x = x[:, ::-1]
    x = cv2.copyMakeBorder(np.ascontiguousarray(x), 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=0)
    oy, ox = rng.randint(0, 20), rng.randint(0, 20)
    x = x[oy:oy + H, ox:ox + W].astype(np.float32) / 255.0
    if rng.random() < 0.8:  # photometric jitter: CCTV exposure/white-balance differs per camera
        x = x * rng.uniform(0.7, 1.3) + rng.uniform(-0.1, 0.1)
        x = x * np.array([rng.uniform(0.9, 1.1) for _ in range(3)], np.float32)
    if rng.random() < 0.3:  # low-res CCTV: downscale then upscale
        s = rng.uniform(0.35, 0.7)
        x = cv2.resize(cv2.resize(x, (max(8, int(W * s)), max(16, int(H * s)))), (W, H))
    x = ((np.clip(x, 0, 1) - MEAN) / STD).transpose(2, 0, 1).copy()
    if rng.random() < 0.5:  # random erasing (occlusion by shelves/other shoppers)
        for _ in range(10):
            area = rng.uniform(0.02, 0.33) * H * W
            ar = math.exp(rng.uniform(math.log(0.3), math.log(3.3)))
            eh, ew = round(math.sqrt(area * ar)), round(math.sqrt(area / ar))
            if eh < H and ew < W:
                y0, x0 = rng.randint(0, H - eh), rng.randint(0, W - ew)
                x[:, y0:y0 + eh, x0:x0 + ew] = nrng.normal(0, 1, (3, eh, ew)).astype(np.float32)
                break
    return x


def make_batch(pool: ThreadPoolExecutor, imgs: list[np.ndarray], batch: list[int], seed: int) -> torch.Tensor:
    """Augment a batch on the thread pool (cv2 releases the GIL); deterministic for a given seed."""
    def one(j_i: tuple[int, int]) -> np.ndarray:
        j, i = j_i
        r = random.Random(seed + j)
        return augment(imgs[i], r, np.random.default_rng(r.getrandbits(32)))
    x = torch.from_numpy(np.stack(list(pool.map(one, enumerate(batch)))))
    return x.pin_memory() if torch.cuda.is_available() else x


class PKSampler:
    """Each batch: P identities x K images (identities with < K images are sampled with replacement).

    Domain-balanced when `target` is given: round(P * target_frac) identities of every batch are
    drawn from the target domain (CAVIAR, the CCTV shop look) and the rest from the source domain
    (Market-1501). An epoch is one pass over the source identities, so the small target domain is
    revisited several times per epoch instead of being drowned out.
    """

    def __init__(self, labels: list[int], p: int, k: int, seed: int,
                 target: set[int] | None = None, target_frac: float = 0.0):
        self.by_id: dict[int, list[int]] = defaultdict(list)
        for i, lab in enumerate(labels):
            self.by_id[lab].append(i)
        target = target or set()
        self.tgt = sorted(l for l in self.by_id if l in target)
        self.src = sorted(l for l in self.by_id if l not in target)
        self.pt = min(len(self.tgt), round(p * target_frac)) if self.tgt and self.src else 0
        if not self.src:  # target only: plain P x K over it
            self.src, self.tgt = self.tgt, []
        self.ps = p - self.pt
        self.p, self.k, self.rng = p, k, random.Random(seed)

    def __len__(self) -> int:
        return max(1, len(self.src) // self.ps)

    def __iter__(self):
        ids = list(self.src)
        self.rng.shuffle(ids)
        for b in range(len(self)):
            chosen = ids[b * self.ps:(b + 1) * self.ps] + (self.rng.sample(self.tgt, self.pt) if self.pt else [])
            batch = []
            for pid in chosen:
                pool = self.by_id[pid]
                batch += self.rng.sample(pool, self.k) if len(pool) >= self.k else self.rng.choices(pool, k=self.k)
            yield batch


def batch_hard_triplet(feat: torch.Tensor, labels: torch.Tensor, margin: float,
                       ignore: torch.Tensor | None = None) -> torch.Tensor:
    """Batch-hard triplet. ``ignore[i, j]`` marks pairs of unknown relation (never used as negatives)."""
    d = torch.cdist(feat, feat)
    same = labels[:, None] == labels[None, :]
    hardest_pos = (d * same).max(1).values
    blocked = same if ignore is None else same | ignore
    hardest_neg = (d + blocked * 1e6).min(1).values
    return F.relu(hardest_pos - hardest_neg + margin).mean()


def sibling_matrix(names: list[str]) -> torch.Tensor:
    """(C, C) bool: class j is the OTHER camera view of the same CAVIAR sequence as class i.

    CAVIAR numbers people per view, so 'seq/cam1/3' and 'seq/cam2/5' may be the same shopper. Treating
    them as different classes would teach the model to push one person's two views apart - exactly the
    cross-camera handover the app needs - so these pairs are masked out of both losses.
    """
    parts = [n.split("/") if not n.startswith("m") else None for n in names]
    sib = torch.zeros(len(names), len(names), dtype=torch.bool)
    by_seq: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for j, p in enumerate(parts):
        if p is not None:
            by_seq[p[0]].append((j, p[1]))
    for members in by_seq.values():
        for a, va in members:
            for b, vb in members:
                if va != vb:
                    sib[a, b] = True
    return sib


def masked_ce(logits: torch.Tensor, y: torch.Tensor, mask: torch.Tensor | None, eps: float = 0.1) -> torch.Tensor:
    """Label-smoothed cross-entropy over the classes NOT in ``mask`` (row-wise)."""
    if mask is None:
        return F.cross_entropy(logits, y, label_smoothing=eps)
    logp = F.log_softmax(logits.masked_fill(mask, float("-inf")), dim=1)
    nll = -logp.gather(1, y[:, None]).squeeze(1)
    allowed = (~mask).sum(1).clamp(min=1)
    smooth = -logp.masked_fill(mask, 0.0).sum(1) / allowed
    return ((1 - eps) * nll + eps * smooth).mean()


# ----------------------------------------------------------------------------- eval
@torch.no_grad()
def embed(model, paths: list[Path], device, bs: int = 128) -> np.ndarray:
    model.eval()
    out = []
    for i in range(0, len(paths), bs):
        rgb = [load(p) for p in paths[i:i + bs]]
        x = torch.from_numpy(np.stack([to_tensor(r) for r in rgb])).to(device)
        xf = torch.flip(x, dims=[3])
        f = model(x) + model(xf)  # flip-averaged, same as the live pipeline's multi-view mean
        out.append(F.normalize(f, dim=1).cpu().numpy())
    return np.concatenate(out)


def eval_market(model, device) -> dict:
    q, g = market_split("query"), market_split("bounding_box_test")
    qf, gf = embed(model, [p for p, _, _ in q], device), embed(model, [p for p, _, _ in g], device)
    qp, qc = np.array([x[1] for x in q]), np.array([x[2] for x in q])
    gp, gc = np.array([x[1] for x in g]), np.array([x[2] for x in g])
    r1, aps = [], []
    for i in range(len(q)):
        s = gf @ qf[i]
        keep = ~((gp == qp[i]) & (gc == qc[i]))
        order = np.argsort(-s[keep])
        match = (gp[keep] == qp[i])[order]
        if not match.any():
            continue
        r1.append(bool(match[0]))
        hits = np.where(match)[0]
        aps.append(np.mean((np.arange(len(hits)) + 1) / (hits + 1)))
    return {"rank1": float(np.mean(r1)), "mAP": float(np.mean(aps)), "queries": len(r1)}


def eval_caviar(model, device, crops: dict, eval_seqs: set[str] = HOLDOUT) -> dict:
    rows = [r for s in sorted(eval_seqs) for r in crops.get(s, [])]
    if not rows:
        return {}
    E = embed(model, [r[0] for r in rows], device)
    seqs = np.array([str(r[0].name).split("_cam")[0] for r in rows])
    ident = np.array([r[1] for r in rows])
    fr = np.array([r[2] for r in rows])
    pos, neg = [], []
    for s in np.unique(seqs):
        idx = np.where(seqs == s)[0]
        S = E[idx] @ E[idx].T
        iu = np.triu(np.ones_like(S, bool), 1)
        same = ident[idx][:, None] == ident[idx][None, :]
        far = np.abs(fr[idx][:, None] - fr[idx][None, :]) >= 75  # >= 3 s apart
        pos.append(S[iu & same & far])
        neg.append(S[iu & ~same])
    pos, neg = np.concatenate(pos), np.concatenate(neg)
    allv = np.concatenate([pos, neg])
    ranks = allv.argsort().argsort()[:len(pos)] + 1
    auc = (ranks.sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))
    th = float(np.quantile(neg, 0.99))
    return {"auc": float(auc), "thr_at_1pct_far": th, "tar_at_1pct_far": float((pos >= th).mean()),
            "same_median": float(np.median(pos)), "diff_median": float(np.median(neg)),
            "pos_pairs": len(pos), "neg_pairs": len(neg), "sequences": sorted(eval_seqs)}


# ----------------------------------------------------------------------------- main
def build(arch: str, num_classes: int, init: Path | None):
    import torchreid

    model = torchreid.models.build_model(name=arch, num_classes=num_classes, loss="triplet", pretrained=False)
    if init:
        torchreid.utils.load_pretrained_weights(model, str(init))
    return model


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arch", default="osnet_ain_x1_0")
    ap.add_argument("--init", default="model_weight/osnet_ain_x1_0_msmt17.pth")
    ap.add_argument("--out", default="model_weight/osnet_ain_x1_0_omnitrack.pth")
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--p", type=int, default=16, help="identities per batch")
    ap.add_argument("--k", type=int, default=4, help="images per identity")
    ap.add_argument("--lr", type=float, default=3.5e-4)
    ap.add_argument("--margin", type=float, default=0.3)
    ap.add_argument("--no-caviar", action="store_true", help="train on Market-1501 only")
    ap.add_argument("--eval-only", metavar="WEIGHTS")
    ap.add_argument("--skip-market-eval", action="store_true")
    ap.add_argument("--before", choices=["full", "caviar", "none"], default="full",
                    help="baseline evaluation before training (Market eval is ~23k images)")
    ap.add_argument("--max-steps", type=int, default=0, help="stop after N steps (smoke test)")
    ap.add_argument("--threads", type=int, default=4, help="torch CPU threads (0 = torch default)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--freeze", default="",
                    help="comma-separated top-level modules to freeze, e.g. conv1,maxpool,conv2 (cuts CPU cost; "
                         "frozen norm layers stay in eval mode)")
    # optimisation methods (see the module docstring)
    ap.add_argument("--no-amp", action="store_true", help="disable fp16 mixed precision on CUDA")
    ap.add_argument("--workers", type=int, default=4, help="augmentation threads (0 = in the main thread)")
    ap.add_argument("--head-warmup-epochs", type=int, default=1,
                    help="epochs that train only the classifier head (backbone and its BN stats frozen)")
    ap.add_argument("--caviar-frac", type=float, default=0.25,
                    help="share of each batch's identities drawn from CAVIAR (0 = no domain balancing)")
    ap.add_argument("--ema", type=float, default=0.998, help="EMA decay of the weights (0 = off)")
    ap.add_argument("--clip-grad", type=float, default=5.0, help="max gradient norm (0 = off)")
    ap.add_argument("--val-seqs", default=VAL_SEQS,
                    help="CAVIAR train sequences held out for checkpoint selection ('' = keep the last epoch)")
    ap.add_argument("--val-every", type=int, default=2, help="validate every N epochs (and after the last)")
    ap.add_argument("--report", default="eval/results/reid_finetune.json", help="where the before/after JSON goes")
    ap.add_argument("--no-sibling-mask", action="store_true",
                    help="treat the two CAVIAR views of a sequence as different people (old behaviour; ablation)")
    # resource limits: training must leave the PC usable
    ap.add_argument("--gpu-mem-frac", type=float, default=0.75, help="cap on this process's share of GPU memory")
    ap.add_argument("--normal-priority", action="store_true",
                    help="run at normal CPU priority (default: below normal, so the PC stays responsive)")
    args = ap.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    if args.threads:
        torch.set_num_threads(args.threads)
    cv2.setNumThreads(1)  # parallelism comes from --workers; avoid oversubscribing the CPU
    if not args.normal_priority:
        try:
            import psutil

            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if hasattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS")
                                  else 10)
        except Exception as exc:  # noqa: BLE001 - priority is a courtesy, never fatal
            print(f"could not lower CPU priority: {exc}", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_amp = device.type == "cuda" and not args.no_amp
    if device.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.gpu_mem_frac)
        torch.backends.cudnn.benchmark = True  # fixed 256x128 input: let cuDNN pick the fastest kernels
    print(f"device={device} amp={use_amp} threads={torch.get_num_threads()} workers={args.workers}", flush=True)
    crops = caviar_crops()
    val_seqs = {s for s in args.val_seqs.split(",") if s} if not args.no_caviar else set()
    if val_seqs & HOLDOUT:
        raise SystemExit(f"--val-seqs must not overlap the hold-out demo sequences: {sorted(val_seqs & HOLDOUT)}")
    val_seqs &= set(crops)

    def evaluate(model, tag: str, market: bool = True) -> dict:
        t = time.time()
        res = {"caviar_holdout": eval_caviar(model, device, crops)}
        if market and not args.skip_market_eval:
            res["market1501"] = eval_market(model, device)
        print(f"[{tag}] {json.dumps(res)}  ({time.time() - t:.0f}s)", flush=True)
        return res

    if args.eval_only:
        evaluate(build(args.arch, 1, BACKEND / args.eval_only).to(device), "eval")
        return

    # identities: Market pid -> "m<pid>", CAVIAR -> "seq/view/pid"; drop ids with < 2 images
    samples: list[tuple[Path, str]] = [(p, f"m{pid}") for p, pid, _ in market_split("bounding_box_train")]
    if not args.no_caviar:
        samples += [(p, i) for s, rows in crops.items() if s not in HOLDOUT | val_seqs for p, i, _ in rows]
    counts = defaultdict(int)
    for _, i in samples:
        counts[i] += 1
    samples = [s for s in samples if counts[s[1]] >= 2]
    names = sorted({i for _, i in samples})
    lab_of = {n: j for j, n in enumerate(names)}
    labels = [lab_of[i] for _, i in samples]
    n_cav = sum(1 for n in names if not n.startswith("m"))
    print(f"train: {len(samples)} images, {len(names)} identities ({n_cav} CAVIAR); "
          f"val: {sorted(val_seqs) or 'none'}", flush=True)
    imgs = [load(p) for p, _ in samples]  # native-size crops (Market is 128x64): a few hundred MB

    model = build(args.arch, len(names), BACKEND / args.init).to(device)
    if device.type == "cuda":
        model = model.to(memory_format=torch.channels_last)
    base = {} if args.before == "none" else evaluate(model, "before", market=args.before == "full")

    frozen = [getattr(model, m) for m in filter(None, args.freeze.split(","))]
    for m in frozen:
        m.requires_grad_(False)
    head = [p for n, p in model.named_parameters() if n.startswith("classifier")]
    body = [p for n, p in model.named_parameters() if not n.startswith("classifier") and p.requires_grad]
    body_modules = [m for n, m in model.named_children() if n != "classifier"]
    opt = torch.optim.AdamW([{"params": body, "lr": args.lr}, {"params": head, "lr": args.lr * 10}],
                            weight_decay=5e-4)
    cav_labels = {lab_of[n] for n in names if not n.startswith("m")}
    sib = None if args.no_sibling_mask else sibling_matrix(names).to(device)
    if sib is not None:
        print(f"cross-view sibling mask: {int(sib.sum())} class pairs of unknown relation excluded from the losses",
              flush=True)
    sampler = PKSampler(labels, args.p, args.k, args.seed, target=cav_labels, target_frac=args.caviar_frac)
    spe = len(sampler)
    steps = args.epochs * spe
    head_steps = min(args.head_warmup_epochs * spe, steps // 3)

    def lr_curve(start: int):
        """0 before `start`, then linear warm-up and cosine decay to a 1% floor."""
        total = max(1, steps - start)
        warm = max(1, min(spe * 2, total // 5))

        def f(s: int) -> float:
            if s < start:
                return 0.0
            s -= start
            if s < warm:
                return (s + 1) / warm
            return 0.01 + 0.99 * 0.5 * (1 + math.cos(math.pi * (s - warm) / max(1, total - warm)))
        return f

    sched = torch.optim.lr_scheduler.LambdaLR(opt, [lr_curve(head_steps), lr_curve(0)])
    scaler = torch.amp.GradScaler(device.type, enabled=use_amp)
    ema = AveragedModel(model, multi_avg_fn=get_ema_multi_avg_fn(args.ema), use_buffers=True) if args.ema else None
    pool = ThreadPoolExecutor(max_workers=1) if args.workers > 0 else None  # prefetches one batch ahead
    print(f"steps/epoch={spe} total={steps} head-only={head_steps} batch={args.p}x{args.k} "
          f"(CAVIAR ids/batch={sampler.pt})", flush=True)

    def batches():
        """Yield (step_seed, indices, tensor) with the next batch prefetched on the thread pool."""
        seed0 = args.seed * 1_000_003
        it = ((seed0 + n * 4096, b) for n, b in enumerate(b for _ in range(args.epochs) for b in sampler))
        if pool is None:
            for s, b in it:
                rng = random.Random(s)
                yield b, torch.from_numpy(np.stack([augment(imgs[i], rng, np.random.default_rng(s + j))
                                                    for j, i in enumerate(b)]))
            return
        pending = None
        for s, b in it:
            fut = pool.submit(make_batch, pool_inner, imgs, b, s)
            if pending is not None:
                yield pending[0], pending[1].result()
            pending = (b, fut)
        if pending is not None:
            yield pending[0], pending[1].result()

    # make_batch fans out over its own small pool so the prefetch thread never blocks on itself
    pool_inner = ThreadPoolExecutor(max_workers=args.workers) if pool else None

    def weights_of(m) -> dict:
        src = m.module if isinstance(m, AveragedModel) else m
        return {k: v.detach().cpu().clone() for k, v in src.state_dict().items() if not k.startswith("classifier")}

    part = BACKEND / (args.out + ".part")
    best, best_key, history = None, None, []
    step, ep, t, tot = 0, 0, time.time(), defaultdict(float)
    body_on = head_steps == 0
    model.train()
    if not body_on:  # head warm-up: backbone frozen, BN running stats untouched
        for p in body:
            p.requires_grad_(False)
        for m in body_modules:
            m.eval()
    for batch, xb in batches():
        if not body_on and step >= head_steps:
            body_on = True
            for p in body:
                p.requires_grad_(True)
            model.train()
            print(f"  step {step}: head warm-up done, backbone unfrozen", flush=True)
        for m in frozen:
            m.eval()
        x = xb.to(device, non_blocking=True)
        if device.type == "cuda":
            x = x.contiguous(memory_format=torch.channels_last)
        y = torch.tensor([labels[i] for i in batch], device=device)
        with torch.autocast(device.type, dtype=torch.float16, enabled=use_amp):
            logits, feat = model(x)
        row_mask = sib[y] if sib is not None else None            # (B, C) classes of unknown relation
        ce = masked_ce(logits.float(), y, row_mask)                # losses in fp32
        tri = batch_hard_triplet(feat.float(), y, args.margin, row_mask.gather(1, y[None, :].expand(len(y), -1))
                                 if row_mask is not None else None)
        loss = ce + tri
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        if args.clip_grad:
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_([p for g in opt.param_groups for p in g["params"]], args.clip_grad)
        scaler.step(opt); scaler.update(); sched.step(); step += 1
        if ema is not None and body_on:
            ema.update_parameters(model)
        tot["ce"] += ce.item(); tot["tri"] += tri.item(); tot["n"] += 1
        if step % 20 == 0:
            print(f"  ep{ep + 1} step {step}/{steps} ce={ce.item():.3f} tri={tri.item():.3f} "
                  f"lr body/head={sched.get_last_lr()[0]:.1e}/{sched.get_last_lr()[1]:.1e} "
                  f"{(time.time() - t) / tot['n']:.2f}s/it", flush=True)
        if args.max_steps and step >= args.max_steps:
            print(f"smoke: {step} steps OK, {(time.time() - t) / tot['n']:.2f}s/it"
                  + (f", peak GPU {torch.cuda.max_memory_allocated() / 2**30:.2f} GB" if device.type == "cuda" else ""),
                  flush=True)
            return
        if step % spe:
            continue
        # ---- end of epoch
        ep += 1
        print(f"epoch {ep}/{args.epochs}: ce={tot['ce'] / tot['n']:.3f} tri={tot['tri'] / tot['n']:.3f} "
              f"({time.time() - t:.0f}s)", flush=True)
        t, tot = time.time(), defaultdict(float)
        scored = ema if (ema is not None and body_on) else model
        if val_seqs and body_on and (ep % args.val_every == 0 or ep == args.epochs):
            v = eval_caviar(scored, device, crops, val_seqs)
            key = (round(v["tar_at_1pct_far"], 4), round(v["auc"], 4))
            history.append({"epoch": ep, "tar_at_1pct_far": v["tar_at_1pct_far"], "auc": v["auc"]})
            print(f"  val ep{ep}: tar@1%far={v['tar_at_1pct_far']:.4f} auc={v['auc']:.4f}"
                  + ("  <- best" if best_key is None or key > best_key else ""), flush=True)
            if best_key is None or key > best_key:
                best, best_key = (ep, weights_of(scored)), key
                torch.save(best[1], part)  # one checkpoint file, overwritten in place
            model.train()
        elif not val_seqs:
            best = (ep, weights_of(scored))
            torch.save(best[1], part)

    for p_ in (pool, pool_inner):
        if p_:
            p_.shutdown()
    if best is None:  # e.g. validation never ran: keep the last weights
        best = (ep, weights_of(ema if ema is not None else model))
        torch.save(best[1], part)
    model.load_state_dict(best[1], strict=False)  # classifier stays as trained; it is not exported
    final = evaluate(model, "after")
    part.replace(BACKEND / args.out)
    report = {
        "arch": args.arch, "init": args.init, "weights": args.out,
        "train": {"images": len(samples), "identities": len(names), "caviar_identities": n_cav,
                  "epochs": args.epochs, "batch": f"{args.p}x{args.k}", "lr": args.lr, "device": str(device),
                  "amp": use_amp, "ema": args.ema, "head_warmup_epochs": args.head_warmup_epochs,
                  "caviar_ids_per_batch": sampler.pt, "clip_grad": args.clip_grad,
                  "val_sequences": sorted(val_seqs), "selected_epoch": best[0], "val_history": history},
        "before": base, "after": final,
        "notes": ["Market-1501 numbers are in-domain after fine-tuning (standard train/test protocol).",
                  "CAVIAR hold-out sequences were never trained on or used for model selection; "
                  "they are the cross-camera demo clips.",
                  "The checkpoint was selected on the separate CAVIAR validation sequences."],
    }
    out = REPO / args.report
    out.write_text(json.dumps(report, indent=2))
    print(f"saved {args.out} and {out}", flush=True)


if __name__ == "__main__":
    main()
