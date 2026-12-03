"""
OmniTrack AI - record the full jury demo (REST setup + real UI driven by Playwright).

What it does
------------
1. Sets the demo up through the real REST API (idempotent: cameras and zones are matched by name
   and reused):
     - Real footage only. Two overlapping cameras of the EPFL multi-camera 'laboratory' (4 people),
       linked in the Re-ID camera topology as an overlapping pair (python eval/fetch_datasets.py epfl).
     - Real store CCTV: store/queue-1 (checkout), real_store/grocery_aisle_shelves,
       real_store/store_entrance_doors (UCF-Crime store cameras, python eval/fetch_datasets.py ucf_store)
       and store/fire-room, with queue/counter/shelf/crowd zones and an entry line.
   Feeds run in phases so that no more than 4 cameras stream at once (GPU limit):
     phase A: 2 room cameras -> phase B: queue + shelf + entrance -> + fire = 4.
2. Drives the real frontend in Microsoft Edge (Playwright, 1600x900, video recorded) through the
   Phase 6 demo script of docs/REMEDIATION_PLAN.md: live view, cross-camera Re-ID, person search,
   zones (dwell, queue length), footfall, fire alarm raised and cleared, video synopsis,
   Evaluation page, audit-chain verification.
3. Writes backend/storage/demo_recording/<timestamp>/:
     omnitrack_demo.webm, screenshots/NN_<scene-id>[-tag].png, scenes.json, run.json.
   Every value under "numbers" in scenes.json is text read from the page DOM, exactly as shown.
   Nothing is computed, injected or invented; a scene without data logs a warning, still takes its
   screenshot and the run continues.

Run (from backend/, with the backend on :8000 and `npm run dev` on :5173):
    $env:OMNITRACK_DEMO_USER = "<admin user>"
    $env:OMNITRACK_DEMO_PASSWORD = "<password>"      # never printed or logged
    .venv\\Scripts\\python scripts\\record_demo.py --api http://localhost:8000 --ui http://localhost:5173
Remove everything the script created (cameras, their zones and analytics rows, topology link,
generated synopsis files):
    .venv\\Scripts\\python scripts\\record_demo.py --api http://localhost:8000 --teardown

The account must be an admin (cameras, zones, topology and synopsis generation are admin-only).
Uses the system Edge (channel="msedge"); it never downloads browsers.

Audit tamper scene
------------------
The recorder never modifies the database. It runs "Verify chain" on System -> Activity log and shows
the measured tamper-detection rate on the Evaluation page (eval/audit_chain). To demo tampering live,
the operator can do it by hand, on a throw-away row, and MUST restore it:
    1. In psql:  SELECT id, description FROM audit_logs ORDER BY id DESC LIMIT 1;   (note both values)
    2.           UPDATE audit_logs SET description = description || ' (edited)' WHERE id = <id>;
    3. In the UI: System -> Activity log -> Verify chain  => "Chain broken at entry #<id>".
    4.           UPDATE audit_logs SET description = '<exact original text>' WHERE id = <id>;
    5. Verify chain again => "Chain intact". Do not leave the row edited.
(An edit inside a transaction that is rolled back is invisible to the app, so it cannot be shown.)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

BACKEND = Path(__file__).resolve().parents[1]
OUT_ROOT = BACKEND / "storage" / "demo_recording"
STATE_FILE = OUT_ROOT / "record_demo_state.json"
# Default EXPORT_DIR ("exports", relative to backend/); only used to remove synopses this script made.
SYNOPSIS_DIR = BACKEND / "exports" / "synopsis"

VIEW_W, VIEW_H = 1600, 900
MAX_LIVE_CAMERAS = 4          # GPU limit on the demo PC (RTX 3060 Ti 8 GB)
NAME_PREFIX = "Demo - "

# ─────────────────────────────────────────────────────────────────────────────
# Demo content. Zone points are normalised (0..1) [x, y] of the frame; zones are tested against the
# foot point (bottom centre) of each tracked person. Geometry was picked on sample frames of each
# clip (resolutions from storage/demo_videos/SOURCES.md).
# ─────────────────────────────────────────────────────────────────────────────

CAMERAS: Dict[str, Dict[str, Any]] = {
    # Real footage only. Cross-camera Re-ID: EPFL multi-camera 'laboratory' (real, 4 people, 2 overlapping
    # cameras, 360x288, 25 fps, 2.6 min; no model or threshold was tuned on it - eval/reid_unseen_video.py).
    # Fetch: python eval/fetch_datasets.py epfl
    "cav_corridor": {
        "name": NAME_PREFIX + "Room camera A (EPFL)",
        "source": "epfl/4p-c0.avi",
        "wh": (360, 288), "fps": 25.0, "zone": "room_a", "camera_type": "general",
        "location": "Shared room - view A", "specialists": "", "loop": False,
    },
    "cav_front": {
        "name": NAME_PREFIX + "Room camera B (EPFL)",
        "source": "epfl/4p-c1.avi",
        "wh": (360, 288), "fps": 25.0, "zone": "room_b", "camera_type": "general",
        "location": "Shared room - view B", "specialists": "", "loop": False,
    },
    # Real store CCTV. queue-1 is the owner's clip; real_store/* are UCF-Crime store cameras
    # (python eval/fetch_datasets.py ucf_store), 320x240, 30 fps.
    "queue": {
        "name": NAME_PREFIX + "Checkout (queue-1)",
        "source": "store/queue-1.mp4",
        "wh": (1280, 720), "fps": 15.0, "zone": "checkout", "camera_type": "checkout",
        "location": "Checkout lanes", "specialists": "emotion", "loop": True,
    },
    "shelf": {
        "name": NAME_PREFIX + "Grocery aisle",
        "source": "real_store/grocery_aisle_shelves.mp4",
        "wh": (320, 240), "fps": 30.0, "zone": "shelf", "camera_type": "shelf",
        "location": "Grocery aisle", "specialists": "product", "loop": True,
    },
    "entrance": {
        "name": NAME_PREFIX + "Store entrance",
        "source": "real_store/store_entrance_doors.mp4",
        "wh": (320, 240), "fps": 30.0, "zone": "entrance", "camera_type": "entrance",
        "location": "Front doors", "specialists": "", "loop": True,
    },
    # Loads the models before recording; never shown and has no zones (a shelf walk with no shoppers).
    "warmup": {
        "name": NAME_PREFIX + "Model warm-up",
        "source": "store/product-detection.mp4",
        "wh": (1080, 1920), "fps": 30.0, "zone": "warmup", "camera_type": "general",
        "location": "Warm-up (not shown)", "specialists": "product", "loop": True,
    },
    "fire": {
        "name": NAME_PREFIX + "Fire watch (fire-room)",
        "source": "store/fire-room.mp4",
        "wh": (1280, 720), "fps": 30.0, "zone": "fire_watch", "camera_type": "general",
        "location": "Back room", "specialists": "fire", "loop": True,   # looping replays the clean start, so the alarm can clear
    },
}

ZONES: Dict[str, List[Dict[str, Any]]] = {
    "cav_corridor": [
        {"name": "Room floor (view A)", "zone_type": "crowd", "capacity": 6,
         "points": [[0.0, 0.3], [1.0, 0.3], [1.0, 1.0], [0.0, 1.0]]},
    ],
    "cav_front": [
        {"name": "Room floor (view B)", "zone_type": "crowd", "capacity": 6,
         "points": [[0.0, 0.3], [1.0, 0.3], [1.0, 1.0], [0.0, 1.0]]},
    ],
    "queue": [
        # Bottom lane: customers arrive from the right with carts (queue), pay at the till (counter).
        {"name": "Lane 1 queue", "zone_type": "queue", "lane": "Lane 1",
         "points": [[0.52, 0.84], [0.88, 0.84], [0.88, 1.0], [0.52, 1.0]]},
        {"name": "Lane 1 till", "zone_type": "counter", "lane": "Lane 1",
         "points": [[0.22, 0.84], [0.52, 0.84], [0.52, 1.0], [0.22, 1.0]]},
        {"name": "Snack displays", "zone_type": "shelf",
         "points": [[0.60, 0.22], [0.88, 0.22], [0.92, 0.46], [0.62, 0.46]]},
        {"name": "Checkout area", "zone_type": "crowd", "capacity": 12,
         "points": [[0.10, 0.40], [0.98, 0.40], [0.98, 1.0], [0.10, 1.0]]},
    ],
    "shelf": [
        # Ceiling camera down a grocery aisle (frame has a black border): the aisle floor, split at the middle.
        {"name": "Aisle (left shelves)", "zone_type": "shelf",
         "points": [[0.12, 0.25], [0.40, 0.25], [0.42, 0.95], [0.12, 0.95]]},
        {"name": "Aisle (right shelves)", "zone_type": "shelf",
         "points": [[0.40, 0.25], [0.62, 0.25], [0.66, 0.95], [0.42, 0.95]]},
    ],
    "entrance": [
        # Camera inside the store facing the glass doors; shoppers walk in towards the camera (down the
        # frame), so "inside" is below the line = the positive side of a left-to-right line.
        {"name": "Front door line", "zone_type": "entry_line", "in_sign": 1,
         "points": [[0.15, 0.72], [0.75, 0.72]]},
    ],
    "fire": [],
    "warmup": [],
}

# The two room cameras overlap in space and time.
TOPOLOGY_LINK = {"a": "cav_corridor", "b": "cav_front", "min_s": 0.0, "max_s": 30.0, "overlapping": True}

PHASE_REID = ["cav_corridor", "cav_front"]
PHASE_STORE = ["queue", "shelf", "entrance"]
PHASE_FIRE = ["fire"]
WARMUP_CAMERA = "warmup"  # no people and no fire in this clip: loads the models without side effects

# ─────────────────────────────────────────────────────────────────────────────
# Logging (secrets are redacted from everything printed)
# ─────────────────────────────────────────────────────────────────────────────

_SECRETS: List[str] = []


def redact(text: Any) -> str:
    s = str(text)
    for secret in _SECRETS:
        if secret and len(secret) >= 4:
            s = s.replace(secret, "***")
    s = re.sub(r"(token=)[A-Za-z0-9._\-]+", r"\1***", s)
    s = re.sub(r"(Bearer )[A-Za-z0-9._\-]+", r"\1***", s)
    return s


# While the browser records, waits must pump Playwright's event loop (page.wait_for_timeout), or the
# screencast fallback stops receiving frames; record() swaps this in.
_sleep: Callable[[float], None] = time.sleep


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {redact(msg)}", flush=True)


def warn(msg: str) -> None:
    log(f"WARNING: {msg}")


# ─────────────────────────────────────────────────────────────────────────────
# REST client
# ─────────────────────────────────────────────────────────────────────────────


class ApiError(RuntimeError):
    pass


def _detail(r: requests.Response) -> str:
    try:
        d = r.json().get("detail")
    except Exception:
        return ""
    if isinstance(d, list):
        d = "; ".join(str(x.get("msg", x)) for x in d)
    return redact(d)[:300] if d else ""


class Api:
    def __init__(self, base: str, user: str, password: str):
        self.base = base.rstrip("/")
        self.s = requests.Session()
        self._user, self._pw = user, password
        self._refresh: Optional[str] = None

    def _set_tokens(self, data: Dict[str, Any]) -> None:
        access, refresh = data.get("access_token"), data.get("refresh_token")
        if not access:
            raise ApiError("login response has no access token")
        _SECRETS.extend([access, refresh or ""])
        self.s.headers["Authorization"] = f"Bearer {access}"
        self._refresh = refresh

    def login(self) -> None:
        r = self.s.post(f"{self.base}/api/auth/login", json={"username": self._user, "password": self._pw}, timeout=20)
        if r.status_code != 200:
            raise ApiError(f"API login failed: HTTP {r.status_code} {_detail(r)}")
        self._set_tokens(r.json())

    def logout(self) -> None:
        try:
            self.s.post(f"{self.base}/api/auth/logout", json={"refresh_token": self._refresh, "all_sessions": False}, timeout=10)
        except requests.RequestException:
            pass

    def _renew(self) -> None:
        if self._refresh:
            r = self.s.post(f"{self.base}/api/auth/refresh", json={"refresh_token": self._refresh}, timeout=20)
            if r.status_code == 200:
                self._set_tokens(r.json())
                return
        self.login()

    def req(self, method: str, path: str, *, ok=(200, 201, 202, 204), timeout: float = 30, **kw) -> Any:
        url = self.base + path
        r = None
        for attempt in range(3):
            r = self.s.request(method, url, timeout=timeout, **kw)
            if r.status_code == 401 and attempt == 0:
                self._renew()
                continue
            if r.status_code == 429 and attempt < 2:
                wait = min(30.0, float(r.headers.get("Retry-After", "5") or 5))
                warn(f"rate limited on {path}; waiting {wait:.0f} s")
                _sleep(wait)
                continue
            break
        assert r is not None
        if r.status_code not in ok:
            raise ApiError(f"{method} {path}: HTTP {r.status_code} {_detail(r)}")
        if r.status_code == 204 or not r.content:
            return None
        try:
            return r.json()
        except ValueError:
            return r.text

    def get(self, path: str, **kw) -> Any:
        return self.req("GET", path, **kw)

    def post(self, path: str, **kw) -> Any:
        return self.req("POST", path, **kw)

    def put(self, path: str, **kw) -> Any:
        return self.req("PUT", path, **kw)

    def delete(self, path: str, **kw) -> Any:
        return self.req("DELETE", path, **kw)


def poll(fn: Callable[[], Any], timeout_s: float, interval_s: float = 3.0, what: str = "condition") -> Any:
    """Call fn until it returns a truthy value or the timeout passes (then return the last value)."""
    deadline = time.monotonic() + timeout_s
    last = None
    while True:
        try:
            last = fn()
        except (ApiError, requests.RequestException) as e:
            warn(f"while waiting for {what}: {e}")
            last = None
        if last:
            return last
        if time.monotonic() >= deadline:
            warn(f"timed out after {timeout_s:.0f} s waiting for {what}")
            return last
        _sleep(interval_s)


# ─────────────────────────────────────────────────────────────────────────────
# State (for idempotent re-runs and --teardown)
# ─────────────────────────────────────────────────────────────────────────────


def load_state() -> Dict[str, Any]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"cameras": {}, "zones": {}, "topology_added": False, "synopses": []}


def save_state(state: Dict[str, Any]) -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# Setup through the API
# ─────────────────────────────────────────────────────────────────────────────


def _same_points(a: List[List[float]], b: List[List[float]]) -> bool:
    return len(a) == len(b) and all(abs(p[0] - q[0]) < 1e-4 and abs(p[1] - q[1]) < 1e-4 for p, q in zip(a, b))


def ensure_cameras(api: Api, state: Dict[str, Any]) -> Dict[str, int]:
    existing = {c["name"]: c for c in (api.get("/api/cameras/") or [])}
    ids: Dict[str, int] = {}
    # Cameras carrying one of this script's exact names are treated as owned by it (reused on re-runs,
    # deleted by --teardown).
    for key, spec in CAMERAS.items():
        cam = existing.get(spec["name"])
        if cam:
            cid, created = int(cam["id"]), True
            log(f"camera reused: {spec['name']} (id {cid})")
        else:
            w, h = spec["wh"]
            cam = api.post("/api/cameras/", json={
                "name": spec["name"], "stream_url": spec["source"], "location": spec["location"],
                "zone": spec["zone"], "resolution_w": w, "resolution_h": h, "fps": spec["fps"],
                "camera_type": spec["camera_type"],
            })
            cid, created = int(cam["id"]), True
            log(f"camera created: {spec['name']} (id {cid})")
        ids[key] = cid
        state["cameras"][key] = {"id": cid, "name": spec["name"], "created": created}
        save_state(state)
    return ids


def ensure_zones(api: Api, state: Dict[str, Any], ids: Dict[str, int]) -> None:
    for key, specs in ZONES.items():
        cid = ids[key]
        have = {z["name"]: z for z in (api.get("/api/zones", params={"camera_id": cid}) or {}).get("zones", [])}
        recorded = state["zones"].setdefault(key, {})
        for spec in specs:
            body = {"camera_id": cid, "name": spec["name"], "zone_type": spec["zone_type"], "points": spec["points"]}
            for opt in ("capacity", "lane", "in_sign"):
                if spec.get(opt) is not None:
                    body[opt] = spec[opt]
            z = have.get(spec["name"])
            if z is None:
                z = api.post("/api/zones", json=body)
                recorded[spec["name"]] = {"id": z["id"], "created": True}
                log(f"zone created: {spec['name']} on camera {cid} ({spec['zone_type']})")
            else:
                changed = (z.get("zone_type") != spec["zone_type"] or not _same_points(z.get("points") or [], spec["points"])
                           or (spec.get("lane") and z.get("lane") != spec["lane"])
                           or (spec.get("capacity") and z.get("capacity") != spec["capacity"]))
                if changed:
                    upd = {k: v for k, v in body.items() if k != "camera_id"}
                    api.put(f"/api/zones/{z['id']}", json=upd)
                    log(f"zone updated: {spec['name']} on camera {cid}")
                recorded[spec["name"]] = {"id": z["id"], "created": True}
            save_state(state)


def ensure_topology(api: Api, state: Dict[str, Any], ids: Dict[str, int]) -> None:
    a, b = ids[TOPOLOGY_LINK["a"]], ids[TOPOLOGY_LINK["b"]]
    topo = api.get("/api/reid/topology") or {}
    links = topo.get("links") or []

    def ours(link: Dict[str, Any]) -> bool:
        return {int(link["from"]), int(link["to"])} == {a, b}

    want = {"min_s": TOPOLOGY_LINK["min_s"], "max_s": TOPOLOGY_LINK["max_s"], "overlapping": TOPOLOGY_LINK["overlapping"]}
    present = [lk for lk in links if ours(lk)]
    good = len(present) == 2 and all(
        abs(float(lk["min_s"]) - want["min_s"]) < 1e-6 and abs(float(lk["max_s"]) - want["max_s"]) < 1e-6
        and bool(lk["overlapping"]) == want["overlapping"] for lk in present)
    if good:
        log(f"topology link cam {a} <-> cam {b} already present")
        return
    keep = [{**lk, "bidirectional": False} for lk in links if not ours(lk)]
    new = keep + [{"from": a, "to": b, **want, "bidirectional": True}]
    res = api.put("/api/reid/topology", json={"links": new})
    state["topology_added"] = True
    save_state(state)
    log(f"topology link cam {a} <-> cam {b} saved (overlapping, {want['min_s']:g}-{want['max_s']:g} s); "
        f"{res.get('directed_links') if isinstance(res, dict) else '?'} directed links active")


# ─────────────────────────────────────────────────────────────────────────────
# Feeds
# ─────────────────────────────────────────────────────────────────────────────


def detection_status(api: Api) -> Dict[str, Any]:
    return api.get("/api/detection/status") or {}


def active_ids(api: Api) -> List[int]:
    return [int(x) for x in (detection_status(api).get("active_cameras") or [])]


def start_feeds(api: Api, keys: List[str], ids: Dict[str, int]) -> List[str]:
    """Start feeds, never exceeding MAX_LIVE_CAMERAS including feeds this script did not start."""
    ours = set(ids.values())
    running = active_ids(api)
    foreign = [c for c in running if c not in ours]
    if foreign:
        warn(f"{len(foreign)} feed(s) not started by this script are running: {foreign}; they count toward the {MAX_LIVE_CAMERAS}-feed limit")
    started: List[str] = []
    for key in keys:
        cid = ids[key]
        live_now = len(set(running) | {ids[k] for k in started})
        if cid not in running and live_now >= MAX_LIVE_CAMERAS:
            warn(f"not starting {CAMERAS[key]['name']}: {MAX_LIVE_CAMERAS} feeds already running")
            continue
        spec = CAMERAS[key]
        api.post(f"/api/detection/start/{cid}", params={
            "source": spec["source"], "stream_type": "file", "zone": spec["zone"],
            "model_mode": "auto", "enable_reid": "true", "tracker": "bytetrack",
            "loop": "true" if spec["loop"] else "false",
            "specialists": spec["specialists"],  # extra models on this feed only; fire only on the fire camera
        }, timeout=120)
        log(f"feed started: camera {cid} {spec['name']} (loop={spec['loop']})")
        started.append(key)
    return started


def stop_feeds(api: Api, keys: List[str], ids: Dict[str, int]) -> None:
    running = set(active_ids(api))
    for key in keys:
        cid = ids.get(key)
        if cid is None or cid not in running:
            continue
        try:
            api.post(f"/api/detection/stop/{cid}")
            log(f"feed stopped: camera {cid}")
        except ApiError as e:
            warn(str(e))


def wait_frames(api: Api, keys: List[str], ids: Dict[str, int], timeout_s: float = 90) -> bool:
    want = [str(ids[k]) for k in keys]

    def ready():
        stats = detection_status(api).get("camera_stats") or {}
        return all(int((stats.get(c) or {}).get("frames_read") or 0) > 0 for c in want)

    return bool(poll(ready, timeout_s, 3.0, f"frames from camera(s) {', '.join(want)}"))


def warm_up(api: Api, ids: Dict[str, int]) -> None:
    """Load detector + Re-ID before recording, so the first seconds of the clips are not spent loading models."""
    if len(active_ids(api)) >= MAX_LIVE_CAMERAS:
        warn("warm-up skipped: feed limit reached")
        return
    log("warm-up: loading models on the warm-up clip (not recorded)")
    start_feeds(api, [WARMUP_CAMERA], ids)
    wait_frames(api, [WARMUP_CAMERA], ids, 120)

    def reid_loaded():
        st = api.get("/api/reid/status") or {}
        return st.get("status") == "ok" and (st.get("model") or {}).get("status") != "not_loaded"

    poll(reid_loaded, 60, 4.0, "the Re-ID model to load")
    stop_feeds(api, [WARMUP_CAMERA], ids)


# ─────────────────────────────────────────────────────────────────────────────
# DOM readers (values exactly as rendered; nothing is computed)
# ─────────────────────────────────────────────────────────────────────────────

JS_CLEAN = "const clean = (s) => String(s || '').replace(/\\s+/g, ' ').trim();"
JS_VISIBLE = "const visible = (el) => !!el && el.getClientRects().length > 0;"

READ_GENERIC_JS = "() => {" + JS_CLEAN + JS_VISIBLE + r"""
  const out = {};
  const put = (k, v) => {
    k = clean(k); v = clean(v);
    if (!k || !v) return;
    let key = k, i = 2;
    while (Object.prototype.hasOwnProperty.call(out, key)) { if (out[key] === v) return; key = `${k} (${i++})`; }
    out[key] = v;
  };
  // Metric / KPI / stat cards
  document.querySelectorAll('.metric').forEach((m) => {
    if (!visible(m) || m.closest('#__demo_caption')) return;
    let label = '';
    const own = m.querySelector(':scope > .metric-label');
    if (own) label = own.innerText;
    if (!clean(label)) {
      const card = m.closest('.an-feature, .ui-stat, .kpi-card, .ops-feature, .adm-feature');
      if (card) {
        const l = card.querySelector('.an-feature-head .metric-label, .ui-stat-label, .kpi-card-label, .adm-feature-head .metric-label, .ops-feature-body > .osd');
        if (l) label = l.innerText;
      }
    }
    const v = m.querySelector(':scope > .metric-value, :scope > .adm-text-value');
    if (v) put(label, v.innerText);
  });
  // Label/value rows (Live feeds session, Re-ID matcher health)
  document.querySelectorAll('.ops-status-row').forEach((r) => {
    if (!visible(r)) return;
    const l = r.querySelector('.ops-status-label'), v = r.querySelector('.ops-status-value');
    if (l && v) put(l.innerText, v.innerText);
  });
  // Panel counters
  document.querySelectorAll('.panel-head, .section-head').forEach((h) => {
    const t = h.querySelector('.panel-title, .section-title'), b = h.querySelector('.count-badge');
    if (t && b && visible(b)) put(`${clean(t.innerText)} (count)`, b.innerText);
  });
  // Analytics rows (crowd zones, fire cameras)
  document.querySelectorAll('.an-row').forEach((r) => {
    if (!visible(r)) return;
    const n = r.querySelector('.an-row-name');
    if (!n) return;
    const parts = [r.querySelector('.an-row-val'), r.querySelector('.pill'), r.querySelector('.an-row-sub')]
      .filter(Boolean).map((e) => clean(e.innerText)).filter(Boolean);
    put(n.innerText, parts.join(' · '));
  });
  // Live feed tiles (fps / detections / tracks overlay)
  document.querySelectorAll('.ops-det-tile').forEach((t) => {
    const n = t.querySelector('.camera-label'), s = t.querySelector('.camera-stats');
    if (n && s && visible(s)) put(`${clean(n.innerText)} · stats`, s.innerText);
  });
  // Fire safety state
  const safety = document.querySelector('.an-safety-label');
  if (safety && visible(safety)) put('Fire state', safety.innerText);
  const safetyDetail = document.querySelector('.an-safety-detail');
  if (safetyDetail && visible(safetyDetail)) put('Fire state detail', safetyDetail.innerText);
  // Audit chain
  const chainPill = document.querySelector('.adm-feature .pill');
  if (chainPill && visible(chainPill)) put('Chain status', chainPill.innerText);
  const head = document.querySelector('.adm-status-title');
  if (head && visible(head)) put('Chain check', head.innerText);
  // Alert rows (first 3)
  [...document.querySelectorAll('.ops-alert[role="listitem"]')].slice(0, 3).forEach((a, i) => {
    put(`Alert ${i + 1}`, a.innerText.slice(0, 220));
  });
  // Banners (first 3)
  [...document.querySelectorAll('.alert-banner')].filter(visible).slice(0, 3).forEach((b, i) => {
    put(`Banner ${i + 1}`, b.innerText.slice(0, 220));
  });
  return out;
}"""

READ_TABLES_JS = "([maxRows, keep]) => {" + JS_CLEAN + JS_VISIBLE + r"""
  const out = [];
  document.querySelectorAll('table.data-table').forEach((t) => {
    if (!visible(t)) return;
    const heads = [...t.querySelectorAll('thead th')].map((th) => clean(th.innerText));
    [...t.querySelectorAll('tbody tr')].filter((tr) => !tr.classList.contains('adm-detail')).slice(0, maxRows).forEach((tr) => {
      const cells = [...tr.children];
      if (cells.length < 2) return;
      const nameEl = cells[0].querySelector('.rank-name, .adm-strong');
      const row = { _row: clean(nameEl ? nameEl.innerText : cells[0].innerText) };
      cells.slice(1).forEach((td, i) => {
        const h = heads[i + 1];
        if (h && (!keep || !keep.length || keep.includes(h))) row[h] = clean(td.innerText);
      });
      out.push(row);
    });
  });
  return out;
}"""

READ_DL_JS = "(sel) => {" + JS_CLEAN + JS_VISIBLE + r"""
  const out = {};
  document.querySelectorAll(sel).forEach((dl) => {
    if (!visible(dl)) return;
    dl.querySelectorAll('dt').forEach((dt) => {
      const dd = dt.nextElementSibling;
      if (dd && dd.tagName === 'DD') { const k = clean(dt.innerText), v = clean(dd.innerText); if (k && v) out[k] = v; }
    });
  });
  return out;
}"""

READ_FOCUS_JS = "() => {" + JS_CLEAN + r"""
  const out = {};
  document.querySelectorAll('.ops-focus .ops-zone').forEach((z) => {
    const name = clean(z.querySelector('.ops-zone-name')?.innerText);
    if (!name) return;
    const big = z.querySelector('.ops-zone-big');
    if (big) out[`${name} · Count`] = clean(big.innerText);
    const lvl = z.querySelector('.ops-zone-level');
    if (lvl) out[`${name} · Level`] = clean(lvl.innerText);
    z.querySelectorAll('.ops-zone-stats > div').forEach((d) => {
      const dt = d.querySelector('dt'), dd = d.querySelector('dd');
      if (dt && dd) out[`${name} · ${clean(dt.innerText)}`] = clean(dd.innerText);
    });
  });
  const osd = document.querySelector('.ops-focus-osd');
  if (osd) out['Focus header'] = clean(osd.innerText);
  return out;
}"""

READ_REID_JS = "() => {" + JS_CLEAN + r"""
  const out = {};
  const head = document.querySelector('.ops-person-head .osd-strip');
  if (head) out['Journey'] = clean(head.innerText);
  document.querySelectorAll('.ops-leg').forEach((l, i) => { if (i < 8) out[`Leg ${i + 1}`] = clean(l.innerText); });
  const simTitle = document.querySelector('.ops-similar-title');
  if (simTitle) out['Find similar'] = clean(simTitle.innerText);
  document.querySelectorAll('.ops-similar-row').forEach((r, i) => {
    const id = clean(r.querySelector('.rank-name')?.innerText);
    const c = clean(r.querySelector('.ops-conf-value')?.innerText);
    if (id && i < 8) out[`Similar ${i + 1} · ${id}`] = c;
  });
  [...document.querySelectorAll('.ops-transition')].slice(0, 6).forEach((t, i) => { out[`Transition ${i + 1}`] = clean(t.innerText); });
  return out;
}"""

METRIC_VALUE_JS = "(label) => {" + JS_CLEAN + r"""
  for (const m of document.querySelectorAll('.metric')) {
    const l = m.querySelector(':scope > .metric-label');
    if (l && clean(l.innerText) === label) {
      const v = m.querySelector(':scope > .metric-value');
      return v ? clean(v.innerText) : null;
    }
  }
  return null;
}"""

READ_EVAL_ROW_JS = "() => {" + JS_CLEAN + r"""
  // The person-search latency row of the Evaluation table, as displayed.
  const out = {};
  const td = document.querySelector('[data-testid="value-search_latency"]');
  if (!td) return out;
  const tr = td.closest('tr');
  const title = clean(tr.querySelector('.adm-strong')?.innerText) || 'Person search latency';
  const cells = [...tr.children];
  out[`${title} · Measured`] = clean(td.innerText);
  if (cells[1]) out[`${title} · Target`] = clean(cells[1].innerText);
  if (cells[3]) out[`${title} · Result`] = clean(cells[3].innerText);
  if (cells[5]) out[`${title} · Hardware`] = clean(cells[5].innerText);
  return out;
}"""

PICK_CROSS_CAMERA_JS = "([a, b]) => {" + JS_CLEAN + r"""
  // Identity rows read "Cam 01, 02 · 12 views": prefer one seen on both demo cameras.
  const rows = [...document.querySelectorAll('button.ops-rank-btn')];
  const camsOf = (r) => (clean(r.querySelector('.rank-sub')?.innerText).match(/Cam ([\d, ]+)/) || [, ''])[1]
    .split(',').map((s) => s.trim()).filter(Boolean);
  const both = rows.find((r) => { const c = camsOf(r); return c.includes(a) && c.includes(b); });
  const multi = rows.find((r) => camsOf(r).length > 1);
  const pick = both || multi || rows[0];
  return pick ? { label: pick.getAttribute('aria-label'), cross: !!(both || multi) } : null;
}"""

CAPTION_JS = r"""([title, caption]) => {
  let el = document.getElementById('__demo_caption');
  if (!el) {
    el = document.createElement('div');
    el.id = '__demo_caption';
    el.setAttribute('aria-hidden', 'true');
    Object.assign(el.style, {
      position: 'fixed', left: '50%', bottom: '16px', transform: 'translateX(-50%)', zIndex: '2147483647',
      maxWidth: '1100px', padding: '10px 18px', borderRadius: '10px', background: 'rgba(12,12,16,0.84)',
      color: '#fff', font: '500 14px/1.45 system-ui, "Segoe UI", sans-serif', pointerEvents: 'none',
      boxShadow: '0 6px 20px rgba(0,0,0,0.28)', textAlign: 'center',
    });
    document.body.appendChild(el);
  }
  el.textContent = '';
  const t = document.createElement('div'); t.textContent = title; t.style.fontWeight = '650'; t.style.fontSize = '16px';
  const c = document.createElement('div'); c.textContent = caption; c.style.opacity = '0.86';
  el.append(t, c);
  el.style.display = 'block';
}"""

CAPTION_TOGGLE_JS = "(show) => { const el = document.getElementById('__demo_caption'); if (el) el.style.display = show ? 'block' : 'none'; }"


# ─────────────────────────────────────────────────────────────────────────────
# Recorder
# ─────────────────────────────────────────────────────────────────────────────


class Recorder:
    def __init__(self, page, ui: str, out_dir: Path, captions: bool, dwell_scale: float):
        self.page = page
        self.ui = ui.rstrip("/")
        self.out = out_dir
        self.shots = out_dir / "screenshots"
        self.shots.mkdir(parents=True, exist_ok=True)
        self.captions = captions
        self.dwell_scale = dwell_scale
        self.t0 = time.monotonic()
        self.scenes: List[Dict[str, Any]] = []
        self.cur: Optional[Dict[str, Any]] = None
        self.shot_no = 0
        self.warnings: List[str] = []
        self._caption = ("", "")

    # timing / dwell
    def t(self) -> float:
        return round(time.monotonic() - self.t0, 2)

    def dwell(self, seconds: float) -> None:
        self.page.wait_for_timeout(int(max(0.0, seconds) * 1000 * self.dwell_scale))

    def warn(self, msg: str) -> None:
        msg = redact(msg)
        warn(msg)
        self.warnings.append(msg)
        if self.cur is not None:
            self.cur["warnings"].append(msg)

    # captions
    def caption(self, title: str, text: str) -> None:
        self._caption = (title, text)
        self.refresh_caption()

    def refresh_caption(self) -> None:
        if self.captions and self._caption[0]:
            try:
                self.page.evaluate(CAPTION_JS, list(self._caption))
            except Exception:
                pass

    # navigation
    def go(self, sidebar: str, path: str, title: str, tab: Optional[str] = None) -> None:
        from playwright.sync_api import expect

        page = self.page
        try:
            nav = page.get_by_role("complementary", name="Primary")
            nav.get_by_role("button", name=re.compile(rf"^{re.escape(sidebar)}")).first.click(timeout=6000)
            if tab:
                page.locator("nav.hub-tabs").get_by_role("link", name=re.compile(rf"{re.escape(tab)}$")).first.click(timeout=6000)
            expect(page.locator(".topbar-title")).to_have_text(title, timeout=10000)
        except Exception as e:
            self.warn(f"in-app navigation to {path} failed ({str(e).splitlines()[0][:140]}); loading the URL instead")
            page.goto(self.ui + path, wait_until="domcontentloaded")
            expect(page.locator(".topbar-title")).to_have_text(title, timeout=20000)
        self.settle()
        self.refresh_caption()

    def settle(self, timeout_ms: int = 6000) -> None:
        """Wait until the route's lazy chunk and first data have rendered (no loading placeholders)."""
        try:
            self.page.wait_for_function(
                "() => !document.querySelector('.app-loading, .ui-skeleton, [aria-busy=\"true\"]')",
                timeout=timeout_ms, polling=500)
        except Exception:
            pass

    def wait_js(self, js: str, arg: Any = None, timeout_s: float = 30, what: str = "page condition",
                polling: Any = 1000) -> bool:
        try:
            self.page.wait_for_function(js, arg=arg, timeout=int(timeout_s * 1000), polling=polling)
            return True
        except Exception:
            self.warn(f"timed out after {timeout_s:.0f} s waiting for {what}")
            return False

    # scenes
    @contextmanager
    def scene(self, sid: str, title: str, caption: str):
        sc: Dict[str, Any] = {
            "id": sid, "title": title, "caption": caption, "screenshot": None, "screenshots": [],
            "t_start_s": self.t(), "t_end_s": None, "numbers": {}, "warnings": [],
        }
        self.scenes.append(sc)
        self.cur = sc
        log(f"scene {len(self.scenes):02d} [{sid}] {title}")
        self.caption(title, caption)
        try:
            yield sc
        except Exception as e:  # a failed scene never stops the recording
            self.warn(f"scene '{sid}' did not complete: {str(e).splitlines()[0][:300] if str(e) else type(e).__name__}")
            if not sc["screenshots"]:
                try:
                    self.shot("as-is")
                except Exception as e2:
                    self.warn(f"fallback screenshot failed: {e2}")
        finally:
            sc["t_end_s"] = self.t()
            self.cur = None

    def read_numbers(self, tables: bool = True, table_keep: Optional[List[str]] = None,
                     extra_js: Optional[List[str]] = None, dl: Optional[str] = None,
                     max_rows: int = 8) -> Dict[str, str]:
        nums: Dict[str, str] = {}
        page = self.page
        try:
            nums.update(page.evaluate(READ_GENERIC_JS) or {})
        except Exception as e:
            self.warn(f"reading page numbers failed: {e}")
        for js in extra_js or []:
            try:
                nums.update(page.evaluate(js) or {})
            except Exception as e:
                self.warn(f"reading page detail failed: {e}")
        if dl:
            try:
                nums.update(page.evaluate(READ_DL_JS, dl) or {})
            except Exception as e:
                self.warn(f"reading definition list failed: {e}")
        if tables:
            try:
                for row in page.evaluate(READ_TABLES_JS, [max_rows, table_keep or []]) or []:
                    label = row.pop("_row", "") or "row"
                    for h, v in row.items():
                        if v:
                            nums[f"{label} · {h}"] = v
            except Exception as e:
                self.warn(f"reading tables failed: {e}")
        return nums

    def shot(self, tag: Optional[str] = None, **read_kw) -> Path:
        sc = self.cur
        sid = sc["id"] if sc else "misc"
        self.shot_no += 1
        name = f"{self.shot_no:02d}_{sid}{'-' + tag if tag else ''}.png"
        path = self.shots / name
        if self.captions:
            try:
                self.page.evaluate(CAPTION_TOGGLE_JS, False)
            except Exception:
                pass
        try:
            self.page.screenshot(path=str(path), full_page=False)
        finally:
            if self.captions:
                try:
                    self.page.evaluate(CAPTION_TOGGLE_JS, True)
                except Exception:
                    pass
        rel = f"screenshots/{name}"
        if sc is not None:
            sc["screenshots"].append(rel)
            sc["screenshot"] = sc["screenshot"] or rel
            nums = self.read_numbers(**read_kw)
            prefix = f"{tag} · " if tag else ""
            for k, v in nums.items():
                sc["numbers"][prefix + k] = v
            if not nums:
                self.warn(f"no values could be read from the page for {name}")
        log(f"  screenshot {rel}")
        return path


class ScreencastVideo:
    """Fallback video capture when Playwright's own recorder is unavailable (its ffmpeg is not installed).

    Chromium's CDP screencast pushes JPEG frames whenever the page repaints; a writer thread samples the
    latest one at a constant rate and encodes VP8 WebM with OpenCV, so the timeline follows wall time
    (and scenes.json t_start_s / t_end_s). Until the first frame arrives it writes black frames.
    """

    def __init__(self, context, page, path: Path, fps: float):
        import threading

        self.cdp = context.new_cdp_session(page)
        self.path, self.fps = path, float(fps)
        self.lock = threading.Lock()
        self.latest: Optional[str] = None
        self.seq = 0
        self.origin = 0.0
        self.stop_at: Optional[float] = None
        self.error: Optional[str] = None
        self.frames_written = 0
        self.thread = threading.Thread(target=self._writer, name="screencast-writer", daemon=True)

    def start(self) -> None:
        self.origin = time.time()
        self.cdp.on("Page.screencastFrame", self._on_frame)
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 82, "maxWidth": VIEW_W,
                                               "maxHeight": VIEW_H, "everyNthFrame": 1})
        self.thread.start()

    def _on_frame(self, params: Dict[str, Any]) -> None:
        with self.lock:
            self.latest = params.get("data")
            self.seq += 1
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": params.get("sessionId")})
        except Exception:
            pass

    def _writer(self) -> None:
        import base64

        import cv2
        import numpy as np

        writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"VP80"), self.fps, (VIEW_W, VIEW_H))
        if not writer.isOpened():
            self.error = "OpenCV could not open a VP8 WebM writer"
            return
        step = 1.0 / self.fps
        blank = np.zeros((VIEW_H, VIEW_W, 3), np.uint8)
        img, seen, k = None, -1, 0
        try:
            while True:
                target = self.origin + k * step
                if self.stop_at is not None and target > self.stop_at:
                    break
                now = time.time()
                if now < target:
                    time.sleep(min(target - now, 0.05))
                    continue
                with self.lock:
                    seq, data = self.seq, self.latest
                if data is not None and seq != seen:
                    frame = cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), cv2.IMREAD_COLOR)
                    if frame is not None:
                        if frame.shape[1] != VIEW_W or frame.shape[0] != VIEW_H:
                            frame = cv2.resize(frame, (VIEW_W, VIEW_H))
                        img, seen = frame, seq
                writer.write(img if img is not None else blank)
                self.frames_written += 1
                k += 1
        finally:
            writer.release()

    def stop(self) -> None:
        try:
            self.cdp.send("Page.stopScreencast")
        except Exception:
            pass
        self.stop_at = time.time()
        self.thread.join(timeout=900)
        if self.thread.is_alive():
            warn("the video writer is still busy; the WebM may be incomplete")
        if self.error:
            warn(self.error)


def open_context(browser, backend: str, raw_video: Path):
    """New context + page with video. Returns (context, page, "playwright" | "screencast")."""
    base = {"viewport": {"width": VIEW_W, "height": VIEW_H}, "device_scale_factor": 1}
    if backend in ("auto", "playwright"):
        context = browser.new_context(**base, record_video_dir=str(raw_video),
                                      record_video_size={"width": VIEW_W, "height": VIEW_H})
        try:
            return context, context.new_page(), "playwright"
        except Exception as e:
            context.close()
            if backend == "playwright" or "ffmpeg" not in str(e).lower():
                raise
            warn("Playwright's video recorder needs its ffmpeg, which is not installed; recording with the CDP "
                 "screencast + OpenCV instead (to use Playwright's recorder: python -m playwright install ffmpeg)")
    context = browser.new_context(**base)
    return context, context.new_page(), "screencast"


# ─────────────────────────────────────────────────────────────────────────────
# Scenes
# ─────────────────────────────────────────────────────────────────────────────


def ui_login(rec: Recorder, user: str, password: str) -> None:
    from playwright.sync_api import expect

    page = rec.page
    page.goto(rec.ui + "/login", wait_until="domcontentloaded")
    expect(page.locator("#login-username")).to_be_visible(timeout=30000)
    rec.dwell(1.5)
    try:
        page.locator("#login-username").fill(user)
        page.locator("#login-password").fill(password)
        page.get_by_role("button", name="Sign in").click()
        expect(page.locator(".topbar-title")).to_be_visible(timeout=30000)
    except Exception as e:
        raise RuntimeError(f"UI sign-in failed: {redact(str(e).splitlines()[0] if str(e) else type(e).__name__)}") from None
    rec.settle()


def scene_overview(rec: Recorder) -> None:
    with rec.scene("overview", "Overview",
                   "Store overview: every figure is measured from the camera feeds; empty states mean no data yet."):
        rec.go("Overview", "/", "Overview")
        rec.dwell(5)
        rec.shot()


def scene_live(rec: Recorder, api: Api, ids: Dict[str, int]) -> None:
    a, b = ids["cav_corridor"], ids["cav_front"]
    with rec.scene("live", "Live view: detection and tracking",
                   f"Real footage: two overlapping cameras {a} and {b} watching the same four people (EPFL), played as live feeds. "
                   "One box and one ID per person (YOLO + ByteTrack + OSNet Re-ID)."):
        rec.go("Live feeds", "/detection", "Live feeds")
        if not wait_frames(api, PHASE_REID, ids, 60):
            rec.warn("room camera feeds did not report frames yet")
        rec.wait_js("() => document.querySelectorAll('.ops-det-tile').length >= 2", timeout_s=20, what="two live feed tiles")
        rec.dwell(12)
        rec.shot()
        rec.dwell(6)


def scene_reid(rec: Recorder, ids: Dict[str, int], clip_end_t: float) -> Optional[str]:
    """Journeys page while the room camera pair is still playing. Returns the selected global ID."""
    a, b = ids["cav_corridor"], ids["cav_front"]
    selected: Optional[str] = None
    with rec.scene("reid", "Cross-camera Re-ID: one global ID on two cameras",
                   f"Journeys: identities matched across camera {a} and camera {b} (overlapping views, topology-gated). "
                   "Camera transitions stream in live."):
        rec.go("Journeys", "/reid", "Journeys")
        start = time.monotonic()
        # Wait (DOM only, no extra API load) until an identity is seen on 2+ cameras, or the clips end.
        remaining = max(25.0, clip_end_t - time.monotonic() + 10.0)
        rec.wait_js(
            "(label) => { const f = " + METRIC_VALUE_JS + "; const v = f(label);"
            " const n = parseInt(String(v || '').replace(/[^0-9]/g, ''), 10); return n >= 1; }",
            arg="Seen on 2+ cameras", timeout_s=remaining, what="an identity seen on 2+ cameras")
        # Let transitions accumulate on screen for at least ~25 s in total.
        rec.dwell(max(0.0, 25.0 - (time.monotonic() - start)))
        rec.shot("gallery", extra_js=[READ_REID_JS])
        pick = rec.page.evaluate(PICK_CROSS_CAMERA_JS, [f"{a:02d}", f"{b:02d}"])
        if not pick or not pick.get("label"):
            rec.warn("no identity in the gallery to open")
            return None
        if not pick.get("cross"):
            rec.warn("no identity was seen on both cameras; opening the most recent one")
        label = pick["label"]
        selected = label.replace("Trace ", "", 1)
        rec.page.get_by_role("button", name=label, exact=True).first.click()
        rec.wait_js("() => !!document.querySelector('.ops-journey')", timeout_s=15, what="the journey panel")
        rec.page.locator(".ops-journey").first.scroll_into_view_if_needed()
        rec.dwell(6)
        rec.shot("journey", extra_js=[READ_REID_JS])
    return selected


def scene_search(rec: Recorder, gid: Optional[str]) -> None:
    with rec.scene("search", "Person search: Find similar people",
                   "Cosine search on OSNet embeddings (live gallery, pgvector HNSW for stored identities). "
                   "Latency below is the measured p95 from eval/results/search_latency.json."):
        page = rec.page
        if gid is None:
            rec.warn("no identity selected; the search button is only shown for an open journey")
        else:
            btn = page.get_by_role("button", name=re.compile(r"Find similar people"))
            btn.first.scroll_into_view_if_needed()
            rec.dwell(1.5)
            t_click = time.monotonic()
            btn.first.click()
            done = rec.wait_js(
                "() => !!document.querySelector('.ops-similar') || !!document.querySelector('.ops-journey .alert-banner.danger')",
                timeout_s=20, what="search results", polling="raf")
            if done and rec.cur is not None:
                # Wall-clock click-to-render time seen by the recorder (includes UI rendering). Kept apart from
                # "numbers", which hold only values shown by the app.
                rec.cur["measured_by_recorder"] = {
                    "find_similar_click_to_render_ms": round((time.monotonic() - t_click) * 1000.0, 1)}
            page.locator(".ops-journey").first.scroll_into_view_if_needed()
            rec.dwell(5)
            rec.shot("results", extra_js=[READ_REID_JS], tables=False)
        # The search latency the jury should quote: measured on the Evaluation page.
        rec.go("System", "/system/evaluation", "System · Evaluation", tab="Evaluation")
        rec.wait_js("() => !!document.querySelector('[data-testid=\"value-search_latency\"]')", timeout_s=15,
                    what="the search-latency row")
        try:
            page.get_by_role("button", name=re.compile(r"Person search latency")).first.click(timeout=5000)
            page.locator("[data-testid='value-search_latency']").first.scroll_into_view_if_needed()
        except Exception as e:
            rec.warn(f"could not open the search-latency row: {str(e).splitlines()[0][:120]}")
        rec.dwell(5)
        rec.shot("latency", tables=False, extra_js=[READ_EVAL_ROW_JS], dl=".adm-detail .adm-kv")


def scene_zones_setup(rec: Recorder, ids: Dict[str, int]) -> None:
    cid = ids["queue"]
    with rec.scene("zones-setup", "Zones drawn on the camera frame",
                   "Queue and counter zones share the lane name 'Lane 1'; a shelf zone and a crowd zone cover the "
                   "displays and the checkout floor. Zones are tested against each person's foot point."):
        page = rec.page
        rec.go("Cameras & zones", "/setup", "Cameras & zones")
        try:
            page.locator("nav[aria-label='Camera sections']").get_by_role("button", name="Zones").click(timeout=6000)
            page.wait_for_url(re.compile(r"/setup/zones"), timeout=10000)
        except Exception:
            page.goto(rec.ui + "/setup/zones", wait_until="domcontentloaded")
        rec.refresh_caption()
        page.locator("#zone-camera").wait_for(timeout=15000)
        page.locator("#zone-camera").select_option(str(cid))
        rec.wait_js("() => !!document.querySelector('.zone-list-row')", timeout_s=15, what="the zone list")
        rec.dwell(6)
        rec.shot(tables=False)


def scene_zones_live(rec: Recorder, ids: Dict[str, int]) -> None:
    cid = ids["queue"]
    with rec.scene("zones-live", "Dwell and queue length, live",
                   f"Focus view of camera {cid}: per-zone counts, visits and median dwell, and the Lane 1 queue "
                   "length and wait, updating every 2 s."):
        page = rec.page
        rec.go("Live feeds", "/detection", "Live feeds")
        rec.wait_js("(n) => document.querySelectorAll('.ops-det-tile').length >= n", arg=len(PHASE_STORE),
                    timeout_s=30, what="the store feed tiles")
        rec.dwell(6)
        rec.shot("wall", tables=False)
        tile = page.locator(".ops-det-tile").filter(
            has=page.locator(".camera-label", has_text=re.compile(rf"^Camera {cid}$")))
        tile.get_by_role("button", name=re.compile(r"Focus")).first.click(timeout=10000)
        page.locator(".ops-focus").wait_for(timeout=10000)
        # Data condition: lanes rendered, or any zone count is a number.
        rec.wait_js(
            "() => { const f = document.querySelector('.ops-focus'); if (!f) return false;"
            " if ([...f.querySelectorAll('h3')].some((h) => /Checkout lanes/i.test(h.innerText))) return true;"
            " return [...f.querySelectorAll('.ops-zone-big')].some((e) => /\\d/.test(e.innerText)); }",
            timeout_s=45, what="live zone figures for the checkout camera")
        rec.dwell(14)
        rec.shot(extra_js=[READ_FOCUS_JS], tables=False)
        rec.dwell(4)
        page.keyboard.press("Escape")
        try:
            page.locator(".ops-focus").wait_for(state="detached", timeout=5000)
        except Exception:
            pass


def scene_hub(rec: Recorder, sid: str, title: str, caption: str, tab: str, path: str, page_title: str,
              ready_js: Optional[str] = None, dwell_s: float = 7) -> None:
    with rec.scene(sid, title, caption):
        rec.go("Floor", path, page_title, tab=tab)
        if ready_js:
            rec.wait_js(ready_js, timeout_s=20, what=f"{tab} data")
        rec.dwell(dwell_s)
        rec.shot()


def scene_fire(rec: Recorder, api: Api, ids: Dict[str, int], timeout_s: float) -> None:
    cid = ids["fire"]
    with rec.scene("fire", "Fire and smoke: alarm raised, evidence, alarm cleared",
                   f"Camera {cid} (fire-room clip, looped). An incident needs several confirming frames; "
                   "it clears once the frames are clean again."):
        page = rec.page
        started = start_feeds(api, PHASE_FIRE, ids)
        if not started and ids["fire"] not in active_ids(api):
            rec.warn("fire feed could not be started (feed limit); showing the fire page as it is")
        rec.go("Incidents", "/incidents/fire", "Incidents · Fire & smoke", tab="Fire & smoke")
        rec.dwell(4)
        raised = rec.wait_js(
            "() => /Fire or smoke detected/i.test(document.querySelector('.an-safety-label')?.innerText || '')",
            timeout_s=timeout_s, what="the fire alarm")
        rec.dwell(4)
        rec.shot("alarm" if raised else "no-alarm")
        # Alerts centre: newest first, with evidence snapshot/clip.
        rec.go("Incidents", "/incidents/alerts", "Incidents · Alerts", tab="Alerts")
        rec.wait_js("() => document.querySelectorAll('.ops-alert[role=\"listitem\"]').length > 0",
                    timeout_s=20, what="an alert row")
        rec.dwell(4)
        rec.shot("alerts", tables=False)
        try:
            row = page.locator(".ops-alert[role='listitem']").filter(has_text=re.compile(r"fire|smoke", re.I)).first
            row.click(timeout=5000)
            page.get_by_role("dialog").first.wait_for(timeout=8000)
            rec.dwell(5)
            rec.shot("evidence", tables=False)
            page.keyboard.press("Escape")
            dialog = page.get_by_role("dialog")
            if dialog.count() and dialog.first.is_visible():
                dialog.first.get_by_role("button", name=re.compile(r"Close")).first.click(timeout=3000)
        except Exception as e:
            rec.warn(f"no fire alert with evidence to open: {str(e).splitlines()[0][:120]}")
        rec.go("Incidents", "/incidents/fire", "Incidents · Fire & smoke", tab="Fire & smoke")
        if raised:
            cleared = rec.wait_js(
                "() => { const t = document.querySelector('.an-safety-label')?.innerText || '';"
                " return !!t && !/Fire or smoke detected|Checking/i.test(t); }",
                timeout_s=timeout_s, what="the fire alarm to clear")
            rec.dwell(4)
            rec.shot("cleared" if cleared else "still-active")
        else:
            rec.dwell(3)
            rec.shot("incidents")


def scene_synopsis(rec: Recorder, api: Api, state: Dict[str, Any], args, ids: Dict[str, int]) -> None:
    with rec.scene("synopsis", "Video synopsis: hours of footage in minutes",
                   "Background model + object tubes re-timed into one short clip. The compression ratio is read "
                   "from the engine's metrics."):
        page = rec.page
        rec.go("Highlights", "/synopsis", "Highlights")
        rec.dwell(3)
        if args.skip_synopsis_generate:
            rec.shot(dl=".ops-syn-metrics")
            return
        before = {s.get("filename") for s in (api.get("/api/synopsis/") or [])}
        rec.wait_js("() => document.querySelectorAll('#syn-source option').length > 1", timeout_s=20,
                    what="the synopsis source list")
        value = page.evaluate(
            "(needle) => { const o = [...document.querySelectorAll('#syn-source option')]"
            ".find((x) => x.value && x.value.replace(/\\\\/g, '/').endsWith(needle)); return o ? o.value : null; }",
            args.synopsis_source.replace("\\", "/"))
        if not value:
            rec.warn(f"synopsis source {args.synopsis_source} is not offered by /api/synopsis/sources")
            rec.shot(dl=".ops-syn-metrics")
            return
        page.locator("#syn-source").select_option(value)
        page.locator("#syn-camera").fill(str(ids["cav_corridor"]))
        page.locator("#syn-compression").fill(str(args.synopsis_compression))
        rec.dwell(2)
        page.get_by_role("button", name=re.compile(r"Generate synopsis")).click()
        rec.wait_js(
            "() => [...document.querySelectorAll('.alert-banner')].some((b) => /Job #\\d+ (done|failed)|no moving objects/i.test(b.innerText))",
            timeout_s=args.synopsis_timeout, what="the synopsis job to finish")
        after = [s.get("filename") for s in (api.get("/api/synopsis/") or [])]
        new = [f for f in after if f and f not in before]
        if new:
            state.setdefault("synopses", []).extend(new)
            save_state(state)
        # Play the new synopsis (button inside the success banner).
        try:
            page.locator(".alert-banner.success").get_by_role("button", name=re.compile(r"Play")).first.click(timeout=4000)
        except Exception:
            pass
        rec.dwell(8)
        rec.shot(dl=".ops-syn-metrics")


def scene_evaluation(rec: Recorder) -> None:
    with rec.scene("evaluation", "Evaluation: measured against the proposal targets",
                   "Every number comes from eval/results/*.json; criteria not yet measured say so."):
        page = rec.page
        rec.go("System", "/system/evaluation", "System · Evaluation", tab="Evaluation")
        rec.wait_js("() => document.querySelectorAll('[data-testid^=\"value-\"]').length > 0", timeout_s=15,
                    what="evaluation results")
        rec.dwell(5)
        rec.shot("summary", table_keep=["Target", "Measured", "Result", "Hardware"], max_rows=30)
        try:
            page.locator("table.data-table").first.scroll_into_view_if_needed()
            page.mouse.wheel(0, 500)
        except Exception:
            pass
        rec.dwell(6)
        rec.shot("criteria", tables=False)


def scene_audit(rec: Recorder) -> None:
    with rec.scene("audit", "Tamper-evident audit log: chain verified",
                   "Every sign-in and admin change is chained with HMAC-SHA256; Verify re-checks the whole chain "
                   "and the signed tail anchor. Tamper detection rate: Evaluation, audit_chain."):
        page = rec.page
        rec.go("System", "/system/activity", "System · Activity log", tab="Activity log")
        rec.wait_js("() => /Chain (intact|broken)/.test(document.querySelector('.adm-feature .pill')?.innerText || '')",
                    timeout_s=120, what="the automatic chain check")
        rec.dwell(2)
        try:
            page.get_by_role("button", name=re.compile(r"Verify chain")).first.click(timeout=5000)
            page.wait_for_timeout(500)
            rec.wait_js(
                "() => { const b = [...document.querySelectorAll('button')].find((x) => /Verify/.test(x.innerText));"
                " return !!b && !/Verifying/.test(b.innerText) && /Chain (intact|broken)/.test(document.querySelector('.adm-feature .pill')?.innerText || ''); }",
                timeout_s=120, what="the chain verification")
        except Exception as e:
            rec.warn(f"verify button: {str(e).splitlines()[0][:120]}")
        rec.dwell(5)
        rec.shot(tables=False)
        try:
            page.locator("table.data-table").first.scroll_into_view_if_needed()
        except Exception:
            pass
        rec.dwell(5)
        rec.shot("events", tables=False)


# ─────────────────────────────────────────────────────────────────────────────
# Main flows
# ─────────────────────────────────────────────────────────────────────────────


def credentials() -> tuple:
    user = os.environ.get("OMNITRACK_DEMO_USER", "").strip()
    password = os.environ.get("OMNITRACK_DEMO_PASSWORD", "")
    if not user or not password:
        sys.exit("Set OMNITRACK_DEMO_USER and OMNITRACK_DEMO_PASSWORD (the password is never printed).")
    _SECRETS.append(password)
    return user, password


def check_backend(api_base: str) -> None:
    try:
        r = requests.get(api_base.rstrip("/") + "/api/health", timeout=10)
    except requests.RequestException as e:
        sys.exit(f"Backend not reachable at {api_base}: {type(e).__name__}. Start uvicorn first.")
    try:
        status = (r.json() or {}).get("status") if r.ok else None
    except ValueError:
        status = None
    if status != "healthy":
        warn(f"backend health is '{status or r.status_code}'")


def setup_all(api: Api, state: Dict[str, Any]) -> Dict[str, int]:
    for key, spec in CAMERAS.items():
        if not (BACKEND / "storage" / "demo_videos" / spec["source"]).is_file():
            warn(f"clip missing: storage/demo_videos/{spec['source']} (copy it from the dev box)")
    me = api.get("/api/auth/me") or {}
    if str(me.get("role", "")).lower() != "admin":
        sys.exit("The demo account must be an admin (cameras, zones, topology and synopsis are admin-only).")
    ids = ensure_cameras(api, state)
    ensure_zones(api, state, ids)
    ensure_topology(api, state, ids)
    return ids


def teardown(api: Api) -> None:
    state = load_state()
    cams = dict(state.get("cameras") or {})
    if not cams:
        # No state file: fall back to this script's camera names.
        names = {spec["name"]: key for key, spec in CAMERAS.items()}
        for c in api.get("/api/cameras/") or []:
            if c["name"] in names:
                cams[names[c["name"]]] = {"id": c["id"], "name": c["name"], "created": True}
    ids = {k: int(v["id"]) for k, v in cams.items()}
    log(f"teardown: cameras {sorted(ids.values())}")
    stop_feeds(api, list(ids), ids)

    # Topology: drop links that touch these cameras (also updates the running coordinator).
    topo = api.get("/api/reid/topology") or {}
    links = topo.get("links") or []
    ours = set(ids.values())
    keep = [{**lk, "bidirectional": False} for lk in links if int(lk["from"]) not in ours and int(lk["to"]) not in ours]
    if len(keep) != len(links):
        api.put("/api/reid/topology", json={"links": keep})
        log(f"topology: removed {len(links) - len(keep)} directed link(s)")

    for key, cam in cams.items():
        cid = int(cam["id"])
        zones = (api.get("/api/zones", params={"camera_id": cid}) or {}).get("zones", [])
        created_zone_ids = {int(z["id"]) for z in (state.get("zones", {}).get(key) or {}).values() if z.get("created")}
        for z in zones:
            if cam.get("created") or int(z["id"]) in created_zone_ids:
                try:
                    api.delete(f"/api/zones/{z['id']}")
                    log(f"zone deleted: {z['name']} (camera {cid})")
                except ApiError as e:
                    warn(str(e))
        if cam.get("created"):
            try:
                api.delete(f"/api/cameras/{cid}")
                log(f"camera deleted: {cam['name']} (id {cid}; its analytics rows cascade)")
            except ApiError as e:
                warn(str(e))
        else:
            log(f"camera kept (it existed before this script): {cam['name']} (id {cid})")

    base = SYNOPSIS_DIR.resolve()
    for fname in state.get("synopses") or []:
        if not re.fullmatch(r"[A-Za-z0-9_\-.]+", str(fname)):
            continue
        for p in (base / fname, (base / fname).with_suffix(".json")):
            try:
                if p.resolve().parent == base and p.is_file():
                    p.unlink()
                    log(f"synopsis file removed: {p.name}")
            except OSError as e:
                warn(f"could not remove {p.name}: {e}")
    try:
        STATE_FILE.unlink()
    except OSError:
        pass
    log("teardown done")


def record(api: Api, args, user: str, password: str) -> Path:
    from playwright.sync_api import sync_playwright

    state = load_state()
    ids = setup_all(api, state)
    if args.setup_only:
        log("setup done (--setup-only)")
        return OUT_ROOT

    out_dir = OUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    raw_video = out_dir / "_raw_video"
    raw_video.mkdir(parents=True, exist_ok=True)

    # Stop any of our feeds left from a previous run, then load the models off camera.
    stop_feeds(api, list(CAMERAS), ids)
    if not args.no_warmup:
        warm_up(api, ids)

    run_meta: Dict[str, Any] = {
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "api": args.api, "ui": args.ui, "viewport": [VIEW_W, VIEW_H],
        "cameras": {k: {"id": ids[k], "name": CAMERAS[k]["name"], "source": CAMERAS[k]["source"]} for k in CAMERAS},
        "zones": {k: [z["name"] for z in v] for k, v in ZONES.items()},
    }
    rec: Optional[Recorder] = None
    video_path = out_dir / "omnitrack_demo.webm"
    global _sleep
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=args.headless)
        context, page, backend = open_context(browser, args.video_backend, raw_video)
        context.set_default_timeout(15000)
        run_meta["video_backend"] = backend
        _sleep = lambda s: page.wait_for_timeout(int(max(0.0, s) * 1000))  # noqa: E731
        rec = Recorder(page, args.ui, out_dir, captions=not args.no_captions, dwell_scale=args.dwell_scale)
        cast: Optional[ScreencastVideo] = None
        if backend == "screencast":
            cast = ScreencastVideo(context, page, video_path, args.fps)
            cast.start()
        def between(what: str, fn: Callable[[], Any]) -> None:
            """Feed changes between scenes: a failure is logged and the recording goes on."""
            try:
                fn()
            except (ApiError, requests.RequestException) as e:
                rec.warn(f"{what}: {e}")

        try:
            ui_login(rec, user, password)
            scene_overview(rec)

            # Phase A: the room camera pair (2 feeds, 2.6-min clips). The Re-ID scene waits up to ~2 min
            # for the first person linked across both cameras.
            between("starting the room camera feeds", lambda: start_feeds(api, PHASE_REID, ids))
            clip_end = time.monotonic() + 120.0
            scene_live(rec, api, ids)
            gid = scene_reid(rec, ids, clip_end)
            scene_search(rec, gid)
            between("stopping the room camera feeds", lambda: stop_feeds(api, PHASE_REID, ids))

            # Phase B: store clips (3 feeds, then the fire feed as the 4th).
            between("starting the store feeds", lambda: start_feeds(api, PHASE_STORE, ids))
            between("waiting for store frames", lambda: wait_frames(api, PHASE_STORE, ids, 60))
            scene_zones_setup(rec, ids)
            scene_zones_live(rec, ids)
            scene_hub(rec, "queues", "Queues: length, wait and service time",
                      "Lane 1 = the queue zone + the counter zone with the same lane name. Wait = queue entry to counter entry.",
                      "Queues", "/floor/queues", "Floor · Queues")
            scene_hub(rec, "shelves", "Shelf engagement: visits and dwell",
                      "A visit is 3 s or more inside a shelf zone; engaged means over 10 s. Zones with no shoppers stay empty.",
                      "Shelves", "/floor/shelves", "Floor · Shelves")
            scene_hub(rec, "footfall", "Footfall and occupancy",
                      "People in the crowd zones now, against capacity, and entries counted on the entry line.",
                      "Footfall", "/floor/footfall", "Floor · Footfall")
            scene_fire(rec, api, ids, args.fire_timeout)
            if not args.keep_cameras:
                between("stopping the store feeds", lambda: stop_feeds(api, PHASE_STORE + PHASE_FIRE, ids))

            scene_synopsis(rec, api, state, args, ids)
            scene_evaluation(rec)
            scene_audit(rec)
            rec.caption("End of demo", "OmniTrack AI")
            rec.dwell(2)
        except Exception as e:
            warn(f"recording stopped early: {e}")
            log(traceback.format_exc(limit=3))
        finally:
            if cast is not None:
                cast.stop()
                log(f"video: {cast.frames_written} frames at {args.fps:g} fps (screencast)")
            video = page.video if backend == "playwright" else None
            try:
                context.close()
            finally:
                browser.close()
                _sleep = time.sleep
            try:
                if video is not None:
                    video.save_as(str(video_path))
                    video.delete()
            except Exception as e:
                warn(f"could not save the video: {e}")
            if not args.keep_cameras:
                try:
                    stop_feeds(api, list(CAMERAS), ids)
                except Exception as e:
                    warn(f"could not stop feeds: {e}")
    shutil.rmtree(raw_video, ignore_errors=True)

    assert rec is not None
    (out_dir / "scenes.json").write_text(json.dumps(rec.scenes, indent=2, ensure_ascii=False), encoding="utf-8")
    run_meta.update({
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "duration_s": rec.t(),
        "video": video_path.name if video_path.is_file() else None,
        "scenes": len(rec.scenes),
        "warnings": rec.warnings,
    })
    (out_dir / "run.json").write_text(json.dumps(run_meta, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"{len(rec.scenes)} scenes, {len(rec.warnings)} warning(s), {rec.t():.0f} s of video")
    return out_dir


def main() -> int:
    ap = argparse.ArgumentParser(description="Record the OmniTrack AI jury demo (API setup + Playwright/Edge UI tour).")
    ap.add_argument("--api", default="http://localhost:8000", help="backend base URL")
    ap.add_argument("--ui", default="http://localhost:5173", help="frontend base URL (vite dev server)")
    ap.add_argument("--teardown", action="store_true", help="delete everything this script created, then exit")
    ap.add_argument("--setup-only", action="store_true", help="create/refresh cameras, zones and topology, then exit")
    ap.add_argument("--headless", action="store_true", help="run Edge headless (video is still recorded)")
    ap.add_argument("--no-captions", action="store_true", help="no scene caption overlay in the video")
    ap.add_argument("--no-warmup", action="store_true", help="skip loading the models on a feed before recording")
    ap.add_argument("--keep-cameras", action="store_true", help="leave the store feeds running at the end")
    ap.add_argument("--dwell-scale", type=float, default=1.0, help="multiply reading pauses (e.g. 1.5 for a slower video)")
    ap.add_argument("--video-backend", choices=("auto", "playwright", "screencast"), default="auto",
                    help="auto: Playwright's recorder if its ffmpeg is installed, else CDP screencast + OpenCV (VP8)")
    ap.add_argument("--fps", type=float, default=12.0, help="frame rate of the screencast fallback video")
    ap.add_argument("--fire-timeout", type=float, default=110.0, help="seconds to wait for the fire alarm and for it to clear")
    ap.add_argument("--synopsis-source", default="caviar/TwoEnterShop1/TwoEnterShop1_cam1_corridor.mpg",
                    help="clip (relative to a video directory) to generate the synopsis from")
    ap.add_argument("--synopsis-compression", type=float, default=10.0)
    ap.add_argument("--synopsis-timeout", type=float, default=300.0)
    ap.add_argument("--skip-synopsis-generate", action="store_true", help="show the synopsis library without generating")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):   # UI text (·, ×, —) must never crash a cp1252 console
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass

    user, password = credentials()
    check_backend(args.api)
    api = Api(args.api, user, password)
    try:
        api.login()
    except (ApiError, requests.RequestException) as e:
        print(redact(e), file=sys.stderr)
        return 1
    try:
        if args.teardown:
            teardown(api)
            return 0
        if not args.setup_only:
            try:
                requests.get(args.ui, timeout=10)
            except requests.RequestException:
                print(f"Frontend not reachable at {args.ui}. Run `npm run dev` in frontend/.", file=sys.stderr)
                return 1
        out = record(api, args, user, password)
        print(f"\nOutput folder: {out}")
        return 0
    except ApiError as e:
        print(f"API error: {redact(e)}", file=sys.stderr)
        return 1
    finally:
        api.logout()


if __name__ == "__main__":
    sys.exit(main())
