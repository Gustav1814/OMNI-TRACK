"""Chapter 8 (Discussion) and Chapter 9 (Conclusion).

Our numbers: docs/EVALUATION.md and eval/results/*.json. Published numbers: as cited in Chapter 2.
"""

BLOCKS = [
    ("h1", "Discussion", True, "discuss"),
    ("p", "Chapter 7 reported each measurement by itself. This chapter steps back. It sets our numbers "
          "beside the published results of Chapter 2 and the products of Chapter 3, says what we think "
          "the results mean and where they could mislead, and covers the questions that are not about "
          "accuracy at all: privacy, fairness and what a shop would have to do before switching the "
          "system on."),

    ("h2", "Comparison with Published Results", "cmp"),
    ("p", "Table {tab:cmp} puts each of our measurements next to the closest published figure. A "
          "warning belongs in front of it. In only three rows is the comparison like for like, the same "
          "model on the same data with the same protocol. Everywhere else the data differs, and the "
          "published number is there to show the range the literature works in, not to rank us against "
          "it."),
    ("table", "cmp", "Our measurements beside published results. \"Same test\" means the same model family, dataset and protocol; otherwise the published figure is context only. Published figures are cited in Chapter 2.",
     ["Area", "Our result", "Published figure", "Comparable?"],
     [
         ["Re-ID, cross-domain", "Rank-1 70.1 %, mAP 43.3 % on Market-1501 (stock OSNet-AIN)", "Rank-1 70.1 %, mAP 43.3 % (torchreid model zoo [@zoo])", "Same test; we reproduce it"],
         ["Re-ID, in-domain", "Rank-1 91.9 %, mAP 78.2 % after our fine-tune", "OSNet: 94.8 %, 84.9 % [@osnet]", "Same test set; our training mixed in CAVIAR and ran 30 epochs"],
         ["Gender and age", "Gender 0.944, age band 0.605 on FairFace", "0.942 to 0.944 and 0.597 to 0.607, White and non-White faces [@fairface]", "Same test; we reproduce it"],
         ["Tracking", "HOTA 0.682, IDF1 0.793, MOTA 0.737 on CAVIAR", "ByteTrack on MOT17: 0.631, 0.773, 0.803 [@bytetrack]", "No: different footage and detector"],
         ["Crowd counting", "MAE 16.26 on Mall, no training", "MAE 3.15, trained on Mall [@mall]", "Same data; theirs is trained on that camera"],
         ["Emotion", "0.560 on FER-2013, trained on AffectNet", "0.733 trained on FER-2013 [@khaireddin]; human about 0.65 [@fer2013]", "Same test set; different training data"],
         ["Fire", "Precision 0.920, recall 0.600 on D-Fire", "Precision 0.949, recall 0.948 on the authors' own data [@yolofm]", "No: different dataset"],
         ["Synopsis", "4.38 to 1 on a busy corridor", "2.34 to 12.40 to 1, tube rearrangement on three clips [@liseam]", "No: different clips; same order of size"],
         ["Adversarial", "PGD: person AP 0.826 to 0.038", "Printed patch: person recall 100 % to 26 % on YOLOv2 [@patch]", "No: different attack"],
     ], [1.05, 1.95, 2.0, 1.4], 9),
    ("p", "<b>Where we reproduce the literature.</b> The stock Re-ID weights give exactly the published "
          "cross-domain figures in our harness, and the FairFace model gives the paper's accuracy for "
          "gender and age. These two rows are worth more than they look. They show that our evaluation "
          "code, written from scratch, agrees with the authors' own, and that gives us some confidence "
          "in the rows where no published figure exists to check against."),
    ("p", "<b>Re-ID.</b> After fine-tuning, our model reaches 91.9 % Rank-1 on Market-1501, about three "
          "points under what OSNet's authors report for a model trained on Market-1501 alone. We accepted "
          "that gap on purpose. A quarter of every batch came from CAVIAR, the training ran 30 epochs "
          "rather than the long schedules of the papers, and we selected the checkpoint on CAVIAR "
          "validation data, not on Market-1501. The number we were optimising, the true accept rate on "
          "shop-like crops at a 1 % false accept rate, rose from 0.46 to 0.65. The comparison in Table "
          "{tab:xdomain} also puts our proposal's criterion in a different light: \"Rank-1 above 0.70 on "
          "Market-1501\" is cleared by a wide margin by any model that trained on Market-1501 and only "
          "just by the best cross-domain model in that table. We reported the second, harder reading."),
    ("p", "<b>Tracking.</b> Our CAVIAR scores are in the same range as ByteTrack's published MOT17 "
          "scores, a little higher on HOTA and IDF1 and lower on MOTA. We would not read more into this "
          "than that the tracker behaves on shop footage about as it does on street footage. The "
          "per-view split of Table {tab:trkseq} is the more useful finding, and we did not find its like "
          "in the papers we read: the same people, tracked from two cameras at once, score on average 0.72 HOTA "
          "from one and 0.46 from the other."),
    ("p", "<b>The missed targets.</b> For three of the four missed criteria the published figure shows "
          "that the target can be reached, but by a method we did not use. The Mall result of about 3 "
          "people comes from a regressor trained on that camera; emotion accuracy above 70 % comes from "
          "training on FER-2013; and synopsis ratios above 10 come from quiet scenes. The fourth miss, "
          "the fire false-positive rate, is a threshold choice explained in {sec:fire}. So the failures "
          "are not mysteries. The first three are the price of using general models without training "
          "them for each test, "
          "which is also what a shop would be doing. We think that makes them more honest indicators of "
          "what a shop would get than a tuned benchmark score, though no more pleasant to report."),

    ("h2", "Comparison with Existing Systems", "cmpsys"),
    ("p", "Chapter 3 compared features. Now that we have measurements, we can say more carefully where "
          "OmniTrack AI stands against the systems a shop could buy or download."),
    ("p", "<b>Counting sensors.</b> The dedicated products claim 95 to 99.9 % counting accuracy at an "
          "entrance, without published methods. We have no entrance-count accuracy to set against that. "
          "We can say what our measurements imply: with a detector recall of 0.75 at the operating point "
          "and tracking that depends heavily on the camera angle, counting from a wall camera will be "
          "less exact than an overhead stereo sensor, which sees separated heads from above. A shop that "
          "needs audited door counts should buy a sensor. What the sensor does not give is the rest of "
          "the floor through the cameras already installed."),
    ("p", "<b>Forensic search and synopsis.</b> BriefCam offers synopsis and appearance search as a "
          "mature product. Our synopsis engine does the same job in principle, measured at 4.38 to 1 on "
          "busy footage with every event kept, and our search answers in about 4 ms over 100,000 "
          "embeddings. We cannot compare quality directly because the BriefCam pages we read give no such figures "
          "and we could not test the product. Ours is certainly the rougher implementation; its advantages are that "
          "it is open, that its numbers are stated, and that it does not use faces."),
    ("p", "<b>Multi-camera tracking.</b> NVIDIA's reference workflow and the AI City Challenge systems "
          "reach much higher multi-camera accuracy than we can claim, with calibrated cameras, offline "
          "processing and server hardware. Our coordinator works online on one consumer GPU without "
          "calibration, and Table {tab:unseen} shows the cost: on unseen footage it splits four people "
          "into nine identities. Calibration is the main thing that separates the two approaches, and "
          "our optional floor calibration, which is built but not yet measured, is a step in that "
          "direction."),
    ("p", "<b>Open-source parts.</b> The Ultralytics solutions and the Supervision library provide "
          "counting, zones and heatmaps for a single video with a few lines of code, and for one camera "
          "they are the simpler choice. What we added on top is what Chapter 3 found missing: identity "
          "across cameras, waiting time as opposed to queue length, alerts with stored evidence, users "
          "and roles, and an audit trail. Table {tab:position} sums up the four comparisons."),
    ("table", "position", "Where OmniTrack AI is weaker and stronger than the alternatives, based on Chapters 3 and 7.",
     ["Compared with", "They are better at", "OmniTrack AI adds"],
     [
         ["Overhead counting sensors", "Entrance counts; proven hardware; vendor support", "Works on existing cameras; whole-floor analytics; no per-door hardware"],
         ["BriefCam and video management systems", "Maturity, scale, search by attributes, integrations", "Open code; measured results; no face matching; tamper-evident log"],
         ["NVIDIA multi-camera workflow", "Cross-camera accuracy with calibration; scale", "Runs on one Windows or Linux PC; no calibration needed; a dashboard for shop staff"],
         ["Ultralytics solutions, Supervision", "Simplicity for one video", "Several cameras, identities, waiting time, alerts, evidence, security"],
     ], [1.7, 2.2, 2.5], 9.5),

    ("h2", "What Worked and What Did Not", "lessons"),
    ("p", "Looking back over FYP-II, a few decisions paid off far beyond their cost, and a few things "
          "we would do differently."),
    ("bullets", [
        "<b>Definitions before code.</b> Writing down what a visit, a dwell and a queue wait are, as pure functions with tests, gave every number on the dashboard one meaning that could be checked. The FYP-I analytics had no such definitions, and where they had no data they returned random values.",
        "<b>Measuring before tuning.</b> Where a threshold looked wrong in a demo, a measurement was a better answer than nudging it. The self-calibrating Re-ID gate, the fire hard negatives and the worker layout all came out of a number that was worse than we expected.",
        "<b>Deciding the rule before the experiment.</b> We fixed the conditions for adopting the fine-tuned Re-ID model before training it. That stopped us from choosing, after the fact, whichever metric happened to improve.",
        "<b>The empty state.</b> Showing \"no data\" leaves a chart blank until real events arrive. That is also what makes missing data visible, since a blank chart cannot hide behind a plausible number.",
        "<b>Criteria set too early.</b> Several targets in our proposal were written before we knew the benchmarks: 0.70 for emotion on a dataset where people score about 0.65, and one synopsis ratio for every kind of scene. Next time we would read the literature before promising numbers.",
        "<b>Ground truth left too late.</b> We built the checkout evaluation script but never annotated the clips for it, and we never measured calibrated cameras. Both are still open.",
        "<b>No real shop.</b> Everything was tested on public footage. A short annotated recording from a real store, made with permission, would have told us things that our benchmark runs cannot.",
    ]),

    ("h2", "Privacy, Ethics and Legal Considerations", "ethics"),
    ("p", "A system that follows people around a shop can be misused, and a report on it should say "
          "how. We built some limits into the design, and others are the responsibility of whoever "
          "installs it."),
    ("p", "<b>What the system keeps.</b> It stores appearance embeddings, track positions, zone events "
          "and, for alerts only, short encrypted clips. It stores no names of shoppers and no separate face images: "
          "face crops for the optional modules are processed in memory and discarded. An evidence clip "
          "is ordinary camera video, so a face that the camera saw is visible in it. A global ID such as "
          "PERSON-00037 means \"the same clothes and build seen again\" and is not tied to who the person "
          "is. It is still personal data in the sense of data protection law, because it singles a "
          "person out during their visit, and a person who returns in the same clothes may be linked to "
          "an earlier visit while their identity is still in the gallery. Evidence is purged after 30 "
          "days, and the configuration has retention periods of 30 days for detections and 90 days for "
          "embeddings, which an operator should review for their own shop."),
    ("p", "<b>What it must not be used for.</b> The Re-ID model was not built or tested to identify "
          "people, and its error rates rule that out: at our threshold it rejects more than half of true "
          "matches on shop-like crops. Nobody should be accused of anything because two crops scored "
          "0.8. The emotion output describes a facial expression on a small, noisy crop with 56 % "
          "accuracy on a benchmark, and the literature doubts that expressions reveal feelings at all "
          "({sec:litface}); it should not be used to judge an individual customer or a member of staff. "
          "The age and gender estimates are less accurate for some groups than for others (Table "
          "{tab:demo}) and are shown only as totals above a minimum count for that reason."),
    ("p", "<b>Staff.</b> Cameras in a shop see employees all day. Dwell times and movement tracks could "
          "be turned into a tool for monitoring workers, which was never our purpose and which in the "
          "European Union would meet specific rules; emotion inference at the workplace is prohibited "
          "there, except for medical or safety reasons ({sec:litlaw}). The system has no feature for excluding staff from the "
          "analytics, and we list that as missing."),
    ("p", "<b>Before switching it on.</b> A shop would need, at the least: visible signs that video "
          "analytics is in use; a decision, with legal advice, on whether the optional face-based "
          "modules may run at all; a retention period for embeddings and events; named administrators, "
          "since the audit log is only useful if somebody reads it; and the rotation of every secret. "
          "Pakistan has no general data protection act in force at the time of writing, which makes "
          "these choices voluntary here, and that is a reason for more care and not for less."),
    ("p", "<b>Bias in what we measured.</b> Our person data comes from a Lisbon shopping centre in the "
          "early 2000s, a Chinese university campus, a Swiss laboratory and a rendered store. None of it "
          "shows a shop in Karachi, with its clothing, its crowding and its lighting. Detection and "
          "Re-ID may behave differently there, for instance on loose or similar-coloured clothing, and "
          "we have no measurement that says by how much."),

    ("h2", "Threats to Validity", "validity"),
    ("bullets", [
        "<b>One dataset carries much of the evidence.</b> Detection, tracking and the Re-ID hold-out all use CAVIAR: one site, 26 short two-view sequences, 384 by 288 pixels. A result on it is a result on that corridor.",
        "<b>Small samples.</b> The cross-view test has 18 hand-linked pairs, the unseen-video test has four people, the adversarial test has 50 images, and one fire clip from a store was tested. These show behaviour, not rates.",
        "<b>Our own labels.</b> The 18 cross-view pairs were linked by eye from contact sheets in a single pass, without a second annotator. Ambiguous cases were left out, which can flatter the result.",
        "<b>Synthetic data.</b> The store scene with its near-perfect Re-ID is rendered. Search latency used synthetic embeddings.",
        "<b>Selection on the test domain.</b> The Re-ID threshold was moved by the shift in the 1 % false-accept point measured on the CAVIAR hold-out, the same crops on which we report the accept rates at that threshold. The fire model was validated on a split of its D-Fire training data and tested on D-Fire's test split. No test item was used for training, but both results stay within one dataset.",
        "<b>A single machine.</b> Throughput was measured on one PC in one configuration, with clips read from disk and not from network cameras.",
        "<b>What was not measured.</b> Queue accuracy, entrance-count accuracy, floor-plane fusion, long recordings for synopsis, and any physical adversarial attack.",
    ]),

    ("h2", "Practical Deployment", "deploy"),
    ("p", "For a shop of the size we had in mind, the measured numbers suggest the following. One PC "
          "with a mid-range graphics card handles four cameras at 20 frames per second, and at the "
          "shipped default of 6 frames per second there is headroom for more; we have not measured how "
          "many. Without a graphics card the same software runs a smaller detector and can serve fewer "
          "cameras; we have no final measurement of how many. Cameras should look along aisles at people of a usable size; a camera that "
          "sees people as small as CAVIAR's front view will track poorly whatever the software. Fire "
          "watch should be enabled only on cameras where a fire is plausible and red packaging is not "
          "in view. Crowd levels should be trusted in small zones only, and the emotion module left off "
          "unless somebody has a specific, lawful use for an aggregate mood chart."),

    # ─────────────────────────────────────────────────────────────────────
    ("h1", "Conclusion", True, "concl"),
    ("p", "OmniTrack AI turns CCTV feeds into store analytics built only from confirmed person tracks. "
          "It links people across cameras with a fine-tuned Re-ID model and a self-calibrating, "
          "topology-aware assignment, raises alerts with encrypted evidence, and keeps a tamper-evident "
          "record of administrative actions. It runs four 720p cameras at over 20 frames per second each "
          "on a mid-range graphics card, and the same code runs on a CPU-only machine with a smaller "
          "detector."),
    ("p", "The most important decision of FYP-II was the no-fake-data rule. It left some pages empty "
          "for a while and made our weak results visible, but every number in the product and in this "
          "report can now be traced to a measurement with a recorded model, dataset and machine. Of the "
          "ten criteria with numeric targets in our proposal, five were met, four were missed and one "
          "was not measured, and we have tried to explain each miss and not to hide it."),

    ("h2", "Objectives Revisited", "objrev"),
    ("p", "Table {tab:obj} returns to the objectives of Chapter 1 and gives the status of each with "
          "the evidence for it."),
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
         ["Dashboard", "Met", "Nine pages with empty states; Activity log"],
     ], [1.75, 1.85, 2.6]),

    ("h2", "Limitations", "limits"),
    ("bullets", [
        "No real ceiling-mounted shop footage with ground truth: our real store clips are unlabelled and the fully labelled store is synthetic.",
        "Cross-camera Re-ID is weak on CAVIAR's two views, and on unseen EPFL video a person is often split into two or three identities.",
        "Floor-plane fusion is implemented and unit-tested, but its double-count rate was never measured because no demo camera pair was calibrated with measured floor points.",
        "Crowd levels come from detector counts and fail in dense scenes; the emotion model is cross-dataset and unreliable on small faces; demographic accuracy differs between groups.",
        "The fire false-positive rate is 0.060, recall is 0.60 and only one store fire clip was tested; synopsis was tested only on busy footage; checkout accuracy is unmeasured.",
        "Embeddings are not encrypted at rest, the backend is a single process, staff cannot be excluded from the analytics, and keys committed early in the repository history must still be rotated by the project owner.",
        "The detector and tracker code we depend on is licensed under AGPL-3.0, which limits closed commercial reuse.",
    ]),

    ("h2", "Future Work", "future"),
    ("p", "The open items follow from the limitations, and we list them in the order we would do "
          "them."),
    ("bullets", [
        "<b>Annotate a checkout clip</b> second by second and run the existing checkout evaluation. This is a small task and closes the one unmeasured criterion.",
        "<b>Label identities across both CAVIAR views</b>, twenty to thirty people, so that a cross-camera threshold can be calibrated properly instead of from 18 pairs.",
        "<b>Measure floor calibration.</b> Mark measured floor points on two overlapping cameras and record the double-count rate with and without fusion.",
        "<b>A density-map counter</b> such as CSRNet [@csrnet] for crowded zones, keeping the detector count for small ones.",
        "<b>Fine-tune the detector</b> on a few hundred frames from real store cameras, and export it to TensorRT or OpenVINO for more cameras per machine.",
        "<b>Emotion:</b> either fine-tune on CCTV-quality faces and re-measure, or remove the module.",
        "<b>Staff exclusion</b>, so that employees can be left out of the analytics ({sec:ethics}).",
        "<b>An off-machine anchor</b> for the audit chain, so that even somebody with the server's key cannot truncate the log unnoticed.",
        "<b>A pilot in a real shop</b>, with the owner's consent and visible signage. Only that would show whether the numbers help a manager make better decisions, which public data cannot answer.",
    ]),
    ("p", "When we started FYP-II the prototype looked finished and was not. Most of our time went into "
          "making each number true and then measuring how true it was. The system's weaknesses are documented, "
          "and the evaluation scripts let the next team check any improvement against the same data."),
]
