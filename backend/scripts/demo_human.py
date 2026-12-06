"""
Human-looking interaction helpers for the recorded walkthrough (Playwright, sync API).

The recorded video only contains page pixels, so a cursor is drawn INSIDE the page: an arrow that
follows every real mouse event, with a ripple on click. Movement is curved and eased with a little
hand jitter, typing has per-key timing, scrolling is stepped. Nothing here changes app behaviour:
every click and key press is a real Playwright input event on the real UI.
"""
from __future__ import annotations

import math
import random
import time
from typing import Optional, Tuple

CURSOR_JS = r"""
(() => {
  if (window.__otCursor) return;
  window.__otCursor = true;
  const mk = () => {
    if (document.getElementById('ot-cursor')) return;
    const c = document.createElement('div');
    c.id = 'ot-cursor';
    c.innerHTML = '<svg width="26" height="26" viewBox="0 0 26 26"><path d="M3 2 L3 21 L8.2 16.4 L11.6 24 L15 22.5 L11.7 15.2 L19 15.2 Z" fill="#ffffff" stroke="#111111" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    Object.assign(c.style, {position: 'fixed', left: '0px', top: '0px', width: '26px', height: '26px',
      zIndex: 2147483647, pointerEvents: 'none', transform: 'translate(-3px,-2px)',
      filter: 'drop-shadow(0 2px 3px rgba(0,0,0,.45))', transition: 'opacity .2s'});
    document.documentElement.appendChild(c);
    const x = window.__otX ?? innerWidth / 2, y = window.__otY ?? innerHeight / 2;
    c.style.left = x + 'px'; c.style.top = y + 'px';
  };
  const move = (e) => {
    window.__otX = e.clientX; window.__otY = e.clientY;
    const c = document.getElementById('ot-cursor'); if (!c) return;
    c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px';
  };
  const ripple = (e) => {
    const r = document.createElement('div');
    Object.assign(r.style, {position: 'fixed', left: (e.clientX - 18) + 'px', top: (e.clientY - 18) + 'px',
      width: '36px', height: '36px', borderRadius: '50%', zIndex: 2147483646, pointerEvents: 'none',
      border: '2px solid rgba(255,122,48,.95)', background: 'rgba(255,122,48,.18)',
      transform: 'scale(.4)', opacity: '1', transition: 'transform .45s ease-out, opacity .45s ease-out'});
    document.documentElement.appendChild(r);
    requestAnimationFrame(() => { r.style.transform = 'scale(1.35)'; r.style.opacity = '0'; });
    setTimeout(() => r.remove(), 520);
    const c = document.getElementById('ot-cursor');
    if (c) { c.style.transform = 'translate(-3px,-2px) scale(.86)'; setTimeout(() => c.style.transform = 'translate(-3px,-2px)', 140); }
  };
  addEventListener('mousemove', move, true);
  addEventListener('mousedown', ripple, true);
  if (document.readyState === 'loading') addEventListener('DOMContentLoaded', mk); else mk();
  new MutationObserver(mk).observe(document.documentElement, {childList: true});
})();
"""

CHAPTER_JS = r"""
([title, sub]) => {
  let el = document.getElementById('ot-chapter');
  if (!el) {
    el = document.createElement('div'); el.id = 'ot-chapter';
    Object.assign(el.style, {position: 'fixed', left: '28px', bottom: '28px', zIndex: 2147483645,
      pointerEvents: 'none', padding: '12px 18px 13px', borderRadius: '12px',
      background: 'rgba(10,10,12,.86)', border: '1px solid rgba(255,255,255,.12)',
      boxShadow: '0 12px 32px -12px rgba(0,0,0,.8)', color: '#f4f5f7',
      font: '600 17px/1.25 Geist Variable, system-ui, sans-serif', maxWidth: '640px',
      opacity: '0', transform: 'translateY(8px)', transition: 'opacity .35s ease, transform .35s ease'});
    document.documentElement.appendChild(el);
  }
  el.innerHTML = '<div style="display:flex;align-items:center;gap:10px"><span style="width:8px;height:8px;border-radius:50%;background:#ff6b2c;box-shadow:0 0 10px #ff6b2c"></span>'
    + title + '</div>' + (sub ? '<div style="margin-top:4px;font-weight:400;font-size:14px;color:#a9adb7">' + sub + '</div>' : '');
  requestAnimationFrame(() => { el.style.opacity = '1'; el.style.transform = 'none'; });
}
"""

HIDE_CHAPTER_JS = "() => { const el = document.getElementById('ot-chapter'); if (el) { el.style.opacity = '0'; } }"


class Human:
    """Moves a visible cursor and drives the page like a person would."""

    def __init__(self, page, speed: float = 1.0, seed: int = 7):
        self.page = page
        self.speed = max(0.3, speed)
        self.x, self.y = 960.0, 540.0
        self.rng = random.Random(seed)
        self.on_move = None      # optional callable(x, y): mirror each step (e.g. the real mouse pointer)

    # ── timing ──────────────────────────────────────────────────────
    def pause(self, seconds: float) -> None:
        self.page.wait_for_timeout(int(1000 * seconds / self.speed))

    def think(self, lo: float = 0.25, hi: float = 0.6) -> None:
        self.pause(self.rng.uniform(lo, hi))

    # ── pointer ─────────────────────────────────────────────────────
    def move_to(self, x: float, y: float, duration: Optional[float] = None) -> None:
        """Curved, eased move with slight jitter (cubic Bezier from the current point)."""
        sx, sy = self.x, self.y
        dist = math.hypot(x - sx, y - sy)
        if dist < 1:
            return
        dur = duration if duration is not None else min(1.1, 0.28 + dist / 1400.0)
        steps = max(8, int(dur * 60 / self.speed))
        # control points pushed sideways for a natural arc
        nx, ny = -(y - sy) / dist, (x - sx) / dist
        bend = self.rng.uniform(-0.18, 0.18) * dist
        c1 = (sx + (x - sx) * 0.3 + nx * bend, sy + (y - sy) * 0.3 + ny * bend)
        c2 = (sx + (x - sx) * 0.75 + nx * bend * 0.4, sy + (y - sy) * 0.75 + ny * bend * 0.4)
        for i in range(1, steps + 1):
            t = i / steps
            e = 1 - (1 - t) ** 3 if t < 0.92 else t  # ease-out, settle at the end
            px = (1 - e) ** 3 * sx + 3 * (1 - e) ** 2 * e * c1[0] + 3 * (1 - e) * e ** 2 * c2[0] + e ** 3 * x
            py = (1 - e) ** 3 * sy + 3 * (1 - e) ** 2 * e * c1[1] + 3 * (1 - e) * e ** 2 * c2[1] + e ** 3 * y
            if i < steps:
                px += self.rng.uniform(-0.6, 0.6)
                py += self.rng.uniform(-0.6, 0.6)
            self.page.mouse.move(px, py)
            if self.on_move is not None:
                self.on_move(px, py)
            self.page.wait_for_timeout(int(1000 * dur / steps / self.speed))
        self.x, self.y = x, y

    def _center(self, locator) -> Tuple[float, float]:
        locator.scroll_into_view_if_needed(timeout=8000)
        self.page.wait_for_timeout(120)
        box = locator.bounding_box()
        if not box:
            raise RuntimeError("element has no box (hidden?)")
        # aim a little off-centre, like a hand would
        return (box["x"] + box["width"] * self.rng.uniform(0.42, 0.58),
                box["y"] + box["height"] * self.rng.uniform(0.42, 0.6))

    def hover(self, locator, dwell: float = 0.6) -> None:
        self._aim(locator)
        self.pause(dwell)

    def _aim(self, locator) -> None:
        """Move onto the element; if the page shifted meanwhile (a banner appeared), correct the aim."""
        x, y = self._center(locator)
        self.move_to(x, y)
        for _ in range(3):
            box = locator.bounding_box()
            if not box or (box["x"] + 2 <= self.x <= box["x"] + box["width"] - 2
                           and box["y"] + 2 <= self.y <= box["y"] + box["height"] - 2):
                return
            x, y = self._center(locator)
            self.move_to(x, y, duration=0.22)

    def click(self, locator, before: float = 0.18, after: float = 0.45) -> None:
        self._aim(locator)
        self.pause(before)
        self.page.mouse.down()
        self.page.wait_for_timeout(int(70 / self.speed))
        self.page.mouse.up()
        self.pause(after)

    def click_at(self, x: float, y: float, before: float = 0.15, after: float = 0.35) -> None:
        self.move_to(x, y)
        self.pause(before)
        self.page.mouse.down()
        self.page.wait_for_timeout(int(70 / self.speed))
        self.page.mouse.up()
        self.pause(after)

    # ── keyboard ────────────────────────────────────────────────────
    def type(self, locator, text: str, clear: bool = True) -> None:
        for attempt in range(3):
            self.click(locator, after=0.2)
            if locator.evaluate("(el) => el === document.activeElement"):
                break                    # the click landed in the field
        else:
            locator.focus()
        if clear:
            self.page.keyboard.press("Control+A")
            self.page.keyboard.press("Delete")
        for ch in text:
            self.page.keyboard.type(ch)
            self.page.wait_for_timeout(int(self.rng.uniform(45, 110) / self.speed))
        self.think()

    def select(self, locator, label: Optional[str] = None, value: Optional[str] = None) -> None:
        """Native <select>: move there, click it, then choose (the OS list is not in the recording)."""
        self.click(locator, after=0.25)
        if value is not None:
            locator.select_option(value=value)
        else:
            locator.select_option(label=label)
        self.page.keyboard.press("Escape")
        self.think()

    # ── scrolling ───────────────────────────────────────────────────
    def scroll(self, dy: float, steps: int = 12) -> None:
        for _ in range(steps):
            self.page.mouse.wheel(0, dy / steps)
            self.page.wait_for_timeout(int(28 / self.speed))
        self.think(0.3, 0.6)

    # ── chapter overlay ─────────────────────────────────────────────
    def chapter(self, title: str, sub: str = "", hold: float = 0.0) -> None:
        self.page.evaluate(CHAPTER_JS, [title, sub])
        if hold:
            self.pause(hold)

    def hide_chapter(self) -> None:
        self.page.evaluate(HIDE_CHAPTER_JS)


def new_recorded_context(browser, out_dir: str, width: int = 1920, height: int = 1080, theme: str = "dark"):
    """A 1920x1080 context that records video and always shows the cursor."""
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        record_video_dir=out_dir,
        record_video_size={"width": width, "height": height},
        device_scale_factor=1,
    )
    ctx.add_init_script(CURSOR_JS)
    ctx.add_init_script("try{localStorage.setItem('omnitrack-theme','%s')}catch(e){}" % theme)
    return ctx


def wait_quiet(page, ms: int = 600) -> None:
    """Let network-driven UI settle without blocking forever on long polling."""
    try:
        page.wait_for_load_state("networkidle", timeout=4000)
    except Exception:
        pass
    page.wait_for_timeout(ms)


if __name__ == "__main__":
    # Smoke test: open the login page, draw the cursor, move around, record 4 s.
    import sys, tempfile
    from playwright.sync_api import sync_playwright
    out = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        ctx = new_recorded_context(b, out)
        pg = ctx.new_page(); h = Human(pg)
        pg.goto("http://localhost:5173/login"); wait_quiet(pg)
        h.chapter("Smoke test", "cursor, movement, ripple")
        h.move_to(300, 300); h.click_at(900, 500); h.move_to(1500, 800); h.pause(1)
        ctx.close(); b.close()
    print("video in", out)
