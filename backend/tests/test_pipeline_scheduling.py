"""Inference scheduling: detect-batch coalescing, cross-camera specialist batching, seconds-based
cadence and per-camera specialist selection (a feed without fire never runs the fire model)."""

import asyncio
import threading
import time

import numpy as np
import pytest

from app.services.pipeline import (
    InferenceWorker,
    ProcessingPipeline,
    _Cam,
    _cadence_slot,
    parse_specialists,
)


class _FakeDetector:
    def __init__(self, ms: float = 5.0):
        self.ms = ms
        self.batches = []

    def predict_batch(self, frames):
        self.batches.append(len(frames))
        time.sleep(self.ms / 1000.0)
        return [f"det{i}" for i in range(len(frames))]


def _frame(h=4, w=4):
    return np.zeros((h, w, 3), np.uint8)


# ── detect coalescing ───────────────────────────────────────────────────────


def test_detect_waits_for_expected_cameras_within_window():
    async def main():
        det = _FakeDetector()
        w = InferenceWorker(det, max_batch=8, coalesce_ms=80.0)
        w.expected_batch = 3
        w.start()
        try:
            futs = []
            for _ in range(3):  # cameras a few ms out of phase
                futs.append(asyncio.ensure_future(w.detect(_frame())))
                await asyncio.sleep(0.01)
            await asyncio.gather(*futs)
        finally:
            w.stop()
        return det.batches

    assert asyncio.run(main()) == [3]


def test_detect_coalescing_never_waits_past_window():
    async def main():
        det = _FakeDetector()
        w = InferenceWorker(det, max_batch=8, coalesce_ms=30.0)
        w.expected_batch = 4  # three cameras never send a frame
        w.start()
        try:
            t0 = time.perf_counter()
            _res, wait_ms, _ms = await w.detect(_frame())
            took = time.perf_counter() - t0
        finally:
            w.stop()
        return det.batches, wait_ms, took

    batches, wait_ms, took = asyncio.run(main())
    assert batches == [1]
    assert 20.0 <= wait_ms < 500.0, wait_ms
    assert took < 1.0


def test_detect_without_detector_fails_fast():
    async def main():
        w = InferenceWorker(None, name="aux")
        w.start()
        try:
            with pytest.raises(RuntimeError):
                await w.detect(_frame())
        finally:
            w.stop()

    asyncio.run(main())


# ── batched specialist calls ────────────────────────────────────────────────


def test_run_batched_groups_queued_jobs_by_key():
    calls = []

    def fire(items):
        calls.append(("fire", len(items)))
        time.sleep(0.01)
        return [f"fire:{x}" for x in items]

    def product(items):
        calls.append(("product", len(items)))
        return [f"product:{x}" for x in items]

    gate = threading.Event()

    async def main():
        w = InferenceWorker(None, max_batch=8, name="spec")
        w.start()
        try:
            # hold the worker in one call while six jobs of two groups queue up, interleaved
            blocker = asyncio.ensure_future(w.run(gate.wait, 5.0, prio=InferenceWorker.PRIO_SPECIALIST))
            deadline = time.perf_counter() + 2.0
            while w.depth() and time.perf_counter() < deadline:
                await asyncio.sleep(0.001)
            jobs = []
            for i in range(3):
                jobs.append(asyncio.ensure_future(w.run_batched("fire", fire, i)))
                jobs.append(asyncio.ensure_future(w.run_batched("product", product, i)))
            await asyncio.sleep(0.02)
            gate.set()
            await blocker
            res = await asyncio.gather(*jobs)
        finally:
            gate.set()
            w.stop()
        return res, w.stats()

    res, stats = asyncio.run(main())
    assert sorted(calls) == [("fire", 3), ("product", 3)], calls
    assert [r[0] for r in res] == ["fire:0", "product:0", "fire:1", "product:1", "fire:2", "product:2"]
    assert stats["avg_group_batch"] == {"fire": 3.0, "product": 3.0}


def test_run_batched_error_fails_every_job_of_the_batch():
    def bad(items):
        return items[:-1]  # one result short

    async def main():
        w = InferenceWorker(None, name="spec")
        w.start()
        try:
            return await asyncio.gather(w.run_batched("x", bad, 1), w.run_batched("x", bad, 2), return_exceptions=True)
        finally:
            w.stop()

    out = asyncio.run(main())
    assert all(isinstance(r, RuntimeError) for r in out), out


# ── batched faces/emotion ───────────────────────────────────────────────────


class _Arr:
    def __init__(self, a):
        self.a = np.asarray(a, np.float32).reshape(-1, 4)

    def cpu(self):
        return self

    def numpy(self):
        return self.a


class _FaceResult:
    def __init__(self, xyxy):
        self.boxes = type("B", (), {"xyxy": _Arr(xyxy)})()


class _FakeFaceModel:
    """One face per frame, placed by the frame's first pixel value so frames are distinguishable."""

    def __init__(self):
        self.calls = []

    def predict(self, frames, imgsz=None, **_kw):
        frames = frames if isinstance(frames, list) else [frames]
        self.calls.append((len(frames), imgsz))
        return [_FaceResult([[10 + f[0, 0, 0], 10, 70 + f[0, 0, 0], 80]]) for f in frames]


class _FakeSession:
    def run(self, _outs, feeds):
        x = next(iter(feeds.values()))
        logits = np.zeros((len(x), 8), np.float32)
        logits[:, 4] = 3.0  # "happy"
        return [logits]


def _recognizer():
    from collections import defaultdict
    from app.ai.emotion import EmotionRecognizer

    r = EmotionRecognizer.__new__(EmotionRecognizer)
    r.zone_aggregation = defaultdict(list)
    r.min_face_px, r.max_faces = 40, 8
    r._face_lock = threading.Lock()
    r._face_model, r._session, r._input_name = _FakeFaceModel(), _FakeSession(), "input"
    r._face_half, r.available = False, True
    return r


def test_analyze_frames_batches_by_shape_and_matches_single_frames():
    r = _recognizer()
    a, b, c = np.full((360, 640, 3), 1, np.uint8), np.full((360, 640, 3), 5, np.uint8), np.full((288, 384, 3), 2, np.uint8)
    batched = r.analyze_frames([a, b, c], [1, 2, 3], ["z1", "z2", "z3"])
    assert sorted(n for n, _ in r._face_model.calls) == [1, 2]  # one call per frame shape
    single = [r.analyze_frame(f, cam, z) for f, cam, z in ((a, 1, "z1"), (b, 2, "z2"), (c, 3, "z3"))]
    assert batched == single
    assert [f[0]["camera_id"] for f in batched] == [1, 2, 3]


# ── cadence ─────────────────────────────────────────────────────────────────


def test_cadence_slot_stays_on_grid_and_never_bursts():
    assert _cadence_slot(float("-inf"), 100.0, 0.5) == 100.0  # first run
    assert _cadence_slot(100.0, 100.53, 0.5) == 100.5          # frame jitter does not stretch the interval
    assert _cadence_slot(100.5, 103.0, 0.5) == 103.0           # after a gap: restart, no catch-up burst
    assert _cadence_slot(100.0, 100.7, 0.0) == 100.7           # frame cadence records the time


# ── per-camera specialists ──────────────────────────────────────────────────


def test_parse_specialists():
    assert parse_specialists(None) == frozenset()
    assert parse_specialists("") == frozenset()
    assert parse_specialists(" Fire, emotion ,") == frozenset({"fire", "emotion"})
    assert parse_specialists(["product"]) == frozenset({"product"})
    with pytest.raises(ValueError):
        parse_specialists(["fire", "smoke"])


class _FakeSpecialist:
    def __init__(self):
        self.frames = 0

    def predict_batch(self, frames):
        self.frames += len(frames)
        box = {"bbox": [10, 10, 50, 50], "xyxy": [10.0, 10.0, 60.0, 60.0], "confidence": 0.9, "class_name": "fire"}
        return [[dict(box)] for _ in frames]


class _FakeEngine:
    def __init__(self):
        self.fire_calls = []

    def on_fire(self, cam, ts, hits):
        self.fire_calls.append((cam, ts, hits))
        return []


@pytest.fixture
def pipeline():
    p = ProcessingPipeline(device="cpu")
    yield p
    p.shutdown()


def _cam(p, cid, specialists):
    return _Cam(camera_id=cid, source="x", stream_type="file", zone="z", fps_target=6.0, enable_reid=False,
                requested_model=None, tracker=p._new_tracker(6.0), specialists=frozenset(specialists))


def test_add_camera_rejects_unknown_specialist(pipeline):
    with pytest.raises(ValueError, match="specialist"):
        pipeline.add_camera(1, "does-not-matter.mp4", stream_type="file", specialists=["fire", "teleport"])
    assert 1 not in pipeline._cams


def _scheduled(p, cs, ts=1000.0, has_people=True):
    spawned = []

    def spawn(coro):
        spawned.append(coro.cr_code.co_name)
        coro.close()

    p._spawn = spawn
    p._schedule_specialists(cs, _frame(), ts, has_people=has_people, track_boxes={})
    return spawned


def test_fire_runs_only_on_cameras_that_selected_it(pipeline):
    pipeline.fire_model = _FakeSpecialist()
    pipeline.product_model = _FakeSpecialist()
    pipeline.emotion = object()
    assert _scheduled(pipeline, _cam(pipeline, 1, [])) == []
    assert _scheduled(pipeline, _cam(pipeline, 2, ["product", "emotion"])) == ["_run_product", "_run_emotion"]
    assert _scheduled(pipeline, _cam(pipeline, 3, ["fire"])) == ["_run_fire"]


def test_fire_cadence_is_seconds_based(pipeline, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "FIRE_INTERVAL_S", 0.5)
    pipeline.fire_model = _FakeSpecialist()
    cs = _cam(pipeline, 3, ["fire"])
    runs = []
    for i in range(31):  # 1.5 s of frames at 20 FPS
        cs.frame_number += 1
        cs.fire_busy = False
        runs += [i] if _scheduled(pipeline, cs, ts=1000.0 + i / 20.0) else []
    assert runs == [0, 10, 20, 30], runs  # every 0.5 s, whatever the frame rate


def test_camera_without_fire_never_produces_fire_hits(pipeline):
    pipeline.fire_model = _FakeSpecialist()
    pipeline.engine = _FakeEngine()

    async def main():
        w = InferenceWorker(None, name="infer-specialists")
        pipeline._worker = w
        w.start()
        try:
            off = _cam(pipeline, 1, ["product"])
            on = _cam(pipeline, 2, ["fire"])
            pipeline._cams = {1: off, 2: on}
            await pipeline._run_fire(off, _frame(100, 100), 1000.0)
            await pipeline._run_fire(on, _frame(100, 100), 1000.0)
        finally:
            w.stop()
        return off, on

    off, on = asyncio.run(main())
    assert pipeline.fire_model.frames == 1  # only camera 2 reached the model
    assert [c[0] for c in pipeline.engine.fire_calls] == ["2"]
    assert off.fire_boxes == [] and on.fire_boxes
    assert pipeline.fire_camera_ids() == [2]
