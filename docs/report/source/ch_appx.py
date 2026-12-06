"""Appendices A-G. The reference tables are built from appx_data.py, which gen_appx.py generates from the code."""
import appx_data as D

GROUP_TITLES = {
    "auth": "Authentication and users", "cameras": "Cameras", "pipeline_health": "Pipeline health",
    "main": "Pipeline control, health and streams", "detection": "Detections", "reid": "Re-identification and search",
    "zones": "Zones and calibration", "zone_analytics": "Zone analytics (queues, shelves, crowd, fire, emotion, demographics)",
    "alerts": "Alerts", "evidence": "Evidence", "export": "Export", "footage": "Footage and recordings",
    "synopsis": "Video synopsis", "security": "Security and audit", "evaluation": "Evaluation results",
    "model": "Model management", "setup": "Store setup", "humanless": "Virtual cart (switched off in the interface)",
}
ORDER = ["auth", "cameras", "main", "pipeline_health", "detection", "reid", "zones", "zone_analytics", "alerts",
         "evidence", "footage", "synopsis", "export", "security", "evaluation", "model", "setup", "humanless"]


def _short(text, n=95):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3].rsplit(" ", 1)[0] + "..."


def api_blocks():
    out = []
    for g in ORDER:
        rows = [[m, p, a, _short(d)] for (grp, m, p, a, d) in D.ROUTES if grp == g]
        if not rows:
            continue
        out.append(("table", "api_" + g, f"API routes: {GROUP_TITLES[g]}",
                    ["Method", "Path", "Access", "Purpose"], rows, [0.6, 2.45, 0.6, 2.55], 7.5))
    return out


def settings_blocks():
    groups = [
        ("cfg_core", "Application, database and startup", lambda n: n.startswith(("APP_", "DEBUG", "LOG_", "DATABASE", "DB_", "REDIS", "REQUIRE_", "PGVECTOR", "STORE_TIMEZONE", "CORS")) or n.endswith("RETENTION_DAYS") and not n.startswith("EVIDENCE")),
        ("cfg_sec", "Security", lambda n: n.startswith(("JWT", "ACCESS_TOKEN", "REFRESH_TOKEN", "FIRST_USER", "ALLOW_PUBLIC", "ENFORCE", "LOGIN_", "TRUSTED", "ADMIN_", "AES_", "AUDIT_", "CAMERA_SOURCE", "ALLOW_WEBCAM", "VIDEO_SOURCE"))),
        ("cfg_det", "Detection and tracking", lambda n: n.startswith(("PERSON_", "TRACK_", "DETECTOR_", "DETECTION_CONFIDENCE", "NMS_", "DEVICE", "YOLO_", "DEFAULT_YOLO", "MODEL_WEIGHTS", "ALLOW_MOCK"))),
        ("cfg_reid", "Re-identification", lambda n: n.startswith(("REID_", "MAX_REID"))),
        ("cfg_spec", "Fire, emotion, demographics and products", lambda n: n.startswith(("FIRE_", "EMOTION_", "FACE_", "DEMOGRAPHICS_", "PRODUCT_", "DEFAULT_FEED"))),
        ("cfg_pipe", "Pipeline and evidence", lambda n: n.startswith(("PROCESSING_", "MAX_CAMERAS", "FRAME_BUFFER", "PIPELINE_", "MEMORY_", "CALLBACK_", "EVIDENCE_", "FOOTAGE_", "MAX_UPLOAD", "EXPORT_"))),
    ]
    out, used = [], set()
    for key, title, pred in groups:
        rows = []
        for name, default, note in D.SETTINGS:
            if name in used or not pred(name):
                continue
            used.add(name)
            rows.append([name, default.strip('"') or "(empty)", _short(note, 110)])
        if rows:
            out.append(("table", key, f"Settings: {title}", ["Setting", "Default", "Meaning"], rows, [2.35, 1.45, 2.4], 8))
    return out


def tables_block():
    rows = [[t, str(n), cols, _short(doc, 90)] for (t, _mod, n, cols, doc) in D.TABLES]
    return ("table", "dbtables", "Database tables. Column lists are abbreviated; the purpose is taken from the model's own description where it has one.",
            ["Table", "Columns", "First columns", "Purpose"], rows, [1.35, 0.55, 2.45, 1.85], 8)


def tests_block():
    rows = [[m, str(n), _short(doc, 120)] for (m, n, doc) in D.TESTS]
    rows.append(["Total", str(sum(n for _m, n, _d in D.TESTS)), ""])
    return ("table", "testcat", "Backend test modules with the number of test functions in each.",
            ["Module", "Tests", "What it covers (from the module's description)"], rows, [2.2, 0.5, 3.5], 8.5)


def prov_block():
    rows = []
    for (f, script, date, dev, model, msha, mansha, commit, dur, rss) in D.PROV:
        if not script:
            continue
        if "3060" in dev or dev == "cuda":
            dev = "RTX 3060 Ti"
        elif f.startswith("audit"):
            dev = "Laptop CPU"
        elif dev == "cpu":
            dev = "Demo PC, CPU"
        else:
            dev = "Demo PC, live app"
        rows.append([f.replace(".json", ""), date, dev, _short(model, 34), msha or "-", mansha or "-", commit,
                     f"{dur:.0f}" if dur else "-"])
    return ("table", "prov", "Provenance of each evaluation result. Hashes are the first 12 characters of the SHA-256; the commit is the git commit of the code that ran.",
            ["Result file", "Date", "Device", "Model", "Model hash", "Sample hash", "Commit", "Seconds"],
            rows, [1.0, 0.75, 0.8, 1.35, 0.85, 0.85, 0.6, 0.5], 7.5)


BLOCKS = [
    # ───────────────────────── A ─────────────────────────
    ("h1", "API Reference", "A", "appapi"),
    ("p", f"This appendix lists the {len(D.ROUTES)} HTTP routes of the backend. The tables were generated from "
          "the running application's route table, the same table that the security test of Listing "
          "{lst:routetest} walks, so they cannot fall out of date with the code. \"Public\" routes need no "
          "token, \"User\" routes need any signed-in account, and \"Admin\" routes need the administrator "
          "role. Besides these there are two WebSocket endpoints, /ws/live for dashboard updates and "
          "/ws/camera/{id} for one camera, which check the token before accepting the connection. Every "
          "analytics route answers with the status \"no_data\" when it has nothing to report."),
    *api_blocks(),

    # ───────────────────────── B ─────────────────────────
    ("h1", "Configuration Reference", "B", "appcfg"),
    ("p", f"The backend reads {len(D.SETTINGS)} settings from environment variables or from the file "
          "backend/.env, which is not in version control. The tables give the default written in the code "
          "(backend/app/config.py). Secrets have no usable default and are shown as \"(set in .env)\"; the "
          "server refuses to start without strong values for them. On the demo PC four values differ "
          "from the defaults: REID_WEIGHTS_PATH points to the fine-tuned weights, REID_T_MATCH is 0.72, "
          "REID_MIN_CROP_HEIGHT_FRAC is 0.17 and FIRE_MODEL_PATH points to the fine-tuned fire model."),
    *settings_blocks(),

    # ───────────────────────── C ─────────────────────────
    ("h1", "Database Schema", "C", "appdb"),
    ("p", f"The database has {len(D.TABLES)} tables, created and changed only through Alembic migrations. "
          "Figure {fig:er} in Chapter 5 shows how the main ones relate. Table {tab:dbtables} lists all of "
          "them, and Table {tab:migr} lists the migrations in the order in which they apply. Three "
          "migrations share the number 004; they were written side by side and then put into one chain."),
    tables_block(),
    ("table", "migr", "Alembic migrations in order",
     ["Migration", "What it adds"],
     [
         ["001_enterprise_schema", "The initial schema: users, cameras, detections, embeddings with the pgvector column, analytics tables, audit log"],
         ["002_humanless_store", "Products, shelf zones, sessions and carts of the virtual-cart prototype"],
         ["003_store_profile", "Store profile and enabled modules"],
         ["004_security", "Refresh tokens, lockout fields and token version on users, the hash algorithm column of the audit log and its append-only trigger"],
         ["004_zones", "Zones, zone events and samples, track visits, fire incidents, emotion aggregates"],
         ["004_reid", "Identity centroids with an HNSW index, camera links, camera calibrations"],
         ["005_alerts_evidence", "Alert acknowledgements, evidence items, the event UID column of zone events, per-visit demographic columns"],
         ["006_calibration_points", "Floor calibration points and fit error per camera"],
     ], [1.9, 4.3]),
    ("p", "The tables of the virtual-cart prototype (products, shelf_zones, store_sessions, virtual_carts, "
          "cart_items, cart_events, loss_prevention_alerts) still exist in the schema, but the module is "
          "switched off in the interface because its events were simulated (Chapter 1)."),

    # ───────────────────────── D ─────────────────────────
    ("h1", "Test Catalogue", "D", "apptests"),
    ("p", "Table {tab:testcat} lists the backend test modules. The fast suite is run with "
          "\"python -m pytest -m 'not slow'\" from the backend folder and the frontend tests with \"npm "
          "test\" from the frontend folder. Tests that need a GPU, a database or a dataset skip themselves "
          "when it is missing, so the suite runs on a laptop."),
    tests_block(),
    ("p", "The frontend has page tests (frontend/src/test) that render every page against a mocked API "
          "returning no data and check for an empty state."),

    # ───────────────────────── E ─────────────────────────
    ("h1", "User Manual", "E", "appmanual"),
    ("p", "This appendix walks through the dashboard as a store manager would use it. The screenshots "
          "are from the recording of 16 November 2026, in which recorded clips were played as live "
          "cameras ({sec:demo}). The sidebar has three groups: Watch (Overview, Live feeds, Incidents), "
          "Understand (Floor, Shoppers, Journeys, Highlights) and Configure (Cameras & zones, System). "
          "A switch at the bottom of the sidebar changes between the light and the dark theme."),
    ("h2", "Signing In and the First Account"),
    ("p", "On a new installation an administrator account is created from the command line "
          "(Appendix F). After that, open the dashboard address in a browser and sign in. An administrator "
          "can add further accounts with the operator or viewer role under System, Account, in the "
          "\"Users and roles\" panel. Accounts that are not administrators can read the analytics pages "
          "but cannot add cameras, edit zones or acknowledge alerts; Cameras & zones is hidden from "
          "viewers and the Activity log from everyone but administrators. Five wrong passwords lock an "
          "account for 15 minutes."),
    ("h2", "Adding a Camera or a Clip"),
    ("p", "Open Live feeds (Figure {fig:m_live}). In the \"Add a feed\" panel choose a feed slot, give "
          "the area a label such as \"entrance\", and choose the input type: an uploaded video, which "
          "can play in a loop like a camera, or a live source such as an RTSP address. Set the FPS cap "
          "and, under \"Extra models on this feed\", switch on what this camera needs (Fire & smoke "
          "watch, Product detection, Emotion & demographics); a camera "
          "without fire watch never raises a fire alarm. Each active feed shows its frame rate, the "
          "number of people and tracks, and buttons for Focus (a full-screen view with live zone "
          "figures) and Record. \"Stop session\" in the top bar stops the analysis session."),
    ("fig", "m_live", ("shots", "08_zones-live-wall.png"),
     "Live feeds page. Three recorded clips running as cameras, each with its frame rate and track count, and the panel for adding a feed.", 5.0, 2.7),
    ("h2", "Drawing Zones"),
    ("p", "Open Cameras & zones, go to its Zones tab, pick a camera and draw on its snapshot (Figure {fig:zones} in Chapter "
          "6). A zone is a polygon with a type: crowd area, shelf, queue, counter, restricted area or entry line (a line of two points). "
          "Give a queue zone and its counter zone the same lane name to form a checkout lane. A crowd "
          "zone needs a capacity, the number of people at which it counts as full. Zones take effect on "
          "the next frame; nothing needs restarting."),
    ("h2", "Reading the Floor Pages"),
    ("p", "Floor has five tabs. Heatmap shows where people spend time. Footfall (Figure {fig:m_foot}) "
          "shows the number of people in the store now, the entries counted over entry lines today and the "
          "fill level of each crowd zone. Rush hours shows visitors per hour. Queues shows, for each "
          "lane, the current length, the waiting time from joining the queue to reaching the counter, the "
          "service time and how many people left the queue. Shelves shows passers-by, visits of three "
          "seconds or more and engaged visits of over ten seconds for each shelf zone. A tab with no "
          "zones of its kind, or no visitors yet, says so and shows no numbers."),
    ("fig", "m_foot", ("shots", "12_footfall.png"),
     "Floor page, Footfall tab. People in the store now from the live cameras, the live zones, the fullest zone and the peak of the last six hours.", 5.0, 2.7),
    ("h2", "Following a Person"),
    ("p", "Journeys (Figure {fig:m_gallery}) lists the identities currently in memory with their best "
          "crop, most recent first. Selecting one shows its journey: which cameras and zones it was seen "
          "in and for how long. \"Find similar people\" searches all stored embeddings for people who "
          "look alike and lists them with their similarity; when nobody is similar enough, the page says "
          "so (part b of the figure). A global ID is an appearance match and not an identification, and "
          "the same person may appear under two IDs ({sec:unseen})."),
    ("fig", "m_gallery", ("pair", "03_reid-gallery.png", "05_search-results.png"),
     "Journeys page. (a) The Re-ID status line with model and thresholds, the identities stored and the gallery. (b) One identity selected, with its camera legs and the result of \"Find similar people\".", 6.0, 2.75),
    ("h2", "Handling Alerts"),
    ("p", "Incidents has three tabs. Alerts lists every alert with its severity, time, camera and a "
          "thumbnail when evidence exists. Opening an alert shows its details and the evidence, and an "
          "administrator can acknowledge it, which is written to the activity log (Figure {fig:m_alert}). "
          "Evidence lists the stored snapshots and clips. Fire & smoke shows the live state of every "
          "camera with fire watch and the incidents of the last 24 hours, 7 days or 30 days. When a fire "
          "alarm is active, the status panel reads \"Fire or smoke detected\", names the camera and offers a "
          "button to open the live feeds."),
    ("fig", "m_alert", ("pair", "15_fire-evidence.png", "16_fire-still-active.png"),
     "Incidents page. (a) An open fire alert with its peak confidence and reference; this alert had no evidence clip and the dialog says so. (b) The Fire & smoke tab while an alarm is active.", 6.0, 2.75),
    ("p", "The left screenshot is worth a remark: the dialog reports that no evidence was captured for "
          "that alert. We left the screenshot as it was recorded: the interface shows the gap and does not "
          "substitute a picture."),
    ("h2", "Highlights"),
    ("p", "Highlights builds a synopsis of a recorded clip (Figure {fig:synopsis} in Chapter 6). Choose "
          "a source clip and press \"Generate synopsis\" (administrators only); the page shows progress and then the short video, in which every person "
          "carries the time at which they originally appeared, together with the compression that was "
          "actually achieved."),
    ("h2", "System Pages"),
    ("p", "System has three tabs. Security shows the access controls of the installation and the "
          "adversarial robustness test of the person detector, which an administrator can run from there. "
          "Activity log (Figure {fig:m_audit}), which only administrators see, lists every sign-in and "
          "administrative action with its entry number and hash, and a button verifies the whole chain. "
          "Account changes the password, which signs out all other sessions, and holds the theme setting "
          "and, for administrators, the list of users. The measured results of Chapter 7 are served by "
          "/api/evaluation; the Evaluation tab that showed them at the time of the recording was removed "
          "in the later redesign of the interface, and its old address now opens the Security tab."),
    ("fig", "m_audit", ("shots", "21_audit-events.png"),
     "Activity log entries. Cameras added and removed and a fire alert, each with its entry number and the start of its HMAC-SHA256 hash.", 5.0, 2.7),
    ("h2", "When a Page Is Empty"),
    ("p", "An empty page is information, not a fault. It means one of four things, and the page says "
          "which: no camera is running; no zone of the needed type has been drawn; the model for that "
          "module is not installed or not enabled for any camera; or no person has been confirmed yet. "
          "The system never fills such a page with example numbers."),

    # ───────────────────────── F ─────────────────────────
    ("h1", "Installation", "F", "appinstall"),
    ("p", "These are the steps for a Windows PC with an NVIDIA graphics card, as used for the "
          "demonstration. On Linux the same commands apply with forward slashes and bin in place of "
          "Scripts. Docker is used only for PostgreSQL and Redis; the backend and the dashboard run from "
          "two terminals. Table {tab:install} gives the steps in order."),
    ("table", "install", "Installation and start-up steps (PowerShell, from the repository root)",
     ["Step", "Command", "Notes"],
     [
         ["1. Infrastructure", ".\\scripts\\start-infra.ps1", "Starts PostgreSQL with pgvector and Redis in Docker"],
         ["2. Python environment", "cd backend; py -3.12 -m venv .venv; .venv\\Scripts\\pip install -r requirements.txt", "Python 3.12. Afterwards swap in the CUDA build of PyTorch; the command is in the header of requirements.txt"],
         ["3. Secrets", ".venv\\Scripts\\python scripts\\generate_secrets.py", "First time only; writes backend\\.env without printing the values"],
         ["4. Model weights", ".venv\\Scripts\\python scripts\\download_default_weights.py", "Fetches the larger weights and checks each SHA-256"],
         ["5. Administrator", ".venv\\Scripts\\python scripts\\create_admin.py <user> <email>", "Prompts for the password"],
         ["6. Backend", ".venv\\Scripts\\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000", "Applies database migrations and verifies the audit chain at start"],
         ["7. Dashboard", "cd frontend; npm ci; npm run dev", "Second terminal; opens on http://localhost:5173"],
         ["8. Check the GPU", "python -c \"import torch; print(torch.cuda.is_available())\"", "Must print True for the GPU path"],
         ["9. Datasets (optional)", "python eval\\fetch_datasets.py all", "Only needed to rerun the evaluation"],
         ["10. Evaluation (optional)", ".\\eval\\run_all_pc.ps1", "Runs every evaluation script and redraws the figures"],
     ], [1.3, 2.9, 2.0], 8.5),
    ("p", "If the server stops at start-up with a message about a weak secret, run step 3 again; it "
          "never starts with default keys. The small model weights are in the repository and the larger "
          "ones are downloaded in step 4. Without a graphics card the application starts with the smaller "
          "detector and a lower frame rate, and nothing else needs changing."),

    # ───────────────────────── G ─────────────────────────
    ("h1", "Evaluation Provenance", "G", "appprov"),
    ("p", "Every number in Chapter 7 comes from a file in eval/results. Table {tab:prov} lists those "
          "files with the script that wrote each one, the date, the device, the model file and the start "
          "of its SHA-256, the hash of the frozen sample and the git commit of the code. With these a "
          "reader who has the repository and the public datasets can run the same script on the same "
          "items and compare."),
    prov_block(),
    ("p", "Three further files (reid_finetune, reid_finetune_v2 and fire_finetune) are written by the "
          "training scripts and hold the training settings and the before-and-after scores quoted in "
          "{sec:ft} and {sec:fire}. Table {tab:dsprov} gives the source, size and licence of each "
          "dataset. None of the datasets is in the repository. The script eval/fetch_datasets.py downloads "
          "most of them and checks or records their hashes; the NVIDIA scene has its own script "
          "(eval/fetch_nvidia_retail.py), the COCO images are downloaded by the adversarial evaluation "
          "and the CAVIAR person crops are cut by the Re-ID training script."),
    ("table", "dsprov", "Datasets, sizes on disk and licences. Source: docs/DATASETS.md.",
     ["Dataset", "Used for", "Size", "Licence"],
     [
         ["CAVIAR, 26 two-view sequences", "Detection, tracking, Re-ID hold-out, fire negatives, synopsis, golden clip", "581 MB", "Research use with acknowledgement"],
         ["CAVIAR person crops", "Re-ID training and hold-out", "47 MB", "As CAVIAR"],
         ["Market-1501", "Re-ID benchmark and fine-tuning", "80 MB", "Research only"],
         ["Mall", "Crowd density", "89 MB", "Research use, cite"],
         ["FER-2013 test split", "Emotion", "37 MB", "Research use"],
         ["FairFace validation", "Demographics", "60 MB", "CC BY 4.0"],
         ["D-Fire test subset", "Fire and smoke", "102 MB", "CC0"],
         ["COCO val2017, 50 person images", "Adversarial robustness", "10 MB", "Annotations CC BY 4.0"],
         ["EPFL laboratory, 2 cameras", "Re-ID on unseen video", "197 MB", "Research use"],
         ["NVIDIA synthetic store scene", "Store detection, tracker comparison, cross-camera Re-ID", "about 3 GB", "CC BY 4.0"],
     ], [1.9, 2.5, 0.7, 1.1], 9),
]
