"""Chapter 4 (Requirements)."""

BLOCKS = [
    ("h1", "Requirements", True, "req"),
    ("p", "The requirements come from three places: the FYP-I proposal, the product specification we wrote at the "
          "start of FYP-II, and the faults we found when we reviewed the FYP-I prototype. The product "
          "specification was the most useful of the three, because for every page it asked one question: what "
          "would a store manager decide after looking at it? Pages that had no answer were merged or removed. "
          "Features in the specification that we did not build, such as e-mail digests, SMS alerts and alert "
          "schedules, are left out of this chapter so that every requirement listed here can be found in the code."),

    ("h2", "Stakeholders"),
    ("p", "The specification describes five kinds of people who would use a system like this in a shop. Table "
          "{tab:stake} lists them with the questions they bring. We did not interview shop staff, so these are "
          "our own assumptions about a mid-sized shop, written down so that they can be challenged."),
    ("table", "stake", "Stakeholders and what they need from the system. Source: docs/PRODUCT_SPEC.md, section 1.",
     ["Stakeholder", "When they look", "What they want to know", "Pages they use"],
     [
         ["Owner", "Once a day or once a week", "Is traffic up or down? Are customers waiting too long? Is the store safe?", "Overview, Floor"],
         ["Store manager", "Through the day, from the back office", "When should a lane open? Which shelves get attention? Where do queues build?", "Overview, Floor, Incidents"],
         ["Floor staff, shift lead", "Live, on a wall screen", "What needs doing right now?", "Live feeds, Incidents"],
         ["Security staff", "During and after an incident", "What happened, who was involved and where did they go?", "Incidents, Journeys, Highlights"],
         ["Administrator", "At setup and when something breaks", "Are the cameras online? Are the zones right? Who did what?", "Cameras & zones, System"],
     ], [1.25, 1.45, 2.3, 1.2], 9.5),

    ("h2", "Users and Roles"),
    ("p", "Five personas would be too many roles for a system of this size, so the application implements three. "
          "An <i>admin</i> can change anything and is the only role whose write requests the API accepts. An "
          "<i>operator</i> can read every dashboard and can also open the Cameras & zones page. A <i>viewer</i> "
          "can read every dashboard. The first account that registers becomes the admin, after which public "
          "registration closes and the admin creates the other accounts. Table {tab:roles} shows what each role "
          "can do. The rule that only an admin may write is enforced once, for the whole API, and not route by "
          "route ({sec:secimpl})."),
    ("table", "roles", "Capabilities of the three implemented roles",
     ["Capability", "Viewer", "Operator", "Admin"],
     [
         ["Read dashboards, live feeds, alerts, evidence and journeys", "Yes", "Yes", "Yes"],
         ["Search for similar people; change own password", "Yes", "Yes", "Yes"],
         ["Open the Cameras & zones page", "No", "Yes", "Yes"],
         ["Add or remove a feed; create, edit or delete a zone", "No", "No", "Yes"],
         ["Acknowledge an alert; start a synopsis job", "No", "No", "Yes"],
         ["Create users, change roles, unlock accounts", "No", "No", "Yes"],
         ["Read the activity log and verify the audit chain", "No", "No", "Yes"],
     ], [3.5, 0.8, 0.9, 0.8]),

    ("h2", "Use Cases"),
    ("p", "Figure {fig:usecase} gives the use cases by role. The five that carry most of the system's behaviour "
          "are written out in Tables {tab:uc1} to {tab:uc5}; the others are short and follow the same pattern "
          "(open a page, read a result that is either measured or marked as missing)."),
    ("fig", "usecase", ("diag", "fig_usecase.png"),
     "Use cases by role. An admin can do everything an operator can, and an operator everything a viewer can.", 5.6, 4.6),
    ("table", "uc1", "Use case UC-01: add a camera feed",
     ["Item", "Description"],
     [
         ["Actor", "Admin"],
         ["Goal", "Start analysing a camera or a recorded clip."],
         ["Precondition", "The admin is signed in. The source is an RTSP URL, an HTTP(S) URL on the allow-list, a webcam index, or a video file inside one of the configured video folders."],
         ["Main flow", "1. The admin opens Live feeds and chooses Add feed. 2. They enter the source, a name and an area label, pick the tracker (ByteTrack or BoT-SORT) and tick the extra models this feed should run: fire and smoke watch, product detection, emotion and demographics. 3. The backend validates the source and the model names. 4. The pipeline starts a reader thread and a camera task. 5. The feed appears with confirmed tracks drawn on it."],
         ["Alternative flows", "3a. The source fails validation (a blocked host, a path outside the video folders): the request is rejected with status 422 and the reason. 4a. The stream cannot be opened: the camera shows an error state and the reader retries with exponential back-off; other cameras are not affected."],
         ["Postcondition", "The camera is processed until it is removed. A feed that did not select fire watch can never raise a fire alert."],
     ], [1.3, 4.9], 9.5),
    ("table", "uc2", "Use case UC-02: draw a zone",
     ["Item", "Description"],
     [
         ["Actor", "Admin"],
         ["Goal", "Tell the system which part of a camera's view is a shelf, a queue, a till, an entry line, a crowd area or a restricted area."],
         ["Precondition", "The camera exists and a snapshot of it is available."],
         ["Main flow", "1. The admin opens Cameras & zones and selects a camera. 2. They choose a zone type and click the polygon's corners on the snapshot (two points for an entry line). 3. They name the zone and, depending on the type, set a capacity, a lane name or a dwell limit. 4. The backend validates the polygon and stores it normalised to the frame size. 5. The running pipeline reloads that camera's zones without a restart."],
         ["Alternative flows", "4a. The polygon has fewer than three points, crosses itself or has no area: it is rejected with a message. 3a. A queue and a counter zone are given the same lane name: together they form one checkout lane for wait and service times."],
         ["Postcondition", "From the next frame on, the zone engine counts confirmed tracks whose foot point is inside the zone."],
     ], [1.3, 4.9], 9.5),
    ("table", "uc3", "Use case UC-03: handle an alert",
     ["Item", "Description"],
     [
         ["Actors", "Any signed-in user (read); admin (acknowledge)"],
         ["Goal", "See what triggered an alert and record that somebody dealt with it."],
         ["Trigger", "The zone engine opens an alert: fire or smoke, restricted-area intrusion, overcrowding, long queue, or dwell overrun."],
         ["Main flow", "1. The alert appears on the Incidents page and the unacknowledged count in the sidebar goes up. 2. The user opens the alert and sees its type, camera, zone, time and severity. 3. They open the evidence: a snapshot with the box drawn and a clip from four seconds before to five seconds after the trigger. 4. An admin acknowledges the alert, optionally with a note."],
         ["Alternative flows", "3a. The evidence queue was full when the alert opened: the alert is shown without evidence, and the drop is logged. 1a. A fire incident that cleared less than five minutes ago triggers again: the same incident is reopened instead of a second alert."],
         ["Postcondition", "The acknowledgement is stored with the user and time. Evidence is deleted after 30 days."],
     ], [1.3, 4.9], 9.5),
    ("table", "uc4", "Use case UC-04: trace a person across cameras",
     ["Item", "Description"],
     [
         ["Actor", "Any signed-in user"],
         ["Goal", "Find where a person went and who looks similar."],
         ["Precondition", "Re-ID weights are loaded and at least one identity exists."],
         ["Main flow", "1. The user opens Journeys. The gallery lists recent global IDs, each with its best crop. 2. They select an identity. 3. The page shows the cameras and zones that identity visited, in time order. 4. They choose Find similar people. 5. The backend returns the closest identities by cosine similarity, first from the in-memory gallery and then from the stored centroids through the pgvector index."],
         ["Alternative flows", "1a. Re-ID weights are missing: the page says Re-ID is disabled; no identities are invented. 2a. The identity was restored from the database after a restart: an icon is shown in place of the crop, because crops are kept in memory only."],
         ["Postcondition", "Nothing is changed; the search is read-only, so any role may run it."],
     ], [1.3, 4.9], 9.5),
    ("table", "uc5", "Use case UC-05: verify the audit chain",
     ["Item", "Description"],
     [
         ["Actor", "Admin"],
         ["Goal", "Prove that the log of logins and administrative actions has not been edited."],
         ["Precondition", "The audit HMAC key is configured."],
         ["Main flow", "1. The admin opens System, Activity log. 2. The page shows the last scheduled verification and the entries. 3. The admin chooses Verify now. 4. The backend recomputes every keyed hash in order, checks each link to the previous row and compares the newest row with the signed anchor file. 5. The page reports the number of entries verified."],
         ["Alternative flows", "4a. A row was edited, deleted, inserted or reordered: the result names the first bad row and the reason. 4b. The newest rows were deleted: the anchored row is missing and the anchor check fails."],
         ["Postcondition", "The result is stored as the last verification status. The same check runs at startup and every 24 hours."],
     ], [1.3, 4.9], 9.5),

    ("h2", "Functional Requirements"),
    ("p", "Table {tab:fr} lists the functional requirements and the part of the system that implements "
          "each one."),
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
         ["FR-15", "Serve each criterion's measured result, or the status \"no_data\".", "/api/evaluation"],
         ["FR-16", "Floor calibration from clicked points; fusion of overlapping cameras.", "Floor calibration"],
         ["FR-17", "Per-camera health: FPS, errors, stage latency.", "/api/pipeline/health"],
     ], [0.6, 4.1, 1.5]),

    ("h2", "Non-Functional Requirements"),
    ("p", "The non-functional requirements in Table {tab:nfr} matter as much as the functional ones for this "
          "project. NFR-03 in particular is unusual: it forbids a behaviour, placeholder data, that many "
          "dashboards ship with and that our own prototype had."),
    ("table", "nfr", "Non-functional requirements",
     ["ID", "Requirement", "How it is checked"],
     [
         ["NFR-01", "Accuracy: each module meets its Table {tab:criteria} target on public data with ground truth.", "Evaluation scripts ({sec:evalch})"],
         ["NFR-02", "Performance: at least 20 frames per second (FPS) per camera with four 720p cameras on the demo PC; person search under 100 ms.", "eval/throughput.py, eval/search_latency.py"],
         ["NFR-03", "Honesty: no random or placeholder values; no data returns \"no_data\" and an empty state.", "Frontend empty-state test; evaluation router test"],
         ["NFR-04", "Fault isolation: a failing camera or a missing model affects only its own feature.", "Pipeline scheduling tests; health endpoint"],
         ["NFR-05", "Security: no weak secrets; short-lived tokens; admin-only writes; rate limits; lockout.", "Security test modules"],
         ["NFR-06", "Privacy: Re-ID by body, not face; no face crops stored; encrypted evidence; retention limits.", "Code review; retention job"],
         ["NFR-07", "Reproducibility: results record model and data hashes, hardware, thresholds and commit.", "Result file of each evaluation script"],
         ["NFR-08", "Portability: runs on CPU or NVIDIA GPU; only PostgreSQL and Redis run in Docker.", "CI on CPU; demo on GPU"],
     ], [0.7, 3.5, 2.0]),

    ("h2", "Success Criteria"),
    ("p", "The proposal fixed eleven success criteria. Table {tab:criteria} repeats them with the script we used to "
          "measure each one. Ten have a numeric target; the adversarial criterion asks for documented resilience, so "
          "it has no pass or fail. The false-positive rate (FPR) is the share of fire-free images on which the model "
          "reports fire. The targets were written in FYP-I before we had measured anything, and we did not change "
          "them afterwards, including the ones we went on to miss. The proposal left the scoring of two "
          "of them open, so we fixed it in eval/criteria.json: \"mAP\" is the average precision for the "
          "person class at an IoU of 0.5, and \"20+ FPS\" is the slowest of four 720p cameras running "
          "together."),
    ("table", "criteria", "Success criteria from the FYP-I proposal",
     ["Criterion", "Target", "Measured with"],
     [
         ["Person detection", "> 85 % mAP", "eval/detect.py, AP@0.5 for people, CAVIAR (both views)"],
         ["Re-ID accuracy", "> 70 % Rank-1", "eval/reid.py, Market-1501"],
         ["Search latency", "< 100 ms", "eval/search_latency.py, 100,000 embeddings"],
         ["Integrity verification", "100 % tamper detection", "eval/audit_chain.py, 7 attack types"],
         ["Fire and smoke", "> 90 % precision, < 5 % FPR", "eval/fire.py, D-Fire test subset"],
         ["Crowd classification", "> 85 % accuracy", "eval/crowd.py, Mall"],
         ["Emotion recognition", "> 70 % accuracy", "eval/emotion.py, FER-2013"],
         ["Video synopsis", "≥ 10x compression", "eval/synopsis.py, CAVIAR corridor"],
         ["Throughput", "20+ FPS", "eval/throughput.py, slowest of 4 live 720p feeds"],
         ["Checkout metrics", "Queue length ±1 person", "eval/checkout.py (needs annotations)"],
         ["Adversarial robustness", "Documented", "eval/adversarial.py, ART on COCO"],
     ], [1.6, 1.9, 2.7]),

    ("h2", "Requirements Traceability"),
    ("p", "Table {tab:trace} links each proposal objective to the requirements that implement it and to the "
          "evidence in Chapter 7. It is the table we used near the end of the project to check that nothing in the "
          "proposal had been dropped without being recorded."),
    ("table", "trace", "Traceability from proposal objectives to requirements and evidence",
     ["Proposal objective", "Requirements", "Evidence"],
     [
         ["Detection and tracking", "FR-01, FR-02, NFR-02", "{sec:deteval}, {sec:trackeval}, {sec:fps}"],
         ["Global Re-ID", "FR-03, FR-04, FR-16", "{sec:reideval}"],
         ["Video synopsis", "FR-11", "{sec:synopsis}"],
         ["Vector search under 100 ms", "FR-04, NFR-02", "{sec:searcheval}"],
         ["Shelf, crowd and checkout analytics", "FR-05, FR-06", "{sec:crowd}, {sec:checkouteval}; unit tests ({sec:tests})"],
         ["Fire and smoke", "FR-07, FR-08, FR-09", "{sec:fire}"],
         ["Emotion recognition", "FR-10", "{sec:emoeval}"],
         ["Security pipeline", "FR-13, FR-14, NFR-05", "{sec:auditeval}"],
         ["Adversarial testing", "NFR-05", "{sec:adv}"],
         ["Dashboard", "FR-12, FR-15, FR-17, NFR-03", "{sec:demo}; Appendix E"],
     ], [2.2, 1.8, 2.2]),

    ("h2", "Constraints and Assumptions"),
    ("p", "The development laptop has no GPU and little free memory, so training and every GPU measurement ran on "
          "a separate PC (Ryzen 5 5600, 16 GB RAM, RTX 3060 Ti 8 GB). That split shaped the code: everything had "
          "to run, slowly, on a CPU, which is why the application picks a smaller detector when no GPU is found and "
          "why the evaluation scripts cap their threads and memory."),
    ("p", "We had no access to a real shop's cameras, and no product or sales data. All footage therefore comes "
          "from public datasets and public CCTV clips played from files, which the pipeline treats exactly like "
          "live streams. Faces in public datasets are used only to evaluate the optional emotion and demographics "
          "modules; the product never identifies anyone by face."),
    ("p", "We assumed fixed cameras, indoor lighting that does not change quickly, and one PC per store. A moving "
          "camera, a store that needs several servers or a deployment across many branches would each need design "
          "work that this project did not do."),
]
