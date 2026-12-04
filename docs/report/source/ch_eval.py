"""Chapter 6 (Testing and Evaluation) and Chapter 7 (Conclusion).

Numbers: docs/EVALUATION.md and eval/results/*.json only (figure numbers via docs/report/FIGURES.md).
"""

F = "docs/report/figures/"

BLOCKS = [
    ("h1", "Testing and Evaluation", True),
    ("p", "Automated tests check that the code does what its definitions say; evaluation scripts measure how well the "
          "models and the whole system meet the criteria of Table {tab:criteria}. This chapter reports both, "
          "including every missed target."),

    ("h2", "Test Strategy", "tests"),
    ("p", "Most of the logic that decides what a user sees is written as pure functions or small state machines "
          "({sec:zoneimpl}), which made thorough testing cheap. The backend suite has 192 test functions in 19 "
          "modules (Table {tab:tests}); tests that need a GPU or a database skip themselves when those are absent. A "
          "slow \"golden clip\" test runs a 20-second recorded clip through the detector and tracker and fails if "
          "identity switches, confirmed tracks or recall leave fixed bounds (at most 3 switches, at most 12 tracks, "
          "recall at least 0.68); it would have caught the FYP-I frame-loop error on the first day. A frontend test "
          "renders every page against a backend that returns no data and fails if any page crashes. GitHub Actions "
          "runs a lint check, the fast backend suite on CPU, the frontend build and the frontend tests on every push "
          "to the main branch and on every pull request."),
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

    ("h2", "Evaluation Setup"),
    ("p", "Unless stated otherwise, results were measured on the demo PC (RTX 3060 Ti 8 GB, Ryzen 5 5600, 16 GB RAM, "
          "Windows 11, PyTorch 2.15 with CUDA 13.2) on 16 November 2026 with the shipped configuration: YOLO11m at 960 "
          "pixels and the fine-tuned OSNet-AIN. The detection comparison was rerun on 3 December 2026 to add YOLO26n, "
          "the audit-chain test ran on the laptop on 14 November, and synopsis "
          "and search latency are CPU-side numbers (the database runs on the same PC). Table {tab:datasets} lists the "
          "datasets; every script froze its sample, so a rerun measures the same items."),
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

    ("h2", "Summary of Results"),
    ("p", "Table {tab:results} gives the result for each proposal criterion: five pass, four fail, one was not "
          "measured, and adversarial robustness is reported without a target. Fire counts as a failure because its "
          "false-positive condition was missed. Table {tab:extra} lists measurements that have no proposal target."),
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

    ("h2", "Person Detection"),
    ("p", "The script eval/detect.py uses every 150th frame of both CAVIAR views of all 26 sequences (487 frames, 1,169 boxes). "
          "The detector runs as in the pipeline but at confidence 0.001 to get the full precision-recall curve, AP@0.5 "
          "uses the 101-point COCO method, and people under 24 pixels tall are ignore regions, as in the Caltech and "
          "CityPersons protocol, because at 384 by 288 they are a few pixels high. The shipped configuration reaches "
          "AP@0.5 0.8734 (target 0.85), maximum recall 0.951 and 28.1 ms per frame (Table {tab:det}). Input size "
          "matters: YOLO11s gains 0.004 AP from 640 to 960 pixels, and YOLO11m at 960 adds 0.023 more. The FYP-I "
          "baseline YOLOv8n is precise but finds only 0.604 of the people at confidence 0.5. We also measured the "
          "newer YOLO26n and did not adopt it, because at the operating threshold it misses more people (recall "
          "0.648 at 640 pixels and 0.613 at 960). CAVIAR labels only the "
          "people relevant to each scenario, so detections of unlabelled bystanders count as false positives and "
          "the precision values are pessimistic."),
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

    ("h2", "Multi-Object Tracking", "trackeval"),
    ("p", "The script eval/track.py runs the detector and the app's tracker on four CAVIAR sequences in both views at every second "
          "frame and scores them with TrackEval [@trackeval]. Only confirmed tracks are scored, because only those are "
          "shown, so the first two frames of every track count as misses. The shipped setup reaches IDF1 0.793, HOTA "
          "0.682 and MOTA 0.737 with 39 identity switches. Figure {fig:trackqual} shows confirmed IDs on three frames "
          "and the first miss the figure script found."),
    ("fig", "trackqual", ("repo", F + "qual_tracking_caviar.png"),
     "Confirmed track IDs on CAVIAR EnterExitCrossingPaths1, corridor view. Three evenly spaced frames and the first miss found by eval/report_figures.py.", 6.0, 1.7),
    ("p", "We compared ByteTrack with BoT-SORT [@botsort], with and without the app's Re-ID features, on identical "
          "cached detections, so only the association differs (Table {tab:ab}). On real CCTV, ByteTrack is best on "
          "all three measures. In the crowded synthetic store, BoT-SORT with Re-ID features is slightly better, but it "
          "computes one embedding per detection, about twice the cost per frame, which would break the four-camera "
          "budget. The store is harder for every tracker (ByteTrack's association accuracy is 0.428 there against "
          "0.709 on CAVIAR). ByteTrack therefore stays the default, and BoT-SORT without Re-ID is a per-feed option "
          "for crowded aisles."),
    ("table", "ab", "Tracker comparison on identical detections. Source: eval/results/tracking.json and retail_store.json.",
     ["Tracker", "CAVIAR IDF1 / HOTA / ID sw.", "Store IDF1 / HOTA / ID sw.", "Cost"],
     [
         ["ByteTrack (default)", "0.793 / 0.682 / 39", "0.556 / 0.577 / 535", "1x"],
         ["BoT-SORT", "0.787 / 0.678 / 51", "0.570 / 0.586 / 513", "about 1x"],
         ["BoT-SORT + Re-ID features", "0.789 / 0.678 / 51", "0.578 / 0.593 / 494", "about 2x"],
     ], [1.8, 1.7, 1.7, 1.0]),

    ("h2", "Re-identification"),
    ("p", "A wrong merge corrupts every number that uses global IDs, so we measured Re-ID five ways."),
    ("h3", "Market-1501 Benchmark"),
    ("p", "The script eval/reid.py follows the standard protocol (3,368 queries, 15,913 gallery images, no re-ranking). For the "
          "criterion we scored the stock MSMT17 weights, which never saw Market-1501. Rank-1 is 0.7007, passing the "
          "0.70 target by 0.0007, with Rank-5 0.840, Rank-10 0.884 and mAP 0.433. The fine-tuned model scores much "
          "higher, but it was trained on Market's own training split, so that number is not used for the criterion."),
    ("h3", "Effect of Fine-tuning", "ft"),
    ("p", "Table {tab:ft} compares the weights as scored by the training script, whose own evaluation code scores the "
          "stock model at Rank-1 0.710 rather than 0.7007; we quote each number with the script that produced it. "
          "The deciding numbers are on the CAVIAR hold-out, never used for training or checkpoint selection: AUC "
          "rose from 0.922 to 0.967 and TAR at 1 % FAR from 0.463 to 0.648 (0.644 when scored by eval/reid_caviar.py "
          "below). A second run that stopped treating the "
          "two CAVIAR views of a sequence as different people was not better (hold-out AUC 0.968 against 0.967, "
          "cross-view AUC 0.889 against 0.896) and was not shipped."),
    ("table", "ft", "Re-ID before and after fine-tuning. Source: eval/results/reid_finetune.json.",
     ["Metric", "Stock MSMT17", "Fine-tuned", "Change"],
     [
         ["CAVIAR hold-out AUC", "0.922", "0.967", "+0.045"],
         ["CAVIAR hold-out TAR @ 1 % FAR", "0.463", "0.648", "+0.185"],
         ["Market-1501 Rank-1 (in-domain after training)", "0.710", "0.919", "+0.209"],
         ["Market-1501 mAP", "0.442", "0.782", "+0.340"],
     ], [2.8, 1.1, 1.1, 0.9]),
    ("h3", "Store Domain: CAVIAR Hold-out"),
    ("p", "The script eval/reid_caviar.py compares ground-truth crops within the seven held-out sequences: a positive pair is the "
          "same person at least three seconds apart. The shipped model reaches AUC 0.967 and TAR 0.644 at 1 % FAR "
          "(Figure {fig:sim}). At the shipped threshold of 0.72 it accepts 43.8 % of same-person pairs and 0.21 % of "
          "different-person pairs. That is deliberate: a split costs one extra identity, while a false merge silently "
          "corrupts dwell times, journeys and visit counts. Because CAVIAR identities are per view, the false accept "
          "rate is slightly pessimistic."),
    ("fig", "sim", ("repo", F + "reid_caviar_similarity.png"),
     "Same-person and different-person similarity on the CAVIAR hold-out. Crop pairs within the held-out sequences, with the shipped threshold; median 0.70 for the same person and 0.41 for different people (eval/results/reid_caviar.json).", 4.9, 2.6),
    ("h3", "Cross-Camera Handover"),
    ("p", "CAVIAR does not link people across its views, so we linked 18 cross-view pairs by eye and ran "
          "eval/reid_crossview.py. On the test sequences appearance separates people moderately (pair AUC 0.90, "
          "Rank-1 0.86), but the shop-front view is small and blurred: keeping precision at 90 % would need a "
          "threshold of 0.69, which accepts only 14 % of handovers, and that threshold was fitted on the same labels; "
          "leave-one-sequence-out precision was 0.64. We therefore did not lower the cross-camera gate by hand. "
          "Figure {fig:xview} shows both failure kinds: two different people at similarity 0.95, and one person whose "
          "two crops score 0.29."),
    ("fig", "xview", ("repo", F + "qual_reid_crossview.png"),
     "Re-ID across CAVIAR views and its failures. Top: tracklets of EnterExitCrossingPaths1 paired across the two views by the Hungarian step; all three pairs (0.63, 0.52, 0.51) fall below 0.72, so no handover is accepted. Bottom: the most similar pair of different people and the least similar pair of the same person in the hold-out sequences (eval/report_figures.py).", 4.0, 4.6),
    ("p", "To separate the method from the footage, we ran the same pipeline on the first 120 s of all 15 cameras of "
          "NVIDIA's synthetic store [@nvidia], where every shopper has one identity across cameras. Cross-camera "
          "Rank-1 is 0.993 and AUC 0.999 over 1,170 queries from 31 shoppers, and at 0.72, 99.1 % of queries are "
          "accepted at 99.5 % precision. The method works when views are clear; CAVIAR's weak result comes from its "
          "blurred front camera. The store is rendered, not filmed, so this is not a real-store number."),
    ("h3", "Unseen Video", "unseen"),
    ("p", "Last, we used footage that played no part in tuning: two overlapping cameras of the EPFL \"laboratory\" "
          "sequence [@epfl] with four people and no topology configured. The first run exposed a design error: "
          "unknown camera pairs were blocked, so 19 identities were created and nobody was linked across cameras. "
          "Table {tab:unseen} shows the effect of the two fixes of {sec:identity}. Self-calibration matters here "
          "because the EPFL people look alike to the model (99th percentile of co-visible similarities 0.87 to 0.94), "
          "so the gate rises. As a check of the rule, on CAVIAR TwoEnterShop1 the label-free 99th percentile was "
          "0.663, the same as from ground truth. Fragmentation remains: 9 identities for 4 people."),
    ("table", "unseen", "Re-ID on unseen EPFL video, 4 people, 2 cameras. Source: eval/results/reid_unseen.json.",
     ["Version", "Identities (ideal 4)", "Seen on both cameras"],
     [
         ["Unknown camera pairs blocked (before)", "19", "0"],
         ["Unknown camera pairs may overlap", "11", "7"],
         ["Plus per-camera self-calibration (shipped)", "9", "6"],
     ], [3.2, 1.5, 1.5]),

    ("h2", "Search Latency"),
    ("p", "The script eval/search_latency.py loads 100,000 normalised 512-dimensional embeddings (10,000 synthetic identities with "
          "10 noisy views) into a temporary table with the app's HNSW index (m = 16, ef_construction = 64, ef_search = "
          "40) and runs 1,000 top-10 queries, timed at the client including the database round trip. The p95 latency "
          "is 4.06 ms against a 100 ms target, with p50 2.82 ms and p99 4.74 ms, and the index returns 97.2 % of the "
          "exact top-10 results. The embeddings are synthetic, so recall describes the index, not real Re-ID data."),

    ("h2", "Throughput", "fps"),
    ("p", "The script eval/throughput.py reads GET /api/pipeline/health while the backend streams four 1280 by 720 feeds with "
          "every model on and the processing cap raised to 30 FPS, and takes each camera's median FPS over 120 s. The "
          "slowest camera ran at 20.6 FPS and the others at 20.8 (Figure {fig:fps}); the GPU was 64 % busy on average, "
          "at 74 °C. Before the worker changes described in {sec:workers} the same test gave 14.85 FPS."),
    ("fig", "fps", ("repo", F + "throughput_fps.png"),
     "Frames per second per model and per live camera. Model rows are from the 16 November evaluation runs; the bottom rows are the per-camera medians of the four-camera test (eval/results/tracking.json, crowd.json, fire.json, throughput.json).", 3.8, 4.0),

    ("h2", "Fire and Smoke", "fire"),
    ("p", "The script eval/fire.py scores the model per image on a frozen third of the D-Fire test split (1,436 images) and runs the "
          "app's alarm rule over the fire-free CAVIAR evaluation half (0.48 hours) and the store clips. At the alarm "
          "gate of 0.5, precision is 0.920 (pass) and the false-positive rate 0.060, missing the 0.05 target by 0.010; "
          "recall is 0.60 and box AP@0.5 is 0.61 for fire and 0.55 for smoke. Every measure improved on the first model "
          "(Table {tab:fire})."),
    ("table", "fire", "Old and new fire model on held-out data. Source: eval/results/fire.json and fire_old_model.json.",
     ["Held-out test", "Old fire-smoke.pt", "New fire-smoke-omnitrack.pt"],
     [
         ["D-Fire precision / recall / FPR at 0.5", "0.804 / 0.277 / 0.078", "0.920 / 0.600 / 0.060"],
         ["D-Fire AP@0.5 fire / smoke", "0.27 / 0.11", "0.61 / 0.55"],
         ["CAVIAR evaluation half, app alarm rule", "8.3 false alarms per hour", "0 per hour"],
         ["Store shelf-aisle clip (packaging)", "1 false alarm", "0"],
         ["Store fire clip", "Alarm at 23.5 s", "Alarm at 11.5 s"],
     ], [2.5, 1.7, 2.0]),
    ("p", "At a threshold of 0.6 the false-positive rate would be 0.040, under the target, but recall would drop to 0.50 "
          "(Figure {fig:fire}). We kept 0.5 because missing a fire is worse than an extra alarm, and in video the 3-of-5 "
          "rule removes single-frame false positives, as the zero false alarms per hour show. The criterion is defined "
          "per image, however, so we record it as failed."),
    ("fig", "fire", ("repo", F + "fire_precision_recall.png"),
     "Fire model precision, recall and false-positive rate at three thresholds. D-Fire test subset of 1,436 images; the app's alarm gate is 0.5 (eval/results/fire.json).", 4.9, 2.7),

    ("h2", "Crowd Density", "crowd"),
    ("p", "The script eval/crowd.py counts people tracked with YOLO11s at 960 pixels whose head point lies in the Mall region of interest and converts the "
          "count to a level with the app's classifier (capacity 50); the true level uses the annotated head count. On "
          "500 frames the level accuracy is 0.144 against 0.85. The count error explains it: mean absolute error 16.26 "
          "with a bias of -16.26 against an average of 31 people, so about half the people are missed (Figure "
          "{fig:crowd}). The Mall camera looks down at a dense, occluded crowd at low resolution, where counting by "
          "detection fails; at 640 pixels the error grows to 20.68. A density-map counter such as CSRNet [@csrnet] is "
          "the known fix for dense zones."),
    ("fig", "crowd", ("repo", F + "qual_crowd_mall.png"),
     "Counted people against annotated heads on Mall frames. Frames marked FAILURE have the wrong crowd level (Mall dataset [@mall], YOLO11s at 960 px, eval/report_figures.py).", 4.2, 3.4),

    ("h2", "Emotion and Demographics"),
    ("p", "The script eval/emotion.py passes all 7,178 FER-2013 test faces through the app's preprocessing and the shipped model, "
          "taking the arg-max over the seven classes FER-2013 shares with it. Accuracy is 0.5599 against 0.70 (strict "
          "8-way 0.553, macro recall 0.523). Happy faces are recognised well (recall 0.852), fear (0.384), sadness "
          "(0.407) and surprise (0.439) poorly (Figure {fig:emo}); 396 of 831 surprised faces were labelled fearful "
          "and 314 of 1,247 sad faces neutral. This is a cross-dataset test: the model learned from AffectNet's colour "
          "photographs and is tested on 48 by 48 grey-scale crops, and published results above 70 % come from models "
          "trained on FER-2013 itself. Store faces are smaller still, which is why the module is optional and skips "
          "faces under 40 pixels."),
    ("fig", "emo", ("repo", F + "emotion_per_class.png"),
     "Per-class recall of the emotion model on FER-2013. All 7,178 test faces; the dashed line is the overall 7-class accuracy (eval/results/emotion.json).", 4.9, 2.6),
    ("p", "Age and gender had no proposal target, but we measured them per group because they can be unfair. On "
          "10,954 FairFace validation faces, gender accuracy is 0.944, the exact age band is right for 0.605 and "
          "within one band for 0.966. Gender accuracy is lowest for the group labelled Black (0.900), and the largest "
          "gap between groups is 0.066 (Figure {fig:demo}). Downscaled to 32 pixels, gender accuracy falls from 0.939 "
          "to 0.926 on the same subset. These numbers are why the module is optional and hides results below 20 "
          "visits."),
    ("fig", "demo", ("repo", F + "demographics_by_group.png"),
     "Gender and age-band accuracy per race group on FairFace. Dataset labels, 10,954 faces; the estimates must not be used for decisions about individuals (eval/results/demographics.json).", 4.2, 3.5),

    ("h2", "Video Synopsis", "synopsis"),
    ("p", "The script eval/synopsis.py joins all 26 CAVIAR corridor sequences into a 24.2-minute clip and runs the synopsis engine. "
          "The result is 5.5 minutes long, a compression of 4.38x against 10x. All 491 tubes that passed the noise "
          "filter were kept (642 of 1,133 were filtered as noise), so no event was lost. The target assumed long, "
          "sparse footage; the corridor has people in view almost all the time, and with at most six tubes on screen "
          "the engine cannot compress further without overlapping people. Peak memory was 101.4 MB, so a "
          "longer, quieter recording of 30 minutes or more is the obvious next test."),

    ("h2", "Checkout, Audit Chain and Adversarial Robustness"),
    ("p", "<b>Checkout.</b> Queue-length accuracy was not measured. The script eval/checkout.py runs the detector, tracker and "
          "checkout analytics as in the pipeline, but needs clips annotated with the lane count every second, which we "
          "did not produce in time. The live queue analytics run in the demo, but without ground truth their numbers "
          "are not evidence of accuracy."),
    ("p", "<b>Audit chain.</b> The script eval/audit_chain.py builds a 1,000-entry chain and runs 100 trials of each of seven "
          "attacks: changing, forging with a guessed key, deleting, inserting, swapping, truncating and downgrading "
          "rows. All 700 were detected and the clean chain verified. Truncation of the newest rows is caught only by "
          "the signed anchor."),
    ("p", "<b>Adversarial robustness.</b> The script eval/adversarial.py wraps the deployed YOLO11m (at 640 pixels) in "
          "ART's PyTorchYolo estimator and attacks it in white-box mode on 50 COCO images containing 249 people, with FGSM and 10-step PGD at L-infinity 8/255. FGSM "
          "lowers person AP@0.5 from 0.826 to 0.535 and PGD to 0.038, a retention (attacked AP divided by clean AP) of 0.047 (Table {tab:adv}). JPEG "
          "re-encoding restores PGD AP to 0.576 and a median filter to 0.403. In Figure {fig:advqual} the perturbation "
          "is invisible: on the clean image the detector finds one of the two people, and after PGD it finds neither "
          "and adds 13 false boxes. We deployed neither defence: an attacker "
          "would also need to inject pixels into the camera stream, which the allow-listed sources and admin-only "
          "changes make the harder step."),
    ("table", "adv", "Person AP@0.5 under attack, 50 COCO images. Source: eval/results/adversarial.json.",
     ["Defence", "Clean", "FGSM (8/255)", "PGD (8/255, 10 steps)"],
     [
         ["None", "0.826", "0.535", "0.038"],
         ["JPEG quality 75", "0.796", "0.608", "0.576"],
         ["Median filter 3 x 3", "0.807", "0.624", "0.403"],
     ], [1.9, 1.2, 1.4, 1.7]),
    ("fig", "advqual", ("repo", F + "qual_adversarial.png"),
     "One COCO image clean and under FGSM and PGD. Image 000000000139, white-box attacks on YOLO11m, detections at confidence 0.5 (eval/report_figures.py).", 6.0, 2.05),

    ("h2", "End-to-End Demonstration"),
    ("p", "The jury demo is recorded on the demo PC with scripts/record_demo.py, which drives the real dashboard in a "
          "browser, adds cameras and zones through the API and captures video and screenshots of each scene: overview, "
          "live tracking, journeys and search, zones, queues, shelves, footfall, the fire alarm and its evidence, "
          "synopsis and the audit chain; the screenshots in Chapter 5 come from it. During the recording, Re-ID runs only "
          "on the pair of cameras used for the cross-camera scene, the other feeds use ByteTrack alone, and at most "
          "two feeds run at once, each analysing 12 frames per second. The demo shows the parts working together; "
          "the accuracy claims rest only on the measurements above."),

    ("h2", "Discussion"),
    ("p", "Detection, search, the audit chain and throughput meet their targets with a margin, and Re-ID meets its "
          "benchmark target only just. The four misses have clear causes: detector-based counting in dense crowds, a "
          "cross-dataset emotion model, a busy scene for synopsis, and a fire threshold chosen for recall. The "
          "evaluation also exposed design problems, namely the topology rule that blocked unknown cameras, fire "
          "alarms on packaging and a GPU idling while detection waited; each was fixed and measured again."),

    # ─────────────────────────────────────────────────────────────────────
    ("h1", "Conclusion", True),
    ("p", "OmniTrack AI turns CCTV feeds into store analytics built only from confirmed person tracks, links people "
          "across cameras with a fine-tuned Re-ID model and a self-calibrating, topology-aware assignment, raises "
          "alerts with encrypted evidence, and keeps a tamper-evident record of administrative actions. It runs four "
          "720p cameras at over 20 FPS each on a mid-range GPU, and the same code runs on a CPU-only machine with a "
          "smaller detector. The most important "
          "decision of FYP-II was the no-fake-data rule: it left some pages empty for a while and made our weak "
          "results visible, but every number in the product and in this report can now be traced to a measurement "
          "with a recorded model, dataset and machine."),

    ("h2", "Objectives Revisited"),
    ("table", "obj", "Status of the proposal objectives",
     ["Objective", "Status", "Evidence"],
     [
         ["Detection and tracking", "Met", "AP@0.5 0.8734; IDF1 0.793"],
         ["Global Re-ID across cameras", "Met on benchmark; partial in practice", "Rank-1 0.7007; store scene 0.993; CAVIAR cross-view weak; EPFL 9 IDs for 4 people"],
         ["Video synopsis", "Built; target missed", "4.38x on busy footage, all events kept"],
         ["Vector search under 100 ms", "Met", "p95 4.06 ms over 100,000 embeddings"],
         ["Shelf engagement", "Built as most-engaged zones", "Visits, dwell, attention; no ground-truth test"],
         ["Fire and smoke", "Built, fine-tuned; FPR missed", "Precision 0.920, FPR 0.060; 0 false alarms per hour on CAVIAR"],
         ["Crowd density", "Built; target missed", "Level accuracy 0.144 on Mall"],
         ["Checkout analytics", "Built; not measured", "Live wait, service and abandonment; no annotations"],
         ["Emotion recognition", "Built; target missed", "0.5599 on FER-2013 (cross-dataset)"],
         ["Security pipeline", "Met", "Tamper detection 1.0; AES-256-GCM; tested auth controls"],
         ["Adversarial evaluation", "Met (measured)", "PGD retention 0.047; JPEG defence 0.576"],
         ["Dashboard", "Met", "Nine hub pages with empty states; Activity log"],
     ], [1.75, 1.85, 2.6]),

    ("h2", "Limitations"),
    ("bullets", [
        "No real ceiling-mounted shop footage with ground truth: our real store clips are unlabelled and the fully labelled store is synthetic.",
        "Cross-camera Re-ID is weak on CAVIAR's two views, and on unseen EPFL video a person is often split into two or three identities.",
        "Floor-plane fusion is implemented and unit-tested, but its double-count rate was never measured because no demo camera pair was calibrated with measured floor points.",
        "Crowd levels come from detector counts and fail in dense scenes; the emotion model is cross-dataset and unreliable on small faces; demographic accuracy differs between groups.",
        "The fire false-positive rate is 0.060 and only one store fire clip was tested; synopsis was tested only on busy footage; checkout accuracy is unmeasured.",
        "Embeddings are not encrypted at rest, the backend is a single process, and keys committed early in the repository history must still be rotated by the project owner.",
    ]),

    ("h2", "Future Work"),
    ("p", "The open items follow from the limitations. The cheapest is to annotate a checkout clip second by second and run the existing checkout evaluation. Labelling twenty to thirty "
          "identities across both CAVIAR views would allow a properly calibrated cross-camera threshold, and measured "
          "floor points on two overlapping cameras would let us measure the double-count rate with and without "
          "fusion. A density-map counter such as CSRNet [@csrnet] could take over in crowded zones. Fine-tuning the "
          "detector on a few hundred frames from real store cameras and exporting it to TensorRT or OpenVINO would "
          "improve accuracy and capacity. Emotion should either be fine-tuned on CCTV-quality faces or dropped. "
          "Finally, a pilot in a real shop, with the owner's consent and visible signage, would show whether the "
          "numbers help a manager make better decisions, which public data cannot answer."),
    ("p", "When we started FYP-II the prototype looked finished and was not. Most of our time went into making each "
          "number true and then measuring how true it was. Its weaknesses are documented, and the evaluation scripts "
          "let the next team check any improvement against the same data."),
]
