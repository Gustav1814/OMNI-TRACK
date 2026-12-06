"""Chapter 5 (Design)."""

BLOCKS = [
    ("h1", "Design", True, "design"),
    ("p", "This chapter describes how the system is put together and why. Most of the decisions in it were made "
          "twice: once in FYP-I, quickly, and again in FYP-II after we had seen what the first version did wrong. "
          "Where a decision replaced an earlier one we say so, because the reason for the second choice is usually "
          "the failure of the first."),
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
    ("p", "Figure {fig:deploy} shows how this is deployed. Everything runs on one PC in the shop. The backend and "
          "the dashboard's development server run directly on the machine, and only PostgreSQL and Redis run in "
          "Docker containers, so that the GPU is used without a container runtime and the database can be reset "
          "without touching the application. Model weights, encrypted evidence, the audit anchor and the secrets "
          "file all stay on the local disk; nothing is sent to a cloud service."),
    ("fig", "deploy", ("diag", "fig_deployment.png"),
     "Deployment on a single store PC. Only the database and Redis run in Docker.", 5.6, 3.4),

    ("h2", "Design Principles"),
    ("p", "Four rules from the remediation review shaped the rest of the design. First, one person detector feeds one "
          "tracker per camera; the fire, product and face models are separate \"specialists\" whose boxes never reach "
          "the tracker or any person count. Second, only confirmed tracks count: a track is confirmed after three "
          "matched detections, and tentative tracks are never drawn, counted, re-identified or analysed. Third, every "
          "analytic has a written definition as a small pure function with documented parameters (Table {tab:defs}). "
          "Fourth, there is no fake data: no data gives an empty state, a missing model disables its feature, and the "
          "evaluation API answers with the status \"no_data\" and null values when a result file is missing."),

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
    ("fig", "states", ("diag", "fig_states.png"),
     "State machines for a track and for a fire incident. (a) A track is drawn, counted and re-identified only while confirmed. (b) A fire alert needs three hits in five inferences and reopens the same incident inside the cooldown.", 5.8, 4.0),
    ("p", "The lifecycle in Figure {fig:states}(a) is the single most important fix of FYP-II. In FYP-I every "
          "detection was drawn and counted the moment it appeared, so a reflection that the detector fired on "
          "for one frame became a customer. Requiring three matched detections removes those, at the cost of "
          "about half a second before a real person is counted at the default rate. We accepted that delay "
          "everywhere, including in the tracking evaluation, where it counts against us ({sec:trackeval})."),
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
     "How a confirmed track receives a global identity. Thresholds are those of the demonstration configuration (Appendix B).", 4.6, 4.2),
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
         ["Dwell overrun", "Optional per-zone threshold; one alert per visit, and the same global ID alerts again only after 60 s out of the zone."],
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

    ("p", "Figure {fig:seq} follows one restricted-area alert from the frame that causes it to the acknowledgement. "
          "Two details in it are deliberate. The evidence job is handed to a separate worker and the camera task "
          "does not wait for it, because writing and encrypting a clip takes far longer than a frame interval. "
          "And the alert reaches the browser over the WebSocket before its evidence exists, so the page shows "
          "the alert at once and the snapshot a few seconds later."),
    ("fig", "seq", ("diag", "fig_seq_alert.png"),
     "Sequence of one restricted-area alert, from frame to acknowledgement. Dashed arrows are replies.", 5.8, 4.4),

    ("h2", "Data Design"),
    ("p", "Figure {fig:er} shows the main tables, which are managed by a chain of eight Alembic migrations; Appendix C lists every table. Cameras "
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

    ("h2", "Session and Token Design"),
    ("p", "Figure {fig:auth} shows the three token flows. A login passes the rate limiter and the lockout check "
          "before the password is compared, and its outcome is written to the audit chain either way. The "
          "access token is short-lived, so the browser exchanges its refresh token for a new pair when the access token "
          "expires, after 15 minutes; each exchange revokes the refresh token that was presented. If a rotated refresh token "
          "is presented again more than 15 seconds later (the allowance covers two browser tabs refreshing at "
          "once), either the user or a thief is holding an old copy, and the server cannot "
          "tell which. It therefore signs out every session of that user and records the event. We chose this "
          "over long-lived access tokens because the dashboard is meant to stay open on a wall screen all day, "
          "which is exactly where a token is most likely to be copied."),
    ("fig", "auth", ("diag", "fig_auth_flow.png"),
     "Login, refresh-token rotation and reuse detection. The accent arrows show a rotated token being presented a second time.", 5.6, 3.6),

    ("h2", "API Design"),
    ("p", "The API follows a few conventions that every router keeps, so the dashboard can treat all endpoints "
          "alike. All routes live under /api and return JSON. Reading needs a signed-in user and writing needs "
          "an admin, unless a route is explicitly marked otherwise. An endpoint with nothing to report returns "
          "an empty result with \"status\": \"no_data\" (or the header X-Data-Status: no_data when the body is a "
          "list) and never an estimate, and the dashboard turns that into an empty state that says what is "
          "missing. Errors use the usual status codes: 401 for a missing or expired token, 403 for the wrong "
          "role, 422 for input that failed validation, 423 for a locked account and 429 with a Retry-After "
          "header when a rate limit is hit."),
    ("p", "Three things do not fit request and response. Live results are pushed over a WebSocket four times a "
          "second, annotated video is served as a Motion JPEG stream, and long jobs such as a synopsis return "
          "status 202 with a job ID that the page polls. Because an image or video element cannot send an "
          "Authorization header, media URLs accept the access token as a query parameter, but only for GET "
          "requests. Appendix A lists every endpoint."),

    ("h2", "User Interface Design"),
    ("p", "The FYP-I dashboard had one page per model: a crowd page, an emotion page, a Re-ID page and so on. "
          "That mirrored how the code was written, not what a manager does. The FYP-II navigation is grouped by "
          "task into three sections: <i>Watch</i> (Overview, Live feeds, Incidents), <i>Understand</i> (Floor, "
          "Shoppers, Journeys, Highlights) and <i>Configure</i> (Cameras & zones, System). Related views share "
          "a hub page with tabs, so that queues, shelves, footfall, rush hours and the heatmap are all under "
          "Floor. The whole navigation is defined in one file from which the sidebar, the command palette and "
          "the redirects from old addresses are generated."),
    ("p", "The visual design, which we call Console, is meant to read like a control room panel and not like a "
          "marketing dashboard. It has a true-black dark theme and a light theme, one orange accent that is used "
          "only for what is live, selected or at its peak, and status shown as a small indicator light with a "
          "word beside it. All colours, type sizes and spacing come from one token file, and components may not "
          "use raw values. The rule that mattered most for the design was NFR-03: every chart and figure has "
          "an empty state of the same size as its loaded state, which names what is missing and what to do "
          "about it: the Queues tab, for example, says \"No checkout lanes configured\" and asks for a queue "
          "zone and a counter zone with the same lane name. A dashboard that looks full "
          "on its first day would be easier to demonstrate and harder to trust."),

    ("h2", "Design Alternatives"),
    ("p", "Table {tab:alts} collects the main alternatives we considered or first built, and why each was "
          "rejected. Several rows record a mistake we made and then measured."),
    ("table", "alts", "Design alternatives considered and the reason for each choice",
     ["Decision", "Alternative", "Chosen", "Reason"],
     [
         ["Process layout", "One service per model with a message queue", "One process, work split by thread", "No extra capacity on one PC; frames would be serialised between services"],
         ["Frame handling", "Queue every frame", "Keep only the newest frame", "A slow model must drop frames, not fall behind real time"],
         ["Person stream", "Merge boxes of several models (FYP-I)", "One person detector feeds one tracker", "Fire and product boxes were being counted as people"],
         ["When a track counts", "Every detection", "After three matched detections", "Single-frame false detections became customers"],
         ["Zone membership", "Box overlaps the zone", "Foot point inside the polygon", "A person standing in front of a shelf was counted inside it"],
         ["Identity decision", "Nearest match per track, greedy", "Joint Hungarian assignment", "Two tracks could claim one person"],
         ["Matching threshold", "One hand-tuned value", "Measured value plus per-camera self-calibration", "One value cannot suit cameras where people look alike"],
         ["Unknown camera pairs", "Blocked until configured (first version)", "Treated as possibly overlapping", "Blocking prevented every cross-camera match on new footage"],
         ["Specialist cadence", "Every N frames", "Every N seconds", "Per-frame cadence makes the load grow with the frame rate"],
         ["Fire alarm", "Any detection above a threshold", "Three hits in five, with a minimum area", "Single-frame glare raised alarms"],
         ["Vector store", "FAISS index in memory", "pgvector HNSW in PostgreSQL", "Embeddings stay transactional with the rest of the data"],
         ["Audit hash", "Plain SHA-256 chain (proposal)", "HMAC-SHA256 chain with a signed anchor", "A database user could recompute plain hashes"],
         ["Missing data", "Show an estimate or zero", "Return no_data and an empty state", "An estimate cannot be told apart from a measurement"],
     ], [1.15, 1.6, 1.55, 1.9], 9),
]
