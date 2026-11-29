"""Live pipeline throughput per camera (run LAST, on the demo machine).

Proposal criterion: >= 20 processed FPS per camera with 4 cameras at 720p.

Method: the backend must already be running with the cameras streaming (e.g.
4 recorded 720p clips added as file cameras in Settings), started with fps=30
(the default PROCESSING_FPS=6 would cap the measurement). This script only
reads the read-only GET /api/pipeline/health endpoint (login required: put an
access token in the OMNITRACK_EVAL_TOKEN environment variable) every
--interval seconds for --duration seconds and reports, per camera, the median
processed_fps over the window; the primary number is the slowest camera.
Samples where a camera is not "ok" are counted and reported, not dropped.
Specialist models run per feed (add_camera specialists=..., default
DEFAULT_FEED_SPECIALISTS): each camera's selection is recorded, so compare runs
only with the same selection. Also recorded: inference-worker utilisation and
batch sizes, person/Re-ID batch latency, and nvidia-smi GPU utilisation/power.

    python eval/throughput.py --url http://localhost:8000 --duration 120
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request

import numpy as np

from common import base_parser, log, write_result


def fetch(url: str) -> dict:
    # The API requires a login; pass an access token in OMNITRACK_EVAL_TOKEN (never logged).
    token = os.environ.get("OMNITRACK_EVAL_TOKEN", "").strip()
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"} if token else {})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


class GpuSampler:
    """Samples ``nvidia-smi`` utilisation / power / memory every ``interval_ms`` while running.
    Records nothing (``available`` False) when nvidia-smi is not on PATH."""

    def __init__(self, interval_ms: int = 500):
        self.interval_ms = int(interval_ms)
        self.rows: list[tuple[float, float, float]] = []  # (util %, power W, memory MiB)
        self.available = shutil.which("nvidia-smi") is not None
        self._proc: subprocess.Popen | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if not self.available:
            return
        self._proc = subprocess.Popen(
            ["nvidia-smi", "--query-gpu=utilization.gpu,power.draw,memory.used",
             "--format=csv,noheader,nounits", f"-lms={self.interval_ms}"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        )
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        for line in self._proc.stdout:  # type: ignore[union-attr]
            try:
                util, power, mem = (float(v) for v in line.strip().split(",")[:3])
            except ValueError:
                continue
            self.rows.append((util, power, mem))

    def stop(self) -> dict | None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if not self.rows:
            return None
        a = np.array(self.rows, dtype=float)
        return {
            "samples": len(self.rows), "interval_ms": self.interval_ms,
            "util_pct_mean": round(float(a[:, 0].mean()), 1), "util_pct_p50": round(float(np.median(a[:, 0])), 1),
            "util_pct_p95": round(float(np.percentile(a[:, 0], 95)), 1),
            "power_w_mean": round(float(a[:, 1].mean()), 1), "memory_mib_max": round(float(a[:, 2].max()), 0),
        }


def _worker_summary(health: dict) -> dict:
    """Inference-worker stats (utilisation, batch sizes, queue, starvation) from /api/pipeline/health."""
    workers = health.get("inference_workers") or {}
    if not workers and health.get("inference_worker"):
        workers = {"inference-worker": health["inference_worker"]}
    keep = ("utilisation_10s", "avg_detect_batch", "avg_group_batch", "expected_batch", "coalesce_ms",
            "cuda_stream", "queue_depth", "starved_served", "jobs", "errors")
    return {name: {k: w.get(k) for k in keep if k in w} for name, w in workers.items()}


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--duration", type=float, default=120.0)
    p.add_argument("--interval", type=float, default=2.0)
    p.add_argument("--warmup", type=float, default=20.0, help="seconds ignored at the start")
    p.add_argument("--hardware-note", default="", help="e.g. 'RTX 3060 Ti demo PC' when run remotely")
    args = p.parse_args()
    started = time.time()
    endpoint = args.url.rstrip("/") + "/api/pipeline/health"
    try:
        first = fetch(endpoint)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"Backend not reachable at {endpoint}: {exc}") from exc
    if not first.get("cameras"):
        raise SystemExit("Pipeline reports no cameras - start the camera streams first.")
    time.sleep(args.warmup)
    samples: dict[int, list[float]] = {}
    not_ok: dict[int, int] = {}
    meta: dict[int, dict] = {}
    util: dict[str, list[float]] = {}  # worker name -> utilisation_10s samples
    gpu = GpuSampler()
    gpu.start()
    health: dict = {}
    t_end = time.time() + args.duration
    while time.time() < t_end:
        health = fetch(endpoint)
        for name, w in _worker_summary(health).items():
            if w.get("utilisation_10s") is not None:
                util.setdefault(name, []).append(float(w["utilisation_10s"]))
        cams = health.get("cameras") or {}
        for cam in (cams.values() if isinstance(cams, dict) else cams):  # {camera_id: health}
            cid = cam["camera_id"]
            samples.setdefault(cid, []).append(float(cam.get("processed_fps") or 0.0))
            healthy = cam.get("connected", True) and not cam.get("finished") and not cam.get("errors_last_min")
            not_ok[cid] = not_ok.get(cid, 0) + (not healthy)
            meta[cid] = {"zone": cam.get("zone"), "target_fps": cam.get("target_fps"),
                         "source_fps": cam.get("source_fps"), "frames_dropped": cam.get("frames_dropped"),
                         "stage_latency_ms": cam.get("stage_latency_ms"), "specialists": cam.get("specialists")}
        time.sleep(args.interval)
    gpu_stats = gpu.stop()
    person = (health.get("models") or {}).get("person") or {}
    reid_model = (health.get("models") or {}).get("reid") or {}
    workers = {
        name: {**w, "utilisation_10s_median": round(float(np.median(util[name])), 3) if util.get(name) else None}
        for name, w in _worker_summary(health).items()
    }
    per_cam = {
        str(cid): {"median_fps": round(float(np.median(v)), 2), "min_fps": round(float(np.min(v)), 2),
                   "samples": len(v), "samples_not_ok": not_ok[cid], **meta[cid]}
        for cid, v in samples.items()
    }
    slowest = min(c["median_fps"] for c in per_cam.values())
    log(f"per camera: {per_cam}")
    write_result(
        "throughput",
        value=slowest,
        metrics={"min_camera_median_fps": slowest, "n_cameras": len(per_cam), "per_camera": per_cam,
                 "window_s": args.duration, "hardware_note": args.hardware_note or None,
                 "inference_workers": workers,
                 "person_batch_latency_ms_p50": person.get("batch_latency_ms_p50"),
                 "person_model": {k: person.get(k) for k in ("model", "backend", "imgsz", "half") if k in person},
                 "reid_batch_latency_ms_p50": reid_model.get("batch_latency_ms_p50"),
                 "gpu": gpu_stats if gpu_stats else ("nvidia-smi not found" if not gpu.available else "no samples")},
        dataset={"name": f"{len(per_cam)} live camera streams", "split": f"{args.duration:g}s window",
                 "source": endpoint, "n_items": len(per_cam)},
        model={"name": "running OmniTrack pipeline"},
        device=None,
        started=started,
        notes=["hardware below is the machine that ran this script; it must be the backend host."],
    )


if __name__ == "__main__":
    main()
