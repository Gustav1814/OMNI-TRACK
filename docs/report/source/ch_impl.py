"""Chapter 5 (Implementation)."""

BLOCKS = [
    ("h1", "Implementation", True),

    ("h2", "Technology Stack and Environment"),
    ("p", "Table {tab:stack} lists the main technologies. Every Python dependency is pinned and the backend targets "
          "Python 3.12, because torch and torchreid were not reliable on newer versions. The application uses CUDA when it is present and falls back to a smaller detector on "
          "the CPU, so the same code runs on both. Module paths in this chapter are relative to backend/app."),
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

    ("h2", "Video Ingestion and Inference Workers", "workers"),
    ("p", "A stream manager opens RTSP and HTTP streams, webcams and files. Each camera's reader thread decodes at the "
          "configured rate, keeps the newest frame and reconnects with exponential back-off; files can loop, which "
          "is how recorded clips become live cameras in the demo. Sources must first pass the validators of "
          "{sec:secimpl}."),
    ("p", "The pipeline (services/pipeline.py) runs one asyncio task per camera. Model calls go through an "
          "InferenceWorker, a thread with three priority queues: detection, embedding and specialists. Detection jobs "
          "of all cameras are batched, and the worker waits up to 6 ms for running cameras' frames so that cameras "
          "slightly out of phase share a batch. Strict priority starved the lower queues on the CPU (no fire "
          "inference at all in 30 s with two cameras), so a job that has waited more than 0.5 s (embedding) or 1 s "
          "(specialists) is served next. On CUDA there is one worker per queue, each with its own CUDA stream, and "
          "specialists are batched across cameras on a time cadence so that their load does not grow with the frame "
          "rate. We reached this design by measurement: with one inference thread, detection queued behind the "
          "specialists and four cameras ran at 14.85 FPS each; after the change the slowest reached 20.6 FPS "
          "({sec:fps}). The shipped default stays at 6 FPS per camera, which is enough for store analytics."),
    ("p", "Drawing, JPEG encoding and recording run in a thread pool, and a feed is rendered only while someone "
          "watches it or it is recorded. A dispatcher pushes results to WebSocket clients at 4 Hz and a persister "
          "writes events to the database at 1 Hz. RAM is checked every 5 s; by default the pipeline never lowers its "
          "processing rate and only logs a warning when usage passes 90 %. An optional memory guard (MEMORY_GUARD) "
          "instead cuts the rate by 30 % per check, down to 20 % of the target, while usage is at least 90 % and less "
          "than 1.2 GB is free, and restores it once usage is 5 points lower or 2 GB is free. Models are never "
          "unloaded. GET /api/pipeline/health reports each camera's FPS, errors in the last minute and stage "
          "latencies."),

    ("h2", "Detection and Tracking"),
    ("p", "The detector (ai/detector.py) runs YOLO11m at 960 pixels in half precision on the GPU, or YOLO11s at 640 "
          "on the CPU, with the person class only, confidence 0.1 and a non-maximum suppression (NMS) IoU of 0.6. On the GPU, letterboxing is also "
          "done on the device with a bilinear kernel that reproduces OpenCV's coefficients, so the input is "
          "bit-identical to the CPU path for 16:9 frames; a gate script confirmed the same CAVIAR accuracy on both "
          "paths before we enabled it."),
    ("p", "The module ai/tracker.py builds an Ultralytics BYTETracker per camera with explicit settings (high and low "
          "thresholds 0.5 and 0.1, new-track 0.6, match 0.8, a 3 s buffer). The processing rate is re-measured every "
          "two seconds and passed to the tracker, so a slower camera does not drop tracks early. Track IDs are "
          "attached through the detection index ByteTrack returns; the FYP-I code re-matched them by greedy IoU, "
          "which could give two people one ID. BoT-SORT can be chosen per feed. Figure {fig:ovlive} shows the "
          "Overview and Live feeds pages."),
    ("fig", "ovlive", ("pair", "01_overview.png", "02_live.png"),
     "Overview and Live feeds pages in the recorded demo. (a) Overview: a figure with no data says what is missing instead of showing zero. (b) Live feeds: recorded clips played as live cameras, with confirmed tracks and their global IDs.", 6.0, 2.75),

    ("h2", "Re-identification"),
    ("p", "The module ai/reid.py loads OSNet-AIN x1.0 through torchreid and turns each 256 by 128 crop into a 512-dimensional "
          "normalised embedding. There is no fallback: without Re-ID-trained weights, Re-ID is disabled, because "
          "ImageNet weights score most different people as the same person and would invent identities."),
    ("p", "<b>Fine-tuning.</b> The stock OSNet-AIN weights, trained on MSMT17, confused people on CAVIAR's small crops. Instead of adjusting "
          "thresholds by eye we fine-tuned it (scripts/train_reid.py) on the Market-1501 training split plus "
          "ground-truth CAVIAR crops: 27,167 images of 940 identities, 189 from CAVIAR. CAVIAR labels people per "
          "view, so a CAVIAR identity is a (sequence, view, person) triple. The seven sequences used in our "
          "cross-camera demo were held out completely, and three others formed a validation split for checkpoint "
          "selection. The loss was label-smoothed cross-entropy [@labelsmooth] plus batch-hard triplet loss "
          "[@triplet] (margin 0.3) on batches of 16 identities with 4 images, 4 of the identities from CAVIAR. "
          "Training ran 30 epochs with mixed precision, a one-epoch head warm-up, gradient clipping, a cosine "
          "schedule and an exponential moving average of the weights; epoch 26 was best on validation."),
    ("p", "Before training we fixed the switch rule: adopt the new weights only if both the area under the receiver "
          "operating characteristic curve (AUC) and the true accept rate (TAR) at a 1 % false accept rate (FAR) improve on the CAVIAR hold-out. Both did ({sec:ft}). Because the new model "
          "produces different similarities, T_match was moved by the change of the 1 % false-accept threshold (0.691 "
          "to 0.663), from 0.75 to 0.72."),
    ("p", "<b>Coordinator and persistence.</b> The module services/track_coordinator.py implements {sec:identity} as one "
          "thread-safe object shared by all cameras. It keeps a tracklet per (camera, track), runs SciPy's "
          "linear_sum_assignment over the ready tracklets, and counts how many frames each pair of tracks was "
          "confirmed together; pairs seen together for six or more frames feed the camera's self-calibration buffer. "
          "Assignments are published on the event bus and mirrored to a Redis stream. New identities and accepted "
          "views go to the embeddings table, centroids to reid_identities, and at startup the in-memory gallery "
          "(at most 2,000 recent identities) is warm-started from the database so IDs survive a restart. The best "
          "quality-gated crop of each ID is kept in memory for the Journeys page (Figure {fig:journey}); identities "
          "restored after a restart show an icon instead, because no image is invented."),
    ("fig", "journey", ("shots", "04_reid-journey.png"),
     "Journeys page. The gallery with each identity's best crop (left) and the camera and zone legs of one global ID with \"Find similar people\" (right).", 5.0, 2.6),

    ("h2", "Specialist Models"),
    ("p", "<b>Fire.</b> The first fire model, a YOLOv8n trained by the team on Roboflow data, alarmed on red and "
          "yellow packaging and corridor glare. We fine-tuned YOLO11s for 40 epochs (42.7 minutes on the RTX 3060 Ti) "
          "on a D-Fire training subset (3,882 fire or smoke images and 1,857 background images) plus hard negatives: "
          "400 SKU-110K shelf photos and 591 frames from the even-indexed half of the CAVIAR sequences. The "
          "threshold was chosen on the validation split; the D-Fire test split, the other CAVIAR half and all store "
          "clips were kept out of training. Figure {fig:fire2} shows an alarm and the alert history."),
    ("fig", "fire2", ("pair", "13_fire-alarm.png", "14_fire-alerts.png"),
     "Fire alarm and alert history in the recorded demo. (a) Fire and smoke tab with an active alarm on a camera with fire watch enabled. (b) Alert history with severity, peak confidence and evidence thumbnails.", 6.0, 2.75),
    ("p", "<b>Emotion and demographics.</b> The module ai/emotion.py detects faces with a small YOLO face model, keeps up to "
          "eight faces of at least 40 pixels and classifies them with HSEmotion EfficientNet-B0 [@hsemotion] on ONNX "
          "Runtime, the inference engine for the Open Neural Network Exchange format. Smaller faces gave nearly uniform, \"neutral\"-biased output, so they are skipped."
          " Results are "
          "aggregated per zone in five-minute buckets with a sentiment from -1 to 1. Age band and gender use the "
          "FairFace ResNet-34 [@fairface] exported to ONNX without its race head; a visit needs two face readings "
          "before it is attributed, and the API hides percentages below 20 attributed visits."),

    ("h2", "Zone Engine, Alerts and Evidence", "zoneimpl"),
    ("p", "The file analytics/definitions.py implements Table {tab:defs} as pure functions and small state machines; "
          "analytics/engine.py keeps per-camera state, feeds it the confirmed tracks of each frame and turns state "
          "changes into events and alerts. Zones are drawn on a camera snapshot (Figure {fig:zones}); a queue and a "
          "counter zone with the same lane name form one checkout lane. The Floor pages (Figure {fig:floor}) read "
          "the persisted events."),
    ("fig", "zones", ("pair", "07_zones-setup.png", "09_zones-live.png"),
     "Zones on a checkout camera. (a) Queue, till, shelf and crowd zones drawn on the frame. (b) Focus view with confirmed tracks, zone outlines and live per-zone counts.", 6.0, 2.75),
    ("fig", "floor", ("pair", "10_queues.png", "11_shelves.png"),
     "Floor analytics in the recorded demo. (a) Queues: wait from queue entry to counter entry, service time and abandonment per lane. (b) Shelves: passers-by, visits (3 s or more) and engaged visits (over 10 s) per zone; zones without shoppers stay empty.", 6.0, 2.75),
    ("p", "The evidence recorder takes frames around an alert from the camera's ring buffer and writes the encrypted "
          "snapshot, thumbnail and clip. Clips use the first codec that OpenCV can read back (H.264, then VP8 in "
          "WebM, then MPEG-4 Part 2); stock OpenCV on Windows has no H.264 encoder, so demo clips are usually WebM. Evidence is purged after 30 days, and above 5 GB the oldest is removed first."),

    ("h2", "Video Synopsis"),
    ("p", "The module ai/synopsis.py follows the tube approach [@ravacha; @pritch] with bounded memory; the FYP-I version loaded "
          "whole videos into RAM. The background is the median of about 50 sampled frames. One sequential decode "
          "finds moving objects with MOG2 [@mog2], links them into tubes by overlap and spools their crops to disk; "
          "tubes shorter than 0.6 s or under 400 square pixels are discarded as noise. A greedy scheduler gives each "
          "tube the earliest offset with little collision, with at most six tubes on screen, and a final pass "
          "composites them over the background with their original time stamps. The timeline grows when tubes do "
          "not fit, so the reported compression is the achieved one (Figure {fig:synopsis})."),
    ("fig", "synopsis", ("shots", "17_synopsis.png"),
     "Highlights (video synopsis) page. A synopsis of a short demo clip with each object's original time stamp; the ratio shown is for this clip, and the measured result is in {sec:synopsis}.", 5.0, 2.6),

    ("h2", "Security Implementation", "secimpl"),
    ("p", "The security package implements the controls of Table {tab:threat}, and each control is covered by the "
          "test_security and test_audit_chain modules."),
    ("bullets", [
        "<b>Secrets.</b> Startup fails if the JWT, AES or audit HMAC key is empty, shorter than 32 bytes, a known default or a placeholder, or if the database password is a known default. The script generate_secrets.py writes new values to the git-ignored backend/.env without printing them.",
        "<b>Authentication.</b> bcrypt (cost 12), with long passwords pre-hashed instead of truncated, and a dummy hash for unknown users so timing does not reveal accounts. Access tokens are 15-minute HS256 JWTs with type, issuer and audience claims. Refresh tokens last 7 days and rotate; reusing a rotated token revokes the whole family and is audited. A token version on the user row ends all access tokens on password or role change.",
        "<b>Authorisation and brute force.</b> A route policy applied to the whole app lets any signed-in user read and only admins write, and a test walks the live route table to prove it. A Redis sliding-window limiter allows 10 logins per minute per IP, and five failed logins lock an account for 15 minutes.",
        "<b>Encryption.</b> Evidence snapshots, thumbnails and clips and the details of audit entries are encrypted with AES-256-GCM and a fresh 96-bit nonce per record; files use their name as associated data so a blob cannot be moved to another record; passphrase keys are expanded with HKDF. Face crops are never written to disk.",
        "<b>Audit chain.</b> Appends are serialised with a PostgreSQL advisory lock so writers cannot fork the chain. It is verified at startup, every 24 hours and on demand (Figure {fig:audit_ui}).",
        "<b>Input safety.</b> Camera URLs need an allowed scheme and allow-listed host, with cloud-metadata addresses always blocked; video paths must stay inside allowed folders; model names must be files in the weights folder, because loading a .pt file runs pickled code.",
    ]),
    ("fig", "audit_ui", ("shots", "20_audit.png"),
     "Activity log. The HMAC-SHA256 chain verified end to end, with the signed tail anchor and the 24-hour scheduled check.", 5.0, 2.6),

    ("h2", "API, Dashboard and Evaluation Harness"),
    ("p", "The backend registers 26 routers from 17 modules under /api, plus WebSocket and MJPEG endpoints, and every "
          "analytics endpoint returns \"no_data\" when it has nothing to report. The dashboard has nine pages, several "
          "with tabs: Overview (the day's key figures), Live feeds, Incidents (alerts, evidence, fire), Floor "
          "(heatmap, footfall, rush hours, queues, shelves), Shoppers (mood, audience), Journeys, Highlights, "
          "Cameras & zones, and System (security, activity log, account)."),
    ("p", "Each success criterion has one script in eval/ that writes one JSON file to eval/results/. On its first run "
          "a script freezes its sample into a hashed manifest, which later runs reuse. Every result records the model "
          "file and SHA-256, input size and thresholds, hardware, git commit, manifest hash, run time and peak "
          "memory. A missed target is recorded and marked as failed, and a failed or skipped run writes nothing, so "
          "no placeholder can reach the report. The script eval/report_figures.py draws every evaluation chart from "
          "these files and GET /api/evaluation serves them, so the report and the API cannot disagree."),
]
