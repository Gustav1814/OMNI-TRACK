"""Per-camera Re-ID self-calibration and the no-topology default (arbitrary uploaded videos)."""

from types import SimpleNamespace

import numpy as np

from app.services.track_coordinator import CameraLink, CoordinatorConfig, Topology, TrackCoordinator


def _unit(seed: int, base: np.ndarray | None = None, mix: float = 0.0) -> np.ndarray:
    v = np.random.default_rng(seed).normal(size=512).astype(np.float32)
    v /= np.linalg.norm(v)
    if base is not None:
        v = (1 - mix) * v + mix * base
    return v / np.linalg.norm(v)


def _feed_pairs(c: TrackCoordinator, cam: int, n_pairs: int, mix: float) -> None:
    """n_pairs of co-visible tracks on `cam`; `mix` controls how alike the two people look."""
    base = _unit(999)
    for i in range(n_pairs):
        a, b = 1000 + 2 * i, 1001 + 2 * i
        ea, eb = _unit(2 * i, base, mix), _unit(2 * i + 1, base, mix)
        for f in range(8):  # 8 frames together (> selfcal_together_frames)
            ts = i * 10.0 + f * 0.2
            c.observe(cam, ts, [(a, [0, 0, 10, 30], 0.9, (5, 30)), (b, [20, 0, 10, 30], 0.9, (25, 30))],
                      {a: (1.0, ea), b: (1.0, eb)} if f < 2 else {})
        c.on_track_lost(cam, a, i * 10.0 + 2.0)
        c.on_track_lost(cam, b, i * 10.0 + 2.0)


def _coord(**kw) -> TrackCoordinator:
    return TrackCoordinator(CoordinatorConfig(t_match=0.72, min_crops=2, selfcal_min_pairs=50, **kw))


def test_selfcal_raises_gate_when_people_look_alike():
    c = _coord()
    _feed_pairs(c, cam=1, n_pairs=60, mix=0.97)       # different people, very similar embeddings
    info = c.selfcal_info()["1"]
    assert info["active"] and info["q99"] > 0.8
    assert c.camera_threshold(1) > 0.85
    assert c.camera_threshold(2) == 0.72              # other cameras keep the calibrated default


def test_selfcal_never_lowers_gate():
    c = _coord()
    _feed_pairs(c, cam=1, n_pairs=60, mix=0.0)        # clearly different people: q99 + margin < t_match
    assert c.selfcal_info()["1"]["active"]
    assert c.camera_threshold(1) == 0.72


def test_selfcal_needs_enough_pairs_and_can_be_disabled():
    c = _coord()
    _feed_pairs(c, cam=1, n_pairs=10, mix=0.97)
    assert c.camera_threshold(1) == 0.72              # too few pairs yet
    off = _coord(selfcal=False)
    _feed_pairs(off, cam=1, n_pairs=60, mix=0.97)
    assert off.camera_threshold(1) == 0.72


def test_cross_camera_gate_takes_the_larger_raise():
    c = _coord(t_match_cross=0.65)
    _feed_pairs(c, cam=1, n_pairs=60, mix=0.97)
    raised = c.camera_threshold(1) - 0.72
    seen_on_1 = SimpleNamespace(cameras=[1], last_camera_id=1)
    assert np.isclose(c.match_threshold(seen_on_1, 1), 0.72 + raised)              # same camera
    assert np.isclose(c.match_threshold(seen_on_1, 2), min(0.95, 0.65 + raised))   # handover from a confusable camera


def test_unconfigured_cameras_link_the_same_person_simultaneously():
    """Two arbitrary videos of one room, no topology: the same person on both keeps one identity."""
    c = TrackCoordinator(CoordinatorConfig(t_match=0.5, t_update=0.6, top_k=5, min_crops=2, selfcal=False))
    p = _unit(42)
    for k in range(5):
        c.observe(1, k * 0.2, [(1, [0, 0, 50, 150], 0.9, (25, 150))], {1: (0.9, _unit(100 + k, p, 0.9))})
    gid = c.step(0.8)[0]["global_id"]
    for k in range(5):  # track 1 still visible on camera 1 while camera 2 sees the same person
        t = 1.0 + k * 0.2
        c.observe(1, t, [(1, [0, 0, 50, 150], 0.9, (25, 150))], {})
        c.observe(2, t, [(7, [0, 0, 50, 150], 0.9, (25, 150))], {7: (0.9, _unit(200 + k, p, 0.9))})
    ev = c.step(1.8)
    assert ev and ev[0]["global_id"] == gid


def test_no_topology_means_cameras_may_overlap():
    t = Topology()
    assert not t.configured
    assert t.overlapping(1, 2) and not t.overlapping(1, 1)
    configured = Topology([CameraLink(1, 2, 0.0, 60.0, False)])
    assert not configured.overlapping(1, 2)            # explicit links keep full control
