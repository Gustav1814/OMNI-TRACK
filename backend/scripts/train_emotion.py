"""Fine-tune the emotion model on the FER-2013 training split.

The shipped HSEmotion model (EfficientNet-B0, trained on AffectNet) is tested cross-dataset on
FER-2013 and reaches 56 %. The proposal's criterion is > 70 % on FER-2013, which the literature
reaches by training on FER-2013's own training split. This script does that:

* start: the shipped ``enet_b0_8_best_afew.onnx`` weights, copied into an equivalent PyTorch
  network (batch-norm is already folded into the convolutions in that file; the copy is checked
  against ONNX Runtime before training);
* data: FER-2013 **train** split only (28,709 faces). 10 % of it is held out for choosing the
  epoch. The test split is never read here; ``eval/emotion.py`` measures it afterwards;
* input: grayscale faces (FER-2013 has no colour). The app does NOT convert face crops to
  grayscale yet, so a model from this script must not be switched on before that is added;
* output: the same 8 classes in the same order (FER-2013 has no "contempt" label, so that
  output simply stays low), exported to ONNX for the app.

    python eval/fetch_datasets.py fer2013        # test split
    python scripts/train_emotion.py              # ~25 min on the RTX 3060 Ti

Status (Dec 2026): experimental. The full run was never finished and no model from this script
is shipped; the app still uses the stock emotion model and docs/EVALUATION.md reports that one.
"""

from __future__ import annotations

import argparse
import json
import sys
import tarfile
import time
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND.parent / "eval"))

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
# FER class index (angry, disgusted, fearful, happy, neutral, sad, surprised) -> model output index
# (angry, contempt, disgust, fear, happy, neutral, sad, surprise)
FER_TO_MODEL = [0, 2, 3, 4, 5, 6, 7]
# EfficientNet-B0 stages: expand ratio, kernel, stride, output channels, repeats
STAGES = [(1, 3, 1, 16, 1), (6, 3, 2, 24, 2), (6, 5, 2, 40, 2), (6, 3, 2, 80, 3), (6, 5, 1, 112, 3),
          (6, 5, 2, 192, 4), (6, 3, 1, 320, 1)]


class SameConv(nn.Conv2d):
    """Convolution with TensorFlow 'same' padding (asymmetric when the stride is 2), as in the ONNX file."""

    def forward(self, x):
        k, s = self.kernel_size[0], self.stride[0]
        total = max(k - s, 0) if x.shape[-1] % s == 0 else max(k - x.shape[-1] % s, 0)
        if total:
            x = F.pad(x, (total // 2, total - total // 2, total // 2, total - total // 2))
        return super().forward(x)


class Block(nn.Module):
    def __init__(self, cin, cout, expand, k, stride):
        super().__init__()
        mid = cin * expand
        self.expand = SameConv(cin, mid, 1) if expand != 1 else None
        self.dw = SameConv(mid, mid, k, stride=stride, groups=mid)
        self.se_reduce = nn.Conv2d(mid, max(1, cin // 4), 1)
        self.se_expand = nn.Conv2d(max(1, cin // 4), mid, 1)
        self.project = SameConv(mid, cout, 1)
        self.residual = stride == 1 and cin == cout

    def forward(self, x):
        y = F.silu(self.expand(x)) if self.expand is not None else x
        y = F.silu(self.dw(y))
        y = y * torch.sigmoid(self.se_expand(F.silu(self.se_reduce(y.mean((2, 3), keepdim=True)))))
        y = self.project(y)
        return x + y if self.residual else y


class EmotionNet(nn.Module):
    """EfficientNet-B0 with batch-norm folded into the convolutions (the shape of the shipped ONNX file)."""

    def __init__(self, n_classes: int = 8):
        super().__init__()
        self.stem = SameConv(3, 32, 3, stride=2)
        blocks, cin = [], 32
        for expand, k, stride, cout, repeats in STAGES:
            for r in range(repeats):
                blocks.append(Block(cin, cout, expand, k, stride if r == 0 else 1))
                cin = cout
        self.blocks = nn.Sequential(*blocks)
        self.head = SameConv(cin, 1280, 1)
        self.drop = nn.Dropout(0.2)
        self.fc = nn.Linear(1280, n_classes)

    def forward(self, x):
        x = F.silu(self.stem(x))
        x = F.silu(self.head(self.blocks(x)))
        return self.fc(self.drop(x.mean((2, 3))))

    def convs_in_order(self):
        out = [self.stem]
        for b in self.blocks:
            out += [c for c in (b.expand, b.dw, b.se_reduce, b.se_expand, b.project) if c is not None]
        return out + [self.head]


def load_from_onnx(net: EmotionNet, path: Path) -> None:
    """Copy the weights of the ONNX file into ``net`` (convolutions in graph order, then the classifier)."""
    import onnx  # noqa: PLC0415
    from onnx import numpy_helper  # noqa: PLC0415

    model = onnx.load(str(path))
    init = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
    convs = [n for n in model.graph.node if n.op_type == "Conv"]
    ours = net.convs_in_order()
    if len(convs) != len(ours):
        raise SystemExit(f"unexpected graph: {len(convs)} convolutions, expected {len(ours)}")
    for node, conv in zip(convs, ours):
        w, b = init[node.input[1]], init[node.input[2]]
        if tuple(w.shape) != tuple(conv.weight.shape):
            raise SystemExit(f"shape mismatch at {node.name}: {w.shape} vs {tuple(conv.weight.shape)}")
        conv.weight.data.copy_(torch.from_numpy(w.copy()))
        conv.bias.data.copy_(torch.from_numpy(b.copy()))
    gemm = next(n for n in model.graph.node if n.op_type == "Gemm")
    net.fc.weight.data.copy_(torch.from_numpy(init[gemm.input[1]].copy()))
    net.fc.bias.data.copy_(torch.from_numpy(init[gemm.input[2]].copy()))


def check_against_onnx(net: EmotionNet, path: Path) -> float:
    import onnxruntime as ort  # noqa: PLC0415

    x = np.random.default_rng(0).normal(size=(4, 3, 224, 224)).astype(np.float32)
    ref = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run(None, {"input": x})[0]
    net.eval()
    with torch.no_grad():
        got = net(torch.from_numpy(x)).numpy()
    return float(np.abs(ref - got).max())


def read_split(root: Path, shards) -> tuple[np.ndarray, np.ndarray]:
    """(N, 48, 48) uint8 grayscale faces and FER labels, in a stable order."""
    xs, ys = [], []
    for shard in sorted(shards):
        samples: dict[str, dict[str, bytes]] = {}
        with tarfile.open(root / shard) as tf:
            for m in tf:
                if m.isfile():
                    key, _, ext = m.name.rpartition(".")
                    samples.setdefault(key, {})[ext] = tf.extractfile(m).read()
        for key in sorted(samples):
            s = samples[key]
            raw = s.get("jpg") or s.get("png") or s.get("webp")
            if "cls" not in s or raw is None:
                continue
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
            xs.append(cv2.resize(img, (48, 48)) if img.shape != (48, 48) else img)
            ys.append(int(s["cls"].decode().strip()))
    return np.stack(xs), np.array(ys)


def to_input(x48: torch.Tensor, train: bool) -> torch.Tensor:
    """(N, 48, 48) uint8 on the GPU -> (N, 3, 224, 224) normalised, with augmentation when training."""
    x = x48.float().div(255.0).unsqueeze(1)
    n = x.shape[0]
    if train:
        # flip, small rotation / zoom / shift, brightness and contrast, one erased patch
        flip = torch.rand(n, device=x.device) < 0.5
        x = torch.where(flip[:, None, None, None], x.flip(3), x)
        ang = (torch.rand(n, device=x.device) - 0.5) * (2 * 15 * np.pi / 180)
        zoom = 1.0 + (torch.rand(n, device=x.device) - 0.5) * 0.3
        theta = torch.zeros(n, 2, 3, device=x.device)
        theta[:, 0, 0] = torch.cos(ang) / zoom
        theta[:, 0, 1] = -torch.sin(ang) / zoom
        theta[:, 1, 0] = torch.sin(ang) / zoom
        theta[:, 1, 1] = torch.cos(ang) / zoom
        theta[:, :, 2] = (torch.rand(n, 2, device=x.device) - 0.5) * 0.2
        grid = F.affine_grid(theta, (n, 1, 48, 48), align_corners=False)
        x = F.grid_sample(x, grid, mode="bilinear", padding_mode="border", align_corners=False)
        c = 1.0 + (torch.rand(n, 1, 1, 1, device=x.device) - 0.5) * 0.4
        b = (torch.rand(n, 1, 1, 1, device=x.device) - 0.5) * 0.2
        x = ((x - 0.5) * c + 0.5 + b).clamp(0, 1)
        for i in torch.nonzero(torch.rand(n, device=x.device) < 0.3).flatten().tolist():
            h, w = np.random.randint(6, 16), np.random.randint(6, 16)
            y0, x0 = np.random.randint(0, 48 - h), np.random.randint(0, 48 - w)
            x[i, :, y0:y0 + h, x0:x0 + w] = 0.5
    x = F.interpolate(x, size=(224, 224), mode="bilinear", align_corners=False).expand(-1, 3, -1, -1)
    mean = torch.tensor(MEAN, device=x.device).view(1, 3, 1, 1)
    std = torch.tensor(STD, device=x.device).view(1, 3, 1, 1)
    return (x - mean) / std


@torch.no_grad()
def accuracy(net, x48, y, batch=256) -> float:
    """7-class accuracy the way eval/emotion.py scores it (argmax over the 7 classes FER shares)."""
    net.eval()
    cols = torch.tensor(FER_TO_MODEL, device=x48.device)
    hit = 0
    for i in range(0, len(x48), batch):
        with torch.autocast("cuda", enabled=x48.is_cuda):
            logits = net(to_input(x48[i:i + batch], False))
        hit += int((logits[:, cols].argmax(1) == y[i:i + batch]).sum())
    return hit / len(x48)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--epochs", type=int, default=40)
    p.add_argument("--batch", type=int, default=96)
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="emotion_fer2013_omnitrack.onnx")
    args = p.parse_args()

    import fetch_datasets as datasets  # noqa: PLC0415

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    weights = BACKEND / "model_weight"
    base = weights / "enet_b0_8_best_afew.onnx"
    net = EmotionNet()
    load_from_onnx(net, base)
    diff = check_against_onnx(net, base)
    print(f"copy of {base.name}: max |difference| vs ONNX Runtime = {diff:.2e}", flush=True)
    if diff > 1e-2:
        raise SystemExit("the PyTorch copy does not reproduce the ONNX model; not training")

    root = datasets.fer2013_train()
    x, y = read_split(root, datasets.FER["train_shards"])
    order = np.random.default_rng(args.seed).permutation(len(x))
    n_val = len(x) // 10
    val_idx, tr_idx = order[:n_val], order[n_val:]
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    xt, yt = torch.from_numpy(x[tr_idx]).to(dev), torch.from_numpy(y[tr_idx]).to(dev)
    xv, yv = torch.from_numpy(x[val_idx]).to(dev), torch.from_numpy(y[val_idx]).to(dev)
    target = torch.tensor(FER_TO_MODEL, device=dev)[yt]  # label in the model's 8-class order
    print(f"FER-2013 train split: {len(x)} faces -> {len(tr_idx)} train, {len(val_idx)} held out; device {dev}", flush=True)

    net.to(dev)
    print(f"start (AffectNet weights, grayscale input): held-out accuracy {accuracy(net, xv, yv):.4f}", flush=True)
    opt = torch.optim.AdamW(net.parameters(), lr=args.lr, weight_decay=0.05)
    steps = args.epochs * (len(tr_idx) // args.batch)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=args.lr, total_steps=steps, pct_start=0.1)
    scaler = torch.amp.GradScaler("cuda", enabled=dev.type == "cuda")
    best, best_state, history = 0.0, None, []
    t0 = time.time()
    for epoch in range(args.epochs):
        net.train()
        perm = torch.randperm(len(xt), device=dev)
        loss_sum, n_steps = 0.0, 0
        for i in range(0, len(perm) - args.batch + 1, args.batch):
            idx = perm[i:i + args.batch]
            with torch.autocast("cuda", enabled=dev.type == "cuda"):
                loss = F.cross_entropy(net(to_input(xt[idx], True)), target[idx], label_smoothing=0.1)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            loss_sum += float(loss)
            n_steps += 1
        acc = accuracy(net, xv, yv)
        history.append({"epoch": epoch + 1, "loss": round(loss_sum / max(n_steps, 1), 4), "held_out_accuracy": round(acc, 4)})
        if acc > best:
            best, best_state = acc, {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
        print(f"epoch {epoch + 1:2d}/{args.epochs}  loss {loss_sum / max(n_steps, 1):.4f}  held-out {acc:.4f}  "
              f"best {best:.4f}  {time.time() - t0:.0f}s", flush=True)

    net.load_state_dict(best_state)
    net.cpu().eval()
    out = weights / args.out
    torch.onnx.export(net, torch.zeros(1, 3, 224, 224), str(out), input_names=["input"], output_names=["output"],
                      dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}}, opset_version=17,
                      dynamo=False)
    diff = check_against_onnx(net, out)
    print(f"exported {out.name}; max |difference| PyTorch vs ONNX Runtime = {diff:.2e}", flush=True)
    log = {"base": base.name, "out": out.name, "train_faces": int(len(tr_idx)), "held_out_faces": int(len(val_idx)),
           "best_held_out_accuracy": round(best, 4), "epochs": args.epochs, "batch": args.batch, "lr": args.lr,
           "seed": args.seed, "seconds": round(time.time() - t0), "history": history,
           "note": "Trained on the FER-2013 train split only; the test split is measured by eval/emotion.py."}
    (weights / (out.stem + ".train.json")).write_text(json.dumps(log, indent=1))
    print(json.dumps({k: v for k, v in log.items() if k != "history"}), flush=True)


if __name__ == "__main__":
    main()
