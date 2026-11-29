"""GPU letterbox path of PersonDetector (#3c) against ultralytics' own LetterBox / scale_boxes / predict().

Runs on CPU tensors: the device only changes where the same tensor ops execute."""

import numpy as np
import pytest
import torch
from ultralytics.data.augment import LetterBox
from ultralytics.utils import ASSETS
from ultralytics.utils.ops import scale_boxes

from app.ai.detector import PersonDetector, cv2_resize_linear, letterbox_geometry, letterbox_tensor

SHAPES = [(720, 1280), (1080, 1920), (288, 384), (480, 640), (576, 704), (1280, 720), (333, 517)]


@pytest.mark.parametrize("imgsz", [640, 960])
@pytest.mark.parametrize("auto", [True, False])
@pytest.mark.parametrize("hw", SHAPES)
def test_geometry_matches_ultralytics_letterbox(hw, auto, imgsz):
    lb = LetterBox((imgsz, imgsz), auto=auto, stride=32)
    p = lb.get_params({"img": np.zeros((*hw, 3), np.uint8)})
    new_h, new_w, top, bottom, left, right = letterbox_geometry(hw, (imgsz, imgsz), 32, auto=auto)
    assert (new_w, new_h) == tuple(p["new_unpad"])
    assert (top, bottom, left, right) == (p["top"], p["bottom"], p["left"], p["right"])
    if auto:
        assert (new_h + top + bottom) % 32 == 0 and (new_w + left + right) % 32 == 0
    else:
        assert (new_h + top + bottom, new_w + left + right) == (imgsz, imgsz)


@pytest.mark.parametrize("hw,new_hw", [
    ((720, 1280), (540, 960)), ((1080, 1920), (540, 960)), ((288, 384), (720, 960)),
    ((333, 517), (618, 960)), ((1280, 720), (960, 540)), ((97, 131), (475, 641)),
])
def test_resize_reproduces_cv2_inter_linear(hw, new_hw):
    import cv2

    img = np.random.default_rng(1).integers(0, 256, (*hw, 3), np.uint8)
    ref = cv2.resize(img, new_hw[::-1], interpolation=cv2.INTER_LINEAR).astype(np.int32)
    got = cv2_resize_linear(torch.from_numpy(img[None]), *new_hw)[0].numpy()
    diff = np.abs(got - ref)
    if hw in ((720, 1280), (1080, 1920)):  # the demo cameras' 16:9 sizes: bit-identical
        assert diff.max() == 0
    assert diff.max() <= 1 and (diff > 0).mean() < 0.002, ((diff > 0).mean(), diff.max())


@pytest.mark.parametrize("hw", [(720, 1280), (1080, 1920), (288, 384), (333, 517)])
def test_letterboxed_pixels_match_cpu_path(hw):
    rng = np.random.default_rng(0)
    frame = rng.integers(0, 256, (*hw, 3), np.uint8)
    frame[: hw[0] // 2] = 90  # flat area + noise: both regimes of the resize
    ref = LetterBox((960, 960), auto=True, stride=32)(image=frame)  # HWC BGR uint8
    ref = torch.from_numpy(np.ascontiguousarray(ref[..., ::-1].transpose(2, 0, 1))).float() / 255.0
    geo = letterbox_geometry(hw, (960, 960), 32, auto=True)
    got = letterbox_tensor(torch.from_numpy(frame[None]), geo)[0]
    assert got.shape == ref.shape
    diff = (got - ref).abs() * 255.0
    if hw in ((720, 1280), (1080, 1920)):
        assert float(diff.max()) < 1e-3, float(diff.max())  # identical input to the model
    assert float(diff.max()) <= 1.0 + 1e-3, float(diff.max())
    assert float((diff > 0.5).float().mean()) < 0.002


@pytest.mark.parametrize("hw", [(720, 1280), (288, 384), (1080, 1920)])
def test_box_rescaling_round_trip(hw):
    geo = letterbox_geometry(hw, (960, 960), 32, auto=True)
    new_h, new_w, top, bottom, left, right = geo
    lb_hw = (new_h + top + bottom, new_w + left + right)
    boxes = torch.tensor([[10.0, 20.0, 110.0, 220.0], [0.0, 0.0, hw[1] * 0.5, hw[0] * 0.75]])
    gx, gy = new_w / hw[1], new_h / hw[0]
    fwd = boxes.clone()
    fwd[:, [0, 2]] = fwd[:, [0, 2]] * gx + left
    fwd[:, [1, 3]] = fwd[:, [1, 3]] * gy + top
    back = scale_boxes(lb_hw, fwd, hw)
    assert torch.allclose(back, boxes, atol=1e-3), (back, boxes)


@pytest.fixture(scope="module")
def detector():
    try:
        return PersonDetector("yolov8n.pt", conf=0.1, iou=0.6, imgsz=640, device="cpu", export="none")
    except FileNotFoundError:
        pytest.skip("yolov8n.pt not present")


def _images():
    import cv2

    bus = cv2.imread(str(ASSETS / "bus.jpg"))
    zidane = cv2.imread(str(ASSETS / "zidane.jpg"))
    if bus is None or zidane is None:
        pytest.skip("ultralytics sample images missing")
    return bus, zidane


def _match(a, b, min_conf=0.25):
    """Greedy IoU match of confident boxes; returns (max corner error px, max conf error, unmatched)."""
    from app.ai.reid import box_iou_matrix

    ka, kb = a.conf >= min_conf, b.conf >= min_conf
    xa, xb, ca, cb = a.xyxy[ka], b.xyxy[kb], a.conf[ka], b.conf[kb]
    if not len(xa) and not len(xb):
        return 0.0, 0.0, 0
    iou = box_iou_matrix(xa.astype(np.float32), xb.astype(np.float32))
    used, px, dc, unmatched = set(), 0.0, 0.0, 0
    for i in np.argsort(-ca):
        j = int(np.argmax(iou[i])) if iou.shape[1] else -1
        if j < 0 or iou[i, j] < 0.9 or j in used:
            unmatched += 1
            continue
        used.add(j)
        px = max(px, float(np.abs(xa[i] - xb[j]).max()))
        dc = max(dc, abs(float(ca[i] - cb[j])))
    return px, dc, unmatched + (len(xb) - len(used))


def test_failure_falls_back_to_ultralytics_for_good(detector, monkeypatch):
    bus, _ = _images()
    calls = []

    def broken(frames):
        calls.append(len(frames))
        raise RuntimeError("simulated device error")

    monkeypatch.setattr(detector, "_predict_tensor", broken)
    monkeypatch.setattr(detector, "_gpu_pre_failed", False)
    # open the CUDA-only gate on CPU (the real gate also checks device/backend/setting)
    monkeypatch.setattr(detector, "_gpu_preprocess_ok", lambda frames: not detector._gpu_pre_failed)
    first = detector.predict_batch([bus])
    second = detector.predict_batch([bus])
    failed = detector._gpu_pre_failed
    assert calls == [1]  # tried once, then ultralytics predict() only
    assert failed and len(first[0]) > 0 and len(second[0]) == len(first[0])


@pytest.mark.parametrize("batch", ["same_shape", "mixed_shapes"])
def test_tensor_path_matches_ultralytics_predict(detector, batch):
    bus, zidane = _images()
    frames = [bus, bus[:, ::-1].copy()] if batch == "same_shape" else [bus, zidane]
    ref = detector._predict_ultralytics(frames)
    with detector._lock:
        got = detector._predict_tensor(frames)
    assert len(got) == len(ref)
    for r, g in zip(ref, got):
        assert len(r) > 0
        px, dc, unmatched = _match(r, g)
        assert unmatched == 0, (r, g)
        assert px <= 1.0, px      # same pixels in (bus.jpg: <0.15% of them one grey level off)
        assert dc <= 0.01, dc
