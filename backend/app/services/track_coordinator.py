"""
OmniTrack AI — Track Coordinator: global identities across cameras.

Every confirmed local track (camera, track_id) becomes a *tracklet*. While it
is visible, crops that pass the Re-ID quality gate are embedded and the best
``top_k`` (by quality) are kept; the tracklet feature is their L2-normalised
mean. Once a tracklet is ready it is matched, together with every other
ready tracklet, against the *recently lost* identities in one Hungarian
assignment:

    cost[i, j] = 1 - sim(tracklet_i, identity_j)
    feasible   = sim >= T_match  and  topology/transit gate allows
                 (identity_j last seen on camera A at t_A,
                  tracklet_i first seen on camera B at t_B)

Unmatched tracklets get a new identity. A tracklet normally keeps its global ID
until ``track_lost``; two reviews (about once a second) can correct it:

* Re-verification: local trackers swap two people who cross. Each live tracklet
  keeps its ``top_k`` most recent crops; when they stop matching its identity
  and match another identity instead, in two consecutive windows of entirely
  new crops, the tracklet moves to that identity (``reason = "switch"``). A
  swap moves both tracklets at once.
* Merge: one person can get two identities (first crops too poor to match, or
  first seen from another side). When a live tracklet's feature also matches a
  second identity at the *update* threshold (the bar for pooling views), and
  the two identities were never seen side by side on one camera, the newer
  identity is merged into the older (``reid_merged`` event).

Identity update: a tracklet's final feature is added to its identity as a new
view only if ``sim >= T_update`` (> T_match), so a wrong match cannot pull the
identity towards someone else. Each identity keeps <= ``max_views`` diverse
views.

Topology (``set_topology``): links ``from -> to`` with ``[min_s, max_s]``
transit and an ``overlapping`` flag. With no links configured, any camera may
follow any other within ``[0, default_max_transit_s]`` (a sane default for an
unmapped store). Once links exist they are authoritative: a pair with no link
is not allowed. Same-camera re-entry is always allowed within
``reentry_max_s``.

Overlapping cameras may see the same person at the same time. When both
cameras have a floor-plane homography (``set_calibration``), a pending
tracklet whose foot point stays within ``fusion_distance_m`` of an assigned
track on the other camera for ``fusion_min_s`` seconds, and whose appearance
agrees (``>= fusion_min_sim``), takes that track's global ID (fusion). With no
calibration, fusion is off and overlapping cameras match on appearance only.

All state is in-process (one coordinator per backend process); assignments
are mirrored to the event bus (and from there to the Redis stream
``tracks.assignments``) for other consumers.
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from loguru import logger

from app.ai.reid import EMBEDDING_DIM, IdentityGallery, box_iou_matrix, l2n

try:
    from scipy.optimize import linear_sum_assignment
except Exception:  # pragma: no cover - scipy is a hard dependency
    linear_sum_assignment = None

INFEASIBLE = 1e6


# ─────────────────────────────────────────────────────────────────────────────
# Topology / transit gating
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class CameraLink:
    from_camera: int
    to_camera: int
    min_s: float = 0.0
    max_s: float = 300.0
    overlapping: bool = False

    def as_dict(self) -> Dict[str, object]:
        return {
            "from_camera": self.from_camera,
            "to_camera": self.to_camera,
            "min_s": self.min_s,
            "max_s": self.max_s,
            "overlapping": self.overlapping,
        }


def parse_links(raw: Iterable[dict]) -> List[CameraLink]:
    """Accept ``{from|from_camera, to|to_camera, min_s, max_s, overlapping, bidirectional}`` dicts."""
    links: List[CameraLink] = []
    for item in raw or []:
        a = int(item.get("from_camera", item.get("from")))
        b = int(item.get("to_camera", item.get("to")))
        lo = float(item.get("min_s", 0.0))
        hi = float(item.get("max_s", 300.0))
        if hi < lo:
            raise ValueError(f"link {a}->{b}: max_s < min_s")
        ov = bool(item.get("overlapping", False))
        links.append(CameraLink(a, b, lo, hi, ov))
        if item.get("bidirectional", False) and a != b:
            links.append(CameraLink(b, a, lo, hi, ov))
    return links


class Topology:
    def __init__(self, links: Sequence[CameraLink] = (), default_max_transit_s: float = 300.0, reentry_max_s: float = 1800.0):
        self.default_max_transit_s = float(default_max_transit_s)
        self.reentry_max_s = float(reentry_max_s)
        self.links: Dict[Tuple[int, int], CameraLink] = {(lk.from_camera, lk.to_camera): lk for lk in links}
        self._linked: set[int] = {c for lk in links for c in (lk.from_camera, lk.to_camera)}

    @property
    def configured(self) -> bool:
        return bool(self.links)

    def governs(self, a: int, b: int) -> bool:
        """Is the pair described by the topology? Only when BOTH cameras appear in some link.

        A camera with no links at all (e.g. a video a user just added) is unknown, so pairs involving
        it fall back to the default gating instead of being silently blocked by an unrelated topology.
        """
        return a in self._linked and b in self._linked

    def overlapping(self, a: int, b: int) -> bool:
        """May cameras ``a`` and ``b`` see the same person at the same moment?

        A camera never overlaps itself. A linked pair overlaps only if its link says so; a pair the
        topology does not govern is unknown and treated as possibly overlapping.
        """
        if a == b:
            return False
        lk = self.links.get((a, b)) or self.links.get((b, a))
        if lk is not None:
            return bool(lk.overlapping)
        return not self.governs(a, b)

    def allowed(self, from_cam: Optional[int], to_cam: int, dt: float) -> bool:
        """Can an identity last seen on ``from_cam`` appear on ``to_cam`` ``dt`` seconds later?"""
        if from_cam is None:  # restored identity with unknown camera
            return 0.0 <= dt <= self.default_max_transit_s
        if from_cam == to_cam:
            return 0.0 <= dt <= self.reentry_max_s
        lk = self.links.get((from_cam, to_cam))
        if lk is not None:
            if lk.overlapping:
                return dt <= lk.max_s  # may be simultaneous (dt < 0 when still visible on from_cam)
            return lk.min_s <= dt <= lk.max_s
        if self.governs(from_cam, to_cam):
            return False  # both cameras are in the topology but not linked: no path between them
        return 0.0 <= dt <= self.default_max_transit_s

    def max_window_s(self) -> float:
        hi = [lk.max_s for lk in self.links.values()]
        return max([self.default_max_transit_s, self.reentry_max_s] + hi)

    def as_list(self) -> List[Dict[str, object]]:
        return [lk.as_dict() for lk in self.links.values()]


def floor_point(H: np.ndarray, foot_xy: Tuple[float, float]) -> Optional[Tuple[float, float]]:
    p = H @ np.array([foot_xy[0], foot_xy[1], 1.0], np.float64)
    if abs(p[2]) < 1e-9:
        return None
    return (float(p[0] / p[2]), float(p[1] / p[2]))


# ─────────────────────────────────────────────────────────────────────────────
# Tracklets
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class Tracklet:
    camera_id: int
    track_id: int
    first_ts: float
    last_ts: float
    top_k: int
    crops: List[Tuple[float, np.ndarray]] = field(default_factory=list)  # (quality score, embedding)
    n_embedded: int = 0
    first_crop_ts: Optional[float] = None
    global_id: Optional[str] = None
    similarity: Optional[float] = None
    assigned_ts: Optional[float] = None
    match_reason: Optional[str] = None
    created_identity: bool = False
    superseded: bool = False  # its identity was handed to a newer tracklet after this one went unseen
    superseded_ts: float = 0.0  # last_ts at that moment: it is matched again only if it is seen after it
    last_bbox: Optional[List[float]] = None
    floor: Deque[Tuple[float, float, float]] = field(default_factory=lambda: deque(maxlen=64))  # (ts, X, Y)
    last_confidence: float = 0.0
    together: Dict[int, int] = field(default_factory=dict)  # other track id -> frames both were confirmed
    recent: List[Tuple[float, float, np.ndarray]] = field(default_factory=list)  # newest top_k crops (ts, score, emb)
    suspect: bool = False                      # recent crops no longer match the assigned identity
    vote: Optional[Tuple[str, float]] = None   # (identity the recent crops point to, ts of that window's last crop)
    ok_since: float = 0.0                      # first crop of the last window that still matched the identity

    def add_crop(self, score: float, emb: np.ndarray, ts: float) -> None:
        self.n_embedded += 1
        if self.first_crop_ts is None:
            self.first_crop_ts = ts
        emb = l2n(emb)
        self.recent.append((float(ts), float(score), emb))
        if len(self.recent) > self.top_k:
            del self.recent[: len(self.recent) - self.top_k]
        self.crops.append((float(score), emb))
        if len(self.crops) > self.top_k:
            self.crops.sort(key=lambda c: c[0], reverse=True)
            del self.crops[self.top_k:]

    def feature(self) -> Optional[np.ndarray]:
        if not self.crops:
            return None
        return l2n(np.mean(np.stack([e for _, e in self.crops]), axis=0))

    def recent_feature(self) -> Optional[np.ndarray]:
        """Mean of the newest ``top_k`` crops, once that many arrived after the assignment."""
        if len(self.recent) < self.top_k or self.assigned_ts is None or self.recent[0][0] <= self.assigned_ts:
            return None
        return l2n(np.mean(np.stack([e for _, _, e in self.recent]), axis=0))

    @property
    def n_crops(self) -> int:
        return len(self.crops)


@dataclass
class CoordinatorConfig:
    t_match: float = 0.55
    # Gate for an identity never seen on the tracklet's camera (cross-camera handover). Cross-view
    # similarities are systematically lower, so it is calibrated separately (eval/reid_crossview.py).
    # None = use t_match. Updates of the gallery still need t_update, so a cross-camera match never
    # adds a view unless it is also a strong match.
    t_match_cross: Optional[float] = None
    # Per-camera self-calibration (works on any footage, no labels): two tracks confirmed in the same
    # frames for >= selfcal_together_frames are certainly different people. Once a camera has
    # selfcal_min_pairs such pairs, its gate becomes max(t_match, q99(those similarities) + selfcal_margin)
    # - the 1%-false-accept rule REID_T_MATCH was set with on CAVIAR (q99 0.663 + 0.057 = 0.72), applied to
    # this camera's own footage. It only ever RAISES the gate (people who look alike => stricter).
    selfcal: bool = True
    selfcal_margin: float = 0.057
    selfcal_min_pairs: int = 200
    selfcal_together_frames: int = 6
    selfcal_max: float = 0.95
    t_update: float = 0.65
    top_k: int = 5
    min_crops: int = 2
    max_wait_s: float = 3.0
    max_views: int = 8
    max_identities: int = 2000
    default_max_transit_s: float = 300.0
    reentry_max_s: float = 1800.0
    fusion_distance_m: float = 0.75
    fusion_min_s: float = 1.0
    fusion_min_sim: float = 0.5
    # A tracklet that appears on the camera an identity was expected at, inside the link's transit
    # window, gets this cost discount in the Hungarian step, so expected handoffs are matched first.
    # It never lowers t_match: the calibrated similarity gate still decides feasibility.
    handoff_bonus: float = 0.1
    refresh_every_s: float = 1.0  # embed an already-full tracklet at most this often (better crops replace worse)
    # Reviews of live tracklets (see the module docstring). No thresholds of their own: re-verification
    # uses the match gate, merging uses the update gate; co-visibility uses selfcal_together_frames.
    reverify: bool = True
    merge: bool = True
    review_every_s: float = 1.0
    together_max_iou: float = 0.3  # two boxes overlapping more than this may be one person detected twice


class TrackCoordinator:
    """Thread-safe owner of the identity gallery and all global-ID decisions."""

    def match_threshold(self, ident, camera_id: int) -> float:
        """Similarity gate for giving ``ident`` to a tracklet on ``camera_id``.

        Same camera as any earlier sighting -> t_match (same-view calibration). An identity never seen
        on this camera -> t_match_cross when configured (cross-view calibration), else t_match.
        """
        cams = {int(c) for c in (getattr(ident, "cameras", None) or
                                 ([ident.last_camera_id] if getattr(ident, "last_camera_id", None) is not None else []))}
        raise_here = self.camera_threshold(camera_id) - self.cfg.t_match
        if int(camera_id) in cams or self.cfg.t_match_cross is None and not cams:
            return self.cfg.t_match + raise_here
        base = self.cfg.t_match if self.cfg.t_match_cross is None else self.cfg.t_match_cross
        raise_other = max((self.camera_threshold(c) - self.cfg.t_match for c in cams), default=0.0)
        return min(self.cfg.selfcal_max, base + max(raise_here, raise_other))

    def camera_threshold(self, camera_id: int) -> float:
        """Same-camera gate for ``camera_id``: t_match, raised by self-calibration on confusable footage."""
        if not self.cfg.selfcal:
            return self.cfg.t_match
        neg = self._neg.get(int(camera_id))
        if neg is None or len(neg) < self.cfg.selfcal_min_pairs:
            return self.cfg.t_match
        q99 = float(np.quantile(np.fromiter(neg, np.float32), 0.99))
        return float(min(self.cfg.selfcal_max, max(self.cfg.t_match, q99 + self.cfg.selfcal_margin)))

    def _sample_negatives(self, tracklets: Sequence["Tracklet"]) -> None:
        """Add similarities of co-visible track pairs (certainly two people) to their camera's buffer."""
        def shown_now(t: Tracklet) -> Optional[np.ndarray]:
            # What is in the box at this moment: a local track can change person, so its newest crops count.
            if len(t.recent) < self.cfg.min_crops:
                return None
            return l2n(np.mean(np.stack([e for _, _, e in t.recent]), axis=0))

        for tl in tracklets:
            fa = shown_now(tl)
            if fa is None:
                continue
            for other_tid, n in tl.together.items():
                if n < self.cfg.selfcal_together_frames:
                    continue
                pair = (tl.camera_id, min(tl.track_id, other_tid), max(tl.track_id, other_tid))
                if pair in self._neg_pairs:
                    continue
                other = self._tracklets.get((tl.camera_id, other_tid))
                fb = shown_now(other) if other is not None else None
                if fb is None:
                    continue
                if len(self._neg_pairs) > 200_000:  # bounded memory; a repeat sample is harmless
                    self._neg_pairs.clear()
                self._neg_pairs.add(pair)
                self._neg.setdefault(tl.camera_id, deque(maxlen=4000)).append(float(fa @ fb))

    def selfcal_info(self) -> Dict[str, Dict[str, object]]:
        """Per-camera self-calibration state for the status API."""
        out = {}
        for cam, neg in self._neg.items():
            out[str(cam)] = {"pairs": len(neg), "active": len(neg) >= self.cfg.selfcal_min_pairs,
                             "q99": round(float(np.quantile(np.fromiter(neg, np.float32), 0.99)), 4) if neg else None,
                             "threshold": round(self.camera_threshold(cam), 4)}
        return out

    def __init__(self, cfg: Optional[CoordinatorConfig] = None, topology: Optional[Topology] = None):
        self.cfg = cfg or CoordinatorConfig()
        self.gallery = IdentityGallery(max_identities=self.cfg.max_identities, max_views=self.cfg.max_views)
        self.topology = topology or Topology(
            default_max_transit_s=self.cfg.default_max_transit_s, reentry_max_s=self.cfg.reentry_max_s
        )
        self._calib: Dict[int, np.ndarray] = {}
        self._tracklets: Dict[Tuple[int, int], Tracklet] = {}
        self._last_embed_ts: Dict[Tuple[int, int], float] = {}
        self._pending_vectors: List[Dict[str, object]] = []
        self._dirty_identities: set[str] = set()
        self._expected: List[Dict[str, object]] = []
        self._neg: Dict[int, Deque[float]] = {}            # camera -> similarities of co-visible track pairs
        self._neg_pairs: set[Tuple[int, int, int]] = set()  # (camera, track a, track b) already sampled
        self._cannot: Dict[str, set[str]] = {}             # identity -> identities seen beside it on one camera
        self._cannot_log: List[Tuple[float, int, int, str, str]] = []  # (ts, camera, track, its identity, the other)
        self._last_review_ts = -1e18
        self._lock = threading.RLock()
        self.stats = {"assigned_existing": 0, "created": 0, "fused": 0, "views_added": 0, "updates_rejected": 0,
                      "handoffs": 0, "switches": 0, "merged": 0}

    # ── configuration ──────────────────────────────────────────────
    def set_topology(self, links: Sequence[CameraLink]) -> None:
        with self._lock:
            self.topology = Topology(links, self.cfg.default_max_transit_s, self.cfg.reentry_max_s)
        logger.info(f"Re-ID topology: {len(links)} link(s)" if links else "Re-ID topology: none configured (default gating)")

    def set_calibration(self, camera_id: int, homography: Optional[Sequence[Sequence[float]]]) -> None:
        with self._lock:
            if homography is None:
                self._calib.pop(int(camera_id), None)
                return
            H = np.asarray(homography, np.float64).reshape(3, 3)
            if not np.isfinite(H).all() or abs(np.linalg.det(H)) < 1e-12:
                raise ValueError("homography must be a finite, invertible 3x3 matrix")
            self._calib[int(camera_id)] = H

    def calibrated_cameras(self) -> List[int]:
        with self._lock:
            return sorted(self._calib)

    # ── warm start ─────────────────────────────────────────────────
    def warm(self, rows: Sequence[Dict[str, object]]) -> Dict[str, int]:
        """Restore identities from pgvector rows ``{global_id, vector, timestamp, camera_id}``."""
        n_rows = 0
        with self._lock:
            by_gid: Dict[str, List[Dict[str, object]]] = {}
            for r in rows or []:
                gid, vec = r.get("global_id"), r.get("vector")
                if not gid or vec is None:
                    continue
                v = np.asarray(vec, np.float32).reshape(-1)
                if v.shape[0] != EMBEDDING_DIM or not np.isfinite(v).all():
                    continue
                by_gid.setdefault(str(gid), []).append({**r, "vector": l2n(v)})
            for gid, items in by_gid.items():
                items.sort(key=lambda r: float(r.get("timestamp") or 0.0))
                ident = self.gallery.get(gid)
                last = items[-1]
                ts_last = float(last.get("timestamp") or 0.0)
                cam = last.get("camera_id")
                if ident is None:
                    ident = self.gallery.create(
                        items[0]["vector"], float(items[0].get("timestamp") or 0.0),
                        int(cam) if cam is not None else None, gid=gid,
                    )
                    ident.restored = True
                for r in items[1:]:
                    ident.add_view(r["vector"], self.gallery.max_views)
                ident.touch(ts_last, int(cam) if cam is not None else None)
                n_rows += len(items)
            self.gallery.seed_counter(by_gid.keys())
            self.gallery.evict()
            return {"rows": n_rows, "identities": len(by_gid), "counter": self.gallery.counter}

    def seed_counter(self, gids: Iterable[str]) -> None:
        with self._lock:
            self.gallery.seed_counter(gids)

    # ── per frame ──────────────────────────────────────────────────
    def wants_embedding(self, camera_id: int, track_id: int, ts: float) -> bool:
        """Should a quality crop of this track be embedded now?"""
        key = (int(camera_id), int(track_id))
        with self._lock:
            tl = self._tracklets.get(key)
            if tl is None or tl.n_crops < self.cfg.top_k or tl.suspect:
                return True
            return ts - self._last_embed_ts.get(key, -1e9) >= self.cfg.refresh_every_s

    def observe(
        self,
        camera_id: int,
        ts: float,
        tracks: Sequence[Tuple[int, List[float], float, Tuple[float, float]]],
        embeddings: Dict[int, Tuple[float, np.ndarray]],
    ) -> None:
        """Record this frame's confirmed tracks ``(track_id, bbox_xywh, conf, foot_xy)`` and new embeddings."""
        cam = int(camera_id)
        with self._lock:
            H = self._calib.get(cam)
            if len(tracks) > 1:
                ids = [int(t[0]) for t in tracks]
                xyxy = np.array([[b[0], b[1], b[0] + b[2], b[1] + b[3]] for _, b, _, _ in tracks], np.float32)
                apart = box_iou_matrix(xyxy, xyxy) < self.cfg.together_max_iou
                for a, tid in enumerate(ids):
                    tl0 = self._tracklets.get((cam, tid))
                    if tl0 is None:
                        continue
                    for b, other in enumerate(ids):
                        if other == tid or not apart[a, b]:
                            continue
                        n = tl0.together[other] = tl0.together.get(other, 0) + 1
                        if n >= self.cfg.selfcal_together_frames and tl0.global_id and not tl0.suspect:
                            tl1 = self._tracklets.get((cam, other))
                            if tl1 is not None and tl1.global_id and tl1.global_id != tl0.global_id and not tl1.suspect:
                                if tl1.global_id not in self._cannot.setdefault(tl0.global_id, set()):
                                    self._cannot_log.append((ts, cam, tid, tl0.global_id, tl1.global_id))
                                    self._cannot_log.append((ts, cam, other, tl1.global_id, tl0.global_id))
                                    if len(self._cannot_log) > 20_000:
                                        del self._cannot_log[:10_000]
                                self._cannot[tl0.global_id].add(tl1.global_id)
                                self._cannot.setdefault(tl1.global_id, set()).add(tl0.global_id)
            for tid, bbox, conf, foot in tracks:
                key = (cam, int(tid))
                tl = self._tracklets.get(key)
                if tl is None:
                    tl = Tracklet(cam, int(tid), first_ts=ts, last_ts=ts, top_k=self.cfg.top_k)
                    self._tracklets[key] = tl
                tl.last_ts = ts
                tl.last_bbox = list(bbox)
                tl.last_confidence = float(conf)
                if H is not None:
                    fp = floor_point(H, foot)
                    if fp is not None:
                        tl.floor.append((ts, fp[0], fp[1]))
                emb = embeddings.get(int(tid))
                if emb is not None:
                    tl.add_crop(emb[0], emb[1], ts)
                    self._last_embed_ts[key] = ts
                if tl.global_id:
                    ident = self.gallery.get(tl.global_id)
                    if ident is not None:
                        ident.touch(ts, cam, tl.last_bbox)
                        if tl.floor:
                            ident.last_foot_xy = (tl.floor[-1][1], tl.floor[-1][2])

    def add_embeddings(self, camera_id: int, ts: float, embeddings: Dict[int, Tuple[float, np.ndarray]]) -> int:
        """Attach crops embedded off the frame loop (taken at ``ts``). Tracks that ended meanwhile are skipped."""
        cam, n = int(camera_id), 0
        with self._lock:
            for tid, (score, feat) in embeddings.items():
                key = (cam, int(tid))
                tl = self._tracklets.get(key)
                if tl is None:
                    continue
                tl.add_crop(score, feat, ts)
                self._last_embed_ts[key] = ts
                n += 1
        return n

    def _ready(self, tl: Tracklet, ts: float, force: bool = False) -> bool:
        if tl.global_id is not None or tl.n_crops == 0:
            return False
        if tl.superseded and tl.last_ts <= tl.superseded_ts:
            return False  # an unseen fragment whose identity moved on: nothing to name until it reappears
        if tl.n_crops >= self.cfg.top_k:
            return True
        first = tl.first_crop_ts if tl.first_crop_ts is not None else ts
        if tl.n_crops >= self.cfg.min_crops and (force or ts - first >= self.cfg.max_wait_s):
            return True
        return False

    def _active_gids(self) -> Dict[str, Tracklet]:
        return {tl.global_id: tl for tl in self._tracklets.values() if tl.global_id}

    def _owners(self) -> Dict[str, List[Tracklet]]:
        """Every live tracklet of each identity (overlapping cameras: one per camera)."""
        out: Dict[str, List[Tracklet]] = {}
        for tl in self._tracklets.values():
            if tl.global_id:
                out.setdefault(tl.global_id, []).append(tl)
        return out

    def _visible_conflict(self, owners: Sequence[Tracklet], tl: Tracklet, since: float) -> Optional[bool]:
        """Can ``tl`` be the person these tracklets show? None = none of them is visible since ``since``.

        Visible on the same camera -> False (two boxes, two people). Visible on other cameras only ->
        True if every such camera may overlap ``tl``'s.
        """
        seen = [o for o in owners if o is not tl and o.last_ts >= since]
        if not seen:
            return None
        return all(o.camera_id != tl.camera_id and self.topology.overlapping(o.camera_id, tl.camera_id) for o in seen)

    def _fusion_partner(self, tl: Tracklet, active: Dict[str, Tracklet], feat: np.ndarray) -> Optional[Tuple[str, float]]:
        """An assigned track on another calibrated camera that has stood where ``tl`` stands for ``fusion_min_s``."""
        if tl.camera_id not in self._calib or len(tl.floor) < 2:
            return None
        best: Optional[Tuple[str, float]] = None
        for gid, other in active.items():
            if other.camera_id == tl.camera_id or other.camera_id not in self._calib or not other.floor:
                continue
            if self.topology.configured and not self.topology.overlapping(tl.camera_id, other.camera_id):
                continue
            o_ts = np.array([p[0] for p in other.floor])
            close_since = None
            ok = True
            for ts, x, y in reversed(tl.floor):
                j = int(np.argmin(np.abs(o_ts - ts)))
                if abs(o_ts[j] - ts) > 0.5:
                    ok = False
                    break
                _, ox, oy = other.floor[j]
                if np.hypot(ox - x, oy - y) > self.cfg.fusion_distance_m:
                    break
                close_since = ts
            if not ok or close_since is None or tl.floor[-1][0] - close_since < self.cfg.fusion_min_s:
                continue
            ident = self.gallery.get(gid)
            if ident is None:
                continue
            sim = ident.similarity(feat)
            if sim >= self.cfg.fusion_min_sim and (best is None or sim > best[1]):
                best = (gid, sim)
        return best

    def step(self, ts: float, force_keys: Iterable[Tuple[int, int]] = ()) -> List[Dict[str, object]]:
        """Assign global IDs to every ready tracklet. Returns assignment events."""
        forced = set(force_keys)
        events: List[Dict[str, object]] = []
        with self._lock:
            if (self.cfg.reverify or self.cfg.merge) and ts - self._last_review_ts >= self.cfg.review_every_s:
                self._last_review_ts = ts
                events += self._review(ts)
            pending = [tl for key, tl in self._tracklets.items() if self._ready(tl, ts, force=key in forced)]
            if self.cfg.selfcal and pending:
                self._sample_negatives(pending)
            if not pending:
                return events
            active = self._active_gids()

            # 1. Fusion with a co-located track on an overlapping, calibrated camera.
            rest: List[Tracklet] = []
            for tl in pending:
                feat = tl.feature()
                partner = self._fusion_partner(tl, active, feat) if self._calib else None
                if partner is not None:
                    gid, sim = partner
                    events.append(self._assign(tl, gid, sim, ts, "fusion"))
                    self.stats["fused"] += 1
                else:
                    rest.append(tl)
            if not rest:
                return events

            # 2. Hungarian against identities not visible right now (+ overlapping visible ones).
            #    An identity whose live tracklet went unseen before this tracklet appeared is a
            #    candidate too: that is a local track fragment (occlusion, ByteTrack re-init).
            feats = np.stack([tl.feature() for tl in rest])
            owners = self._owners()
            cand: List[str] = [ident.global_id for ident in self.gallery.identities()]
            cost = np.full((len(rest), max(1, len(cand))), INFEASIBLE, np.float64)
            sims = np.full(cost.shape, -1.0, np.float32)
            if cand:
                sims = self.gallery.similarity_matrix(feats, cand)
                for j, gid in enumerate(cand):
                    ident = self.gallery.get(gid)
                    for i, tl in enumerate(rest):
                        if sims[i, j] < self.match_threshold(ident, tl.camera_id):
                            continue
                        # Simultaneously visible: only on cameras that may overlap, never on the same camera.
                        visible = self._visible_conflict(owners.get(gid, ()), tl, tl.first_ts)
                        if visible is False:
                            continue
                        if visible is None:
                            dt = tl.first_ts - ident.last_seen
                            if not self.topology.allowed(ident.last_camera_id, tl.camera_id, dt):
                                continue
                        cost[i, j] = 1.0 - float(sims[i, j])
                        if self._is_expected(gid, tl.camera_id, tl.first_ts):
                            cost[i, j] -= self.cfg.handoff_bonus
            matched: Dict[int, Tuple[str, float]] = {}
            if cand and linear_sum_assignment is not None:
                rows, cols = linear_sum_assignment(cost)
                for i, j in zip(rows, cols):
                    if cost[i, j] < INFEASIBLE:
                        matched[int(i)] = (cand[int(j)], float(sims[i, j]))
            for i, tl in enumerate(rest):
                if i in matched:
                    gid, sim = matched[i]
                    for owner in owners.get(gid, ()):
                        if owner.camera_id == tl.camera_id and owner.last_ts < tl.first_ts:
                            owner.global_id, owner.superseded = None, True  # local track fragment
                            owner.superseded_ts = owner.last_ts
                    handoff = self._is_expected(gid, tl.camera_id, tl.first_ts)
                    events.append(self._assign(tl, gid, sim, ts, "handoff" if handoff else "match"))
                    self.stats["assigned_existing"] += 1
                    if handoff:
                        self.stats["handoffs"] += 1
                else:
                    ident = self.gallery.create(feats[i], tl.first_ts, tl.camera_id, tl.last_bbox)
                    self.gallery.evict(protected=self._active_gids().keys())
                    tl.created_identity = True
                    self._queue_vector(tl, ident.global_id, feats[i], ts)
                    events.append(self._assign(tl, ident.global_id, None, ts, "new"))
                    self.stats["created"] += 1
        return events

    # ── reviews of live tracklets ──────────────────────────────────
    def _review(self, ts: float) -> List[Dict[str, object]]:
        events: List[Dict[str, object]] = []
        if self.cfg.reverify:
            events += self._reverify(ts)
        if self.cfg.merge:
            for tl in [t for t in self._tracklets.values() if t.global_id and not t.suspect and t.n_crops >= self.cfg.top_k]:
                if tl.global_id:  # an earlier merge in this loop may have relabelled it
                    events += self._try_merge(tl, ts)
        return events

    def _reverify(self, ts: float) -> List[Dict[str, object]]:
        """Move tracklets whose recent crops show another known person (local tracker swapped two people).

        A tracklet is doubted when its recent crops are no match for its identity (below the match gate),
        or are a strong match (update gate) for another identity while only an ordinary match for its own.
        """
        live = [(tl, tl.recent_feature()) for tl in self._tracklets.values() if tl.global_id]
        live = [(tl, r) for tl, r in live if r is not None and self.gallery.get(tl.global_id) is not None]
        if not live or linear_sum_assignment is None:
            return []
        gids = [i.global_id for i in self.gallery.identities()]
        col = {g: j for j, g in enumerate(gids)}
        sims_all = self.gallery.similarity_matrix(np.stack([r for _, r in live]), gids)
        suspects: List[Tuple[Tracklet, np.ndarray, float, bool]] = []  # (tracklet, sims row, s_cur, weak)
        for (tl, _), row in zip(live, sims_all):
            own = self.gallery.get(tl.global_id)
            s_cur = float(row[col[tl.global_id]])
            weak = s_cur < self.match_threshold(own, tl.camera_id)
            rival = s_cur < self._merge_gate(own, tl.camera_id) and any(
                g != tl.global_id and row[j] > s_cur and row[j] >= self._merge_gate(self.gallery.get(g), tl.camera_id)
                for j, g in enumerate(gids))
            tl.suspect = weak or rival
            if tl.suspect:
                suspects.append((tl, row, s_cur, weak))
            else:
                tl.vote = None
                tl.ok_since = tl.recent[0][0]
        if not suspects:
            return []
        owners = self._owners()
        doubted = {id(tl) for tl, _, _, _ in suspects}
        sims = np.stack([row for _, row, _, _ in suspects])
        cost = np.full(sims.shape, INFEASIBLE, np.float64)
        for i, (tl, _, s_cur, weak) in enumerate(suspects):
            cost[i, col[tl.global_id]] = 1.0 - s_cur  # staying is always possible
            for j, gid in enumerate(gids):
                if gid == tl.global_id or sims[i, j] <= s_cur:
                    continue
                ident = self.gallery.get(gid)
                need = self.match_threshold(ident, tl.camera_id) if weak else self._merge_gate(ident, tl.camera_id)
                if sims[i, j] < need:
                    continue
                # A person tracked on this camera by an undoubted tracklet is not the one in this box.
                others = [o for o in owners.get(gid, ()) if not (o.camera_id == tl.camera_id and id(o) in doubted)]
                visible = self._visible_conflict(others, tl, tl.recent[0][0])
                if visible is False:
                    continue
                if visible is None and not owners.get(gid) and not self.topology.allowed(
                        ident.last_camera_id, tl.camera_id, max(0.0, ts - ident.last_seen)):
                    continue
                cost[i, j] = 1.0 - float(sims[i, j])
        rows, cols = linear_sum_assignment(cost)
        moves: Dict[int, Tuple[Tracklet, str, float]] = {}
        for i, j in zip(rows, cols):
            tl = suspects[int(i)][0]
            target = gids[int(j)]
            window_end = tl.recent[-1][0]
            if cost[i, j] >= INFEASIBLE or target == tl.global_id:
                tl.vote = None
                continue
            # Same verdict from two windows that share no crop.
            if tl.vote is not None and tl.vote[0] == target and tl.recent[0][0] > tl.vote[1]:
                moves[id(tl)] = (tl, target, float(sims[i, j]))
            elif tl.vote is None or tl.vote[0] != target:
                tl.vote = (target, window_end)
        # A target tracked on the same camera must be leaving its tracklet in this same round.
        changed = True
        while changed:
            changed = False
            for key, (tl, target, _) in list(moves.items()):
                if any(o.camera_id == tl.camera_id and o is not tl and id(o) not in moves for o in owners.get(target, ())):
                    del moves[key]
                    changed = True
        events = []
        for tl, target, sim in moves.values():
            previous = tl.global_id
            self._forget_links(tl, previous)
            tl.crops = [(score, emb) for _, score, emb in tl.recent]  # only crops of the person it shows now
            for other in self._tracklets.values():
                if other.camera_id == tl.camera_id:
                    other.together.pop(tl.track_id, None)
            tl.together.clear()
            tl.suspect, tl.vote, tl.created_identity = False, None, False
            ev = self._assign(tl, target, sim, ts, "switch")
            ev["previous_global_id"] = previous
            events.append(ev)
            self.stats["switches"] += 1
        return events

    def _forget_links(self, tl: Tracklet, gid: str) -> None:
        """Drop the side-by-side records ``tl`` made for ``gid`` after it was last verified: by then it showed someone else."""
        keep = []
        for ts, cam, tid, g1, g2 in self._cannot_log:
            if cam == tl.camera_id and tid == tl.track_id and g1 == gid and ts >= tl.ok_since:
                self._cannot.get(g1, set()).discard(g2)
                self._cannot.get(g2, set()).discard(g1)
            else:
                keep.append((ts, cam, tid, g1, g2))
        self._cannot_log = keep

    def _merge_gate(self, ident, camera_id: int) -> float:
        """Pooling two identities' views needs the same bar as adding a view (t_update), never less than the match gate."""
        return max(self.cfg.t_update, self.match_threshold(ident, camera_id))

    def _try_merge(self, tl: Tracklet, ts: float) -> List[Dict[str, object]]:
        """Merge ``tl``'s identity with another identity its feature also matches (one person, two IDs)."""
        gid = tl.global_id
        mine = self.gallery.get(gid)
        feat = tl.feature()
        if mine is None or feat is None:
            return []
        blocked = self._cannot.get(gid, ())
        owners = self._owners()
        mine_live = owners.get(gid, [])
        best: Optional[Tuple[str, float]] = None
        for ident in self.gallery.identities():
            other = ident.global_id
            if other == gid or other in blocked or not ident.views:
                continue
            theirs_live = owners.get(other, [])
            if theirs_live:
                # Both tracked right now: one person only if no camera shows both and the cameras may overlap.
                if any(a.camera_id == b.camera_id or not self.topology.overlapping(a.camera_id, b.camera_id)
                       for a in mine_live for b in theirs_live):
                    continue
            else:
                dt = tl.first_ts - ident.last_seen
                if dt < 0:  # seen while this tracklet was already alive
                    if ident.last_camera_id is None or not self.topology.overlapping(ident.last_camera_id, tl.camera_id):
                        continue
                elif not self.topology.allowed(ident.last_camera_id, tl.camera_id, dt):
                    continue
            sim = ident.similarity(feat)
            if sim >= self._merge_gate(ident, tl.camera_id) and (best is None or sim > best[1]):
                best = (other, sim)
        if best is None:
            return []
        other, sim = best
        theirs = self.gallery.get(other)
        keep, drop = (mine, theirs) if mine.first_seen <= theirs.first_seen else (theirs, mine)
        return [self._merge(keep, drop, tl, sim, ts)]

    def _merge(self, keep, drop, tl: Tracklet, sim: float, ts: float) -> Dict[str, object]:
        for v in drop.views:
            keep.add_view(v, self.gallery.max_views)
        keep.first_seen = min(keep.first_seen, drop.first_seen)
        for c in drop.cameras:
            if c not in keep.cameras:
                keep.cameras.append(c)
        if drop.last_seen > keep.last_seen:
            keep.last_seen, keep.last_camera_id, keep.last_bbox = drop.last_seen, drop.last_camera_id, drop.last_bbox
        keep.n_updates += drop.n_updates + 1
        a, b = keep.global_id, drop.global_id
        links = (self._cannot.pop(b, set()) | self._cannot.get(a, set())) - {a, b}
        if links:
            self._cannot[a] = links
        for g, s in self._cannot.items():
            if b in s:
                s.discard(b)
                if g != a:
                    s.add(a)
        self._cannot_log = [(t, c, k, a if g1 == b else g1, a if g2 == b else g2) for t, c, k, g1, g2 in self._cannot_log]
        moved = []
        for other in self._tracklets.values():
            if other.global_id == b:
                other.global_id = a
                moved.append({"camera_id": other.camera_id, "track_id": other.track_id})
        for e in self._expected:
            if e["global_id"] == b:
                e["global_id"] = a
        for v in self._pending_vectors:
            if v["global_id"] == b:
                v["global_id"] = a
        self.gallery.remove(b)
        self._dirty_identities.discard(b)
        self._dirty_identities.add(a)
        self.stats["merged"] += 1
        return {
            "type": "reid_merged", "global_id": a, "from_global_id": b, "camera_id": tl.camera_id,
            "track_id": tl.track_id, "similarity": round(float(sim), 4), "tracks": moved, "ts": ts,
        }

    def _is_expected(self, gid: str, camera_id: int, ts: float) -> bool:
        return any(
            e["global_id"] == gid and e["to_camera"] == camera_id and e["earliest"] <= ts <= e["latest"]
            for e in self._expected
        )

    def _assign(self, tl: Tracklet, gid: str, sim: Optional[float], ts: float, reason: str) -> Dict[str, object]:
        tl.global_id = gid
        tl.similarity = sim
        tl.assigned_ts = ts
        tl.match_reason = reason
        ident = self.gallery.get(gid)
        if ident is not None:
            ident.touch(ts, tl.camera_id, tl.last_bbox)
        self._expected = [e for e in self._expected if e["global_id"] != gid]
        self._dirty_identities.add(gid)
        return {
            "type": "reid_assigned",
            "camera_id": tl.camera_id,
            "track_id": tl.track_id,
            "global_id": gid,
            "similarity": None if sim is None else round(float(sim), 4),
            "reason": reason,
            "crops": tl.n_crops,
            "ts": ts,
        }

    def _queue_vector(self, tl: Tracklet, gid: str, vec: np.ndarray, ts: float) -> None:
        self._pending_vectors.append({
            "camera_id": tl.camera_id,
            "track_id": tl.track_id,
            "global_id": gid,
            "embedding": [float(x) for x in vec],
            "confidence": float(tl.last_confidence),
            "timestamp": float(ts),
        })
        self._dirty_identities.add(gid)

    def on_track_lost(self, camera_id: int, track_id: int, ts: float) -> List[Dict[str, object]]:
        """Finalise a tracklet: last-chance assignment, guarded identity update, handoff expectations."""
        key = (int(camera_id), int(track_id))
        events: List[Dict[str, object]] = []
        with self._lock:
            tl = self._tracklets.get(key)
            if tl is None:
                return events
            if tl.global_id is None and tl.n_crops >= self.cfg.min_crops:
                events += self.step(ts, force_keys=[key])
            if self.cfg.selfcal:
                self._sample_negatives([tl])  # co-visibility counts are complete now
            if self.cfg.merge and tl.global_id and not tl.suspect and tl.n_crops >= self.cfg.top_k:
                events += self._try_merge(tl, ts)
            tl = self._tracklets.pop(key)
            self._last_embed_ts.pop(key, None)
            gid = tl.global_id
            ident = self.gallery.get(gid) if gid else None
            if ident is not None:
                feat = tl.feature()
                if feat is not None and not (tl.created_identity and tl.n_crops <= 1) and not tl.suspect:
                    sim = ident.similarity(feat)
                    if sim >= self.cfg.t_update:
                        if ident.add_view(feat, self.gallery.max_views):
                            ident.n_updates += 1
                            self.stats["views_added"] += 1
                            self._queue_vector(tl, gid, feat, ts)
                    else:
                        self.stats["updates_rejected"] += 1
                ident.touch(tl.last_ts, tl.camera_id, tl.last_bbox)
                # Expected arrivals on linked (non-overlapping) cameras: the handoff window.
                for (a, b), lk in self.topology.links.items():
                    if a == tl.camera_id and not lk.overlapping:
                        self._expected.append({
                            "global_id": gid, "from_camera": a, "to_camera": b,
                            "earliest": tl.last_ts + lk.min_s, "latest": tl.last_ts + lk.max_s,
                        })
                events.append({
                    "type": "reid_track_ended", "camera_id": tl.camera_id, "track_id": tl.track_id,
                    "global_id": gid, "ts": ts, "duration_s": round(tl.last_ts - tl.first_ts, 2),
                })
        return events

    def drop_camera(self, camera_id: int, ts: float) -> List[Dict[str, object]]:
        with self._lock:
            keys = [k for k in self._tracklets if k[0] == int(camera_id)]
        events: List[Dict[str, object]] = []
        for k in keys:
            events += self.on_track_lost(k[0], k[1], ts)
        with self._lock:  # track ids restart with the camera: forget its sampled pairs (not its statistics)
            self._neg_pairs = {p for p in self._neg_pairs if p[0] != int(camera_id)}
        return events

    def maintain(self, ts: float) -> None:
        """Expire handoff windows and identities older than every gating window."""
        with self._lock:
            self._expected = [e for e in self._expected if e["latest"] >= ts]
            cutoff = ts - self.topology.max_window_s()
            self.gallery.prune_older_than(cutoff, protected=self._active_gids().keys())

    # ── read side ──────────────────────────────────────────────────
    def global_id(self, camera_id: int, track_id: int) -> Optional[str]:
        tl = self._tracklets.get((int(camera_id), int(track_id)))
        return tl.global_id if tl else None

    def tracklet_info(self, camera_id: int, track_id: int) -> Optional[Dict[str, object]]:
        tl = self._tracklets.get((int(camera_id), int(track_id)))
        if tl is None:
            return None
        return {"global_id": tl.global_id, "similarity": tl.similarity, "reason": tl.match_reason, "crops": tl.n_crops}

    def drain_vectors(self) -> List[Dict[str, object]]:
        with self._lock:
            out, self._pending_vectors = self._pending_vectors, []
            return out

    def drain_dirty_identities(self) -> List[Dict[str, object]]:
        """Identity rows (centroid etc.) changed since the last drain, for the ``reid_identities`` table."""
        with self._lock:
            out = []
            for gid in self._dirty_identities:
                ident = self.gallery.get(gid)
                if ident is None or not ident.views:
                    continue
                out.append({
                    "global_id": gid,
                    "centroid": [float(x) for x in ident.centroid],
                    "n_views": len(ident.views),
                    "first_seen": ident.first_seen,
                    "last_seen": ident.last_seen,
                    "last_camera_id": ident.last_camera_id,
                })
            self._dirty_identities.clear()
            return out

    def active(self) -> List[Dict[str, object]]:
        with self._lock:
            return [
                {
                    "global_id": tl.global_id, "camera_id": tl.camera_id, "track_id": tl.track_id,
                    "similarity": tl.similarity, "reason": tl.match_reason, "last_seen": tl.last_ts,
                    "bbox": tl.last_bbox,
                }
                for tl in self._tracklets.values() if tl.global_id
            ]

    def identity(self, global_id: str) -> Optional[Dict[str, object]]:
        with self._lock:
            ident = self.gallery.get(global_id)
            return ident.summary() if ident is not None else None

    def identities(self, limit: int = 100) -> List[Dict[str, object]]:
        """Most recently seen in-memory identities (summaries, newest first)."""
        with self._lock:
            items = sorted(self.gallery.identities(), key=lambda i: i.last_seen, reverse=True)
            return [{**i.summary(), "last_bbox": i.last_bbox} for i in items[: max(0, int(limit))]]

    def similar_to(self, global_id: str, top_k: int = 10, threshold: float = 0.0) -> Optional[List[Dict[str, object]]]:
        """Identities whose views look like ``global_id``'s centroid; None if it is not in memory."""
        with self._lock:
            ident = self.gallery.get(global_id)
            q = ident.centroid if ident is not None else None
            if q is None:
                return None
            out = []
            for hit in self.gallery.search(q, top_k=top_k, threshold=threshold, exclude=(global_id,)):
                other = self.gallery.get(str(hit["id"]))
                if other is not None:
                    out.append({**other.summary(), "last_bbox": other.last_bbox, "similarity": hit["similarity"]})
            return out

    def expected_arrivals(self) -> List[Dict[str, object]]:
        with self._lock:
            return [dict(e) for e in self._expected]

    def snapshot(self) -> Dict[str, object]:
        with self._lock:
            n_pending = sum(1 for tl in self._tracklets.values() if tl.global_id is None)
            return {
                **self.gallery.stats(),
                "tracklets": len(self._tracklets),
                "tracklets_pending": n_pending,
                "t_match": self.cfg.t_match,
                "t_match_cross": self.cfg.t_match_cross,
                "selfcal": self.selfcal_info() if self.cfg.selfcal else "off",
                "t_update": self.cfg.t_update,
                "topology_links": len(self.topology.links),
                "calibrated_cameras": sorted(self._calib),
                "fusion": "on" if len(self._calib) >= 2 else "off (needs 2+ calibrated cameras)",
                "expected_arrivals": len(self._expected),
                **self.stats,
            }
