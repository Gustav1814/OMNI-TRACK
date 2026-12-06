"""
Record the real Windows desktop to a video file (no extra software: GDI screen grab + OpenCV).

Used by record_jury_demo.py so the jury video shows the whole screen of a real, visible browser.
The primary screen is copied at native size and scaled to the output size, frames are written at a constant rate that
follows wall time (a late frame is repeated, never dropped from the timeline).

    python scripts/screen_capture.py out.mp4 --stop-file stop.flag [--fps 20] [--size 1920x1080]

Stops when the stop file appears (or on Ctrl+C). GDI does not copy the mouse pointer, so the current
pointer (arrow, hand, text bar ...) is drawn onto each frame at its real position.
"""
from __future__ import annotations

import argparse
import ctypes
import sys
import time
from ctypes import wintypes
from pathlib import Path

import cv2
import numpy as np

SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
BI_RGB = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hCursor", wintypes.HANDLE), ("pt", POINT)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]


class ScreenGrabber:
    """Grabs the primary screen, scaled to (width, height), as a BGR numpy array."""

    def __init__(self, width: int, height: int):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)   # real pixels, not DPI-virtualised
        except Exception:
            pass
        self.user32, self.gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
        for fn, res, args in (
            (self.user32.GetDC, wintypes.HDC, [wintypes.HWND]),
            (self.gdi32.CreateCompatibleDC, wintypes.HDC, [wintypes.HDC]),
            (self.gdi32.CreateCompatibleBitmap, wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]),
            (self.gdi32.SelectObject, wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
        ):
            fn.restype, fn.argtypes = res, args
        self.gdi32.BitBlt.argtypes = [wintypes.HDC] + [ctypes.c_int] * 4 + [wintypes.HDC] + [ctypes.c_int] * 2 + [wintypes.DWORD]
        self.gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                         ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        self.w, self.h = width, height
        self.sw, self.sh = self.user32.GetSystemMetrics(0), self.user32.GetSystemMetrics(1)
        self.screen = self.user32.GetDC(None)
        self.mem = self.gdi32.CreateCompatibleDC(self.screen)
        # Copy at native size (fast), then scale with OpenCV (area filter: clean small text).
        self.bmp = self.gdi32.CreateCompatibleBitmap(self.screen, self.sw, self.sh)
        self.gdi32.SelectObject(self.mem, self.bmp)
        self.info = BITMAPINFOHEADER()
        self.info.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        self.info.biWidth, self.info.biHeight = self.sw, -self.sh    # top-down rows
        self.info.biPlanes, self.info.biBitCount, self.info.biCompression = 1, 32, BI_RGB
        self.buf = np.empty((self.sh, self.sw, 4), np.uint8)
        self.user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
        self.user32.GetIconInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ICONINFO)]
        self.user32.DrawIconEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.HANDLE, ctypes.c_int,
                                           ctypes.c_int, wintypes.UINT, wintypes.HANDLE, wintypes.UINT]
        self.gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        self._hot: dict = {}

    def _draw_pointer(self) -> None:
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not self.user32.GetCursorInfo(ctypes.byref(ci)) or not (ci.flags & 1) or not ci.hCursor:
            return
        hot = self._hot.get(ci.hCursor)
        if hot is None:
            ii = ICONINFO()
            hot = (0, 0)
            if self.user32.GetIconInfo(ci.hCursor, ctypes.byref(ii)):
                hot = (int(ii.xHotspot), int(ii.yHotspot))
                for bmp in (ii.hbmMask, ii.hbmColor):
                    if bmp:
                        self.gdi32.DeleteObject(bmp)
            self._hot[ci.hCursor] = hot
        self.user32.DrawIconEx(self.mem, ci.pt.x - hot[0], ci.pt.y - hot[1], ci.hCursor, 0, 0, 0, None, 3)

    def grab(self) -> np.ndarray:
        self.gdi32.BitBlt(self.mem, 0, 0, self.sw, self.sh, self.screen, 0, 0, SRCCOPY)
        self._draw_pointer()
        self.gdi32.GetDIBits(self.mem, self.bmp, 0, self.sh, self.buf.ctypes.data, ctypes.byref(self.info), DIB_RGB_COLORS)
        frame = self.buf
        if (self.sw, self.sh) != (self.w, self.h):
            frame = cv2.resize(frame, (self.w, self.h), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)


def record(out: Path, stop_file: Path, fps: float, width: int, height: int, max_seconds: float) -> int:
    grabber = ScreenGrabber(width, height)
    fourcc = "mp4v" if out.suffix.lower() == ".mp4" else "VP80"
    writer = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*fourcc), fps, (width, height))
    if not writer.isOpened():
        print(f"cannot open a {fourcc} writer for {out}", file=sys.stderr)
        return 2
    step, origin, k, grabs = 1.0 / fps, time.perf_counter(), 0, 0
    frame = grabber.grab()
    try:
        while not stop_file.exists() and k * step < max_seconds:
            target = origin + k * step
            now = time.perf_counter()
            if now < target:
                time.sleep(min(target - now, 0.02))
                continue
            if now - target < step:           # on time: take a new frame; when late, repeat the last one
                frame = grabber.grab()
                grabs += 1
            writer.write(frame)
            k += 1
    except KeyboardInterrupt:
        pass
    finally:
        writer.release()
    print(f"{out.name}: {k} frames at {fps:g} fps ({k * step:.1f} s), {grabs} distinct grabs, screen {grabber.sw}x{grabber.sh}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Record the Windows desktop to a video file.")
    ap.add_argument("out", type=Path)
    ap.add_argument("--stop-file", type=Path, required=True, help="recording stops when this file exists")
    ap.add_argument("--fps", type=float, default=20.0)
    ap.add_argument("--size", default="1920x1080")
    ap.add_argument("--max-seconds", type=float, default=900.0)
    args = ap.parse_args()
    w, h = (int(v) for v in args.size.lower().split("x"))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    return record(args.out, args.stop_file, args.fps, w, h, args.max_seconds)


if __name__ == "__main__":
    sys.exit(main())
