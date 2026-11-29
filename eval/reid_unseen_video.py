"""Re-ID on unseen multi-camera video, through the running app (generalisation check).

Plays two synchronised cameras of a clip set the models never saw - by default the EPFL
multi-camera 'laboratory' sequence (4 people, 4 overlapping views; CVLab-EPFL, research use)
- as file cameras with Re-ID on, NO topology configured and NO extra models, exactly as a user
adding two arbitrary videos would. Afterwards it reads the identity gallery and reports how many
global identities were created and how many were seen on both cameras. With N people in the
scene, an ideal result is N identities, each on both cameras.

Needs the backend running and an admin login in OMNITRACK_EVAL_USER / OMNITRACK_EVAL_PASSWORD.

    python eval/reid_unseen_video.py --people 4
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from urllib.parse import urlencode

from common import base_parser, log, write_result

CLIPS = ["epfl/4p-c0.avi", "epfl/4p-c1.avi"]


class Api:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        body = self.call("/api/auth/login", {"username": os.environ["OMNITRACK_EVAL_USER"],
                                             "password": os.environ["OMNITRACK_EVAL_PASSWORD"]})
        self.token = body["access_token"]

    def call(self, path: str, body=None, method=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     method=method, headers={"Content-Type": "application/json",
                                                             **({"Authorization": f"Bearer {self.token}"}
                                                                if getattr(self, "token", None) else {})})
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
            return json.loads(raw) if raw else None


def main() -> None:
    p = base_parser(__doc__.split("\n")[0])
    p.add_argument("--api", default="http://127.0.0.1:8000")
    p.add_argument("--people", type=int, default=4, help="people actually in the scene (from the dataset)")
    p.add_argument("--clips", nargs="+", default=CLIPS)
    args = p.parse_args()
    started = time.time()
    api = Api(args.api)
    before = {i["global_id"] for i in api.call("/api/reid/gallery")["identities"]}
    status0 = api.call("/api/reid/status")
    cams = []
    for n, clip in enumerate(args.clips):
        cam = api.call("/api/cameras/", {"name": f"Unseen test {n} ({clip})", "stream_url": clip,
                                         "location": "unseen-video Re-ID test", "zone": "unseen",
                                         "resolution_w": 360, "resolution_h": 288, "fps": 25, "camera_type": "general"})
        cams.append(cam["id"])
    for cid, clip in zip(cams, args.clips):
        q = urlencode({"source": clip, "stream_type": "file", "zone": "unseen", "model_mode": "auto",
                       "enable_reid": "true", "tracker": "bytetrack", "loop": "false", "specialists": ""})
        api.call(f"/api/detection/start/{cid}?{q}", body={}, method="POST")
    log(f"cameras {cams} started; waiting for both clips to finish")
    deadline = time.time() + 900
    while time.time() < deadline:
        time.sleep(5)
        h = api.call("/api/pipeline/health")
        states = [(h.get("cameras") or {}).get(str(c)) or (h.get("cameras") or {}).get(c) for c in cams]
        if all(s is None or s.get("finished") for s in states):
            break
    time.sleep(6)  # let the last tracklets finalise
    gallery = [i for i in api.call("/api/reid/gallery")["identities"] if i["global_id"] not in before]
    status1 = api.call("/api/reid/status")
    for cid in cams:
        try:
            api.call(f"/api/detection/stop/{cid}", body={}, method="POST")
        except urllib.error.HTTPError:
            pass
        api.call(f"/api/cameras/{cid}", method="DELETE")
    per_cam = Counter(len({c for c in i["cameras"] if c in cams}) for i in gallery)
    multi = [i for i in gallery if len({c for c in i["cameras"] if c in cams}) >= 2]
    gate = {k: status1["quality_gate"].get(k, 0) - status0["quality_gate"].get(k, 0) for k in status1["quality_gate"]}
    metrics = {
        "people_in_scene": args.people,
        "identities_created": len(gallery),
        "identities_on_both_cameras": len(multi),
        "identities_by_camera_count": dict(per_cam),
        "fragmentation": round(len(gallery) / max(args.people, 1), 2),
        "views_per_identity_median": sorted(i["views"] for i in gallery)[len(gallery) // 2] if gallery else None,
        "quality_gate_this_run": gate,
        "t_match": status1.get("t_match"), "t_match_cross": status1.get("t_match_cross"),
        "clips": args.clips,
    }
    log(json.dumps(metrics))
    write_result(
        "reid_unseen",
        value=metrics["identities_on_both_cameras"] / max(args.people, 1),
        metrics=metrics,
        dataset={"name": "EPFL multi-camera pedestrian 'laboratory' 4p (CVLab-EPFL, research use)",
                 "split": f"cameras {args.clips}", "source": "https://www.epfl.ch/labs/cvlab/data/data-pom-index-php/",
                 "n_people": args.people},
        model={"name": "running OmniTrack pipeline (shipped Re-ID weights and thresholds)"},
        device=None,
        started=started,
        notes=["Unseen footage: no model or threshold was tuned on it. No topology configured.",
               "Ideal: identities_created == people_in_scene and every identity on both cameras."],
    )


if __name__ == "__main__":
    main()
