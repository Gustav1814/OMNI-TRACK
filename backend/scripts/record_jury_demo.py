"""
OmniTrack AI - record the jury demo as a person would give it (max 10 minutes).

Everything is done through the real UI with a visible pointer: sign in on an EMPTY dashboard,
upload each clip, add it as a feed, draw zones with the mouse, open every result page. Nothing is
created through the API and nothing is seeded; the script refuses to start if cameras exist.

Feeds never run more than two at a time, each use case has its own clip:
  1. Cross-camera Re-ID   epfl/4p-c0.avi + epfl/4p-c1.avi (Re-ID on, the only feeds with Re-ID)
  2. Queue + footfall     store/queue-1.mp4 + real_store/mall_corridor_entry.mp4 (zones drawn by hand; per loop of
                          the corridor clip 4 people cross the line towards the camera and 1 away, checked by eye)
  3. Product detection    store/product-detection.mp4 (product model on this feed only)
  4. Fire and smoke       fire/yard_cctv_fire.avi (fire watch on this feed only)
then evidence, the audit chain and the now-populated overview.

Capture
  --capture screen  (default) a real, full-screen Edge window; the whole Windows desktop is recorded
                    by scripts/screen_capture.py to MP4 (1920x1080). Do not touch the PC while it runs,
                    and close any DRM video (Netflix etc.): protected video blanks screen capture.
  --capture page    Playwright's page video (WebM); works with --headless, for rehearsals.

Run (from backend/, backend on :8000, `npm run dev` on :5173, empty database):
    $env:OMNITRACK_DEMO_USER = "<admin user>"; $env:OMNITRACK_DEMO_PASSWORD = "<password>"
    .venv\\Scripts\\python scripts\\record_jury_demo.py
Output: backend/storage/demo_recording/<timestamp>/omnitrack_jury_demo.mp4 + run.json (scene times, warnings).
"""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_human import CURSOR_JS, Human  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
STORAGE = BACKEND / "storage"
OUT_ROOT = STORAGE / "demo_recording"
W, H = 1920, 1080
LIMIT_S = 600.0            # the demo must fit in ten minutes

CLIPS = {
    "room_a": STORAGE / "datasets" / "epfl" / "4p-c0.avi",
    "room_b": STORAGE / "datasets" / "epfl" / "4p-c1.avi",
    "checkout": STORAGE / "demo_videos" / "store" / "queue-1.mp4",
    "entrance": STORAGE / "demo_videos" / "real_store" / "mall_corridor_entry.mp4",   # CAVIAR ThreePastShop1, corridor view
    "shelf": STORAGE / "demo_videos" / "store" / "product-detection.mp4",
    "faces": STORAGE / "demo_videos" / "store" / "queue-2.mp4",          # tills seen from the front: faces large enough to read
    "fire": STORAGE / "demo_videos" / "fire" / "yard_cctv_fire.avi",
}

# Zone shapes, as fractions of the camera frame (people are placed by their feet).
ZONE_QUEUE = [(0.52, 0.84), (0.88, 0.84), (0.88, 0.993), (0.52, 0.993)]
ZONE_TILL = [(0.22, 0.84), (0.515, 0.84), (0.515, 0.993), (0.22, 0.993)]
ZONE_FLOOR = [(0.10, 0.40), (0.975, 0.40), (0.975, 0.993), (0.10, 0.993)]
ZONE_SHELF = [(0.04, 0.28), (0.22, 0.28), (0.22, 0.62), (0.04, 0.62)]
LINE_DOOR = [(0.20, 0.50), (0.85, 0.50)]

CAPTION_JS = r"""
([title, sub]) => {
  let el = document.getElementById('ot-chapter');
  if (!el) {
    el = document.createElement('div'); el.id = 'ot-chapter';
    Object.assign(el.style, {position: 'fixed', left: '50%', bottom: '18px', zIndex: 2147483645,
      pointerEvents: 'none', padding: '9px 16px 10px', borderRadius: '10px', textAlign: 'center',
      background: 'rgba(10,10,12,.88)', border: '1px solid rgba(255,255,255,.14)',
      boxShadow: '0 12px 32px -12px rgba(0,0,0,.8)', color: '#f4f5f7',
      font: '600 15px/1.25 "Geist Variable", system-ui, "Segoe UI", sans-serif', maxWidth: '760px',
      opacity: '0', transform: 'translate(-50%, 8px)', transition: 'opacity .3s ease, transform .3s ease'});
    document.documentElement.appendChild(el);
  }
  el.textContent = '';
  const t = document.createElement('div'); t.textContent = title; el.appendChild(t);
  if (sub) { const s = document.createElement('div'); s.textContent = sub;
    Object.assign(s.style, {marginTop: '3px', fontWeight: '400', fontSize: '13px', color: '#b4b8c2'}); el.appendChild(s); }
  clearTimeout(window.__otChapterTimer);
  requestAnimationFrame(() => { el.style.opacity = '1'; el.style.transform = 'translate(-50%, 0)'; });
  window.__otChapterTimer = setTimeout(() => { el.style.opacity = '0'; }, 5200);
}
"""


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


# ─────────────────────────────────────────────────────────────────────────────
# REST: checks, warm-up and clean-up only. The demo itself never creates data through the API.
# ─────────────────────────────────────────────────────────────────────────────


class Api:
    def __init__(self, base: str, user: str, password: str):
        self.base, self.s = base.rstrip("/"), requests.Session()
        r = self.s.post(f"{self.base}/api/auth/login", json={"username": user, "password": password}, timeout=20)
        if r.status_code != 200:
            sys.exit(f"API login failed (HTTP {r.status_code}). Check OMNITRACK_DEMO_USER / OMNITRACK_DEMO_PASSWORD.")
        data = r.json()
        self.s.headers["Authorization"] = f"Bearer {data['access_token']}"
        self._refresh = data.get("refresh_token")

    def get(self, path: str) -> Any:
        r = self.s.get(self.base + path, timeout=30)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, timeout: float = 180) -> requests.Response:
        return self.s.post(self.base + path, timeout=timeout)

    def active(self) -> List[int]:
        return [int(c) for c in (self.get("/api/detection/status").get("active_cameras") or [])]

    def stop_all_feeds(self) -> None:
        for cid in self.active():
            self.post(f"/api/detection/stop/{cid}")

    def logout(self) -> None:
        try:
            self.s.post(f"{self.base}/api/auth/logout", json={"refresh_token": self._refresh, "all_sessions": False}, timeout=10)
        except requests.RequestException:
            pass


def preflight(api: Api, allow_existing: bool) -> None:
    missing = [str(p) for p in CLIPS.values() if not p.is_file()]
    if missing:
        sys.exit("Demo clips missing (python eval/fetch_datasets.py epfl ucf_store firesense):\n  " + "\n  ".join(missing))
    me = api.get("/api/auth/me")
    if str(me.get("role", "")).lower() != "admin":
        sys.exit("The demo account must be an admin.")
    cams, feeds = api.get("/api/cameras/"), api.active()
    if (cams or feeds) and not allow_existing:
        sys.exit(f"The dashboard is not empty ({len(cams)} camera(s), {len(feeds)} feed(s) running). "
                 "The demo starts from an empty system; clear it first or pass --allow-existing.")


def warm_up(api: Api) -> None:
    """Load the detector and Re-ID weights before recording (no camera, no data is created)."""
    log("warm-up: loading models (no feed, nothing is recorded or stored)")
    r = api.post("/api/pipeline/warmup", timeout=600)
    if r.status_code >= 300:
        log(f"warm-up: HTTP {r.status_code}; the first feed will load the models instead")
        return
    info = r.json()
    log(f"warm-up: models ready={info.get('ready')} in {info.get('seconds')} s")


# ─────────────────────────────────────────────────────────────────────────────
# The walkthrough
# ─────────────────────────────────────────────────────────────────────────────


class Demo:
    def __init__(self, page, ui: str, speed: float, captions: bool):
        self.page, self.ui, self.captions = page, ui.rstrip("/"), captions
        self.h = Human(page, speed=speed)
        self.open_app: Optional[Callable[[], None]] = None   # screen take: type the address in the real address bar
        self.t0 = time.monotonic()
        self.scenes: List[Dict[str, Any]] = []
        self.warnings: List[str] = []

    # ── bookkeeping ──────────────────────────────────────────────────
    def t(self) -> float:
        return round(time.monotonic() - self.t0, 1)

    def warn(self, msg: str) -> None:
        msg = msg.splitlines()[0][:240] if msg else "unknown problem"
        log(f"WARNING: {msg}")
        self.warnings.append(f"{self.t():.0f}s {msg}")

    def scene(self, name: str, fn: Callable[[], None]) -> None:
        start = self.t()
        log(f"scene '{name}' at {start:.0f} s")
        try:
            fn()
        except Exception as e:  # one failed step never stops the recording
            self.warn(f"scene '{name}' did not finish: {type(e).__name__}: {e}")
            try:
                self.page.keyboard.press("Escape")
            except Exception:
                pass
        self.scenes.append({"scene": name, "t_start_s": start, "t_end_s": self.t()})

    def say(self, title: str, sub: str = "") -> None:
        if self.captions:
            try:
                self.page.evaluate(CAPTION_JS, [title, sub])
            except Exception:
                pass

    # ── small human actions ──────────────────────────────────────────
    def wait(self, js: str, arg: Any = None, timeout_s: float = 30, what: str = "the page") -> bool:
        try:
            self.page.wait_for_function(js, arg=arg, timeout=int(timeout_s * 1000), polling=250)
            return True
        except Exception:
            self.warn(f"timed out after {timeout_s:.0f} s waiting for {what}")
            return False

    def nav(self, label: str) -> None:
        btn = self.page.locator("aside.sidebar nav.sidebar-nav button.nav-item").filter(
            has=self.page.locator("span", has_text=re.compile(rf"^{re.escape(label)}$")))
        self.h.click(btn.first)
        self.settle()

    def tab(self, label: str) -> None:
        self.h.click(self.page.locator("nav.hub-tabs a.hub-tab", has_text=re.compile(rf"^{re.escape(label)}$")).first)
        self.settle()

    def settle(self, ms: int = 500) -> None:
        try:
            self.page.wait_for_function("() => !document.querySelector('.app-loading')", timeout=6000, polling=200)
        except Exception:
            pass
        self.page.wait_for_timeout(ms)

    def park(self, x: float = 1090, y: float = 560) -> None:
        """Rest the pointer over the page body (so the wheel scrolls the page)."""
        self.h.move_to(x + self.h.rng.uniform(-40, 40), y + self.h.rng.uniform(-30, 30))

    def scroll_to(self, locator, top: float = 96) -> None:
        """Wheel the page until the element's top edge sits `top` px below the viewport top."""
        for _ in range(4):
            box = locator.bounding_box()
            if not box:
                return
            dy = box["y"] - top
            if abs(dy) < 14:
                return
            self.h.scroll(dy, steps=max(6, min(22, int(abs(dy) / 45))))

    def pick(self, select, value: Optional[str] = None, index: Optional[int] = None) -> None:
        """Choose from a native drop-down the way a person does: open it, arrow to the row, Enter."""
        if value is None:
            value = select.evaluate("(el, i) => el.options[i] ? el.options[i].value : null", index)
        if value is None:
            raise RuntimeError("drop-down option not found")
        cur, want = select.evaluate(
            "(el, v) => [el.selectedIndex, [...el.options].findIndex((o) => o.value === v)]", value)
        if want < 0:
            raise RuntimeError(f"drop-down has no option '{value}'")
        self.h.click(select, after=0.4)
        key = "ArrowDown" if want >= cur else "ArrowUp"
        for _ in range(abs(want - cur)):
            self.page.keyboard.press(key)
            self.page.wait_for_timeout(int(self.h.rng.uniform(110, 190)))
        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(250)
        if select.evaluate("(el) => el.value") != value:   # the list did not take the keys: set it directly
            select.select_option(value=value)
            self.page.keyboard.press("Escape")
        self.h.think(0.2, 0.4)

    def toggle(self, label: str, on: bool) -> None:
        key = self.page.locator("button.ops-key", has_text=re.compile(rf"^{re.escape(label)}$")).first
        if (key.get_attribute("aria-pressed") == "true") != on:
            self.h.click(key, after=0.3)

    # ── scenes ───────────────────────────────────────────────────────
    def sign_in(self, user: str, password: str) -> None:
        page, h = self.page, self.h
        if self.open_app is not None:
            self.open_app()
        else:
            page.goto(self.ui + "/login", wait_until="domcontentloaded")
        page.locator("#login-username").wait_for(timeout=30000)
        self.t0 = time.monotonic()          # the demo clock starts when the sign-in page is up
        h.pause(1.0)
        self.say("OmniTrack AI", "Retail store analytics from CCTV video - live demo")
        h.move_to(1180, 420)
        h.type(page.locator("#login-username"), user)
        h.type(page.locator("#login-password"), password)
        h.click(page.get_by_role("button", name="Sign in"))
        page.locator(".topbar-title").wait_for(timeout=30000)
        self.settle(900)

    def empty_overview(self) -> None:
        h = self.h
        self.say("A fresh install: nothing is seeded", "Every number comes from what the cameras see. No cameras, no data.")
        self.park(900, 520)
        h.pause(1.2)
        h.click(self.page.locator(".theme-toggle button", has_text="Light"), after=0.7)   # the demo runs in the light theme
        h.hover(self.page.locator("text=Visitors today").first, dwell=0.8)
        h.scroll(520)
        h.pause(0.8)

    def add_feed(self, slot: int, clip: Path, area: str, *, reid: bool, loop: bool,
                 extras: Sequence[str] = ()) -> None:
        """Upload a clip and add it as a feed, all through the Add a feed form."""
        page, h = self.page, self.h
        form = page.locator("form.ops-form")
        for _attempt in range(3):
            if "/detection" not in page.url:
                self.nav("Live feeds")
            page.wait_for_timeout(900)           # let the wall settle after a feed was stopped
            self.scroll_to(page.locator("#det-add"), top=120)
            h.type(page.locator("#det-slot"), str(slot))
            if "/detection" in page.url and page.locator("#det-slot").input_value() == str(slot):
                break
        with page.expect_file_chooser(timeout=15000) as chooser:
            h.click(page.locator("label.ops-upload-btn"), after=0.2)
        chooser.value.set_files(str(clip))
        h.type(page.locator("#det-zone"), area)
        self.toggle("Re-ID on this feed", reid)
        self.toggle("Loop video", loop)
        for label in ("Fire & smoke watch", "Product detection", "Emotion & demographics"):
            self.toggle(label, label in extras)
        # The uploaded clip is listed once the upload finishes.
        needle = re.sub(r"[^\w\-.]", "_", clip.name)
        self.wait("(n) => [...document.querySelectorAll('#det-source option')].some((o) => o.value.endsWith(n))",
                  arg=needle, timeout_s=90, what=f"the upload of {clip.name}")
        value = page.locator("#det-source").evaluate(
            "(el, n) => { const o = [...el.options].find((x) => x.value.endsWith(n)); return o ? o.value : null; }", needle)
        self.pick(page.locator("#det-source"), value=value)
        add = form.get_by_role("button", name="Add feed")
        for attempt in range(3):                 # a click that did not land is simply clicked again
            try:
                with page.expect_request(lambda r: "/detection/start/" in r.url, timeout=3500):
                    h.click(add, after=0.3)
                break
            except Exception:
                if attempt == 2:
                    self.warn(f"'Add feed' did not respond for feed {slot}")
        self.wait("(tag) => [...document.querySelectorAll('article.ops-cammod .ops-tag')].some((t) => t.innerText.trim() === tag)",
                  arg=f"Cam {slot:02d}", timeout_s=120, what=f"feed {slot} on the camera wall")

    def cam_module(self, slot: int):
        return self.page.locator("article.ops-cammod").filter(
            has=self.page.locator(".ops-tag", has_text=re.compile(rf"^Cam {slot:02d}$")))

    def stop_feed(self, slot: int) -> None:
        mod = self.cam_module(slot)
        if mod.count():
            self.h.click(mod.locator("button[aria-label='Stop feed']"), after=0.5)
            try:
                mod.first.wait_for(state="detached", timeout=10000)
            except Exception:
                pass

    def reid_feeds(self) -> None:
        page, h = self.page, self.h
        self.nav("Live feeds")
        self.say("1 · Add cameras", "Upload a clip and run it as a camera. Two views of the same room, Re-ID on.")
        h.pause(0.8)
        self.add_feed(1, CLIPS["room_a"], "Room A", reid=True, loop=False)
        self.add_feed(2, CLIPS["room_b"], "Room B", reid=True, loop=False)
        self.say("Detection and tracking, live", "YOLO11 + ByteTrack at 12 fps per feed; each box keeps one ID.")
        self.park()
        self.scroll_to(page.locator(".ops-det-wall"), top=150)
        h.pause(1.5)
        mod = self.cam_module(1)
        h.click(mod.locator("button[aria-label='Maximize feed']"), after=0.4)
        self.park(1100, 640)
        h.pause(5.0)
        h.click(self.cam_module(1).locator("button[aria-label='Restore feed size']"), after=0.6)
        h.hover(self.cam_module(2).locator(".ops-cammod-stats"), dwell=0.8)

    def journeys(self) -> None:
        page, h = self.page, self.h
        self.nav("Journeys")
        self.say("2 · Cross-camera Re-ID", "The same person gets one global ID on both cameras (OSNet embeddings).")
        self.wait("() => !!document.querySelector('.ops-ids .ops-id-multi')", timeout_s=45,
                  what="a person matched on both cameras")
        h.hover(page.locator(".ops-readout-row").first, dwell=0.7)
        cards = page.locator(".ops-ids button[aria-label^='Trace ']")
        multi = cards.filter(has=page.locator(".ops-id-multi"))
        target = multi.first if multi.count() else cards.first
        h.hover(cards.first, dwell=0.5)
        h.click(target, after=0.6)
        self.wait("() => !!document.querySelector('.ops-journey')", timeout_s=15, what="the journey panel")
        h.hover(page.locator(".ops-journey .ops-person-head").first, dwell=1.2)
        legs = page.locator(".ops-journey .ops-leg")
        if legs.count():
            h.hover(legs.first, dwell=0.8)
        self.say("The person on video", "A short clip is saved for each camera the person was seen on.")
        try:
            page.wait_for_function("() => { const v = document.querySelector('.ops-clips video'); "
                                   "return v && v.readyState >= 2; }", timeout=25000)
            self.scroll_to(page.locator(".ops-clips"), top=260)
            h.hover(page.locator(".ops-clips .ops-clip").first, dwell=3.0)
            if page.locator(".ops-clips .ops-clip").count() > 1:
                h.hover(page.locator(".ops-clips .ops-clip").nth(1), dwell=3.0)
        except Exception:
            self.warn("no clip of the traced person")
        self.say("Find similar people", "Search every stored identity by appearance (pgvector cosine search).")
        h.click(page.get_by_role("button", name=re.compile(r"Find similar people")).first, after=0.5)
        self.wait("() => !!document.querySelector('.ops-similar, .ops-journey .alert-banner')", timeout_s=20,
                  what="similar people")
        sim = page.locator(".ops-similar")
        if sim.count():
            h.hover(sim.first, dwell=1.8)
        self.park()
        self.scroll_to(page.locator("#reid-matches"), top=140)
        h.hover(page.locator("#reid-matches").first, dwell=1.8)

    def store_feeds(self) -> None:
        h = self.h
        self.nav("Live feeds")
        self.say("3 · Store cameras", "Stop the room pair; add a checkout camera and a mall entrance corridor (plain tracking, no Re-ID).")
        self.stop_feed(1)
        self.stop_feed(2)
        self.add_feed(3, CLIPS["checkout"], "checkout", reid=False, loop=True)
        self.add_feed(4, CLIPS["entrance"], "entrance", reid=False, loop=True)
        self.park()
        self.scroll_to(self.page.locator(".ops-det-wall"), top=150)
        h.pause(1.2)

    def _canvas_point(self, frac: Tuple[float, float]) -> Tuple[float, float]:
        box = self.page.locator(".zone-editor:has(.zone-list-wrap) .zone-canvas svg").bounding_box()
        return box["x"] + frac[0] * box["width"], box["y"] + frac[1] * box["height"]

    def draw_zone(self, kind: str, points: Sequence[Tuple[float, float]], name: str, *,
                  lane: Optional[str] = None, capacity: Optional[int] = None) -> None:
        page, h = self.page, self.h
        h.click(page.locator(".zone-new .zone-type-key", has_text=re.compile(rf"^{re.escape(kind)}$")), after=0.3)
        h.click(page.locator(".zone-new button.btn-primary"), after=0.4)
        canvas = page.locator(".zone-editor:has(.zone-list-wrap) .zone-canvas")
        self.scroll_to(canvas, top=128)
        for frac in points:
            x, y = self._canvas_point(frac)
            h.click_at(x, y, before=0.12, after=0.28)
        if len(points) > 2:                      # click the first point again to close the shape
            x, y = self._canvas_point(points[0])
            h.click_at(x, y, before=0.12, after=0.4)
        h.type(page.locator("#zone-name"), name)
        if lane is not None:
            h.type(page.locator("#zone-lane"), lane)
        if capacity is not None:
            h.type(page.locator("#zone-cap"), str(capacity))
        h.click(page.locator(".zone-form .zone-commit button.btn-primary"), after=0.3)
        self.wait("(n) => [...document.querySelectorAll('.zone-list-name')].some((e) => e.innerText.trim() === n)",
                  arg=name, timeout_s=15, what=f"zone '{name}' to be saved")
        h.pause(0.5)

    def zones(self) -> None:
        page, h = self.page, self.h
        self.nav("Cameras & zones")
        self.say("4 · Zones drawn by hand", "Analytics only run inside zones drawn on the real camera frame.")
        h.hover(page.locator(".adm-cams").first, dwell=1.2)
        h.click(page.locator("nav.adm-tabs button", has_text="Zones"), after=0.5)
        page.locator("#zone-camera").wait_for(timeout=15000)
        cam_value = lambda label: page.locator("#zone-camera").evaluate(  # noqa: E731
            "(el, t) => { const o = [...el.options].find((x) => x.textContent.trim().toLowerCase().startsWith(t)); return o ? o.value : null; }",
            label)
        self.pick(page.locator("#zone-camera"), value=cam_value("checkout"))
        self.wait("() => !!document.querySelector('.zone-editor:has(.zone-list-wrap) .zone-canvas img')", timeout_s=15, what="the checkout frame")
        self.draw_zone("Queue", ZONE_QUEUE, "Lane 1 queue", lane="1")
        self.draw_zone("Counter / till", ZONE_TILL, "Lane 1 till", lane="1")
        self.draw_zone("Crowd area", ZONE_FLOOR, "Checkout floor", capacity=12)
        self.draw_zone("Shelf / display", ZONE_SHELF, "Ice freezer")
        self.say("Entry line", "People crossing the line in the arrow direction count as visitors.")
        self.scroll_to(page.locator(".zone-editor:has(.zone-list-wrap) .zone-toolbar"), top=110)
        self.pick(page.locator("#zone-camera"), value=cam_value("entrance"))
        self.wait("() => document.querySelectorAll('.zone-list-row').length === 0 && !!document.querySelector('.zone-editor:has(.zone-list-wrap) .zone-canvas img')",
                  timeout_s=15, what="the entrance frame")
        self.draw_zone("Entry line", LINE_DOOR, "Mall entrance")

    def focus_and_floor(self) -> None:
        page, h = self.page, self.h
        self.nav("Live feeds")
        self.say("5 · Live zone figures", "Focus view: queue length, wait and occupancy update every 2 s.")
        self.scroll_to(page.locator(".ops-det-wall"), top=150)
        h.click(self.cam_module(3).get_by_role("button", name=re.compile(r"Focus")), after=0.6)
        page.locator(".ops-focus").wait_for(timeout=10000)
        self.wait("() => [...document.querySelectorAll('.ops-focus .ops-zone-big')].some((e) => /\\d/.test(e.innerText))",
                  timeout_s=20, what="live zone figures")
        self.park(760, 560)
        h.pause(5.0)
        pane = page.locator(".ops-focus-pane .ops-zone")
        for i in range(min(pane.count(), 3)):
            h.hover(pane.nth(i), dwell=1.6)
        h.pause(3.0)
        h.click(page.locator("button[aria-label='Close focus view']"), after=0.5)

        self.say("Entry line: people in and out", "Each person whose feet cross the door line is counted once, by direction.")
        h.click(self.cam_module(4).get_by_role("button", name=re.compile(r"Focus")), after=0.6)
        page.locator(".ops-focus").wait_for(timeout=10000)
        try:
            read = (r"() => { const d = [...document.querySelectorAll('.ops-focus-pane .ops-zone-stats div')]"
                    r".find((e) => /in\s*\/\s*out/i.test(e.innerText)); return d ? d.innerText.replace(/\s+/g, ' ') : ''; }")
            line_stat = page.locator(".ops-focus-pane .ops-zone-stats div").filter(has_text=re.compile(r"in\s*/\s*out", re.I)).first
            line_stat.wait_for(timeout=15000)
            before = page.evaluate(read)
            h.hover(line_stat, dwell=1.5)
            self.park(760, 560)
            # Watch until the next person crosses and the count goes up (the clip has crossings about every 20-45 s).
            self.wait("([js, was]) => { const now = eval(js)(); return !!now && now !== was; }", arg=[read, before],
                      timeout_s=55, what="the next line crossing")
            h.pause(1.0)
            h.hover(line_stat, dwell=3.0)
        finally:
            h.click(page.locator("button[aria-label='Close focus view']"), after=0.5)

        self.nav("Floor")
        self.say("6 · Queues, footfall, heatmap", "Measured from the zones just drawn; empty until people are seen.")
        self.tab("Queues")
        h.hover(page.locator("text=Median wait").first, dwell=2.5)
        h.hover(page.locator("text=Median service").first, dwell=2.0)
        self.tab("Footfall")
        self.park(1100, 520)
        h.pause(2.2)
        h.scroll(380)
        h.pause(1.4)
        self.tab("Heatmap")
        self.park(1000, 600)
        h.pause(2.4)
        self.tab("Rush hours")
        self.park(1000, 560)
        h.pause(2.2)
        self.tab("Shelves")
        self.park(1000, 560)
        h.pause(2.6)

    def shoppers(self) -> None:
        h = self.h
        self.nav("Shoppers")
        self.say("Mood and audience", "Read from faces on the till camera. Group totals only; small samples are held back.")
        self.park(1000, 520)
        h.pause(3.5)
        h.scroll(420)
        h.pause(2.2)
        h.scroll(-420)
        self.tab("Audience")
        self.park(1000, 520)
        h.pause(3.0)

    def products(self) -> None:
        page, h = self.page, self.h
        self.nav("Live feeds")
        self.say("7 · Product detection", "A shelf camera with the product model ticked, and a till camera that reads faces.")
        self.stop_feed(3)
        self.stop_feed(4)
        self.add_feed(5, CLIPS["shelf"], "shelf", reid=False, loop=True, extras=("Product detection",))
        self.add_feed(6, CLIPS["faces"], "tills", reid=False, loop=True, extras=("Emotion & demographics",))
        self.park()
        self.scroll_to(page.locator(".ops-det-wall"), top=150)
        h.hover(self.cam_module(5).locator(".ops-cammod-screen"), dwell=2.0)
        h.click(self.cam_module(5).get_by_role("button", name=re.compile(r"Focus")), after=0.6)
        page.locator(".ops-focus").wait_for(timeout=10000)
        self.park(1500, 620)
        h.pause(9.0)
        h.click(page.locator("button[aria-label='Close focus view']"), after=0.5)

    def fire(self) -> None:
        page, h = self.page, self.h
        self.nav("Live feeds")
        self.say("8 · Fire and smoke", "Another clip with fire watch on. Only feeds with fire watch can raise a fire alarm.")
        self.stop_feed(5)
        self.add_feed(7, CLIPS["fire"], "yard", reid=False, loop=True, extras=("Fire & smoke watch",))
        self.park()
        self.scroll_to(page.locator(".ops-det-wall"), top=150)
        h.hover(self.cam_module(7).locator(".ops-cammod-screen"), dwell=3.0)
        self.nav("Incidents")
        self.say("Alert with evidence", "The alarm is raised after several confirming frames; a snapshot and clip are stored encrypted.")
        row = page.locator(".ops-alert[role='listitem']").first
        row.wait_for(timeout=45000)
        h.hover(row, dwell=0.8)
        # The clip waits for the 5 s after the alarm; the row then shows its thumbnail by itself.
        self.wait("() => { const i = document.querySelector('.ops-alert[role=\"listitem\"] .ops-alert-evidence img'); "
                  "return !!i && i.complete && i.naturalWidth > 0; }", timeout_s=25, what="the evidence thumbnail")
        h.pause(1.0)
        h.click(page.locator(".ops-alert[role='listitem'] .ops-alert-what").first, after=0.6)
        dialog = page.get_by_role("dialog").first
        dialog.wait_for(timeout=10000)
        h.pause(1.2)
        # The dialog opens on the clip (4 s before the alarm to 5 s after), playing.
        try:
            page.wait_for_function("() => { const v = document.querySelector('[role=dialog] video'); "
                                   "return v && v.readyState >= 2; }", timeout=20000)
            video = dialog.locator("video").first
            if video.evaluate("(v) => v.paused"):
                video.evaluate("(v) => v.play()")
            box = video.bounding_box()
            h.move_to(box["x"] + box["width"] + 120, box["y"] + box["height"] / 2)
            h.pause(7.0)
        except Exception:
            self.warn("the evidence clip did not load")
        tabs = dialog.locator("[role='tablist'] [role='tab']")
        if tabs.count() > 1:
            h.click(tabs.nth(1), after=0.4)       # the snapshot, with the detection box
            h.pause(2.5)
        h.click(dialog.locator("button[aria-label='Close (Esc)']"), after=0.5)
        self.tab("Fire & smoke")
        self.park(1000, 520)
        h.pause(3.0)
        self.tab("Evidence")
        self.park(1000, 560)
        h.pause(2.5)
        h.scroll(700)                           # export panel: CSV / JSON of events, visits, alerts, identities
        h.pause(2.2)
        h.scroll(-700)

    def audit_and_close(self) -> None:
        page, h = self.page, self.h
        self.nav("System")
        self.say("9 · Security", "Every sign-in and change is chained with HMAC-SHA256; Verify re-checks the whole chain.")
        self.park(900, 560)
        h.pause(1.2)
        self.tab("Activity log")
        self.wait("() => /Chain (intact|broken)/.test(document.body.innerText)", timeout_s=60, what="the chain check")
        h.click(page.get_by_role("button", name=re.compile(r"Verify chain")).first, after=0.6)
        self.wait("() => ![...document.querySelectorAll('button')].some((b) => /Verifying/.test(b.innerText))",
                  timeout_s=60, what="the chain verification")
        h.pause(1.2)
        h.scroll(520)
        h.pause(1.4)
        self.tab("Account")
        self.park(1000, 520)
        h.pause(2.0)
        self.nav("Overview")
        self.say("The same overview, now measured", "Occupancy, visitors, queue wait and incidents - all from this session.")
        self.park(1500, 520)
        h.pause(4.0)
        h.scroll(620)
        h.pause(3.0)
        h.scroll(-620)
        h.pause(1.0)
        h.click(page.locator(".theme-toggle button", has_text="Dark"), after=0.6)   # the same console in the dark theme
        self.park(1500, 520)
        h.pause(2.6)
        h.click(page.locator(".theme-toggle button", has_text="Light"), after=0.6)
        self.say("OmniTrack AI", "End of demo")
        h.pause(1.6)

    def run(self, user: str, password: str) -> None:
        self.scene("sign in", lambda: self.sign_in(user, password))
        self.scene("empty overview", self.empty_overview)
        self.scene("re-id feeds", self.reid_feeds)
        self.scene("journeys", self.journeys)
        self.scene("store feeds", self.store_feeds)
        self.scene("zones", self.zones)
        self.scene("focus and floor", self.focus_and_floor)
        self.scene("products", self.products)
        self.scene("fire", self.fire)
        self.scene("shoppers", self.shoppers)
        self.scene("audit and close", self.audit_and_close)


# ─────────────────────────────────────────────────────────────────────────────
# Recording
# ─────────────────────────────────────────────────────────────────────────────


def screen_size() -> Tuple[int, int]:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    u = ctypes.windll.user32
    return u.GetSystemMetrics(0), u.GetSystemMetrics(1)


class RealPointer:
    """The real Windows mouse pointer, kept on top of the walkthrough's pointer (screen take only).

    The page-to-screen mapping is measured, not assumed: the pointer is put on two screen points and the
    page reports where it saw it, which accounts for the tab strip, the address bar and display scaling.
    """

    def __init__(self, page):
        self.page, self.u = page, ctypes.windll.user32
        page.evaluate("() => { window.__otCal = null; addEventListener('mousemove', "
                      "(e) => { window.__otCal = [e.clientX, e.clientY]; }, true); }")
        sw, sh = screen_size()
        seen = []
        for sx, sy in ((sw // 3, sh // 2), (2 * sw // 3, 3 * sh // 4)):
            page.evaluate("() => { window.__otCal = null; }")
            self.u.SetCursorPos(sx - 9, sy - 9)
            page.wait_for_timeout(120)
            self.u.SetCursorPos(sx, sy)
            page.wait_for_function("() => !!window.__otCal", timeout=5000)
            page.wait_for_timeout(200)
            seen.append(((sx, sy), page.evaluate("() => window.__otCal")))
        (s1, c1), (s2, c2) = seen
        self.kx = (s2[0] - s1[0]) / (c2[0] - c1[0])
        self.ky = (s2[1] - s1[1]) / (c2[1] - c1[1])
        self.ox, self.oy = s1[0] - c1[0] * self.kx, s1[1] - c1[1] * self.ky
        self.page_xy = tuple(c2)

    def follow(self, x: float, y: float) -> None:
        self.u.SetCursorPos(int(round(self.ox + x * self.kx)), int(round(self.oy + y * self.ky)))

    # -- real input, for the browser's own address bar (the page cannot reach it) --
    def glide(self, sx: int, sy: int, seconds: float = 0.7) -> None:
        pt = wintypes.POINT()
        self.u.GetCursorPos(ctypes.byref(pt))
        n = max(10, int(seconds * 60))
        for i in range(1, n + 1):
            e = 1 - (1 - i / n) ** 3
            self.u.SetCursorPos(int(pt.x + (sx - pt.x) * e), int(pt.y + (sy - pt.y) * e))
            time.sleep(seconds / n)

    def click(self) -> None:
        self.u.mouse_event(0x0002, 0, 0, 0, 0)
        time.sleep(0.07)
        self.u.mouse_event(0x0004, 0, 0, 0, 0)

    def type(self, text: str, rng: random.Random) -> None:
        for ch in text:
            _send_key(0, ord(ch), 0x0004)
            _send_key(0, ord(ch), 0x0004 | 0x0002)
            time.sleep(rng.uniform(0.05, 0.13))

    def enter(self) -> None:
        _send_key(0x0D, 0, 0)
        _send_key(0x0D, 0, 0x0002)


class _KI(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MI(ctypes.Structure):       # only here so the union has the size Windows expects
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _IU(ctypes.Union):
    _fields_ = [("ki", _KI), ("mi", _MI)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _IU)]


def _send_key(vk: int, scan: int, flags: int) -> None:
    inp = _INPUT(type=1, u=_IU(ki=_KI(vk, scan, flags, 0, 0)))
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))


def demo_window_in_front(marker: str) -> bool:
    """True when the foreground window is the demo's browser (its title carries `marker`).

    Real mouse and keyboard input goes to whatever is in front, so nothing is sent unless this holds.
    """
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = wintypes.HWND
    hwnd = u.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(hwnd, buf, 512)
    return marker.lower() in buf.value.lower()


def screen_is_capturable() -> bool:
    """False when the desktop grabs as pure black (DRM video on screen, locked session, display off)."""
    from screen_capture import ScreenGrabber

    return int(ScreenGrabber(480, 270).grab().max()) > 8


def record(args, user: str, password: str, api: Api) -> Path:
    from playwright.sync_api import sync_playwright

    out_dir = OUT_ROOT / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    video = out_dir / ("omnitrack_jury_demo.mp4" if args.capture == "screen" else "omnitrack_jury_demo.webm")
    stop_flag = out_dir / "stop.flag"
    cap: Optional[subprocess.Popen] = None
    demo: Optional[Demo] = None

    with sync_playwright() as p:
        if args.capture == "screen":
            sw, sh = screen_size()
            browser = p.chromium.launch(
                channel="msedge", headless=False,
                args=["--start-maximized", f"--force-device-scale-factor={sw / W:.4f}", "--no-first-run",
                      "--disable-infobars", "--hide-crash-restore-bubble", "--disable-features=Translate"],
                ignore_default_args=["--enable-automation"])
            context = browser.new_context(no_viewport=True)
        else:
            browser = p.chromium.launch(channel="msedge", headless=args.headless)
            ph = args.page_height
            context = browser.new_context(viewport={"width": W, "height": ph}, device_scale_factor=1,
                                          record_video_dir=str(out_dir / "_raw"), record_video_size={"width": W, "height": ph})
        if args.capture == "page":
            context.add_init_script(CURSOR_JS)      # the screen take shows the real mouse pointer instead
        context.set_default_timeout(15000)
        page = context.new_page()
        try:
            if args.capture == "screen":
                marker = "New tab​"       # looks like an ordinary new tab; the hidden character identifies it
                page.goto("about:blank")
                page.evaluate("(t) => { document.title = t; }", marker)
                page.bring_to_front()
                page.wait_for_timeout(1500)
                if not demo_window_in_front(marker):
                    raise SystemExit("The demo browser is not the window in front (another full-screen app is). "
                                     "Nothing was clicked or typed. Close or minimise the other app and run again.")
                pointer = RealPointer(page)
                vw = page.evaluate("() => [innerWidth, innerHeight]")
                log(f"page area {vw[0]}x{vw[1]} CSS px; it starts {pointer.oy:.0f} px below the top of the screen")
                if abs(vw[0] - W) > 40:
                    log(f"WARNING: the page is {vw[0]} CSS px wide, expected {W}")
                if not screen_is_capturable():
                    raise SystemExit("The screen grabs as black (protected video playing, or the session is locked). "
                                     "Close Netflix or other DRM video and run again.")
                cap = subprocess.Popen([sys.executable, str(Path(__file__).with_name("screen_capture.py")), str(video),
                                        "--stop-file", str(stop_flag), "--fps", str(args.fps), "--size", f"{W}x{H}",
                                        "--max-seconds", str(LIMIT_S + 120)])
                page.wait_for_timeout(700)
            demo = Demo(page, args.ui, args.speed, captions=not args.no_captions)
            if args.capture == "screen":
                demo.h.on_move = pointer.follow
                demo.h.x, demo.h.y = pointer.page_xy

                def open_app() -> None:          # click the address bar, type the address, Enter: like a person
                    address = args.ui.split("://", 1)[-1]
                    if not demo_window_in_front(marker):
                        log("WARNING: the demo browser lost the foreground; opening the app without typing")
                        page.goto(args.ui + "/login", wait_until="domcontentloaded")
                        return
                    pointer.glide(int(sw * 0.24), int(pointer.oy * 0.72))
                    time.sleep(0.25)
                    pointer.click()
                    time.sleep(0.5)
                    pointer.type(address, demo.h.rng)
                    time.sleep(0.4)
                    pointer.enter()
                    try:
                        page.wait_for_url(re.compile(re.escape(address)), timeout=8000)
                    except Exception:
                        log("WARNING: typing in the address bar did not open the app; opening it directly")
                        page.goto(args.ui + "/login", wait_until="domcontentloaded")

                demo.open_app = open_app
            demo.run(user, password)
        finally:
            if cap is not None:
                stop_flag.write_text("stop")
                try:
                    cap.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    cap.kill()
                stop_flag.unlink(missing_ok=True)
            raw = page.video if args.capture == "page" else None
            context.close()
            if raw is not None:
                try:
                    raw.save_as(str(video))
                    raw.delete()
                    (out_dir / "_raw").rmdir()
                except Exception as e:
                    log(f"WARNING: could not save the page video: {e}")
            browser.close()
            try:
                api.stop_all_feeds()
            except Exception as e:
                log(f"WARNING: could not stop the feeds: {e}")

    if demo is not None:
        total = demo.t()
        (out_dir / "run.json").write_text(json.dumps({
            "finished_at": datetime.now().isoformat(timespec="seconds"), "capture": args.capture,
            "video": video.name if video.is_file() else None, "duration_s": total,
            "within_limit": total <= LIMIT_S, "scenes": demo.scenes, "warnings": demo.warnings,
        }, indent=2), encoding="utf-8")
        log(f"{len(demo.scenes)} scenes, {len(demo.warnings)} warning(s), {total:.0f} s "
            f"({'within' if total <= LIMIT_S else 'OVER'} the 10-minute limit)")
    return out_dir


def main() -> int:
    ap = argparse.ArgumentParser(description="Record the OmniTrack AI jury demo through the real UI.")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--ui", default="http://localhost:5173")
    ap.add_argument("--capture", choices=("screen", "page"), default="screen")
    ap.add_argument("--headless", action="store_true", help="only with --capture page (rehearsal)")
    ap.add_argument("--page-height", type=int, default=960,
                    help="page height for --capture page: what is left of 1080 under the tab strip, address bar and taskbar")
    ap.add_argument("--fps", type=float, default=24.0, help="frame rate of the screen recording")
    ap.add_argument("--speed", type=float, default=1.1, help="pointer/typing/pauses speed (1.2 = 20 %% faster)")
    ap.add_argument("--no-captions", action="store_true", help="no chapter captions at the bottom of the page")
    ap.add_argument("--no-warmup", action="store_true", help="do not load the models before recording")
    ap.add_argument("--allow-existing", action="store_true", help="run even if cameras already exist")
    args = ap.parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    user, password = os.environ.get("OMNITRACK_DEMO_USER", "").strip(), os.environ.get("OMNITRACK_DEMO_PASSWORD", "")
    if not user or not password:
        sys.exit("Set OMNITRACK_DEMO_USER and OMNITRACK_DEMO_PASSWORD (the password is never printed).")
    if args.headless and args.capture == "screen":
        sys.exit("--headless needs --capture page (the screen recording shows a real window).")
    try:
        requests.get(args.api.rstrip("/") + "/api/health", timeout=10)
        requests.get(args.ui, timeout=10)
    except requests.RequestException:
        sys.exit("Backend (:8000) or frontend (:5173) is not reachable. Start both first.")
    api = Api(args.api, user, password)
    try:
        preflight(api, args.allow_existing)
        if not args.no_warmup:
            warm_up(api)
        out = record(args, user, password, api)
        print(f"\nOutput folder: {out}")
        return 0
    finally:
        api.logout()


if __name__ == "__main__":
    sys.exit(main())
