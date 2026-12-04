"""Chapter 1 (Introduction) and Chapter 2 (Related Work)."""

BLOCKS = [
    ("h1", "Introduction", True),
    ("p", "Most supermarkets and clothing shops already have several closed-circuit television (CCTV) cameras. They are bought for security, and in "
          "practice somebody looks at the recordings only after a theft or a complaint. The same footage holds "
          "information a store manager would like every day: how many people came in, where they stopped, how long "
          "they waited at the till, and whether anything dangerous is happening on the floor."),
    ("p", "OmniTrack AI takes ordinary camera streams, or recorded clips played as live feeds, finds and follows the "
          "people in them, links the same person across cameras without face recognition, and turns those tracks "
          "into store analytics, alerts and evidence. Because the system handles video of real people and one of us "
          "is a Cyber Security student, a second goal from the start was that its data can be trusted: weak secrets "
          "stop the server from starting, alert evidence is encrypted, and administrative actions go into a "
          "tamper-evident audit chain."),

    ("h2", "Problem Statement"),
    ("p", "A detector alone gives flickering boxes and double counts; a tracker fixes that within one camera, but the shopper still becomes a new person on "
          "every camera they enter. Store cameras are high, low-resolution and often overlapping, so linking people "
          "by appearance is error-prone, and one wrong merge corrupts every number built on it. Analytics shown to a "
          "manager must also be honest: a dashboard that fills empty charts with plausible values cannot be told "
          "apart from real data."),
    ("p", "Our problem was therefore to build a multi-camera system that produces analytics only from measured person "
          "tracks, keeps one identity per person across cameras where the evidence supports it, raises alerts with "
          "evidence, protects its data and audit trail against tampering, and to measure each part on public "
          "datasets with ground truth."),

    ("h2", "Aims and Objectives"),
    ("p", "The aim in our FYP-I proposal was a secure, AI-driven multi-camera retail analytics platform with "
          "cryptographic data integrity. Its objectives, which we kept for FYP-II, were:"),
    ("bullets", [
        "real-time person detection and multi-object tracking with YOLO and ByteTrack;",
        "global re-identification (Re-ID) with torchreid across camera feeds;",
        "a video synopsis engine for long footage;",
        "vector search on pgvector with sub-100 ms retrieval;",
        "shelf engagement, crowd density and checkout analytics (queue, service time, throughput);",
        "fire and smoke detection with a custom-trained YOLO model;",
        "facial emotion recognition;",
        "a security pipeline with keyed hashing and AES-256 encryption, and adversarial testing of the detector with ART;",
        "a React dashboard for all modules and the audit log.",
    ]),

    ("h2", "Scope"),
    ("p", "The system works on people and zones only. We have no product catalogue and no sales data, so the "
          "proposal's \"top-selling products\" became \"most-engaged zones\", ranked by how many shoppers stop in a "
          "zone and for how long. A virtual-cart module from an earlier prototype is switched off because its cart "
          "events are simulated. Face recognition, watch lists, weapon and fall detection are out of scope. All "
          "footage comes from public datasets and public CCTV clips played from files."),

    ("h2", "From FYP-I to FYP-II"),
    ("p", "At the end of FYP-I our prototype showed boxes and charts on every page, but when we checked it against the "
          "success criteria in November 2026, many of those numbers turned out not to be real. Analytics routes "
          "returned random values when they had no data, the emotion module labelled every face \"neutral\", boxes "
          "from several models were merged into one person stream so that product and fire boxes were counted as "
          "people, and the Re-ID model used ImageNet weights, which cannot tell people apart. An error in the frame "
          "loop was caught and logged, so every frame was silently discarded."),
    ("p", "We wrote these findings into a remediation plan and rebuilt the core around one rule: <b>no fake data</b>. "
          "A module without a measurement returns \"no_data\" and the page shows an empty state; mock AI is disabled, "
          "and a missing model disables only its own feature."),

    ("h2", "Report Organisation"),
    ("p", "Chapter 2 reviews related work, Chapter 3 gives the requirements, Chapter 4 the design and Chapter 5 the "
          "implementation. Chapter 6 reports testing and measured results, including missed targets, and Chapter 7 "
          "concludes."),

    # ─────────────────────────────────────────────────────────────────────
    ("h1", "Related Work", True),
    ("p", "OmniTrack AI combines several research areas. For each we summarise the work we relied on; Table "
          "{tab:choices} at the end lists the resulting choices."),

    ("h2", "Person Detection and Tracking"),
    ("p", "YOLO (You Only Look Once) [@redmon2016] framed detection as a single regression from image to boxes, which made real-time "
          "detection practical. The Ultralytics YOLOv8 and YOLO11 models [@ultralytics], trained on Common Objects in Context (COCO) [@coco], come "
          "in several sizes so that accuracy can be traded for speed. People in CCTV frames are small, which is why we run the "
          "detector at 960 pixels on the GPU instead of the default 640. Detectors are compared by average precision "
          "at an intersection over union (IoU) of 0.5, written AP@0.5."),
    ("p", "SORT [@sort] links detections with a Kalman filter and Hungarian matching, and DeepSORT [@deepsort] adds "
          "an appearance embedding. ByteTrack [@bytetrack] showed that low-confidence boxes, which most trackers "
          "discard, continue partly occluded tracks in a second association step; this only works if the detector "
          "runs with a low threshold, a detail our FYP-I prototype got wrong. BoT-SORT [@botsort] adds camera-motion "
          "compensation and an optional appearance cue. Tracking is scored with the multiple object tracking accuracy (MOTA) of the CLEAR MOT metrics [@clear], "
          "the identity F1 score (IDF1) [@idf1] and higher order tracking accuracy (HOTA) [@hota], for which we used "
          "TrackEval [@trackeval]."),

    ("h2", "Person Re-identification"),
    ("p", "Re-ID decides whether two crops show the same person. Market-1501 [@market] is the standard benchmark and "
          "MSMT17 [@msmt] a larger, harder one; models are compared by Rank-1 accuracy, the share of queries whose "
          "closest gallery image shows the same person. OSNet [@osnet] learns features at several scales in each block, and "
          "OSNet-AIN [@osnetain] adds instance normalisation so that a model generalises better to unseen cameras; "
          "both are in the torchreid library [@torchreid]. Training recipes usually combine a label-smoothed "
          "classification loss [@labelsmooth] with a batch-hard triplet loss over P identities times K images "
          "[@triplet; @bot]."),
    ("p", "A live system must also decide consistently when two tracks are the same person. Assigning several new "
          "tracks to known identities at once is an assignment problem that the Hungarian method [@kuhn] solves "
          "optimally. Testing cross-camera linking needs identities that are consistent across cameras, as in the "
          "EPFL sequences [@epfl] and NVIDIA's synthetic PhysicalAI-SmartSpaces store [@nvidia]; the CAVIAR "
          "shopping-centre sequences [@caviar] have two synchronised views but label people per view."),

    ("h2", "Vector Search"),
    ("p", "FAISS [@faiss] is a common library for nearest-neighbour search, and hierarchical navigable small world "
          "(HNSW) graphs [@hnsw] give high recall at "
          "low latency. pgvector [@pgvector] adds a vector type with HNSW indexes to PostgreSQL. We chose it because "
          "embeddings then live with the rest of the data, inside transactions and backups, with no extra service."),

    ("h2", "Crowd Counting, Emotion and Demographics"),
    ("p", "Counting by detection works when people are separated; in dense scenes occluded people are missed. "
          "Density-map methods such as MCNN [@mcnn] and CSRNet [@csrnet] regress a density whose integral is the "
          "count. The Mall dataset [@mall] has 2,000 frames of a shopping-centre camera with every head annotated."),
    ("p", "FER-2013 [@fer2013] has 48 by 48 grey-scale faces with seven expressions; AffectNet [@affectnet] is a "
          "larger in-the-wild set with eight. We use the HSEmotion models [@hsemotion], trained on AffectNet, and the "
          "FairFace model [@fairface] for age band and gender. Such estimates are inaccurate on small CCTV faces and "
          "may count as biometric processing that needs a legal basis [@gdpr], so we treat them as optional modules "
          "and report their accuracy per group."),

    ("h2", "Fire Detection and Video Synopsis"),
    ("p", "Fire detection in surveillance video with convolutional neural networks (CNNs) is well studied [@muhammad]. D-Fire [@dfire] provides over "
          "21,000 labelled fire and smoke images, and the FIRESENSE database [@firesense] contains fixed-camera fire videos. "
          "Shop scenes add false alarms on red packaging and warm lighting, which we addressed with hard negatives "
          "from SKU-110K [@sku110k] shelf images."),
    ("p", "Video synopsis [@ravacha; @pritch] extracts each moving object as a space-time tube and shifts tubes in time "
          "so that events from different moments play together over a static background. Objects are usually found "
          "with background subtraction such as MOG2, a Gaussian mixture model [@mog2]. The reachable compression depends on how busy the "
          "scene is."),

    ("h2", "Security and Adversarial Attacks"),
    ("p", "Schneier and Kelsey [@schneier] described audit logs in which each entry is chained to the previous one "
          "with a keyed hash, so that past entries cannot be changed without the key; we use a keyed-hash message "
          "authentication code over SHA-256 (HMAC-SHA256) [@hmac]. "
          "Data at rest uses the Advanced Encryption Standard in Galois/Counter Mode (AES-GCM) [@gcm] with HMAC-based "
          "key derivation (HKDF) [@hkdf], sessions use JSON Web Tokens [@jwt] and "
          "passwords bcrypt [@bcrypt]. Detectors are vulnerable to crafted perturbations: the fast gradient sign "
          "method (FGSM) [@fgsm] takes one gradient step and projected gradient descent (PGD) [@pgd] iterates. The Adversarial Robustness Toolbox (ART) [@art] implements both "
          "and can wrap Ultralytics models, so we attacked the deployed detector itself."),
    ("p", "Public shop footage with ground truth is rare; UCF-Crime [@ucfcrime] clips served as demo footage only."),

    ("h2", "Summary"),
    ("p", "None of these techniques is new. What we missed in the literature we read, and in our own prototype, "
          "was the glue: when a track counts, when two tracks are the same person, how a threshold is calibrated on "
          "unlabelled store footage, and how every displayed number is traced back to a measurement."),
    ("table", "choices", "Building blocks used in OmniTrack AI",
     ["Area", "Options considered", "Used", "Reason"],
     [
         ["Detection", "YOLOv8n, YOLO11s, YOLO11m, YOLO26n", "YOLO11m at 960 px (GPU), YOLO11s at 640 px (CPU)",
          "Highest AP@0.5 on CAVIAR (Table {tab:det})"],
         ["Tracking", "ByteTrack, BoT-SORT, BoT-SORT with Re-ID", "ByteTrack; BoT-SORT per feed",
          "Best IDF1 on real CCTV and cheapest ({sec:trackeval})"],
         ["Re-ID model", "OSNet x1.0, OSNet-AIN x1.0", "OSNet-AIN, fine-tuned by us",
          "Designed for unseen cameras; fine-tuning improved store-domain accuracy ({sec:ft})"],
         ["Identity decision", "Greedy nearest match, Hungarian", "Hungarian with topology and per-camera gates",
          "Two new tracks cannot claim the same person"],
         ["Vector store", "FAISS, pgvector", "pgvector HNSW (cosine)", "One transactional database, fast enough"],
         ["Emotion", "FYP-I module (always \"neutral\"), HSEmotion", "HSEmotion EfficientNet-B0 (ONNX)",
          "Trained 8-class model on ONNX Runtime"],
         ["Fire", "Team YOLOv8n, fine-tuned YOLO11s", "YOLO11s with hard negatives",
          "Fewer false alarms ({sec:fire})"],
         ["Audit integrity", "SHA-256 chain, HMAC chain", "HMAC-SHA256 chain with signed anchor",
          "Database users cannot recompute keyed hashes"],
     ], [1.0, 1.5, 1.8, 1.9]),
]
