"""Chapter 3 (Requirements) and Chapter 4 (Design)."""

BLOCKS = [
    ("h1", "Requirements", True),
    ("p", "The requirements come from the FYP-I proposal, from the product specification we wrote at the start of "
          "FYP-II, which asked for every page what decision a manager would make from it, and from the problems found "
          "in the remediation review. Features of the specification that we did not build, such as e-mail digests, "
          "are left out."),

    ("h2", "Users and Roles"),
    ("p", "The specification describes owners, managers, floor staff, security staff and administrators; the system "
          "implements three roles. An <i>admin</i> can change anything and is the only role allowed to make "
          "write requests to the API; an <i>operator</i> can also open the camera and zone setup pages; a "
          "<i>viewer</i> can read every dashboard. The first registered account becomes the admin, after which "
          "public registration closes."),

    ("h2", "Functional Requirements"),
    ("p", "Table {tab:fr} lists the functional requirements and where each is implemented."),
    ("table", "fr", "Functional requirements",
     ["ID", "Requirement", "Implemented in"],
     [
         ["FR-01", "Add a camera from an RTSP/HTTP(S) URL, webcam or file; loop a file as a live feed.", "Live feeds"],
         ["FR-02", "Detect and track people; draw and count only confirmed tracks.", "Pipeline, tracker"],
         ["FR-03", "Keep one global ID per person across cameras and restarts.", "Track coordinator"],
         ["FR-04", "Show a person's journey and find similar people.", "Journeys"],
         ["FR-05", "Draw crowd, shelf, queue, counter, entry-line and restricted zones.", "Cameras & zones"],
         ["FR-06", "Compute occupancy, crowd level, dwell, attention, queue wait, service time, abandonment, entries and a heatmap.", "Zone engine; Floor"],
         ["FR-07", "Raise and acknowledge fire, intrusion, crowd, queue and dwell-overrun alerts.", "Incidents"],
         ["FR-08", "Store an encrypted snapshot and clip for each alert.", "Evidence recorder"],
         ["FR-09", "Run fire, product and face models only on feeds that select them.", "Per-feed specialists"],
         ["FR-10", "Optional emotion, age band and gender per zone, with minimum samples.", "Shoppers"],
         ["FR-11", "Generate a video synopsis and report the compression reached.", "Highlights"],
         ["FR-12", "Export data as CSV, JSON or ZIP.", "/api/export"],
         ["FR-13", "Sign in and out, change password, lockout, role-based access.", "/api/auth"],
         ["FR-14", "Tamper-evident log of logins and admin actions, verified on demand.", "Activity log"],
         ["FR-15", "Serve each criterion's measured result, or \"Not measured\".", "/api/evaluation"],
         ["FR-16", "Floor calibration from clicked points; fusion of overlapping cameras.", "Floor calibration"],
         ["FR-17", "Per-camera health: FPS, errors, stage latency.", "/api/pipeline/health"],
     ], [0.6, 4.1, 1.5]),

    ("h2", "Non-Functional Requirements"),
    ("table", "nfr", "Non-functional requirements",
     ["ID", "Requirement"],
     [
         ["NFR-01", "Accuracy: each module meets its Table {tab:criteria} target on public data with ground truth."],
         ["NFR-02", "Performance: at least 20 frames per second (FPS) per camera with four 720p cameras on the demo PC; person search under 100 ms."],
         ["NFR-03", "Honesty: no random or placeholder values; no data returns \"no_data\" and an empty state."],
         ["NFR-04", "Fault isolation: a failing camera or a missing model affects only its own feature."],
         ["NFR-05", "Security: no weak secrets; short-lived tokens; admin-only writes; rate limits; lockout."],
         ["NFR-06", "Privacy: Re-ID by body, not face; no face crops stored; encrypted evidence; retention limits."],
         ["NFR-07", "Reproducibility: results record model and data hashes, hardware, thresholds and commit."],
         ["NFR-08", "Portability: runs on CPU or NVIDIA GPU; only PostgreSQL and Redis run in Docker."],
     ], [0.7, 5.5]),

    ("h2", "Success Criteria"),
    ("p", "The proposal fixed eleven success criteria. Table {tab:criteria} repeats them with the script we used to "
          "measure each one. Ten have a numeric target; the adversarial criterion asks for documented resilience, so "
          "it has no pass or fail. The false-positive rate (FPR) is the share of fire-free images on which the model "
          "reports fire."),
    ("table", "criteria", "Success criteria from the FYP-I proposal",
     ["Criterion", "Target", "Measured with"],
     [
         ["Person detection", "> 85 % AP@0.5", "eval/detect.py, CAVIAR (both views)"],
         ["Re-ID accuracy", "> 70 % Rank-1", "eval/reid.py, Market-1501"],
         ["Search latency", "< 100 ms", "eval/search_latency.py, 100,000 embeddings"],
         ["Integrity verification", "100 % tamper detection", "eval/audit_chain.py, 7 attack types"],
         ["Fire and smoke", "> 90 % precision, < 5 % FPR", "eval/fire.py, D-Fire test subset"],
         ["Crowd classification", "> 85 % accuracy", "eval/crowd.py, Mall"],
         ["Emotion recognition", "> 70 % accuracy", "eval/emotion.py, FER-2013"],
         ["Video synopsis", "≥ 10x compression", "eval/synopsis.py, CAVIAR corridor"],
         ["Throughput", "≥ 20 FPS per camera", "eval/throughput.py, 4 live 720p feeds"],
         ["Checkout metrics", "Queue length ±1 person", "eval/checkout.py (needs annotations)"],
         ["Adversarial robustness", "Documented", "eval/adversarial.py, ART on COCO"],
     ], [1.6, 1.9, 2.7]),

    ("h2", "Constraints"),
    ("p", "Besides the scope limits of Chapter 1, the development laptop has no GPU and little free memory, so "
          "training and every GPU measurement ran on a separate PC (Ryzen 5 5600, 16 GB RAM, RTX 3060 Ti 8 GB). Faces "
          "in public datasets are used only for evaluation; the product never identifies anyone by face."),

    # ─────────────────────────────────────────────────────────────────────
    ("h1", "Design", True),
    ("h2", "System Architecture"),
    ("p", "Figure {fig:arch} shows the architecture. A React single-page application talks to a FastAPI backend over "
          "REST, WebSockets for live updates, and Motion JPEG (MJPEG) for annotated video. Every request passes middleware for "
          "tracing, security headers and rate limiting, and a route policy that lets only admins write. The routers "
          "are thin; the work is done by the processing pipeline, which owns cameras and models, and by services for "
          "persistence, export, synopsis and maintenance. PostgreSQL stores everything, including 512-dimensional "
          "Re-ID embeddings in a pgvector column with an HNSW index; Redis holds rate-limit counters and mirrors "
          "track events to streams."),
    ("fig", "arch", ("diag", "fig_architecture.png"),
     "System architecture of OmniTrack AI. The accent marks the per-camera processing pipeline.", 5.0, 5.1),
    ("p", "We kept the backend as one process. A service per model connected by a message queue would add "
          "serialisation cost and moving parts on a single PC without adding capacity. Work is instead separated by "
          "thread: camera reading, inference and rendering run on their own threads, and the asyncio event loop only "
          "does input and output."),

    ("h2", "Design Principles"),
    ("p", "Four rules from the remediation review shaped the rest of the design. First, one person detector feeds one "
          "tracker per camera; the fire, product and face models are separate \"specialists\" whose boxes never reach "
          "the tracker or any person count. Second, only confirmed tracks count: a track is confirmed after three "
          "matched detections, and tentative tracks are never drawn, counted, re-identified or analysed. Third, every "
          "analytic has a written definition as a small pure function with documented parameters (Table {tab:defs}). "
          "Fourth, there is no fake data: no data gives an empty state, a missing model disables its feature, and the "
          "evaluation API reports \"Not measured\" when a result file is missing."),

    ("h2", "Per-Camera Processing Pipeline"),
    ("p", "Figure {fig:pipe} shows the data flow for one frame. A reader thread per camera decodes at the processing rate and keeps "
          "only the newest frame, so no backlog builds up. One asyncio task per camera submits that frame to the "
          "detect worker, which waits a few milliseconds for the other cameras' frames and runs them as one batch."),
    ("p", "The detector returns person boxes down to a confidence of 0.1 on purpose: ByteTrack uses the weak boxes to "
          "continue occluded tracks and itself decides which boxes start a track (0.6 and above). Our wrapper adds a "
          "lifecycle: tentative until three hits, then confirmed, occluded while ByteTrack still buffers it (three "
          "seconds, converted to frames at the measured rate), then lost. Confirmed tracks go to the Re-ID step, "
          "whose embeddings are computed off the frame loop, and to the zone engine. On a GPU, detection, embedding "
          "and specialists run on three worker threads with their own CUDA streams; on a CPU they share one worker "
          "with priorities."),
    ("p", "Specialists run on a time cadence (fire every 0.5 s, faces every 1 s and only when people are present) and "
          "only on feeds where an operator selected them. We made fire watch a per-feed choice after the first fire "
          "model raised alarms on shelves of red packaging: a camera pointed at a till has no reason to run it, and "
          "a feed without fire watch now cannot raise a fire alert."),

    ("fig", "pipe", ("diag", "fig_pipeline.png"),
     "Data flow for one frame. Accent boxes are the models and identity logic; dashed arrows run on their own cadence.", 5.0, 4.3),
    ("h2", "Global Identity Across Cameras", "identity"),
    ("p", "The tracker owns identity within a camera. Re-ID only decides which global person a confirmed track is when "
          "it first appears, and the track keeps that ID until it is lost, so an ID never flips mid-walk. Figure "
          "{fig:reid} summarises the decision."),
    ("p", "<b>Quality gate and tracklets.</b> A crop is embedded only if detection confidence is at least 0.6, the box "
          "is tall enough, its width-to-height ratio is 0.25 to 0.6, it does not touch the frame edge and it overlaps "
          "no other person by an IoU of 0.3 or more; one bad crop can merge two people. A track's feature is the "
          "normalised mean of its five best crop embeddings, ready at five crops or at two crops after three seconds."),
    ("fig", "reid", ("diag", "fig_reid_flow.png"),
     "How a confirmed track receives a global identity. Thresholds are the shipped defaults.", 4.6, 4.2),
    ("p", "<b>Assignment.</b> All ready tracklets are matched at once to candidate identities with the Hungarian "
          "method [@kuhn], cost one minus cosine similarity. A pair is feasible only if the similarity reaches the "
          "camera's gate and the topology allows the move inside the transit window configured for that camera "
          "link. Joint assignment means two new tracks can never take the same person, which a greedy nearest match "
          "allows. When a track is lost on a camera linked to other, non-overlapping cameras, an \"expected "
          "arrival\" is created on each; a match to an expected identity gets a cost discount of 0.1, but the gate "
          "still applies. Cameras that appear in no link are treated as unknown: they may overlap and use a default "
          "transit window. Our first version blocked such pairs, which prevented every cross-camera match on new "
          "footage ({sec:unseen})."),
    ("p", "<b>Self-calibrating gate.</b> One threshold does not suit every camera; where people look alike it must be "
          "higher. Each camera provides free negative examples: two tracks confirmed together for at least six "
          "processed frames (one second at the default 6 FPS) are certainly different people. Once a camera has 50 "
          "such pairs, its gate becomes the larger of T_match and the 99th percentile of their similarities plus "
          "0.057, capped at 0.95. The margin is the gap between "
          "T_match (0.72) and the 1 % false-accept threshold (0.663) measured on labelled CAVIAR data, so the rule "
          "reproduces our CAVIAR operating point on any camera. The gate is never lowered."),
    ("p", "<b>Gallery update and fusion.</b> A tracklet adds a view to its identity only if its similarity is at "
          "least 0.85, and an identity keeps at most eight views, so one wrong match cannot drag an identity towards "
          "someone else. When two overlapping cameras both have a floor homography, a new track that stands within "
          "0.75 m of a track on the other camera for at least one second, with similarity 0.5 or more, takes its "
          "global ID."),

    ("h2", "Zone Analytics"),
    ("p", "Zone analytics use the foot point of a confirmed track, the bottom-centre of its box, because box overlap "
          "would count someone standing in front of a zone as inside it. Polygons are stored normalised to the "
          "frame. Table {tab:defs} lists the definitions."),
    ("table", "defs", "Zone analytics definitions. Source: backend/app/analytics/definitions.py and engine.py.",
     ["Metric", "Definition (default parameters)"],
     [
         ["Occupancy, crowd level", "Tracks in the zone, median over 3 s; level at 10/30/60/90 % of capacity with hysteresis."],
         ["Overcrowding alert", "Critical level (≥ 90 % of capacity) for 60 s; closes after 30 s below."],
         ["Visit, dwell, engaged", "Visit after 3 s inside, ends after 1 s outside; dwell = last minus first inside; engaged if over 10 s."],
         ["Attention score", "Engaged visits x median dwell, top zone = 100."],
         ["Queue length, long queue", "Median count in the queue polygon over 2 s; alert at 5 or more for 120 s."],
         ["Wait, service, abandonment", "Wait = queue entry to counter entry (paired by lane); service = time at the counter; abandoned = left the queue and no counter within 10 s."],
         ["Entry-line count", "Foot point crosses the line by a margin; direction from the line's \"in\" side."],
         ["Restricted area", "Inside for 2 s raises one intrusion alert; the same person on a new track does not re-alert."],
         ["Dwell overrun", "Optional per-zone threshold; one alert per global ID."],
         ["Heatmap", "Foot points on a 48 x 27 grid weighted by seconds present, per minute."],
         ["Store vibe", "Weighted mean of measured parts only: occupancy 0.30, flow 0.25, engagement 0.25, sentiment 0.20; missing parts dropped."],
     ], [1.6, 4.6]),

    ("h2", "Alerts and Evidence", "alerts"),
    ("p", "Every alert opening and fire incident triggers an evidence capture. Each camera keeps a ring buffer of "
          "recent frames (8 per second, at most 960 pixels wide, 150 MB shared). A background worker waits for the "
          "post-roll, then writes a snapshot with the box drawn, a thumbnail and a clip from 4 s before to 5 s after "
          "the alert, all encrypted with AES-256-GCM. If its bounded queue is full, the capture is dropped with a "
          "warning rather than blocking the frame loop."),
    ("p", "A fire incident starts when 3 of the last 5 fire inferences contain a box with confidence at least 0.5 "
          "and an area of at least 0.05 % of the frame; it clears after 30 s without a hit, and a trigger within 5 "
          "minutes of clearing reopens it. Only boxes that could count towards an alarm are drawn, so warm lights "
          "below the threshold never look like fire to an operator."),

    ("h2", "Data Design"),
    ("p", "Figure {fig:er} shows the main tables, which are managed by a chain of eight Alembic migrations. Cameras "
          "and zones are the configuration; zone_events, zone_samples, track_visits, fire_incidents and "
          "emotion_aggregates hold what the engine produced; embeddings and reid_identities hold the Re-ID gallery; "
          "camera_links and camera_calibrations hold topology and homographies. Several history tables keep "
          "camera_id without a foreign key so that deleting a camera does not delete what it saw, and evidence links "
          "to its alert by an event UID because it is captured before the alert row is written."),
    ("h2", "Security Design"),
    ("p", "Table {tab:threat} gives the threat model for the assets an attacker would care about."),
    ("table", "threat", "Threat model and controls. Source: docs/SECURITY.md and backend/app/security.",
     ["Asset", "Threat", "Control"],
     [
         ["Accounts", "Credential stuffing, brute force", "Per-IP rate limit; lockout after 5 failures for 15 min"],
         ["Sessions", "Stolen token", "15-min access JWT; rotating refresh tokens with reuse detection"],
         ["API", "Non-admin changing state", "Deny-by-default route policy: writes need admin"],
         ["Audit trail", "Insider edits or deletes rows", "HMAC-SHA256 chain and signed anchor, checked at startup and every 24 h"],
         ["Evidence, audit details", "Disk or backup theft", "AES-256-GCM at rest, fresh nonce per record"],
         ["Server", "Server-side request forgery (SSRF), path traversal, pickle via model name", "Input validators and allow-lists"],
         ["Detector", "Adversarial perturbations", "Measured with ART (not mitigated)"],
         ["Secrets", "Default or committed keys", "Startup refuses weak or known secrets"],
     ], [1.3, 2.0, 2.9]),
    ("fig", "er", ("diag", "fig_er.png"),
     "Entity-relationship diagram of the main tables. Derived from backend/app/models; the disabled virtual-cart tables are omitted.", 5.4, 5.7),

    ("p", "Figure {fig:audit} shows the audit chain. Each row's hash is an HMAC over its canonical JSON and the "
          "previous hash, keyed with a secret that never enters the database. The proposal's plain SHA-256 chain "
          "would not stop someone with database write access, who could recompute every hash; with a keyed HMAC "
          "they cannot. A signed anchor file outside the database detects deletion of the newest rows, which a "
          "chain alone cannot."),
    ("fig", "audit", ("diag", "fig_audit_chain.png"),
     "Tamper-evident audit chain with a signed tail anchor.", 5.6, 2.0),
    ("p", "Re-ID embeddings are not encrypted at rest, by design: the HNSW index must read raw vectors, and encrypting "
          "them would turn every search into a full decrypt-and-scan. They are appearance vectors, not images, but "
          "still personal data, so they rely on database access control, retention limits and disk encryption."),

]
