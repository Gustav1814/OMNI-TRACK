"""
OmniTrack AI — person detector (one model, batched, optional export).

The person stream uses exactly one detector. It runs at a deliberately low
confidence (``conf=0.1``) with ``classes=[person]`` and NMS ``iou=0.6``:
ByteTrack's two-stage association decides which boxes become tracks, so the
detector must not throw away the weak boxes of partly-occluded people.

``predict_batch`` takes the frames of several cameras and runs one
``model.predict([...])`` call, which is what the shared inference worker in
the pipeline uses.

Export (``DETECTOR_EXPORT``):
  * ``none``     – plain PyTorch (FP16 on CUDA).
  * ``openvino`` – CPU; needs the ``openvino`` package.
  * ``onnx``     – ONNX Runtime (CPU, or CUDA when onnxruntime-gpu is present).
  * ``engine``   – TensorRT FP16 on CUDA; needs ``tensorrt``.
  * ``auto``     – CPU: OpenVINO, else ONNX Runtime (yolo11s@640 on CAVIAR,
                   i5-1245U/4 threads: ONNX 91 ms vs PyTorch 192 ms per frame,
                   identical AP50); CUDA: TensorRT when installed, else PyTorch FP16.
Every export failure logs a warning and falls back to PyTorch; it never
disables detection. Exports are cached next to the weights
(``model_weight/exports/``) and reused on the next start.
"""

from __future__ import annotations

import importlib.util
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from loguru import logger

from app.config import settings

try:
    from ultralytics import YOLO

    ULTRALYTICS_AVAILABLE = True
except ImportError:  # pragma: no cover
    YOLO = None
    ULTRALYTICS_AVAILABLE = False
    logger.error("Ultralytics not installed. Person detection is unavailable.")


def _drop_profile_sync() -> bool:
    """ultralytics times predict()'s preprocess/inference/postprocess with ``ops.Profile``, whose clock
    calls ``torch.cuda.synchronize(device)``: six device-wide barriers per call. With the detection,
    embedding and specialist workers on separate CUDA streams, each barrier would make one worker wait
    for every other worker's kernels. Only ``Results.speed`` uses these timings, and nothing here reads
    it, so the clock is made sync-free. Outputs do not change: results are still copied to the host
    (a stream-ordered sync) before they are used."""
    try:
        from ultralytics.utils import ops as _ops

        prof = getattr(_ops, "Profile", None)
        if prof is None or getattr(prof, "_omnitrack_nosync", False):
            return prof is not None
        prof.time = lambda self: time.perf_counter()
        prof._omnitrack_nosync = True
        return True
    except Exception as e:  # pragma: no cover - ultralytics layout changed
        logger.warning(f"ultralytics Profile sync left in place ({e})")
        return False


if ULTRALYTICS_AVAILABLE:
    _drop_profile_sync()


@dataclass
class Detections:
    """Person boxes for one frame. ``xyxy`` is (N, 4) float32 pixels, ``conf`` is (N,)."""

    xyxy: np.ndarray
    conf: np.ndarray

    @classmethod
    def empty(cls) -> "Detections":
        return cls(np.zeros((0, 4), np.float32), np.zeros(0, np.float32))

    def __len__(self) -> int:
        return int(len(self.conf))


def resolve_device(device: str = "auto") -> str:
    """``auto`` → ``cuda`` when a CUDA device is present, else ``cpu``."""
    device = (device or "auto").strip().lower()
    if device != "auto":
        return device
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda"
        if getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


def _has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def export_runtime_available(fmt: str) -> bool:
    return {
        "openvino": _has("openvino"),
        "onnx": _has("onnx") and _has("onnxruntime"),
        "engine": _has("tensorrt"),
        "none": True,
    }.get(fmt, False)


def choose_export_format(requested: str, device: str) -> str:
    requested = (requested or "none").strip().lower()
    if requested == "auto":
        if device == "cpu":
            for fmt in ("openvino", "onnx"):
                if export_runtime_available(fmt):
                    return fmt
            return "none"
        if device.startswith("cuda"):
            return "engine" if export_runtime_available("engine") else "none"
        return "none"
    if requested not in {"none", "openvino", "onnx", "engine"}:
        logger.warning(f"Unknown DETECTOR_EXPORT={requested!r}; using PyTorch")
        return "none"
    if requested == "engine" and not device.startswith("cuda"):
        logger.warning("DETECTOR_EXPORT=engine needs CUDA; using PyTorch on this device")
        return "none"
    if not export_runtime_available(requested):
        logger.warning(f"DETECTOR_EXPORT={requested} requested but its runtime is not installed; using PyTorch")
        return "none"
    return requested


def letterbox_geometry(hw: Sequence[int], new_shape, stride: int = 32, auto: bool = True) -> Tuple[int, int, int, int, int, int]:
    """``(new_h, new_w, top, bottom, left, right)`` of ultralytics ``LetterBox`` (center=True,
    scaleup=True; ``auto`` = minimum rectangle, which predict() uses when all frames of a batch share
    a shape). Integer arithmetic kept identical so GPU letterboxing places pixels where the CPU one does."""
    h, w = int(hw[0]), int(hw[1])
    if isinstance(new_shape, int):
        new_shape = (new_shape, new_shape)
    nh, nw = int(new_shape[0]), int(new_shape[1])
    r = min(nh / h, nw / w)
    new_w, new_h = max(round(w * r), 1), max(round(h * r), 1)
    dw, dh = nw - new_w, nh - new_h
    if auto:
        dw, dh = dw % stride, dh % stride
    dw, dh = dw / 2, dh / 2
    return new_h, new_w, round(dh - 0.1), round(dh + 0.1), round(dw - 0.1), round(dw + 0.1)


_COEF_BITS = 11  # cv2 INTER_RESIZE_COEF_BITS
_coef_cache: Dict[tuple, tuple] = {}


def _cv2_linear_coeffs(n_in: int, n_out: int):
    """Source indices and 11-bit fixed-point weights of cv2.resize INTER_LINEAR along one axis
    (resize.cpp: float32 fx, clamped edges, saturate_cast<short>(w * 2048) with round-half-even)."""
    scale = 1.0 / (n_out / n_in)
    fx = ((np.arange(n_out, dtype=np.float64) + 0.5) * scale - 0.5).astype(np.float32)
    sx = np.floor(fx).astype(np.int64)
    fx = (fx - sx.astype(np.float32)).astype(np.float32)
    left = sx < 0
    fx[left], sx[left] = 0, 0
    right = sx >= n_in - 1
    fx[right], sx[right] = 0, n_in - 1
    one = np.float32(1 << _COEF_BITS)
    w0 = np.rint((np.float32(1) - fx) * one).astype(np.int32)
    w1 = np.rint(fx * one).astype(np.int32)
    return sx, np.minimum(sx + 1, n_in - 1), w0, w1


def cv2_resize_linear(frames_bhwc, new_h: int, new_w: int):
    """``cv2.resize(..., INTER_LINEAR)`` of a (B, H, W, C) uint8 tensor on any device, as int32 grey
    levels (B, new_h, new_w, C). Reproduces OpenCV's fixed-point arithmetic: 11-bit weights, the
    horizontal pass in int32, the SIMD vertical pass ((b*(S>>4))>>16 per row, then (sum+2)>>2) and its
    scalar tail, and the exact-2x INTER_AREA shortcut. Measured on this OpenCV (4.14): bit-identical
    for 720p/1080p -> 540x960; other sizes within one grey level on <0.15% of pixels."""
    import torch

    B, H, W, C = frames_bhwc.shape
    s = frames_bhwc.to(torch.int32)
    if H == 2 * new_h and W == 2 * new_w:  # cv2 switches INTER_LINEAR to INTER_AREA for an exact 2x shrink
        return (s[:, 0::2, 0::2] + s[:, 0::2, 1::2] + s[:, 1::2, 0::2] + s[:, 1::2, 1::2] + 2) >> 2
    dev = s.device
    key = (W, new_w, H, new_h, str(dev))
    if key not in _coef_cache:
        xs = [torch.from_numpy(np.ascontiguousarray(v)).to(dev) for v in _cv2_linear_coeffs(W, new_w)]
        ys = [torch.from_numpy(np.ascontiguousarray(v)).to(dev) for v in _cv2_linear_coeffs(H, new_h)]
        width = new_w * C  # elements per row; the SIMD loop covers 16-lane chunks, then one 8-lane chunk if > 8 remain
        x = (width // 16) * 16
        x += 8 if width - x > 8 else 0
        tail = (torch.arange(width, device=dev).reshape(new_w, C) >= x)[None, None]
        _coef_cache[key] = (xs, ys, tail)
        while len(_coef_cache) > 16:
            _coef_cache.pop(next(iter(_coef_cache)))
    (x0, x1, a0, a1), (y0, y1, b0, b1), tail = _coef_cache[key]
    h = s[:, :, x0] * a0[None, None, :, None] + s[:, :, x1] * a1[None, None, :, None]
    r0, r1 = h[:, y0], h[:, y1]
    b0, b1 = b0[None, :, None, None], b1[None, :, None, None]
    simd = ((((b0 * (r0 >> 4)) >> 16) + ((b1 * (r1 >> 4)) >> 16)) + 2) >> 2
    scalar = (b0 * r0 + b1 * r1 + (1 << (2 * _COEF_BITS - 1))) >> (2 * _COEF_BITS)
    return torch.where(tail, scalar, simd).clamp_(0, 255)


def letterbox_tensor(frames_bhwc, geo: Sequence[int], dtype=None):
    """Letterbox a (B, H, W, 3) uint8 BGR tensor (any device) like ``LetterBox`` + the predictor's
    preprocess: cv2 INTER_LINEAR resize to ``geo``'s size (``cv2_resize_linear``), pad 114, BGR->RGB,
    /255. Returns (B, 3, h, w) in ``dtype`` (float32 by default)."""
    import torch
    import torch.nn.functional as F

    new_h, new_w, top, bottom, left, right = (int(v) for v in geo)
    if (new_h, new_w) != tuple(frames_bhwc.shape[1:3]):
        frames_bhwc = cv2_resize_linear(frames_bhwc, new_h, new_w)
    t = frames_bhwc.permute(0, 3, 1, 2).float()
    if top or bottom or left or right:
        t = F.pad(t, (left, right, top, bottom), value=114.0)
    return t.flip(1).div_(255.0).to(dtype or torch.float32)


class PersonDetector:
    """One YOLO person detector. Thread-safe; load once, never unloaded."""

    def __init__(
        self,
        model_path: str,
        conf: float = 0.1,
        iou: float = 0.6,
        imgsz: int = 640,
        device: str = "auto",
        export: str = "none",
        max_det: int = 300,
    ):
        if not ULTRALYTICS_AVAILABLE:
            raise RuntimeError("ultralytics is not installed")
        self.conf = float(conf)
        self.iou = float(iou)
        self.imgsz = int(imgsz)
        self.max_det = int(max_det)
        self.device = resolve_device(device)
        self.half = self.device.startswith("cuda")
        self._lock = threading.Lock()
        self.weights = self._resolve(model_path)
        self.name = self.weights.name
        base = YOLO(str(self.weights), task="detect")
        names = dict(getattr(base, "names", {}) or {})
        self.person_classes = [int(k) for k, v in names.items() if str(v).lower() == "person"]
        if not self.person_classes:
            raise ValueError(
                f"{self.name} has no 'person' class (classes: {list(names.values())[:8]}); "
                "it cannot be used as the person detector"
            )
        self.backend = "pytorch"
        self.model = base
        fmt = choose_export_format(export, self.device)
        if fmt != "none":
            exported = self._load_export(base, fmt)
            if exported is not None:
                self.model, self.backend = exported, fmt
        self._lat_ms: List[float] = []
        self._gpu_pre_failed = False
        self._pinned: Dict[tuple, object] = {}  # (h, w) -> pinned uint8 host buffer (CUDA path)
        self._copy_done = None                   # CUDA event: last upload out of the pinned buffer
        self._warmup()
        logger.info(
            f"Person detector ready: {self.name} backend={self.backend} device={self.device} "
            f"imgsz={self.imgsz} conf={self.conf} iou={self.iou} classes={self.person_classes} half={self.half}"
        )

    # ── loading ───────────────────────────────────────────────────
    @staticmethod
    def _resolve(model_path: str) -> Path:
        path = Path(model_path).expanduser()
        if not path.is_absolute():
            path = settings.weight_path(model_path)
        if not path.is_file() and not path.is_dir():
            raise FileNotFoundError(f"Person detector weights not found: {path}")
        return path

    def _export_dir(self) -> Path:
        d = Path(settings.MODEL_WEIGHTS_DIR) / "exports"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _load_export(self, base, fmt: str):
        """Export once (cached by name/imgsz/format), then load. ``None`` on any failure."""
        stem = f"{self.weights.stem}_{self.imgsz}"
        target = {
            "openvino": self._export_dir() / f"{stem}_openvino_model",
            "onnx": self._export_dir() / f"{stem}.onnx",
            "engine": self._export_dir() / f"{stem}_fp16.engine",
        }[fmt]
        try:
            if not target.exists():
                t0 = time.perf_counter()
                logger.info(f"Exporting {self.name} to {fmt} at imgsz={self.imgsz} (one-off, cached in {target.parent})")
                kwargs = dict(format=fmt, imgsz=self.imgsz, verbose=False)
                if fmt == "engine":
                    kwargs.update(half=True, dynamic=True, batch=max(1, int(settings.MAX_CAMERAS)), device=0)
                else:
                    kwargs.update(dynamic=True)
                out = Path(str(base.export(**kwargs)))
                if out.resolve() != target.resolve():
                    out.rename(target)
                logger.info(f"Export done in {time.perf_counter() - t0:.0f}s → {target}")
            return YOLO(str(target), task="detect")
        except Exception as e:
            logger.warning(f"{fmt} export/load of {self.name} failed ({e}); using PyTorch")
            return None

    def _warmup(self) -> None:
        try:
            self.predict_batch([np.zeros((self.imgsz, self.imgsz, 3), np.uint8)])
        except Exception as e:
            raise RuntimeError(f"Person detector {self.name} failed its warm-up inference: {e}") from e
        self._lat_ms.clear()

    def warmup_batches(self, max_batch: int, hw: Optional[Sequence[int]] = None) -> float:
        """Run batches of 1..max_batch letterboxed-size frames (default: the letterbox of a 16:9 frame,
        544x960 at imgsz 960) so cuDNN benchmarking (cudnn.benchmark) happens at start-up, not on a
        live frame. Returns the seconds spent."""
        t0 = time.perf_counter()
        if hw is None:
            hw = (-(-self.imgsz * 9 // 16 // 32) * 32, self.imgsz)
        h, w = (int(v) for v in hw)
        frame = np.zeros((h, w, 3), np.uint8)
        try:
            for b in range(1, max(1, int(max_batch)) + 1):
                self.predict_batch([frame] * b)
        except Exception as e:  # pragma: no cover - device specific
            logger.warning(f"Person detector batch warm-up stopped: {e}")
        self._lat_ms.clear()
        dt = time.perf_counter() - t0
        logger.info(f"Person detector warmed up for batches 1..{max_batch} at {h}x{w} in {dt:.1f}s")
        return dt

    # ── inference ─────────────────────────────────────────────────
    def predict_batch(self, frames: Sequence[np.ndarray]) -> List[Detections]:
        """One batched predict over frames from any number of cameras.

        CUDA + PyTorch backend (``PERSON_GPU_PREPROCESS``): letterbox on the GPU and call the loaded
        model directly (``_predict_tensor``). Otherwise, and for good after any failure there, the
        ultralytics ``predict()`` path."""
        if not frames:
            return []
        if self._gpu_preprocess_ok(frames):
            t0 = time.perf_counter()
            try:
                with self._lock:
                    out = self._predict_tensor(frames)
                self._note_latency(t0)
                return out
            except Exception as e:  # never lose detection: fall back to ultralytics predict()
                self._gpu_pre_failed = True
                logger.warning(f"GPU preprocessing for {self.name} failed ({type(e).__name__}: {e}); "
                               "using ultralytics predict() from now on")
        return self._predict_ultralytics(frames)

    def _note_latency(self, t0: float) -> None:
        self._lat_ms.append((time.perf_counter() - t0) * 1000.0)
        if len(self._lat_ms) > 200:
            del self._lat_ms[:-200]

    def _gpu_preprocess_ok(self, frames: Sequence[np.ndarray]) -> bool:
        if self._gpu_pre_failed or not settings.PERSON_GPU_PREPROCESS:
            return False
        if self.backend != "pytorch" or not self.device.startswith("cuda"):
            return False
        if getattr(getattr(self.model, "predictor", None), "model", None) is None:
            return False  # the first (warm-up) call builds the predictor through predict()
        return all(isinstance(f, np.ndarray) and f.dtype == np.uint8 and f.ndim == 3 and f.shape[2] == 3
                   for f in frames)

    def _upload(self, frames: Sequence[np.ndarray], device) -> "torch.Tensor":
        """(B, H, W, 3) uint8 on ``device``. CUDA: through a reused pinned host buffer, non-blocking."""
        import torch

        h, w = frames[0].shape[:2]
        n = len(frames)
        if device.type != "cuda":
            return torch.from_numpy(np.stack(frames)).to(device)
        if self._copy_done is not None:
            self._copy_done.synchronize()  # the previous upload has left the pinned buffer
        buf = self._pinned.get((h, w))
        if buf is None or buf.shape[0] < n:
            buf = torch.empty((max(n, int(settings.MAX_CAMERAS)), h, w, 3), dtype=torch.uint8, pin_memory=True)
            self._pinned[(h, w)] = buf
            while len(self._pinned) > 4:  # a few camera resolutions at most
                self._pinned.pop(next(iter(self._pinned)))
        host = buf.numpy()
        for i, f in enumerate(frames):
            np.copyto(host[i], f)
        dev = buf[:n].to(device, non_blocking=True)
        self._copy_done = torch.cuda.Event()
        self._copy_done.record()
        return dev

    def _predict_tensor(self, frames: Sequence[np.ndarray]) -> List[Detections]:
        """ultralytics' predict() for the loaded PyTorch model, with the letterbox done on the device:
        same geometry as ``LetterBox`` (rect when all frames share a shape, else square), bilinear
        resize without antialiasing (cv2 INTER_LINEAR), rounded to whole grey levels like the uint8
        CPU path, pad 114, BGR->RGB, /255; then the model, ``non_max_suppression`` and ``scale_boxes``
        with the same arguments as ``DetectionPredictor.postprocess``. Works on any device (tests run
        it on CPU); callers hold ``self._lock``."""
        import torch
        from ultralytics.utils import nms as ul_nms
        from ultralytics.utils.ops import scale_boxes

        predictor = self.model.predictor
        ab = predictor.model
        device = ab.device
        stride = ab.stride
        stride = int(stride.max()) if hasattr(stride, "max") else int(stride)
        imgsz = getattr(predictor, "imgsz", None) or (self.imgsz, self.imgsz)
        shapes = [tuple(f.shape[:2]) for f in frames]
        same = len(set(shapes)) == 1
        geo = [letterbox_geometry(s, imgsz, stride, auto=same) for s in shapes]
        out_h = geo[0][0] + geo[0][2] + geo[0][3]
        out_w = geo[0][1] + geo[0][4] + geo[0][5]
        dtype = torch.float16 if getattr(ab, "fp16", False) else torch.float32
        groups: Dict[tuple, List[int]] = {}
        for i, s in enumerate(shapes):
            groups.setdefault(s, []).append(i)
        with torch.inference_mode():
            x = None if same else torch.empty((len(frames), 3, out_h, out_w), device=device, dtype=dtype)
            for shape, idx in groups.items():
                t = letterbox_tensor(self._upload([frames[i] for i in idx], device), geo[idx[0]], dtype)
                if same:
                    x = t
                else:
                    x[idx] = t
            preds = ab(x)
            dets = ul_nms.non_max_suppression(
                preds, self.conf, self.iou, self.person_classes, False,
                max_det=self.max_det, nc=0, end2end=getattr(ab, "end2end", False),
            )
            out: List[Detections] = []
            for d, f in zip(dets, frames):
                if d is None or len(d) == 0:
                    out.append(Detections.empty())
                    continue
                d = d.float()
                d[:, :4] = scale_boxes(x.shape[2:], d[:, :4], f.shape)
                d = d.cpu().numpy()
                out.append(Detections(d[:, :4].astype(np.float32), d[:, 4].astype(np.float32)))
        return out

    def _predict_ultralytics(self, frames: Sequence[np.ndarray]) -> List[Detections]:
        kwargs = dict(
            conf=self.conf,
            iou=self.iou,
            imgsz=self.imgsz,
            classes=self.person_classes,
            max_det=self.max_det,
            verbose=False,
        )
        if self.backend == "pytorch":
            kwargs.update(device=self.device)
            if self.half:  # ultralytics 8.4 warns on every call when half= is passed at all
                kwargs["half"] = True
        t0 = time.perf_counter()
        with self._lock:
            results = self.model.predict(list(frames), **kwargs)
        self._note_latency(t0)
        out: List[Detections] = []
        for r in results:
            if r.boxes is None or len(r.boxes) == 0:
                out.append(Detections.empty())
                continue
            out.append(Detections(
                r.boxes.xyxy.cpu().numpy().astype(np.float32),
                r.boxes.conf.cpu().numpy().astype(np.float32),
            ))
        return out

    def detect(self, frame: np.ndarray) -> Detections:
        return self.predict_batch([frame])[0]

    # ── introspection ─────────────────────────────────────────────
    @property
    def is_loaded(self) -> bool:
        return self.model is not None

    def get_class_names(self) -> Dict[int, str]:
        return {i: "person" for i in self.person_classes}

    def info(self) -> Dict[str, object]:
        lat = sorted(self._lat_ms)
        return {
            "model": self.name,
            "backend": self.backend,
            "device": self.device,
            "imgsz": self.imgsz,
            "conf": self.conf,
            "iou": self.iou,
            "half": self.half,
            "preprocess": "gpu" if (self.backend == "pytorch" and self.device.startswith("cuda")
                                    and settings.PERSON_GPU_PREPROCESS and not self._gpu_pre_failed) else "ultralytics",
            "batch_latency_ms_p50": round(lat[len(lat) // 2], 1) if lat else None,
        }


class SpecialistDetector:
    """A non-person YOLO model (fire/smoke, products) run on its own cadence.

    Its boxes never enter the tracker or any people count.
    """

    def __init__(self, model_path: str, conf: float = 0.4, imgsz: int = 640, device: str = "auto", label: str = ""):
        if not ULTRALYTICS_AVAILABLE:
            raise RuntimeError("ultralytics is not installed")
        self.weights = PersonDetector._resolve(model_path)
        self.name = self.weights.name
        self.label = label or self.weights.stem
        self.conf = float(conf)
        self.imgsz = int(imgsz)
        self.device = resolve_device(device)
        self.half = self.device.startswith("cuda")
        self.model = YOLO(str(self.weights), task="detect")
        self.names = {int(k): str(v) for k, v in (getattr(self.model, "names", {}) or {}).items()}
        self._lock = threading.Lock()

    def predict_batch(self, frames: Sequence[np.ndarray]) -> List[List[Dict[str, object]]]:
        if not frames:
            return []
        with self._lock:
            results = self.model.predict(
                list(frames), conf=self.conf, imgsz=self.imgsz, device=self.device, verbose=False,
                **({"half": True} if self.half else {}),
            )
        out = []
        for r in results:
            items = []
            if r.boxes is not None and len(r.boxes):
                xyxy = r.boxes.xyxy.cpu().numpy()
                conf = r.boxes.conf.cpu().numpy()
                cls = r.boxes.cls.cpu().numpy().astype(int)
                for b, c, k in zip(xyxy, conf, cls):
                    x1, y1, x2, y2 = (float(v) for v in b)
                    items.append({
                        "bbox": [x1, y1, x2 - x1, y2 - y1],
                        "xyxy": [x1, y1, x2, y2],
                        "confidence": float(c),
                        "class_name": self.names.get(int(k), str(int(k))),
                    })
            out.append(items)
        return out
