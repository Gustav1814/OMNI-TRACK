"""Chapter 7 (Testing and Evaluation).

Numbers: docs/EVALUATION.md and eval/results/*.json only (figure numbers via docs/report/FIGURES.md).
"""

F = "docs/report/figures/"

BLOCKS = [
    ("h1", "Testing and Evaluation", True, "evalch"),
    ("p", "This chapter answers two different questions. Automated tests check that the code does what "
          "its definitions say. Evaluation scripts measure how well the models and the whole system meet "
          "the criteria of Table {tab:criteria}. We report both, and for every criterion we give the "
          "measured value whether or not it reached the target. Each section says which data was used, "
          "shows the numbers, shows example images including failures, and ends with what we take from "
          "the result."),

    ("h2", "Test Strategy", "tests"),
    ("p", "Most of the logic that decides what a user sees is written as pure functions or small state "
          "machines ({sec:zoneimpl}), which made thorough testing cheap. The backend suite has 192 test "
          "functions in 19 modules (Table {tab:tests}); tests that need a GPU or a database skip themselves "
          "when those are absent. We test at four levels."),
    ("bullets", [
        "<b>Unit tests</b> feed single functions with hand-made input: a foot point on a polygon edge, a track that jitters over an entry line, an audit chain with one changed byte.",
        "<b>Component tests</b> run a whole module without the network or the GPU: the Re-ID coordinator with synthetic embeddings, the inference worker with a fake model that sleeps, the tracker with scripted boxes.",
        "<b>A golden-clip test</b> runs a 20-second recorded clip through the real detector and tracker and fails if identity switches, confirmed tracks or recall leave fixed bounds (at most 3 switches, at most 12 tracks, recall at least 0.68). It is slow, so it runs on request and before a release.",
        "<b>Frontend tests</b> render every page against a mocked backend that returns no data and fail if any page crashes or renders nothing.",
    ]),
    ("p", "GitHub Actions runs a lint check, the fast backend suite on the CPU, the frontend build and "
          "the frontend tests on every push to the main branch and on every pull request. Appendix D "
          "lists the test modules in more detail."),
    ("table", "tests", "Backend test modules",
     ["Module", "Tests", "What it checks"],
     [
         ["test_analytics_definitions, test_analytics_engine", "51", "Foot point and polygon membership, line crossing, dwell, crowd hysteresis, queues, alerts, fire k-of-n"],
         ["test_core_reid, test_reid_selfcal, test_reid_flows", "31", "Quality gate, gallery views, topology, Hungarian assignment, handoff, fusion, self-calibration, camera-to-camera flows"],
         ["test_security_primitives, test_security_routes", "23", "Token types and lifetimes, password hashing, AES-GCM, weak secrets; every write route needs admin"],
         ["test_audit_chain", "14", "Every edit, deletion, reorder and truncation detected; recomputed hashes without the key"],
         ["test_alerts_evidence_export", "13", "Admin-only writes, encrypted evidence, queue overflow, path escape, exports"],
         ["test_pipeline_scheduling, test_core_worker, test_core_tracker, test_memory_guard", "29", "Batching and coalescing, specialist cadence, tracker confirmation and occlusion buffer, memory throttling and recovery"],
         ["test_demographics, test_eval_helpers, test_evaluation_router", "19", "Minimum samples per visit; AP and manifests; no result gives no_data"],
         ["test_detector_gpu_preprocess, test_stream_loop_ring", "11", "GPU letterbox equals OpenCV; file looping and frame ring bounds"],
         ["test_core_golden_clip (slow)", "1", "End-to-end tracking quality on a recorded clip"],
     ], [2.45, 0.55, 3.2], 9.5),

    ("h2", "Evaluation Setup", "setup"),
    ("p", "Unless stated otherwise, results were measured on the demo PC (Table {tab:hw}) on 16 November "
          "2026 with the shipped configuration: YOLO11m at 960 pixels and the fine-tuned OSNet-AIN. The "
          "detection comparison was rerun on 3 December 2026 to add YOLO26n. The audit-chain test ran on "
          "a laptop on 14 November, because it needs no GPU. Synopsis and search latency are CPU-side "
          "numbers; the database runs in Docker on the same PC."),
    ("table", "hw", "Evaluation hardware and software",
     ["Item", "Demo PC (all GPU results)", "Development machine"],
     [
         ["Processor", "AMD Ryzen 5 5600, 6 cores, 12 threads", "Intel Core i5-1245U (laptop)"],
         ["Memory", "16 GB", "4 to 7 GB free during work"],
         ["Graphics card", "NVIDIA GeForce RTX 3060 Ti, 8 GB", "None"],
         ["Operating system", "Windows 11", "Linux"],
         ["Python, PyTorch", "3.12, PyTorch 2.15 with CUDA 13.2", "3.12, CPU build"],
         ["Database", "PostgreSQL 16.15 with pgvector 0.8.6 in Docker", "Same"],
         ["Used for", "Training, all evaluations, demo recording", "Coding, unit tests, audit-chain evaluation"],
     ], [1.3, 2.7, 2.2]),
    ("p", "Table {tab:datasets} lists the datasets. All of them are public, and Appendix G gives the "
          "source and licence of each together with the provenance of every result file. Every script "
          "froze its sample on the first run ({sec:harness}), so a rerun measures the same items."),
    ("table", "datasets", "Datasets used for evaluation and training",
     ["Dataset", "Used for", "Licence"],
     [
         ["CAVIAR [@caviar], 26 two-view sequences", "Detection, tracking, Re-ID hold-out, fire negatives, synopsis", "Research, acknowledge"],
         ["Market-1501 [@market]", "Re-ID benchmark, fine-tuning", "Research only"],
         ["Mall [@mall]", "Crowd density", "Research, cite"],
         ["FER-2013 [@fer2013] test split", "Emotion", "Research"],
         ["FairFace [@fairface] validation", "Age band and gender", "CC BY 4.0"],
         ["D-Fire [@dfire]; SKU-110K [@sku110k]", "Fire training and test; hard negatives", "CC0; authors' terms"],
         ["COCO val2017 [@coco], person subset", "Adversarial evaluation", "CC BY 4.0 (labels)"],
         ["NVIDIA PhysicalAI-SmartSpaces [@nvidia]", "Store scene, tracker A/B, cross-camera Re-ID", "CC BY 4.0"],
         ["EPFL \"laboratory\" [@epfl]", "Re-ID on unseen video", "Research"],
         ["UCF-Crime [@ucfcrime]; FIRESENSE [@firesense]", "Demo footage only", "Research; CC BY 4.0"],
     ], [2.5, 2.5, 1.2], 9.5),
    ("p", "CAVIAR carries most of our evaluation, and its limits should be stated once. It was filmed "
          "in a shopping centre in Lisbon with two synchronised cameras, one along the corridor and one "
          "facing the shop front, at 384 by 288 pixels. That is low even for CCTV, and it is one place "
          "with one set of people. It is also the only public shop-like footage we found that has "
          "person boxes with identities, which is why we used it."),

    ("h2", "Summary of Results", "summary"),
    ("p", "Table {tab:results} gives the result for each proposal criterion: five pass, four fail, one "
          "was not measured, and adversarial robustness is reported without a target. Fire counts as a "
          "failure because its false-positive condition was missed. Table {tab:extra} lists measurements "
          "that have no proposal target. The dashboard shows the same results from the same files "
          "(Figure {fig:evalui})."),
    ("table", "results", "Results against the success criteria. Source: docs/EVALUATION.md and eval/results.",
     ["Criterion", "Target", "Measured", "Result"],
     [
         ["Person detection, AP@0.5", "> 0.85", "0.8734", "Pass"],
         ["Re-ID Rank-1, Market-1501", "> 0.70", "0.7007", "Pass (by 0.0007)"],
         ["Search latency p95, top-10 of 100k", "< 100 ms", "4.06 ms", "Pass"],
         ["Audit tamper detection", "1.0", "1.0", "Pass"],
         ["Throughput, 4 x 720p", "≥ 20 FPS per camera", "20.6 FPS", "Pass"],
         ["Fire precision / false-positive rate", "> 0.90 / < 0.05", "0.920 / 0.060", "Pass / Fail (FPR by 0.010)"],
         ["Crowd level accuracy", "> 0.85", "0.144", "Fail"],
         ["Emotion accuracy, FER-2013", "> 0.70", "0.5599", "Fail"],
         ["Synopsis compression", "≥ 10x", "4.38x", "Fail"],
         ["Checkout queue length", "MAE ≤ 1 person", "None", "Not measured"],
         ["Adversarial robustness", "Documented", "PGD retention 0.047", "Reported"],
     ], [2.35, 1.35, 1.25, 1.25]),
    ("table", "extra", "Additional measurements without a proposal target. Source: eval/results.",
     ["Measurement", "Value", "Notes"],
     [
         ["Tracking on CAVIAR", "IDF1 0.793, HOTA 0.682, MOTA 0.737", "ByteTrack, 39 ID switches"],
         ["Store scene: detection", "AP@0.5 0.948", "Synthetic store, 15 cameras, 43,225 boxes"],
         ["Store scene: cross-camera Re-ID", "Rank-1 0.993, AUC 0.999", "31 shoppers, 1,170 queries"],
         ["Re-ID, CAVIAR hold-out", "AUC 0.967, TAR at 1 % FAR 0.644", "Shipped fine-tuned model"],
         ["Demographics, FairFace", "Gender 0.944, age ±1 band 0.966", "10,954 faces; lowest group gender 0.900"],
     ], [1.9, 2.0, 2.3]),
    ("fig", "evalui", ("shots", "18_evaluation-summary.png"),
     "Evaluation tab of the System page in the recorded interface (the tab was removed in the later redesign). The page reads the result files of this chapter: 15 of 16 criteria measured, with pass, fail, reported-only and not-measured counts and the hardware of each run.", 5.0, 2.6),

    ("h2", "Person Detection", "deteval"),
    ("p", "<b>Method.</b> The script eval/detect.py uses every 150th frame of both CAVIAR views of all "
          "26 sequences (487 frames, 1,169 boxes). The detector runs as in the pipeline but at confidence "
          "0.001 to get the full precision-recall curve, and AP@0.5 uses the 101-point COCO method. People "
          "under 24 pixels tall are ignore regions, as in the Caltech and CityPersons protocols "
          "[@caltech; @citypersons], because at 384 by 288 they are a few pixels high."),
    ("p", "<b>Result.</b> The shipped configuration reaches AP@0.5 0.8734 against a target of 0.85, with "
          "a maximum recall of 0.951 and 28.1 ms per frame (Table {tab:det}, Figure {fig:detbar}). Input "
          "size matters: YOLO11s gains 0.004 AP from 640 to 960 pixels, and YOLO11m at 960 adds 0.023 "
          "more. The FYP-I baseline YOLOv8n is precise but finds only 0.604 of the people at confidence "
          "0.5. We also measured the newer YOLO26n and did not adopt it, because at the operating "
          "threshold it misses more people (recall 0.648 at 640 pixels and 0.613 at 960)."),
    ("table", "det", "Person detection on CAVIAR, 487 frames. Source: eval/results/detection.json (RTX 3060 Ti; times are per frame and vary slightly between runs).",
     ["Model and input size", "AP@0.5", "Precision @0.5", "Recall @0.5", "ms / frame"],
     [
         ["YOLO11m @ 960 (shipped, GPU)", "0.8734", "0.9248", "0.7468", "28.1"],
         ["YOLO11s @ 960", "0.8503", "0.9116", "0.7237", "17.6"],
         ["YOLO11s @ 640 (shipped, CPU)", "0.8462", "0.9169", "0.7365", "11.6"],
         ["YOLO26n @ 640", "0.8297", "0.9571", "0.6484", "12.5"],
         ["YOLO26n @ 960", "0.8032", "0.9586", "0.6133", "14.5"],
         ["YOLOv8n @ 640 (FYP-I baseline)", "0.8289", "0.9792", "0.6039", "10.3"],
     ], [2.3, 0.85, 1.1, 1.0, 0.95]),
    ("fig", "detbar", ("repo", F + "detection_ap_recall.png"),
     "Person AP@0.5 and recall at confidence 0.5 for each detector and input size. CAVIAR, both views, 487 frames; the first row is the shipped configuration (eval/results/detection.json).", 4.6, 3.1),
    ("p", "<b>Reading the numbers.</b> Two points need care. First, CAVIAR labels only the people who "
          "take part in each acted scenario, so a correct detection of an unlabelled bystander counts as "
          "a false positive, and our precision values are pessimistic. Second, AP and the operating point "
          "tell different stories. The three smallest models have similar AP, but at the confidence the "
          "application uses for confirmed tracks their recall differs by more than ten points. A shop "
          "manager experiences recall, the person who was or was not counted, so we chose the model on "
          "both columns. The margin over the target is 0.023, which is small, and it holds for this "
          "footage only."),
    ("p", "Figure {fig:detqual} shows the shipped detector on the first COCO validation images that "
          "contain people, chosen by image number and not by us. Three of the four panels are marked as "
          "failures by the script's own rule (F1 below 0.8): a small person at the back of a living room "
          "is missed, one of two overlapping baseball players is missed, and in a tennis scene the "
          "detector reports five boxes along the top edge, where the stands begin, that the annotation "
          "does not contain. We show it because a page of perfect examples would say nothing about where the "
          "detector breaks."),
    ("fig", "detqual", ("repo", F + "qual_detection_coco.png"),
     "Detections of the shipped YOLO11m at 960 pixels on the first four COCO val2017 person images. Confidence 0.5, IoU 0.5 matching; panels with F1 below 0.8 are marked FAILURE by the figure script (eval/report_figures.py).", 4.6, 3.8),

    ("h2", "Multi-Object Tracking", "trackeval"),
    ("p", "<b>Method.</b> The script eval/track.py runs the detector and the application's tracker on "
          "four CAVIAR sequences in both views at every second frame (12.5 frames per second, 5,270 "
          "frames) and scores them with TrackEval [@trackeval]. Only confirmed tracks are scored, because "
          "only those are shown to the user, so the first two frames of every track count as misses."),
    ("p", "<b>Result.</b> The shipped setup reaches IDF1 0.793, HOTA 0.682 and MOTA 0.737 with 39 "
          "identity switches. TrackEval counts 38 people as tracked for most of their time in view "
          "and 13 as mostly lost. Figure {fig:trackqual} shows confirmed IDs on three frames and the "
          "first miss the figure script found."),
    ("fig", "trackqual", ("repo", F + "qual_tracking_caviar.png"),
     "Confirmed track IDs on CAVIAR EnterExitCrossingPaths1, corridor view. Three evenly spaced frames and the first miss found by eval/report_figures.py.", 6.0, 1.7),
    ("p", "The combined figure hides a split that Table {tab:trkseq} makes visible. In the corridor "
          "view, where people walk along the camera axis at a usable size, HOTA is between 0.69 and 0.75. "
          "In the front view of the same four scenes, where people are far away and small, it is between "
          "0.35 and 0.60. The two cameras see the same people at the same time, so the difference is the "
          "viewpoint alone. Almost all errors in the front view are misses (false negatives), not false "
          "boxes: the tracker cannot follow people the detector does not find. For a shop, the practical "
          "meaning is that camera placement decides tracking quality more than the choice of tracker."),
    ("table", "trkseq", "Tracking per sequence and view, ByteTrack with YOLO11m at 960 pixels. Source: eval/results/tracking.json.",
     ["Sequence", "View", "HOTA", "MOTA", "IDF1", "ID switches", "Misses"],
     [
         ["EnterExitCrossingPaths1", "Corridor", "0.685", "0.536", "0.744", "1", "54"],
         ["EnterExitCrossingPaths1", "Front", "0.601", "0.664", "0.798", "0", "84"],
         ["OneStopMoveEnter1", "Corridor", "0.737", "0.878", "0.831", "10", "801"],
         ["OneStopMoveEnter1", "Front", "0.466", "0.513", "0.647", "7", "943"],
         ["ThreePastShop1", "Corridor", "0.712", "0.779", "0.806", "4", "962"],
         ["ThreePastShop1", "Front", "0.352", "0.335", "0.456", "6", "501"],
         ["TwoEnterShop1", "Corridor", "0.753", "0.773", "0.886", "5", "381"],
         ["TwoEnterShop1", "Front", "0.417", "0.438", "0.575", "6", "689"],
         ["All eight (combined)", "", "0.682", "0.737", "0.793", "39", "4,415"],
     ], [2.0, 0.8, 0.7, 0.7, 0.7, 0.85, 0.7], 9.5),
    ("p", "<b>Tracker comparison.</b> We compared ByteTrack with BoT-SORT [@botsort], with and without "
          "the application's Re-ID features, on identical cached detections, so only the association "
          "differs (Table {tab:ab}, Figure {fig:trkbar}). On real CCTV, ByteTrack is best on all three "
          "measures, though the gaps are small. In the crowded synthetic store, BoT-SORT with Re-ID "
          "features is slightly better, but it computes one embedding per detection, about twice the cost "
          "per frame, which would break the four-camera budget. The store is harder for every tracker: "
          "ByteTrack's association accuracy is 0.428 there against 0.709 on CAVIAR, because many "
          "shoppers cross each other in the aisles. ByteTrack therefore stays the default, and "
          "BoT-SORT without Re-ID is a per-feed option for crowded aisles."),
    ("table", "ab", "Tracker comparison on identical detections. Source: eval/results/tracking.json and retail_store.json.",
     ["Tracker", "CAVIAR IDF1 / HOTA / ID sw.", "Store IDF1 / HOTA / ID sw.", "Cost"],
     [
         ["ByteTrack (default)", "0.793 / 0.682 / 39", "0.556 / 0.577 / 535", "1x"],
         ["BoT-SORT", "0.787 / 0.678 / 51", "0.570 / 0.586 / 513", "about 1x"],
         ["BoT-SORT + Re-ID features", "0.789 / 0.678 / 51", "0.578 / 0.593 / 494", "about 2x"],
     ], [1.8, 1.7, 1.7, 1.0]),
    ("fig", "trkbar", ("repo", F + "tracking_hota_mota_idf1.png"),
     "HOTA, MOTA and IDF1 of the three tracker settings on the CAVIAR tracking subset. Four sequences in two views, identical detections (eval/results/tracking.json).", 4.8, 2.5),

    ("h2", "Re-identification", "reideval"),
    ("p", "A wrong merge corrupts every number that uses global IDs, so we measured Re-ID five ways: on "
          "the standard benchmark, before and after fine-tuning, on shop-like crops, across two real "
          "views, and on footage the system had never seen."),
    ("h3", "Market-1501 Benchmark"),
    ("p", "The script eval/reid.py follows the standard protocol (3,368 queries, 15,913 gallery images, "
          "no re-ranking). For the criterion we scored the stock MSMT17 weights, which never saw "
          "Market-1501. Rank-1 is 0.7007, passing the 0.70 target by 0.0007, with Rank-5 0.840, Rank-10 "
          "0.884 and mAP 0.433 (Figure {fig:market}). The fine-tuned model scores much higher, but it was "
          "trained on Market's own training split, so that number is not used for the criterion. A pass "
          "by seven ten-thousandths is a pass on paper and nothing more; what matters for the "
          "application is the next four measurements."),
    ("fig", "market", ("repo", F + "reid_market1501.png"),
     "Rank-1, Rank-5, Rank-10 and mAP of the stock OSNet-AIN weights on Market-1501. Standard test protocol; the weights never saw Market-1501 (eval/results/reid.json).", 4.4, 2.4),
    ("h3", "Effect of Fine-tuning", "ft"),
    ("p", "Table {tab:ft} and Figure {fig:ftbar} compare the weights as scored by the training script, "
          "whose own evaluation code scores the stock model at Rank-1 0.710 rather than 0.7007; we quote "
          "each number with the script that produced it. The deciding numbers are on the CAVIAR hold-out, "
          "never used for training or checkpoint selection: AUC rose from 0.922 to 0.967 and TAR at 1 % "
          "FAR from 0.463 to 0.648 (0.644 when scored by eval/reid_caviar.py below). In plain terms, at a "
          "setting that wrongly accepts one in a hundred different-person pairs, the stock model "
          "recognised 46 % of same-person pairs and the fine-tuned model 65 %. Both conditions of our "
          "switch rule were met, so the fine-tuned weights are the ones shipped."),
    ("table", "ft", "Re-ID before and after fine-tuning. Source: eval/results/reid_finetune.json.",
     ["Metric", "Stock MSMT17", "Fine-tuned", "Change"],
     [
         ["CAVIAR hold-out AUC", "0.922", "0.967", "+0.045"],
         ["CAVIAR hold-out TAR @ 1 % FAR", "0.463", "0.648", "+0.185"],
         ["Market-1501 Rank-1 (in-domain after training)", "0.710", "0.919", "+0.209"],
         ["Market-1501 mAP", "0.442", "0.782", "+0.340"],
     ], [2.8, 1.1, 1.1, 0.9]),
    ("fig", "ftbar", ("repo", F + "reid_finetune_before_after.png"),
     "Re-ID before and after fine-tuning. Market-1501 test protocol and CAVIAR hold-out sequences; 30 epochs on the RTX 3060 Ti (eval/results/reid_finetune.json).", 4.6, 2.5),
    ("p", "We also tried a second training run that stopped treating the two CAVIAR views of a sequence "
          "as different people in every loss term. It was not better (hold-out AUC 0.968 against 0.967, "
          "cross-view AUC 0.889 against 0.896), so it was not shipped. We mention it because a report "
          "that lists only the experiments that worked gives a wrong picture of how the result was "
          "reached."),
    ("h3", "Store Domain: CAVIAR Hold-out"),
    ("p", "The script eval/reid_caviar.py compares ground-truth crops within the seven held-out "
          "sequences: a positive pair is the same person at least three seconds apart. The shipped model "
          "reaches AUC 0.967 and TAR 0.644 at 1 % FAR (Figure {fig:sim}). At the shipped threshold of "
          "0.72 it accepts 43.8 % of same-person pairs and 0.21 % of different-person pairs. That is "
          "deliberate: a split costs one extra identity, while a false merge silently corrupts dwell "
          "times, journeys and visit counts. Because CAVIAR identities are per view, the false accept "
          "rate is slightly pessimistic. The figures are for single crop pairs; the application averages "
          "the best five crops of a track, which is more stable than any single pair."),
    ("fig", "sim", ("repo", F + "reid_caviar_similarity.png"),
     "Same-person and different-person similarity on the CAVIAR hold-out. Crop pairs within the held-out sequences, with the shipped threshold; median 0.70 for the same person and 0.41 for different people (eval/results/reid_caviar.json).", 4.9, 2.6),
    ("h3", "Cross-Camera Handover"),
    ("p", "CAVIAR does not link people across its views, so 18 cross-view pairs were linked by eye from "
          "contact sheets (a single pass, without a second annotator) and scored with eval/reid_crossview.py. On the test sequences appearance separates people moderately (pair "
          "AUC 0.90, Rank-1 0.86), but the shop-front view is small and blurred: keeping precision at "
          "90 % would need a threshold of 0.69, which accepts only 14 % of handovers, and that threshold "
          "was fitted on the same labels; leave-one-sequence-out precision was 0.64. We therefore did not "
          "lower the cross-camera gate by hand. Figure {fig:xview} shows both failure kinds: two different "
          "people at similarity 0.95, and one person whose two crops score 0.29."),
    ("fig", "xview", ("repo", F + "qual_reid_crossview.png"),
     "Re-ID across CAVIAR views and its failures. Top: tracklets of EnterExitCrossingPaths1 paired across the two views by the Hungarian step; all three pairs (0.63, 0.52, 0.51) fall below 0.72, so no handover is accepted. Bottom: the most similar pair of different people and the least similar pair of the same person in the hold-out sequences (eval/report_figures.py).", 4.0, 4.6),
    ("p", "To separate the method from the footage, we ran the same pipeline on the first 120 s of all "
          "15 cameras of NVIDIA's synthetic store [@nvidia], where every shopper has one identity across "
          "cameras. Cross-camera Rank-1 is 0.993 and AUC 0.999 over 1,170 queries from 31 shoppers, and "
          "at 0.72, 99.1 % of queries are accepted at 99.5 % precision. The method works when views are "
          "clear; CAVIAR's weak result comes from its blurred front camera. The store is rendered, not "
          "filmed: its people are sharp, evenly lit and never motion-blurred, so this is an upper bound "
          "and not a real-store number."),
    ("h3", "Unseen Video", "unseen"),
    ("p", "Last, we used footage that played no part in tuning: two overlapping cameras of the EPFL "
          "\"laboratory\" sequence [@epfl] with four people and no topology configured. The first run "
          "exposed a design error: unknown camera pairs were blocked, so 19 identities were created and "
          "nobody was linked across cameras. Table {tab:unseen} shows the effect of the two fixes of "
          "{sec:identity}. Self-calibration matters here because the EPFL people look alike to the model "
          "(the 99th percentile of co-visible similarities is 0.87 to 0.94), so the gate rises. As a "
          "check of the rule, on CAVIAR TwoEnterShop1 the label-free 99th percentile was 0.663, the same "
          "as the value from ground truth."),
    ("table", "unseen", "Re-ID on unseen EPFL video, 4 people, 2 cameras. Source: eval/results/reid_unseen.json (shipped version) and docs/EVALUATION.md (earlier versions).",
     ["Version", "Identities (ideal 4)", "Seen on both cameras"],
     [
         ["Unknown camera pairs blocked (before)", "19", "0"],
         ["Unknown camera pairs may overlap", "11", "7"],
         ["Plus per-camera self-calibration (shipped)", "9", "6"],
     ], [3.2, 1.5, 1.5]),
    ("p", "Fragmentation remains: 9 identities for 4 people, about 2.25 per person. The run also "
          "recorded why crops were rejected by the quality gate: 1,149 were cut by the frame edge, 200 "
          "had the wrong shape, 110 were weak detections, 43 were occluded and 10 were too small, against "
          "841 that passed. The room is small and people are often half out of view, so more than half of "
          "all crops were unusable, which goes a long way to explain the split identities. We count this "
          "as a partial result. Linking across cameras works on footage we never tuned for, but one "
          "person is still two or three IDs over a few minutes. The clip has no identity labels, so "
          "the script counts identities and cannot show whether two people were ever merged."),
    ("h3", "What the five measurements say together"),
    ("p", "On clear views the method links people across cameras almost perfectly; on small, blurred "
          "views it mostly refuses to link, which is the safe failure; and on new footage it links but "
          "fragments. The benchmark number that our proposal asked for turned out to be the least "
          "informative of the five."),

    ("h2", "Search Latency", "searcheval"),
    ("p", "The script eval/search_latency.py loads 100,000 normalised 512-dimensional embeddings (10,000 "
          "synthetic identities with 10 noisy views each) into a temporary table with the application's "
          "HNSW index (m = 16, ef_construction = 64, ef_search = 40) and runs 1,000 top-10 queries, timed "
          "at the client including the round trip to the database. Table {tab:search} and Figure "
          "{fig:searchbar} give the result: the 95th percentile is 4.06 ms against a target of 100 ms, "
          "and the index returns 97.2 % of the exact top-10 results."),
    ("table", "search", "Top-10 search over 100,000 embeddings with the pgvector HNSW index. Source: eval/results/search_latency.json.",
     ["Measure", "Value"],
     [
         ["Median latency (p50)", "2.82 ms"],
         ["95th percentile (p95), the criterion", "4.06 ms"],
         ["99th percentile (p99)", "4.74 ms"],
         ["Mean latency", "2.94 ms"],
         ["Recall of the top 10 against exact search", "0.972"],
         ["Loading 100,000 vectors", "1.3 s"],
         ["Building the HNSW index", "70.3 s"],
     ], [3.6, 2.0]),
    ("fig", "searchbar", ("repo", F + "search_latency.png"),
     "Latency of top-10 cosine search over 100,000 embeddings. 1,000 queries, timed at the client with the database on the same machine (eval/results/search_latency.json).", 4.4, 2.4),
    ("p", "The margin is a factor of about 25, so the target was not ambitious for this size. The "
          "query plan was checked to confirm that the index is used. Two limits apply. The embeddings "
          "are synthetic, so the recall figure describes the index and not real Re-ID data. And the index took 70 "
          "seconds to build for 100,000 vectors; in the application it is built incrementally as rows "
          "arrive, but a shop that wanted to re-embed its whole history with a new model would wait."),

    ("h2", "Throughput", "fps"),
    ("p", "<b>Method.</b> The script eval/throughput.py reads GET /api/pipeline/health while the backend "
          "streams four 1280 by 720 feeds with every model switched on (detection, Re-ID, fire, product "
          "and emotion) and the processing cap raised to 30 FPS, and takes each camera's median frame "
          "rate over 120 seconds."),
    ("p", "<b>Result.</b> The slowest camera ran at 20.6 FPS and the others at 20.8 (Figure {fig:fps}), "
          "which meets the target of 20. The graphics card was 64 % busy on average, drew 159 W and used "
          "2,050 MiB of its 8 GB memory. Before the worker changes described in {sec:workers} the same "
          "test gave 14.85 FPS."),
    ("fig", "fps", ("repo", F + "throughput_fps.png"),
     "Frames per second per model and per live camera. Model rows are from the 16 November evaluation runs; the bottom rows are the per-camera medians of the four-camera test (eval/results/detection.json, tracking.json, crowd.json, fire.json, throughput.json).", 3.8, 4.0),
    ("p", "Table {tab:stage} breaks one frame of one camera into stages. Detection is nearly all of "
          "it: 44.9 ms of a 49.0 ms median, and that is the time for one batch of four frames, one from "
          "each camera. Tracking, the identity lookup and the zone analytics together take under one "
          "millisecond. The detection worker was busy 91 % of the time with an average batch of 4.0 "
          "frames, so the pipeline is limited by the detector model and not by our code around it. The "
          "specialist models run on their own worker on a time cadence (fire every 0.5 s, faces every "
          "second, products every two seconds) and do not appear in "
          "the frame total."),
    ("table", "stage", "Stage latency for one camera in the four-camera test, in milliseconds. Source: eval/results/throughput.json.",
     ["Stage", "Median", "95th percentile", "Notes"],
     [
         ["Frame age at start", "17.6", "32.9", "Time since the frame was decoded"],
         ["Wait in the detection queue", "2.7", "3.9", "Includes the 6 ms coalescing window"],
         ["Detection", "44.9", "51.6", "One batch of four frames, YOLO11m at 960"],
         ["Tracking", "0.7", "0.9", "ByteTrack"],
         ["Identity lookup", "0.1", "0.1", "Coordinator, per frame"],
         ["Zone analytics", "0.1", "0.1", ""],
         ["Frame total", "49.0", "56.2", "About 20.4 frames per second"],
         ["Re-ID embedding (separate worker)", "42.5", "61.9", "Only when a track has a new good crop"],
         ["Fire model (separate worker)", "29.2", "36.2", "Time cadence"],
         ["Emotion model (separate worker)", "26.0", "37.6", "Time cadence"],
     ], [2.2, 0.8, 1.2, 2.2], 9.5),
    ("p", "The margin over the target is 0.6 FPS, and it was reached with a consumer GPU at two thirds "
          "of its load, so there is some room but not much. The shipped default is 6 frames per second "
          "per camera. That is enough for dwell times and queue lengths, which change over seconds, and "
          "it leaves the card free for more cameras or for someone to watch a live feed."),

    ("h2", "Fire and Smoke", "fire"),
    ("p", "<b>Method.</b> The script eval/fire.py scores the model per image on a frozen third of the "
          "D-Fire test split (1,436 images) and runs the application's alarm rule over the fire-free "
          "CAVIAR evaluation half (0.48 hours) and the store clips."),
    ("p", "<b>Result.</b> At the alarm gate of 0.5, precision is 0.920 (pass) and the false-positive "
          "rate 0.060, missing the 0.05 target by 0.010; recall is 0.60 and box AP@0.5 is 0.61 for fire "
          "and 0.55 for smoke. Every measure improved on the first model (Table {tab:fire})."),
    ("table", "fire", "Old and new fire model on held-out data. Source: eval/results/fire.json and fire_old_model.json.",
     ["Held-out test", "Old fire-smoke.pt", "New fire-smoke-omnitrack.pt"],
     [
         ["D-Fire precision / recall / FPR at 0.5", "0.804 / 0.277 / 0.078", "0.920 / 0.600 / 0.060"],
         ["D-Fire AP@0.5 fire / smoke", "0.27 / 0.10", "0.61 / 0.55"],
         ["CAVIAR evaluation half, app alarm rule", "8.3 false alarms per hour", "0 per hour"],
         ["Store shelf-aisle clip (packaging)", "1 false alarm", "0"],
         ["Store fire clip", "Alarm at 23.5 s", "Alarm at 11.5 s"],
     ], [2.5, 1.7, 2.0]),
    ("p", "Table {tab:firethr} shows the trade-off behind the missed criterion. At a threshold of 0.6 "
          "the false-positive rate would be 0.040, under the target, but recall would drop to 0.50 "
          "(Figure {fig:fire}). We kept 0.5 because missing a fire is worse than an extra alarm, and in "
          "video the 3-of-5 rule removes single-frame false positives, as the zero false alarms per hour "
          "on store footage show. The criterion is defined per image, however, so we record it as "
          "failed."),
    ("table", "firethr", "Fire model at three confidence thresholds on 1,436 D-Fire test images (768 with fire or smoke, 668 without). Source: eval/results/fire.json.",
     ["Threshold", "Precision", "Recall", "False-positive rate", "Correct alarms", "False alarms", "Missed"],
     [
         ["0.4", "0.906", "0.678", "0.081", "521", "54", "247"],
         ["0.5 (shipped)", "0.920", "0.600", "0.060", "461", "40", "307"],
         ["0.6", "0.935", "0.504", "0.040", "387", "27", "381"],
     ], [1.1, 0.8, 0.7, 1.2, 0.95, 0.85, 0.7], 9.5),
    ("fig", "fire", ("repo", F + "fire_precision_recall.png"),
     "Fire model precision, recall and false-positive rate at three thresholds. D-Fire test subset of 1,436 images; the application's alarm gate is 0.5 (eval/results/fire.json).", 4.9, 2.7),
    ("p", "The recall of 0.60 deserves as much attention as the false-positive rate. Four of ten D-Fire "
          "images with fire or smoke raise no detection at the gate. Figure {fig:firequal} shows the "
          "pattern on the first test images: the image without fire is correctly left alone, both night "
          "fires raise the alarm, and thin smoke against a bright sky is missed. Distant smoke is the weak class. Indoors we have a different gap: "
          "the only indoor fire clip we could find, a kitchen fire from FIRESENSE, stays mostly below the "
          "0.5 gate with this model, so the live demonstration uses an outdoor CCTV clip. A shop should "
          "treat this module as an early warning beside its smoke detectors and never as a "
          "replacement."),
    ("fig", "firequal", ("repo", F + "qual_fire_dfire.png"),
     "The shipped fire model on the first negative, smoke-only and fire images of the frozen D-Fire test subset. Alarm gate 0.5; a panel is a FAILURE when the alarm decision disagrees with the label (eval/report_figures.py).", 4.6, 3.8),

    ("h2", "Crowd Density", "crowd"),
    ("p", "<b>Method.</b> The script eval/crowd.py counts people detected by YOLO11s at 960 pixels whose "
          "head point lies in the Mall region of interest and converts the count to a level with the "
          "application's classifier (capacity 50, with level borders at 5, 15, 30 and 45 people). The "
          "true level uses the same classifier on the annotated head count. The sample is every fourth "
          "frame, 500 frames."),
    ("p", "<b>Result.</b> The level accuracy is 0.144 against a target of 0.85, our clearest failure. "
          "The count error explains it: the mean absolute error is 16.26 people with a bias of -16.26 "
          "against an average of 31 people in view, so about half the people are missed, in every single "
          "frame (Table {tab:crowdres}, Figure {fig:crowdbar})."),
    ("table", "crowdres", "Crowd counting on Mall, 500 frames, average of 31.2 people per frame. Source: eval/results/crowd.json.",
     ["Detector input", "Count MAE", "Bias", "RMSE", "Level accuracy", "ms / frame"],
     [
         ["YOLO11s at 960 px (reported)", "16.26", "-16.26", "17.22", "0.144", "15.7"],
         ["YOLO11s at 640 px", "20.68", "-20.68", "21.92", "0.018", "5.8"],
     ], [2.2, 0.9, 0.8, 0.8, 1.1, 0.8]),
    ("fig", "crowdbar", ("repo", F + "crowd_count_error.png"),
     "Count error and crowd-level accuracy on Mall for two detector input sizes. Detector counts inside the dataset's region of interest at confidence 0.5, capacity 50 (eval/results/crowd.json).", 5.6, 2.0),
    ("p", "The reason the level accuracy is so much worse than \"half\" lies in the make-up of the data. "
          "Of the 500 frames, 270 are truly at level high, 208 at medium and 20 at critical. A counter "
          "that sees half the people reports low or medium nearly always, so it is wrong on almost every "
          "high and critical frame and right mainly by accident on some medium ones. Figure {fig:crowd} "
          "shows frames with 50 and 30 annotated heads on which we counted 16 and 10."),
    ("fig", "crowd", ("repo", F + "qual_crowd_mall.png"),
     "Counted people against annotated heads on Mall frames. Frames marked FAILURE have the wrong crowd level (Mall dataset [@mall], YOLO11s at 960 px, eval/report_figures.py).", 4.2, 3.4),
    ("p", "The Mall camera looks down a concourse at a dense, overlapping crowd at 640 by 480, where "
          "most people show only a head and shoulders. That is exactly the case in which the literature "
          "says counting by detection fails ({sec:litcrowd}), and the published regression method on this "
          "dataset, trained on the first 800 frames of this same camera, has an error of about 3 people "
          "where ours has 16. A density-map counter such as "
          "CSRNet [@csrnet] is the known fix. We did not have time to train one, and we did not want to "
          "tune the level borders until the number looked better, so the module ships with this result "
          "stated. For a zone with a handful of people, such as a queue, the same counter works; the "
          "failure is specific to dense scenes."),

    ("h2", "Emotion and Demographics", "emoeval"),
    ("p", "<b>Emotion.</b> The script eval/emotion.py passes all 7,178 FER-2013 test faces through the "
          "application's preprocessing and the shipped model, taking the highest score over the seven "
          "classes FER-2013 shares with it. Accuracy is 0.5599 against a target of 0.70 (strict 8-way "
          "0.553, macro recall 0.523). Happy faces are recognised well (recall 0.852); fear (0.384), "
          "sadness (0.407) and surprise (0.439) poorly (Figure {fig:emo})."),
    ("fig", "emo", ("repo", F + "emotion_per_class.png"),
     "Per-class recall of the emotion model on FER-2013. All 7,178 test faces; the dashed line is the overall 7-class accuracy (eval/results/emotion.json).", 4.9, 2.6),
    ("p", "The confusion matrix (Figure {fig:emoconf}) shows where the errors go. Of 831 surprised "
          "faces, 396 were labelled fearful, more than were labelled surprised (365). Of 1,247 sad faces, "
          "314 were labelled neutral. These pairs share much of their facial movement, wide eyes in one "
          "case and a still mouth in the other. Figure {fig:emoqual} shows the first eight test faces in the frozen order with "
          "the model's answer, three of them wrong."),
    ("fig", "emoconf", ("repo", F + "emotion_confusion.png"),
     "Confusion matrix of the emotion model on FER-2013. Rows are the true class, in percent of the row with counts (eval/results/emotion.json).", 4.0, 3.8),
    ("fig", "emoqual", ("repo", F + "qual_emotion_fer2013.png"),
     "The first eight FER-2013 test faces in the frozen order with the model's prediction. The model was trained on AffectNet, so this is a cross-dataset test (eval/report_figures.py).", 5.0, 2.9),
    ("p", "This is a cross-dataset test: the model learned from AffectNet's colour photographs and is "
          "tested on 48 by 48 grey-scale crops. Published results above 70 % on FER-2013 come from models "
          "trained on FER-2013 itself ({sec:litface}), and the dataset's own authors put human accuracy at "
          "about 65 %. Our criterion of 0.70 was therefore set without knowing the benchmark well. Store "
          "faces are smaller and less frontal still, which is why the module is optional and skips faces "
          "under 40 pixels."),
    ("p", "<b>Age and gender.</b> These had no proposal target, but we measured them per group because "
          "they can be unfair. On 10,954 FairFace validation faces, gender accuracy is 0.944, the exact "
          "age band is right for 0.605 and within one band for 0.966. Gender accuracy is lowest for the "
          "group the dataset labels Black (0.900) and highest for Middle Eastern (0.965), a gap of 0.066 "
          "(Table {tab:demo}, Figure {fig:demo})."),
    ("table", "demo", "Gender and age-band accuracy per FairFace race group (the dataset's labels), 10,954 faces. Source: eval/results/demographics.json.",
     ["Group", "Gender", "Age band exact", "Age band within one"],
     [
         ["East Asian", "0.953", "0.622", "0.968"],
         ["Indian", "0.957", "0.606", "0.968"],
         ["Black", "0.900", "0.573", "0.956"],
         ["White", "0.942", "0.597", "0.967"],
         ["Middle Eastern", "0.965", "0.619", "0.979"],
         ["Latino or Hispanic", "0.952", "0.611", "0.964"],
         ["Southeast Asian", "0.944", "0.615", "0.963"],
         ["All faces", "0.944", "0.605", "0.966"],
     ], [1.9, 1.1, 1.4, 1.6]),
    ("fig", "demo", ("repo", F + "demographics_by_group.png"),
     "Gender and age-band accuracy per race group on FairFace. Dataset labels, 10,954 faces; the estimates must not be used for decisions about individuals (eval/results/demographics.json).", 4.2, 3.5),
    ("p", "Exact age bands are right only six times in ten, but Figure {fig:ageconf} shows that the "
          "errors are nearly always one band off: a person of 30 to 39 is most often mistaken for 20 to "
          "29. For a chart that shows the rough age mix of an afternoon's visitors that is tolerable; for "
          "anything about one person it is not. Figure {fig:demolow} repeats the test with faces shrunk "
          "to 32 pixels wide, closer to what a store camera sees: gender accuracy falls from 0.939 to "
          "0.926 and exact age from 0.615 to 0.582 on the same subset. Figure {fig:demoqual} shows the "
          "first eight validation faces with the predictions. These numbers are why the module is "
          "optional and hides results below 20 visits."),
    ("fig", "ageconf", ("repo", F + "demographics_age_confusion.png"),
     "Age-band confusion matrix on FairFace validation. Rows are the true band; most errors fall in a neighbouring band (eval/results/demographics.json).", 4.0, 3.8),
    ("fig", "demolow", ("repo", F + "demographics_lowres.png"),
     "Demographics accuracy at native resolution and at 32 pixels wide. Every fourth FairFace validation face, approximating faces seen by a store camera (eval/results/demographics.json).", 4.4, 2.4),
    ("fig", "demoqual", ("repo", F + "qual_demographics_fairface.png"),
     "The first eight FairFace validation faces with predicted gender and age band. A panel is a FAILURE when the gender is wrong or the age is off by more than one band; the binary gender label is the dataset's (eval/report_figures.py).", 5.0, 3.0),

    ("h2", "Video Synopsis", "synopsis"),
    ("p", "The script eval/synopsis.py joins all 26 CAVIAR corridor sequences into a 24.2-minute clip and "
          "runs the synopsis engine. The result is 5.5 minutes long, a compression of 4.38 times against "
          "a target of 10 (Table {tab:synres}, Figure {fig:synbar}). All 491 tubes that passed the noise "
          "filter were kept, so no event was lost; 642 of the 1,133 candidate tubes were filtered as "
          "noise for being too short or too small."),
    ("table", "synres", "Video synopsis of 26 concatenated CAVIAR corridor sequences. Source: eval/results/synopsis.json.",
     ["Measure", "Value"],
     [
         ["Original length", "1,451.8 s (36,296 frames)"],
         ["Synopsis length", "331.5 s (8,288 frames)"],
         ["Compression achieved (target 10)", "4.38"],
         ["Candidate tubes found", "1,133"],
         ["Filtered as noise", "642"],
         ["Tubes kept in the synopsis", "491 of 491"],
         ["Processing time on the CPU", "201.6 s"],
         ["Peak memory", "101.4 MB"],
     ], [3.2, 2.4]),
    ("fig", "synbar", ("repo", F + "synopsis_compression.png"),
     "Length of the source recording and of its synopsis. CAVIAR corridor camera, all 26 sequences concatenated, 24.2 minutes (eval/results/synopsis.json).", 4.8, 1.95),
    ("p", "The target assumed long, sparse footage. The CAVIAR corridor has people in view almost all "
          "the time, and with at most six tubes on screen and a limit on overlap, the engine cannot "
          "compress further without drawing people on top of each other. The published ratios in Table "
          "{tab:synlit} show the same dependence on the scene: between 2 and 12 for the same method on "
          "different clips. Two things did work as intended. Processing took 3.4 minutes for 24 minutes "
          "of video, about seven times faster than real time on the CPU, and peak memory was 101 MB, "
          "which matters because the remediation plan lists a memory blow-up as the fault of the FYP-I synopsis. The clip is also shorter than the 30 "
          "minutes the criterion names; a longer, quieter recording, such as a shop at night, is the "
          "obvious next test, and we expect a much higher ratio there but have not measured it."),

    ("h2", "Audit Chain", "auditeval"),
    ("p", "The script eval/audit_chain.py builds a 1,000-entry chain and runs 100 trials of each of "
          "seven attacks. Table {tab:audit} lists them. All 700 were "
          "detected and the clean chain verified, so the detection rate is 1.0."),
    ("table", "audit", "Tampering attacks on a 1,000-entry audit chain, 100 trials each. Source: eval/results/audit_chain.json.",
     ["Attack", "What the attacker does", "Detected"],
     [
         ["Mutate", "Changes the content of one row", "100 of 100"],
         ["Forge", "Changes a row and recomputes its hash with a guessed key", "100 of 100"],
         ["Delete", "Removes one row from the middle", "100 of 100"],
         ["Insert", "Adds a row between two existing ones", "100 of 100"],
         ["Swap", "Exchanges two adjacent rows", "100 of 100"],
         ["Truncate", "Removes the newest rows", "100 of 100"],
         ["Downgrade", "Replaces a keyed row with an old-style unkeyed one", "100 of 100"],
     ], [1.1, 3.9, 1.2]),
    ("p", "A perfect score here is what the construction promises, and the test mainly guards against "
          "our own mistakes in implementing it. The interesting row is truncation: the chain alone "
          "cannot detect it, and it is caught only because the run supplies the signed anchor, as the "
          "server does. The test does not cover an attacker who has the HMAC key, for example somebody "
          "who can read the server's environment. Against that attacker no log kept on the same machine "
          "is safe, and the remedy would be to send the anchor to a second machine, which we have not "
          "built."),

    ("h2", "Adversarial Robustness", "adv"),
    ("p", "The script eval/adversarial.py wraps the deployed YOLO11m (at 640 pixels) in ART's "
          "PyTorchYolo estimator and attacks it in white-box mode on 50 COCO images containing 249 "
          "people, with FGSM and 10-step PGD at an L-infinity bound of 8/255. FGSM lowers person AP@0.5 "
          "from 0.826 to 0.535 and PGD to 0.038, a retention (attacked AP divided by clean AP) of 0.047 "
          "(Table {tab:adv}, Figure {fig:advbar})."),
    ("table", "adv", "Person AP@0.5 under attack, 50 COCO images. Source: eval/results/adversarial.json.",
     ["Defence", "Clean", "FGSM (8/255)", "PGD (8/255, 10 steps)"],
     [
         ["None", "0.826", "0.535", "0.038"],
         ["JPEG quality 75", "0.796", "0.608", "0.576"],
         ["Median filter 3 x 3", "0.807", "0.624", "0.403"],
     ], [1.9, 1.2, 1.4, 1.7]),
    ("fig", "advbar", ("repo", F + "adversarial_ap.png"),
     "Person AP@0.5 of the deployed detector on clean, FGSM and PGD images, without and with input defences. White-box attacks with ART on 50 COCO images (eval/results/adversarial.json).", 4.6, 2.5),
    ("fig", "advqual", ("repo", F + "qual_adversarial.png"),
     "One COCO image clean and under FGSM and PGD. Image 000000000139, white-box attacks on YOLO11m, detections at confidence 0.5 (eval/report_figures.py).", 6.0, 2.05),
    ("p", "In Figure {fig:advqual} the perturbation is invisible: on the clean image the detector finds "
          "one of the two people, and after PGD it finds neither and adds 13 false boxes. Under PGD the "
          "detector produced 10,279 boxes on the 50 images against 1,970 on the clean ones, so the attack "
          "both hides people and floods the scene with phantoms. JPEG re-encoding restores PGD AP to "
          "0.576 at a cost of 0.03 on clean images, and a median filter restores it to 0.403. These are "
          "defences against this attack as run; an attacker who knows about the JPEG step can attack "
          "through it, as the literature notes ({sec:litsec})."),
    ("p", "We deployed neither defence. To use these attacks, somebody must be able to change the "
          "pixels the detector receives, which means controlling the camera or the network path, and the "
          "allow-listed sources and admin-only camera changes make that the harder step. A printed patch "
          "worn in front of the camera [@patch] needs no such access and is the more realistic threat in "
          "a shop; we did not test it, and we list it as an open risk."),

    ("h2", "Checkout Analytics", "checkouteval"),
    ("p", "Queue-length accuracy was not measured. The script eval/checkout.py runs the detector, the "
          "tracker and the checkout analytics as in the pipeline, but it needs clips annotated with the "
          "number of people in each lane every second, and we did not produce those annotations in "
          "time. The live queue analytics run in the demonstration (Figure {fig:floor}), and the zone "
          "logic under them is unit tested, but without ground truth their numbers are not evidence of "
          "accuracy and we do not present them as such. Of everything in this chapter this is the gap we "
          "regret most, because it is the cheapest to close: an afternoon of annotation."),

    ("h2", "End-to-End Demonstration", "demo"),
    ("p", "The demonstration is recorded on the demo PC with the script backend/scripts/record_demo.py, which "
          "drives the real dashboard in a browser, adds cameras and zones through the API and captures "
          "video and screenshots of each scene: overview, live tracking, journeys and search, zones, "
          "queues, shelves, footfall, the fire alarm and its evidence, synopsis, the evaluation page and the audit chain. "
          "Nothing in it is staged in the interface: every figure on screen is computed by the pipeline "
          "from the clip that is playing."),
    ("p", "The screenshots in Chapter 6 and Appendix E come from the recording of 16 November 2026. "
          "That run played six clips as live cameras: a real checkout CCTV clip, a hand-held shelf clip, "
          "a street entrance clip, both CAVIAR views of one sequence and a home-camera fire clip. After it we replaced part of the footage for the jury "
          "demonstration with real in-store clips from UCF-Crime [@ucfcrime], the EPFL pair for "
          "cross-camera Re-ID [@epfl] and a fixed-camera fire clip from FIRESENSE [@firesense], on which "
          "the fire model scores between 0.58 and 0.90 on nearly every frame. The UCF-Crime clips are "
          "320 by 240 pixels, which is low even for CCTV."),
    ("p", "During a recording, Re-ID runs only on the pair of cameras used for the cross-camera scene, "
          "the other feeds use ByteTrack alone, and at most two feeds run at once, each analysing 12 "
          "frames per second. The demonstration shows the parts working together. It is not a "
          "measurement, and the accuracy claims of this report rest only on the sections above."),

    ("h2", "Summary", "evalsum"),
    ("p", "Detection, search, the audit chain and throughput meet their targets, and Re-ID meets its "
          "benchmark target only just. The four misses have clear causes: detector-based counting in a "
          "dense crowd, an emotion model tested across datasets, a busy scene for synopsis, and a fire "
          "threshold chosen for recall. One criterion was not measured. The evaluation also did "
          "something we had not planned: it exposed design problems, namely the topology rule that "
          "blocked unknown cameras, fire alarms on packaging and detection queuing behind the other models on a single inference thread. "
          "Each was fixed and measured again, and those before-and-after pairs are in the tables of this "
          "chapter. Chapter 8 sets the results beside published work and existing products."),
]
