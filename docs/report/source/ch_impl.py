"""Chapter 6 (Implementation).

Listings are cut from the repository at build time (see build.read_code), so the code shown is the code
that runs. The text around each listing describes only what the lines shown do.
"""

BLOCKS = [
    ("h1", "Implementation", True, "impl"),
    ("p", "This chapter describes how the design of Chapter 5 was built. We do not walk through every file. "
          "Instead each section explains one part of the system and then shows the piece of code we think "
          "matters most in it, with a short account of what it does and why it is written that way. The "
          "listings are copied from the repository by the script that builds this report, so they are the "
          "code that ran in the evaluation of Chapter 7 and not a tidied version. Paths are relative to the "
          "repository root."),

    ("h2", "Technology Stack and Environment"),
    ("p", "Table {tab:stack} lists the main technologies. The Python dependencies in requirements.txt are pinned and the backend "
          "targets Python 3.12, because torch and torchreid were not yet reliable on Python 3.14 when we "
          "started. The application uses CUDA when it is present and falls back to a smaller detector on the "
          "CPU, so the same code runs on both of our machines: a Linux development box without a GPU, where "
          "we wrote and tested most of the code, and the Windows PC with an RTX 3060 Ti, where we trained "
          "the models, ran every measurement and recorded the demonstration."),
    ("table", "stack", "Technology stack",
     ["Layer", "Technology", "Used for"],
     [
         ["Vision", "PyTorch [@pytorch] 2.15 (CUDA 13.2), Ultralytics 8.4, torchreid 0.2.5, ONNX Runtime 1.32, OpenCV 4.14 [@opencv]", "Detection, tracking, Re-ID, emotion and demographics, video I/O"],
         ["Backend", "FastAPI [@fastapi] 0.162, Uvicorn, Pydantic 2, SQLAlchemy 2.1 (async), Alembic", "REST and WebSocket API, migrations"],
         ["Data", "PostgreSQL 16 with pgvector 0.8.6, Redis", "Persistence, HNSW vector search, rate limits, track streams"],
         ["Security", "python-jose, bcrypt, PyCryptodome and cryptography, ART 1.20", "Tokens, password hashing, AES-GCM, HKDF, adversarial evaluation"],
         ["Frontend", "React 18, Vite 6, React Router, Recharts, Chart.js, Vitest", "Dashboard, charts, page tests"],
         ["Tooling", "GitHub Actions, Docker (PostgreSQL and Redis only), TrackEval, matplotlib", "CI, local infrastructure, evaluation"],
     ], [0.95, 3.0, 2.25]),
    ("p", "The repository has three top-level parts. The folder backend/app holds the server: ai (models), "
          "services (the pipeline, the Re-ID coordinator, evidence), analytics (zone definitions and engine), "
          "routers (the API) and security. The folder frontend holds the React dashboard, and eval holds one "
          "measurement script per success criterion. Docker runs only PostgreSQL and Redis; the backend and "
          "the dashboard are started from a terminal, which made it much easier to debug GPU problems than "
          "our earlier all-in-Docker setup."),

    ("h2", "Video Ingestion and Inference Workers", "workers"),
    ("p", "A stream manager opens RTSP and HTTP streams, webcams and files. Each camera has a reader thread "
          "that decodes at the configured rate, keeps only the newest frame and reconnects with exponential "
          "back-off. Files can loop, which is how recorded clips become live cameras in the demo. A source "
          "must first pass the validators of {sec:secimpl}."),
    ("p", "The pipeline (backend/app/services/pipeline.py) runs one asyncio task per camera, but the models "
          "are shared, so model calls go through an InferenceWorker: a thread that owns three queues, for "
          "detection, embedding and the specialist models. Listing {lst:sched} is the method that decides "
          "what the worker does next, and two of our measured problems were solved in these thirty lines."),
    ("code", "sched", "backend/app/services/pipeline.py",
     [("def _next(self)", "^                    return batch")],
     "Choosing the next unit of work on an inference worker. Starved queues are served first, and detection frames are held briefly so that cameras share a batch."),
    ("p", "The first block deals with starvation. Detection has the highest priority, and on the CPU strict "
          "priority meant that the lower queues were never served: with two cameras we saw no fire inference "
          "at all in thirty seconds. Each lower queue therefore has a patience limit (0.5 s for embeddings, "
          "1 s for specialists). If the oldest job of a queue has waited longer than its limit, that queue "
          "is served next, and when two queues are overdue the one that is furthest past its limit wins. "
          "The counter starved_served is exported in the health endpoint, so we can see how often this "
          "rescue path is used."),
    ("p", "The second block is batch coalescing. A detection job is one frame from one camera. Four cameras "
          "rarely deliver their frames in the same millisecond, so a worker that takes whatever is in the "
          "queue usually runs four batches of one, which wastes the GPU. Here the worker knows how many "
          "cameras submitted recently (expected_batch, set by the frame loop) and waits for the missing "
          "frames, but only for what is left of a 6 ms window measured from the oldest frame in the queue. "
          "After the wait the loop starts again from the top, because in the meantime the worker may have "
          "been stopped or a starved queue may have become overdue. In the throughput run of {sec:fps} the "
          "average detection batch was 4.0 frames for four cameras, so the window does its job."),
    ("p", "On CUDA there is one worker per queue, each with its own CUDA stream, and the specialist models "
          "run on a time cadence so their load does not grow with the frame rate. We reached this layout by "
          "measurement: with a single inference thread, detection queued behind the specialists and four "
          "cameras ran at 14.85 FPS each; with separate workers the slowest reached 20.6 FPS. Figure "
          "{fig:workers} shows the arrangement, and Listing {lst:cadence} shows two small pure functions "
          "from the same file that control timing."),
    ("fig", "workers", ("diag", "fig_workers.png"),
     "Inference workers on the GPU. Each camera task submits jobs to three queues; each queue has its own worker thread and CUDA stream, and detection frames from different cameras are joined into one batch.", 5.6),
    ("code", "cadence", "backend/app/services/pipeline.py",
     [("def memory_fps_scale", "^    return scale"), ("def _cadence_slot", "return nxt if ts - nxt")],
     "Two timing rules kept as pure functions so that they can be unit tested: the optional memory guard and the specialist cadence."),
    ("p", "The function memory_fps_scale is the optional memory guard. A rule that throttles whenever RAM use "
          "passes 90 % is wrong on a 16 GB desktop, which sits near that level with several gigabytes "
          "still free, and would slow the pipeline to a fifth of its rate for no reason. The rule "
          "now needs both conditions (high usage and little free memory), lowers the rate in steps of 0.7 "
          "down to a floor of 0.2, and recovers with a margin so that the rate cannot stick at the floor. "
          "The guard is off by default; the default behaviour is to log a warning and keep the rate. The "
          "function _cadence_slot decides when a specialist model last \"ran\" for scheduling purposes. If "
          "the run was on time it records the planned grid point and not the actual time, so frame jitter "
          "does not slowly stretch a 0.5 s fire interval to 0.6 s. If the run was late by a whole interval it "
          "records the actual time, so a model that was busy does not fire a burst of catch-up runs."),
    ("p", "Drawing, JPEG encoding and recording run in a thread pool, and a feed is rendered only while "
          "someone watches it or it is being recorded. A dispatcher pushes results to WebSocket clients at "
          "4 Hz and a persister writes events to the database once a second. GET /api/pipeline/health "
          "reports each camera's frame rate, its errors in the last minute and the latency of each stage, "
          "which is where the stage timings of Chapter 7 come from."),

    ("h2", "Detection", "detimpl"),
    ("p", "The detector (backend/app/ai/detector.py) runs YOLO11m at 960 pixels in half precision on the "
          "GPU, or YOLO11s at 640 on the CPU, with the person class only, a confidence threshold of 0.1 and "
          "a non-maximum suppression (NMS) IoU of 0.6. The low threshold is deliberate: ByteTrack needs the "
          "weak boxes for its second matching step, and confirmation by the tracker, not the detector "
          "threshold, decides what is counted."),
    ("p", "When we profiled four cameras, a large share of each frame's time went into preparing the "
          "image on the CPU: resizing 720p frames to the model size and padding them (letterboxing). "
          "Doing this on the GPU is simple, but a different resize gives slightly different pixels, and "
          "we did not want a speed change to move our accuracy numbers without us noticing. Listing "
          "{lst:letterbox} is our answer: the padding geometry is computed with the same integer "
          "arithmetic as the Ultralytics LetterBox class, and the resize repeats OpenCV's own fixed-point "
          "bilinear arithmetic on the GPU."),
    ("code", "letterbox", "backend/app/ai/detector.py",
     [("def letterbox_geometry", "return new_h, new_w, round(dh - 0.1)"),
      ("(x0, x1, a0, a1), (y0, y1, b0, b1), tail = _coef_cache[key]", "return torch.where(tail, scalar, simd)")],
     "Letterboxing on the GPU. The geometry matches the CPU path, and the last lines of the resize reproduce OpenCV's fixed-point bilinear kernel."),
    ("p", "The second part of the listing looks odd because it copies an implementation detail. OpenCV "
          "resizes with 11-bit integer weights, and its vectorised vertical pass rounds in a slightly "
          "different way from its plain C loop, which handles the last few elements of each row. Our code "
          "computes both variants and uses torch.where to pick the scalar result for exactly those tail "
          "elements. On our OpenCV build the output is bit-identical for 720p and 1080p frames resized to "
          "540 by 960, and on other sizes it differs by at most one grey level on under 0.15 % of pixels. "
          "Before switching the option on (PERSON_GPU_PREPROCESS) we ran a gate script, "
          "eval/detect_gpu_gate.py, which compares CAVIAR detection accuracy on the two paths; the "
          "accuracy was the same, so the option ships enabled."),

    ("h2", "Tracking", "trkimpl"),
    ("p", "The module backend/app/ai/tracker.py builds an Ultralytics BYTETracker per camera with explicit "
          "settings (high and low thresholds 0.5 and 0.1, new-track threshold 0.6, match threshold 0.8, a "
          "3 s buffer). The processing rate is measured again every two seconds and passed to the tracker, "
          "so a camera that runs slower does not drop its tracks early. BoT-SORT can be chosen per feed. "
          "Listing {lst:trackupd} is the centre of our wrapper: it turns the tracker's output rows into "
          "our own Track objects and events."),
    ("code", "trackupd", "backend/app/ai/tracker.py",
     [("for row in np.asarray(rows).reshape(-1, 8)", "matched.append(t)")],
     "Attaching track IDs to detections and confirming tracks. The detection index returned by ByteTrack is used, and a track is confirmed after min_hits matched frames."),
    ("p", "Two details in this loop fixed bugs of the FYP-I prototype. First, the tracker returns for each "
          "track the index of the detection it was matched to (column 7), and we use that index to attach "
          "the ID. The old code ignored it and matched tracks back to boxes by greedy IoU, which could give "
          "two overlapping people the same ID. We also report the detector's box and not the Kalman-filtered "
          "one, because the box is what was observed and the Re-ID crop is cut from it. Second, a track "
          "starts as tentative and becomes confirmed only after min_hits matched frames. Nothing in the "
          "analytics sees a tentative track, so a one-frame false detection never becomes a visitor. A track "
          "that returns from occlusion inside the buffer keeps its ID and produces an update event, not a "
          "second \"confirmed\" event, so the person is not counted twice. Figure {fig:ovlive} shows the "
          "confirmed tracks on the Overview and Live feeds pages."),
    ("fig", "ovlive", ("pair", "01_overview.png", "02_live.png"),
     "Overview and Live feeds pages in the recorded demo. (a) Overview: a figure with no data says what is missing instead of showing zero. (b) Live feeds: recorded clips played as live cameras, with confirmed tracks and their global IDs.", 6.0, 2.75),

    ("h2", "Re-identification", "reidimpl"),
    ("p", "The module backend/app/ai/reid.py loads OSNet-AIN x1.0 through torchreid and turns each 256 by "
          "128 crop into a 512-dimensional normalised embedding. There is no fallback: without weights "
          "trained for Re-ID the feature is disabled, because ImageNet weights score most pairs of different "
          "people as the same person and would invent identities. The rest of this section follows a crop "
          "from the frame to a global ID."),
    ("h3", "Crop quality"),
    ("p", "A Re-ID embedding is only as good as the crop it is computed from. Half a person at the frame "
          "edge, or two people in one box, produces a vector that matches the wrong identity with high "
          "confidence. Listing {lst:quality} is the filter every crop passes before it is embedded."),
    ("code", "quality", "backend/app/ai/reid.py",
     [("def crop_quality(", 'return True, "ok", score')],
     "The crop quality gate. A crop is rejected with a named reason, or accepted with a score used to rank the crops of one track."),
    ("p", "Each test removes one kind of bad crop we met in practice: weak detections, people who are too "
          "small, boxes whose shape is not that of a standing person, boxes cut by the frame edge and boxes "
          "that overlap another person. The minimum height is 128 pixels on a high-definition camera and a "
          "fraction of the frame height on small frames; for the 384 by 288 CAVIAR footage we set that "
          "fraction to 0.17 after the fine-tune. The function returns the reason for a rejection, and the "
          "pipeline counts rejections per reason, which shows directly why a camera "
          "yields few usable crops, for example when its doorway lies at the frame border. Accepted crops get a score "
          "that prefers confident, large, unoccluded boxes, with the size term capped so that a person "
          "close to the camera does not always win."),
    ("h3", "Tracklets and the per-camera gate"),
    ("p", "The coordinator (backend/app/services/track_coordinator.py) keeps a tracklet for each (camera, "
          "track) pair. Listing {lst:tracklet} shows how a tracklet builds its feature and how the "
          "acceptance threshold of a camera is chosen."),
    ("code", "tracklet", "backend/app/services/track_coordinator.py",
     [("def add_crop", "return l2n(np.mean(np.stack"), ("def camera_threshold", "return float(min(self.cfg.selfcal_max")],
     "Tracklet feature and self-calibrated threshold. A tracklet keeps its best crops and averages them; a camera's gate rises when different people on it look alike."),
    ("p", "A tracklet keeps only its top five crops by quality score and uses the normalised mean of their "
          "embeddings. Averaging removes a good deal of the frame-to-frame noise of a single embedding, and "
          "keeping the best crops instead of the latest means that one bad moment, such as walking behind a "
          "shelf, does not spoil the feature."),
    ("p", "The method camera_threshold is the part of the Re-ID work we are most satisfied with, because "
          "it solved a problem that we first tried to solve by hand. A threshold calibrated on one dataset "
          "is wrong on another: on footage where everybody wears dark winter clothes, two different people "
          "can be more similar than the threshold. Labels for new footage do not exist, but one fact is "
          "free. Two tracks that are visible in the same camera in the same frames are certainly two "
          "different people. The coordinator collects the similarity of such pairs (those confirmed together "
          "for at least six frames) for each camera. Once a camera has 50 pairs, its threshold becomes the "
          "99th percentile of those similarities plus a margin, never lower than the global threshold and "
          "never higher than 0.95. The margin, 0.057, is the gap between our global threshold (0.72) and the "
          "1 % false-accept point measured on the CAVIAR hold-out (0.663), so the per-camera rule aims at "
          "the same error rate the global one was tuned for. On easy footage nothing changes; on confusable "
          "footage the gate rises without anyone touching a setting."),
    ("h3", "Assignment"),
    ("p", "When tracklets are ready (enough good crops, or the track has ended), the coordinator decides "
          "for all of them together which known identity each one is, if any. Listing {lst:hungarian} is "
          "that decision."),
    ("code", "hungarian", "backend/app/services/track_coordinator.py",
     [("feats = np.stack([tl.feature() for tl in rest])", "matched[int(i)] = (cand[int(j)], float(sims[i, j]))")],
     "Joint assignment of new tracklets to known identities. Pairs that break a rule stay infeasible, and the Hungarian method chooses among the rest."),
    ("p", "The code builds a cost matrix with one row per new tracklet and one column per candidate "
          "identity, and every cell starts as infeasible. A cell becomes feasible only if three conditions "
          "hold. The similarity must reach the threshold for that identity on that camera. If the identity "
          "is being tracked somewhere at this moment, the pair is allowed only between two cameras that are "
          "declared to overlap, and never within one camera, because one person cannot be in two places in "
          "the same view. Otherwise the time since the identity was last seen must fit the transit window "
          "between the two cameras in the topology. A feasible cell costs one minus the similarity, with a "
          "small discount when the topology expected this person at this camera about now; the discount "
          "only helps to order feasible cells and can never make an infeasible pair feasible."),
    ("p", "SciPy's linear_sum_assignment then finds the assignment with the lowest total cost, and the "
          "final check discards any pairing that landed on an infeasible cell. Solving all tracklets at once "
          "matters when two people enter together: a greedy matcher could give both of them the same "
          "identity, while here each identity can be taken by one tracklet only. A tracklet left without a "
          "match becomes a new identity. That is the cautious choice. A person split into two IDs inflates "
          "a count slightly, but two people merged into one ID corrupts every journey that passes through "
          "it."),
    ("h3", "Gallery views and persistence"),
    ("p", "An identity keeps up to eight embeddings, called views, so that it can hold a person seen from "
          "the front, the back and the side. Listing {lst:views} shows how a new view is admitted once the "
          "gallery of an identity is full."),
    ("code", "views", "backend/app/ai/reid.py",
     [("def add_view", "^        return False")],
     "Keeping a small but diverse set of views per identity. A near-duplicate is dropped, and a new view replaces one of the two most similar stored views only if it adds variety."),
    ("p", "A view that is almost identical to a stored one (similarity 0.97 or more) is ignored. Otherwise "
          "the code finds the two stored views that are most alike. If the new view is less similar to "
          "everything stored than those two are to each other, it replaces one of them, namely the one that "
          "is closer to the remaining views. The effect is that eight slots are spent on eight different "
          "looks of the person and not on eight copies of the same walk across a room. A view is added at "
          "all only when the tracklet matched its identity with a similarity of at least 0.85 "
          "(REID_T_UPDATE), which is stricter than the matching threshold, so a doubtful match is never "
          "allowed to change what the identity looks like."),
    ("p", "Assignments are published on the event bus and mirrored to a Redis stream. New identities and "
          "accepted views are written to the embeddings table and centroids to reid_identities, and at "
          "startup the gallery in memory (at most 2,000 recent identities) is loaded from the database, so "
          "IDs survive a restart. The best quality-gated crop of each identity is kept in memory for the "
          "Journeys page (Figure {fig:journey}). Identities restored after a restart show an icon instead, "
          "because the crop was never written to disk and we do not invent one."),
    ("fig", "journey", ("shots", "04_reid-journey.png"),
     "Journeys page. The gallery with each identity's best crop (left) and the camera and zone legs of one global ID with \"Find similar people\" (right).", 5.0, 2.6),
    ("h3", "Similarity search"),
    ("p", "\"Find similar people\" and the search API use the same embeddings through pgvector. Listing "
          "{lst:search} is the query. The operator <=> is pgvector's cosine distance, and because the "
          "ORDER BY uses the same expression as the HNSW index, PostgreSQL answers from the index and does "
          "not scan the table. The model_version filter keeps vectors from different Re-ID weights apart: "
          "after the fine-tune the old vectors stayed in the table, but they are never compared with new "
          "ones, since similarities between two different models mean nothing."),
    ("code", "search", "backend/app/services/crud.py",
     [("qv = _vector_literal(query_vector)", 'result = await db.execute(stmt, {"qv": qv')],
     "Nearest-neighbour search over stored embeddings with pgvector. Cosine distance is ordered through the HNSW index."),

    ("h3", "Fine-tuning the Re-ID model", "ftimpl"),
    ("p", "The stock OSNet-AIN weights, trained on MSMT17, confused people on CAVIAR's small crops. "
          "Instead of adjusting thresholds by eye we fine-tuned the model (backend/scripts/train_reid.py) on "
          "the Market-1501 training split plus ground-truth CAVIAR crops: 27,167 images of 940 identities, "
          "189 of them from CAVIAR. The seven sequences used in our cross-camera demo were held out "
          "completely, and three others formed a validation split for choosing the checkpoint. Each batch "
          "holds 16 identities with 4 images each, and 4 of the 16 identities come from CAVIAR, so the small "
          "shop-like set is seen in every batch and is not drowned by Market-1501. Training ran for 30 "
          "epochs with mixed precision, a one-epoch warm-up of the classifier head, gradient clipping, a "
          "cosine schedule and an exponential moving average of the weights; epoch 26 was the best on "
          "validation."),
    ("code", "losses", "backend/scripts/train_reid.py",
     [("def batch_hard_triplet", "return F.relu(hardest_pos"), ("def masked_ce", "return ((1 - eps) * nll + eps * smooth).mean()")],
     "The two training losses in their final form, with masking. Pairs whose relation is unknown are used neither as triplet negatives nor as wrong classes."),
    ("p", "Listing {lst:losses} shows the two losses, and the masking in them comes from a trap in the "
          "data. CAVIAR numbers people separately in each of its two views, so person 3 in the corridor view "
          "and person 5 in the front view of the same sequence may be the same shopper, and nothing tells us "
          "whether they are. If we treated them as different classes, training would push the two views of "
          "one person apart, which is the exact opposite of what cross-camera linking needs. The batch-hard "
          "triplet loss [@triplet] therefore takes, for each image, the farthest image of the same identity "
          "and the nearest image of a different identity, but an \"ignore\" matrix blocks pairs from the "
          "other view of the same sequence from being chosen as negatives. The cross-entropy loss with label "
          "smoothing [@labelsmooth] does the same on the class side: the classes of the sibling view are "
          "removed from the softmax, so the model is neither rewarded nor punished for confusing them. "
          "The masking was added for a second training run. That run was not better than the first "
          "(hold-out AUC 0.968 against 0.967, cross-view AUC 0.889 against 0.896), so the shipped "
          "weights are those of the first run, trained with the same two losses without the mask."),
    ("p", "Before training we fixed the rule for adopting the result: switch to the new weights only if "
          "both the area under the receiver operating characteristic curve (AUC) and the true accept rate "
          "(TAR) at a 1 % false accept rate (FAR) improve on the CAVIAR hold-out. Both did ({sec:ft}). "
          "Because the new model produces different similarities, T_match was moved by the change of the "
          "1 % false-accept threshold (0.691 to 0.663), from 0.75 to 0.72."),

    ("h2", "Zone Engine", "zoneimpl"),
    ("p", "The file backend/app/analytics/definitions.py implements the definitions of Table {tab:defs} as "
          "pure functions and small state machines with no database, clock or camera inside them. That "
          "choice paid for itself: every rule below has unit tests that feed it a handful of points and "
          "time stamps, and the golden-clip test of {sec:tests} replays a real clip through the same "
          "functions. The engine (analytics/engine.py) keeps the state per camera, feeds it the confirmed "
          "tracks of each frame and turns state changes into events and alerts."),
    ("code", "geom", "backend/app/analytics/definitions.py",
     [("def foot_point", "return ((x1 + x2) / 2.0, max(y1, y2))"), ("def point_in_polygon", "^    return inside")],
     "Where a person is. The foot point of a box, and the even-odd test that decides whether it lies in a zone."),
    ("p", "Listing {lst:geom} holds the two functions everything else rests on. A person is located by the "
          "bottom centre of their box, the foot point, because that is where they stand on the floor; the "
          "centre of the box would put a person standing in front of a shelf \"inside\" the shelf behind "
          "them. Zones are polygons in normalised coordinates, and the membership test is the classical "
          "even-odd rule: count how many polygon edges a horizontal ray from the point crosses. We added "
          "an explicit on-edge test so that a point exactly on a border counts as inside. Without it, two "
          "zones that share an edge gave different answers for the same point depending on the order of "
          "their corners."),
    ("code", "line", "backend/app/analytics/definitions.py",
     [("def update(self, pt: Point, a: Point, b: Point", "^        return result")],
     "Counting entries and exits over a line without jitter. The side is confirmed only at a distance from the line, and a crossing must fall within the drawn segment."),
    ("p", "Entry counting (Listing {lst:line}) looks trivial and was not. A detector box trembles by a few "
          "pixels from frame to frame, so a person who stops on the entry line would be counted in, out, "
          "in and out again. The state machine therefore remembers on which side of the line the person "
          "was last seen clearly, meaning at least 1 % of the frame away from it, and counts a crossing "
          "only when that confirmed side flips. The crossing point is estimated as the midpoint of the last "
          "two confirmed positions and must project onto the drawn segment, with 5 % tolerance at each end, "
          "so that somebody walking around the end of the line is not counted."),
    ("code", "presence", "backend/app/analytics/definitions.py",
     [("def presence_step(", "^    return state, PresenceUpdate()")],
     "The dwell state machine. A presence becomes a visit after 3 s inside and ends after 1 s outside."),
    ("p", "Listing {lst:presence} is the dwell rule used for shelves, queues and restricted areas. It "
          "separates three things that the FYP-I code mixed up. A person whose foot point enters a zone is "
          "a passer-by. After three seconds inside, the presence becomes a visit. The presence ends only "
          "when the person has been outside for a full second, so a single frame in which the box slips "
          "over the border does not split one visit into two. Dwell time is measured from the first to the "
          "last moment inside, so the closing second outside is not added to it. The function is pure: it "
          "takes the old state and one observation and returns the new state with a small record of what "
          "happened, and the engine turns that record into events such as zone_enter and visit_start."),
    ("fig", "zones", ("pair", "07_zones-setup.png", "09_zones-live.png"),
     "Zones on a checkout camera. (a) Queue, till, shelf and crowd zones drawn on the frame. (b) Focus view with confirmed tracks, zone outlines and live per-zone counts.", 6.0, 2.75),
    ("p", "Zones are drawn on a camera snapshot (Figure {fig:zones}); a queue zone and a counter zone with "
          "the same lane name form one checkout lane. Queue wait is the time from entering the queue zone "
          "to entering the counter zone, service time is the dwell in the counter zone, and a person who "
          "leaves the queue without reaching the counter is an abandonment. The Floor pages (Figure "
          "{fig:floor}) read the persisted events."),
    ("fig", "floor", ("pair", "10_queues.png", "11_shelves.png"),
     "Floor analytics in the recorded demo. (a) Queues: wait from queue entry to counter entry, service time and abandonment per lane. (b) Shelves: passers-by, visits (3 s or more) and engaged visits (over 10 s) per zone; zones without shoppers stay empty.", 6.0, 2.75),

    ("h2", "Fire, Emotion and Demographics", "specimpl"),
    ("p", "<b>Fire model.</b> The first fire model, a YOLOv8n trained by the team on Roboflow data, raised "
          "alarms on red and yellow packaging and on glare in corridors. We fine-tuned YOLO11s for 40 epochs "
          "(42.7 minutes on the RTX 3060 Ti) on a subset of the D-Fire training split (3,882 fire or smoke "
          "images and 1,857 background images) plus hard negatives: 400 SKU-110K shelf photos and 591 frames "
          "from the even-indexed half of the CAVIAR sequences. About a tenth of these images were set aside "
          "for validation. The D-Fire test split, the other CAVIAR half and all store clips were kept out of "
          "training, and the alarm gate of the application stayed at a confidence of 0.5."),
    ("p", "<b>Fire alarm logic.</b> A detector with a precision of 92 % still produces a false "
          "box now and then, and one box must not ring an alarm in a shop. Listing {lst:firestep} is the "
          "state machine between the model and the alert."),
    ("code", "firestep", "backend/app/analytics/definitions.py",
     [("def fire_step(", "return fire_check_clear(state, ts, clear_s)")],
     "From fire detections to one alert. An alarm needs 3 hits in the last 5 inferences, clears after 30 s without a hit, and re-opens the same incident within 5 minutes."),
    ("p", "A hit is a fire or smoke box that already passed a confidence of 0.5 and a minimum area. The "
          "state keeps the last five inference results, and an alarm is raised only when three of them were "
          "hits. While the alarm is active, further hits do not create new alerts; they update the peak "
          "confidence and the box, which the evidence snapshot uses. The alarm clears after 30 seconds "
          "without a hit. If fire is seen again within five minutes of clearing, the same incident is "
          "re-opened and its retrigger counter goes up. Without that rule a fire flickering behind smoke "
          "would open a new incident each time it reappeared. Fire, product and "
          "emotion models run only on feeds for which they were selected, so a camera without fire watch "
          "can never raise a fire alarm. Figure {fig:fire2} shows an alarm and the alert history."),
    ("fig", "fire2", ("pair", "13_fire-alarm.png", "14_fire-alerts.png"),
     "Fire alarm and alert history in the recorded demo. (a) Fire and smoke tab with an active alarm on a camera with fire watch enabled. (b) Alert history with severity, peak confidence and evidence thumbnails.", 6.0, 2.75),
    ("p", "<b>Emotion and demographics.</b> The module backend/app/ai/emotion.py detects faces with a small "
          "YOLO face model, keeps up to eight faces of at least 40 pixels and classifies them with HSEmotion "
          "EfficientNet-B0 [@hsemotion] on ONNX Runtime, the inference engine for the Open Neural Network "
          "Exchange format. Smaller faces carry too little detail for the model, so they are "
          "skipped. Results are aggregated per zone in five-minute buckets with a sentiment from -1 to 1. "
          "Age band and gender use the FairFace ResNet-34 [@fairface] exported to ONNX without its race "
          "head. A visit needs two face readings before it is attributed, and the API hides percentages "
          "below 20 attributed visits, because a pie chart of three people is not a statistic. Face crops "
          "are processed in memory and never written to disk."),

    ("h2", "Alerts and Evidence", "evimpl"),
    ("p", "An alert without proof is hard to act on, so every alert that the engine raises (fire, "
          "restricted-area intrusion, dwell overrun, overcrowding, long queue) asks the evidence recorder for a snapshot "
          "and a clip. Each camera keeps a short ring buffer of recent frames, encoded off the frame loop "
          "so that recording never slows detection. The recorder takes the frames around the alert from "
          "that buffer and writes an encrypted snapshot, thumbnail and clip. Clips use the first codec that "
          "OpenCV can read back on the machine (H.264, then VP8 in WebM, then MPEG-4 Part 2); the OpenCV "
          "build on the demo PC could not write H.264, so the demo clips are WebM. Evidence is purged after 30 days, "
          "and above 5 GB the oldest files go first."),
    ("code", "aes", "backend/app/security/encryption.py",
     [("def encrypt_bytes", "return nonce + ciphertext + tag"), ("def _file_aad", "^    return path")],
     "Encrypting evidence. AES-256-GCM with a fresh nonce per record, and the file name bound into the authentication tag."),
    ("p", "Listing {lst:aes} shows how evidence is encrypted. Each call draws a new random 96-bit nonce "
          "and stores it in front of the ciphertext, followed by the authentication tag, so one blob holds "
          "everything needed to decrypt it except the key. The interesting part is _file_aad. GCM can "
          "authenticate additional data that is not encrypted, and we pass the file name. The effect is "
          "that a valid encrypted clip cannot be renamed or copied over another alert's clip: decryption "
          "under the other name fails its tag check. An attacker with write access to the evidence folder "
          "could otherwise swap the clip of an incident for an innocent one without knowing the key. "
          "Writing goes to a temporary file that is then renamed, so a crash cannot leave half a file "
          "under the final name."),

    ("h2", "Video Synopsis", "synimpl"),
    ("p", "The module backend/app/ai/synopsis.py follows the tube approach [@ravacha; @pritch] with bounded "
          "memory; the remediation plan lists a memory blow-up as the fault of the FYP-I version. "
          "The background is the median of about 50 sampled frames. One sequential decode finds "
          "moving objects with MOG2 [@mog2], links them into tubes by overlap and spools their crops to "
          "disk; tubes shorter than 0.6 s or smaller than 400 square pixels are discarded as noise. Listing "
          "{lst:schedule} is the step that decides when each tube plays in the short video."),
    ("code", "schedule", "backend/app/ai/synopsis.py",
     [("for t in sorted(tubes, key=lambda m: (m.start, m.tube_id)):", "cur_len = max(cur_len, choice * stride + t.length)")],
     "Scheduling tubes in the synopsis. Each tube takes the earliest start at which it collides little with tubes already placed."),
    ("p", "The published methods minimise a global energy over all tube positions, which is slow. We use "
          "a greedy pass that is good enough for shop footage. Each tube carries a coarse occupancy grid "
          "saying which cells of the frame it covers at each step. Tubes are taken in the order in which "
          "they happened. For every possible start, the code computes how much of the tube would overlap "
          "tubes that are already placed (one matrix product per step of the tube) and how many tubes "
          "would be on screen at once. A start is feasible if the overlap is at most 15 % of the tube's "
          "area and no more than six tubes play together. Among the feasible starts the earliest with little "
          "collision wins, and a small penalty on later starts keeps events roughly in their real order. "
          "If no start fits inside the current length, the timeline grows. For that reason the compression "
          "we report is the one actually achieved and not the one requested, and it is the reason the "
          "busy CAVIAR scene reached only 4.38 times against a target of 10 ({sec:synopsis}). A final pass "
          "pastes the tubes over the background with their original time stamps (Figure {fig:synopsis})."),
    ("fig", "synopsis", ("shots", "17_synopsis.png"),
     "Highlights (video synopsis) page. A synopsis of a short demo clip with each object's original time stamp; the ratio shown is for this clip, and the measured result is in {sec:synopsis}.", 5.0, 2.6),

    ("h2", "Security Implementation", "secimpl"),
    ("p", "The security package implements the controls of Table {tab:threat}. This section shows three of "
          "them in code and summarises the rest."),
    ("h3", "Refusing to start with weak secrets"),
    ("p", "The FYP-I repository contained a default JWT secret and a default database password, and the "
          "server ran happily with them. Now the first thing the application does at startup is check its "
          "secrets, and Listing {lst:secrets} is the test applied to each of them."),
    ("code", "secrets", "backend/app/security/secrets_check.py",
     [("def _problem", "^    return None")],
     "Rejecting weak secrets at startup. A secret fails if it is a known default, looks like a placeholder, is shorter than 32 bytes or has too little variety."),
    ("p", "The check covers the JWT signing key, the AES key and the audit HMAC key, and the same test "
          "covers the database password. The list of known defaults includes the values that were once "
          "committed to our own repository, so those can never be used again by accident. If any secret "
          "fails, the server prints which one and why, never the value, and exits. The script "
          "generate_secrets.py writes fresh random values to the git-ignored file backend/.env without "
          "showing them on screen."),
    ("h3", "One access rule for every route"),
    ("p", "With more than a hundred routes, protecting each one by hand is how one gets forgotten. The "
          "routers still declare their own role checks, but we added one policy that applies to the whole "
          "application, so a forgotten check cannot leave a route open (Listing {lst:policy})."),
    ("code", "policy", "backend/app/security/route_policy.py",
     [("def required_role_for", "return UserRole.ADMIN.value"), ("async def enforce_route_policy", 'detail="Requires role: admin")')],
     "The route policy. Reading needs a signed-in user and changing anything needs an administrator, unless a route is explicitly marked otherwise."),
    ("p", "The rule is short: a route is public only if it is marked public; a safe method (GET, HEAD, "
          "OPTIONS) needs any signed-in user; every other method needs an administrator, unless the route "
          "carries the marker for actions any user may perform. Only two routes carry that marker, changing "
          "one's own password and running a similarity search. Because the default is the strict one, a new "
          "route that somebody forgets to think about ends up admin-only, which is the safe way to be "
          "wrong. Listing {lst:routetest} is the test that keeps this true."),
    ("code", "routetest", "backend/tests/test_security_routes.py",
     [("def test_every_mutating_route_requires_admin", "assert not offenders")],
     "A test that walks the live route table. It fails if any route that changes data is open to non-administrators or if a public route is not on the allow-list."),
    ("p", "The test does not check a list of routes that we wrote down. It asks the running application "
          "for all of its routes and applies the policy to each, so a route added next month is covered "
          "without anyone editing the test. Public routes must appear in a short allow-list inside the "
          "test file (six routes, such as login, token refresh and the health check); a new public route therefore fails the "
          "build until somebody adds it to that list on purpose."),
    ("h3", "The audit chain"),
    ("p", "Every administrative action, login, failed login and alert acknowledgement is written to the "
          "audit log. Listing {lst:hmac} shows how one entry is sealed."),
    ("code", "hmac", "backend/app/security/audit_chain.py",
     [("def canonical_payload(", "return json.dumps(payload, sort_keys=True"), ("def compute_hmac", "return hmac.new(key, msg")],
     "Sealing an audit entry. The entry is serialised in one fixed form and authenticated together with the hash of the previous entry."),
    ("p", "Two things make this work. The payload is canonical: keys are sorted, separators are fixed and "
          "the time stamp has one format, so the same entry always gives the same bytes, whichever "
          "database driver or Python version reads it back. Without this, a time "
          "stamp that comes back from PostgreSQL in a different textual form than it was written in would break the chain. "
          "The second point is the key. A plain SHA-256 chain can be recomputed by anybody who can edit "
          "the table: change a row, then rehash everything after it. With HMAC-SHA256 [@hmac] the hashes "
          "cannot be recomputed without the key, which lives in the server's environment and not in the "
          "database, so a database administrator or an SQL injection cannot quietly rewrite history."),
    ("code", "verify", "backend/app/security/audit_chain.py",
     [("^    for entry in entries:", 'result["hmac_entries"] += 1')],
     "Verifying the chain. Each row must have a higher ID than the one before, link to its hash, and carry a correct HMAC."),
    ("p", "Verification (Listing {lst:verify}) walks the rows in ID order and names the reason for the "
          "first failure, which matters to the person reading the report: reordered IDs, a broken link "
          "(a row was deleted or inserted) and a wrong HMAC (a row was edited) are told apart. The "
          "comparison uses hmac.compare_digest, which takes the same time whether the strings differ in the "
          "first or the last character. One attack the loop cannot see is cutting off the newest rows, "
          "because a shorter chain is still a valid chain. For this the server keeps a small signed anchor "
          "file outside the database with the ID and hash of the last row; if the table ends before the "
          "anchor, verification fails. Appends are serialised with a PostgreSQL advisory lock so that two "
          "writers cannot fork the chain, and it is verified at startup, every 24 hours and on demand "
          "(Figure {fig:audit_ui})."),
    ("fig", "audit_ui", ("shots", "20_audit.png"),
     "Activity log. The HMAC-SHA256 chain verified end to end, with the signed tail anchor and the 24-hour scheduled check.", 5.0, 2.6),
    ("h3", "Other controls"),
    ("bullets", [
        "<b>Authentication.</b> Passwords use bcrypt with cost 12; long passwords are pre-hashed instead of truncated, and an unknown user name is checked against a dummy hash so that response time does not reveal which accounts exist. Access tokens are 15-minute HS256 JWTs with type, issuer and audience claims.",
        "<b>Refresh tokens.</b> They last 7 days and rotate on every use. Presenting a token that was already rotated means it was copied, so the whole token family is revoked and the event is audited. A version number on the user row ends all access tokens when the password or role changes.",
        "<b>Brute force.</b> A Redis sliding-window limiter allows 10 login attempts per minute per IP address, and five failed logins lock an account for 15 minutes.",
        "<b>Append-only table.</b> A database trigger on the audit table rejects UPDATE, DELETE and TRUNCATE unless a transaction explicitly switches on a maintenance flag, so ordinary application code cannot alter history even by mistake.",
        "<b>Input safety.</b> Camera URLs need an allowed scheme and an allow-listed host, and cloud-metadata addresses are always blocked. Video paths must stay inside allowed folders. Model names must be files in the weights folder, because loading a .pt file runs pickled code.",
    ]),

    ("h2", "Dashboard", "uiimpl"),
    ("p", "The dashboard is a React application built with Vite. It has nine pages grouped under three "
          "headings in the sidebar: Watch (Overview, Live feeds, Incidents), Understand (Floor, Shoppers, "
          "Journeys, Highlights) and Configure (Cameras and zones, System). Several pages have tabs, which "
          "replaced the nineteen separate pages of the prototype, many of which had shown the same "
          "numbers in different charts. Live data arrives over a WebSocket; everything else is fetched "
          "from the REST API with the access token and a silent refresh when it expires."),
    ("p", "The rule that shaped the interface most is the one against invented numbers, and its smallest "
          "expression is the component in Listing {lst:empty}."),
    ("code", "empty", "frontend/src/components/zones/analyticsUi.jsx",
     [("export function NoData", "^}")],
     "The empty state component of the analytics pages. A panel renders it when there is nothing measured to show."),
    ("p", "The component is eleven lines and has no logic, and that is the point. When an endpoint "
          "has nothing to report, for example because it answers with the status \"no_data\" or because "
          "no zone is configured, the panel shows this block with a title that says what is missing, a "
          "sentence that says why, and where it helps a button for the next step, for example \"No "
          "checkout lanes configured\" with a link to the zone editor. The alternative, a chart of zeros, "
          "would read as \"nobody came today\", which is a different statement and possibly a false one. "
          "The page tests in frontend/src/test render every page against a mocked API that returns no "
          "data and assert that the page renders without an error."),

    ("h2", "Evaluation Harness", "harness"),
    ("p", "Each success criterion has one script in eval/ that writes one JSON file to eval/results/. A "
          "result that can be regenerated on a slightly different sample each time is not worth much, so "
          "the first run of a script freezes its sample (Listing {lst:manifest})."),
    ("code", "manifest", "eval/common.py",
     [("def load_or_freeze_manifest(", "^    return manifest")],
     "Freezing an evaluation sample. The first run writes the list of items with a hash; later runs must use exactly that list."),
    ("p", "The manifest lists the exact images, sequences or identities a script uses, with a SHA-256 "
          "over the list. Later runs load the same file and stop with an error if the list no longer "
          "matches its hash, so nobody, including us on a bad day, can drop the hard examples and report "
          "a better number. Every result file records the manifest hash together with the model file and "
          "its SHA-256, the input size and thresholds, the hardware, the git commit, the run time and the "
          "peak memory. A missed target is recorded and marked as failed; a run that crashes or is skipped "
          "writes nothing, so no placeholder can reach this report. Figure {fig:evalflow} shows the path "
          "from a script to the pages of Chapter 7: the script eval/report_figures.py draws every chart "
          "from the result files, and GET /api/evaluation serves the same files to the dashboard, so the "
          "report and the application cannot disagree."),
    ("fig", "evalflow", ("diag", "fig_eval_flow.png"),
     "From measurement to report. Each script freezes its sample, writes one result file with its provenance, and both the report figures and the dashboard read those files.", 5.6),
]
