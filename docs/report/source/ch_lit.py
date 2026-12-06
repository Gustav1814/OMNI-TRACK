"""Chapter 2 (Literature Review).

Published numbers in this chapter were read from the cited paper or the project's own documentation in
December 2026. Where we could not open a source, the text gives no number for it.
"""

BLOCKS = [
    ("h1", "Literature Review", True, "lit"),
    ("p", "OmniTrack AI sits on top of several research areas, and for each one we had to choose a method "
          "and know what accuracy to expect from it. This chapter reviews the work we relied on, area by "
          "area. The published figures quoted here were read from the papers themselves or from the "
          "official documentation of the models; where we could not open a paper, we describe it without "
          "numbers. Most benchmarks in this literature were recorded in streets, campuses and stations "
          "with good cameras. Shop CCTV is harder, and the gap between benchmark results and results on "
          "such footage is a theme that returns in every section. Table {tab:choices} at the end lists "
          "the choices we made."),

    ("h2", "Object and Person Detection", "litdet"),
    ("p", "Modern detectors fall into two families. Two-stage detectors first propose regions and then "
          "classify them. Faster R-CNN [@fasterrcnn] made the proposal step almost free by sharing "
          "convolutional features between a region proposal network and the detector, and reached 42.7 % "
          "average precision at an intersection over union (IoU) of 0.5 on the Common Objects in Context "
          "(COCO) benchmark [@coco] at about 5 frames per second. One-stage detectors skip the proposals. "
          "YOLO (You Only Look Once) [@redmon2016] treated detection as a single regression from the image "
          "to boxes and class scores, and reached a mean average precision (mAP) of 63.4 % on PASCAL VOC "
          "2007 at 45 frames per second, more than twice the accuracy of the real-time detectors before "
          "it. SSD [@ssd] "
          "predicted from feature maps at several scales, and RetinaNet [@retinanet] showed that the "
          "accuracy gap to two-stage detectors came from the flood of easy background examples, which its "
          "focal loss down-weights."),
    ("p", "A third line removes hand-made parts of the pipeline. DETR [@detr] treats detection as set "
          "prediction with a transformer and needs neither anchors nor non-maximum suppression; RT-DETR "
          "[@rtdetr] made that idea fast enough for real-time use. Table {tab:detlit} summarises these "
          "results as their authors reported them. The numbers are not directly comparable across rows, "
          "because the benchmarks and hardware differ, but they show the trend from 5 to over 100 frames "
          "per second in less than ten years."),
    ("table", "detlit", "Published results of representative object detectors. Figures are as reported by each paper on the benchmark named.",
     ["Detector", "Year", "Main idea", "Reported result"],
     [
         ["Faster R-CNN [@fasterrcnn]", "2015", "Region proposal network sharing features", "COCO test-dev: 42.7 AP@0.5, 21.9 AP@[.5,.95]; 5 FPS"],
         ["YOLO [@redmon2016]", "2016", "Detection as one regression", "VOC 2007: 63.4 mAP at 45 FPS"],
         ["SSD300 [@ssd]", "2016", "Default boxes on multi-scale maps", "VOC 2007: 74.3 mAP at 59 FPS"],
         ["RetinaNet [@retinanet]", "2017", "Focal loss for class imbalance", "COCO test-dev: 39.1 AP at 5 FPS"],
         ["DETR [@detr]", "2020", "Set prediction with a transformer", "COCO val: 42.0 AP at 28 FPS"],
         ["RT-DETR-R50 [@rtdetr]", "2024", "Real-time end-to-end transformer", "COCO val: 53.1 AP at 108 FPS (T4 GPU)"],
     ], [1.45, 0.5, 2.1, 2.15]),
    ("p", "For a student project the practical choice is the Ultralytics family [@ultralytics], which "
          "continues the YOLO line with trained weights in several sizes and one programming interface. "
          "Table {tab:ullit} gives the figures from its documentation [@uldocs]. Going from the nano to "
          "the medium model costs about ten times the computation and buys roughly twelve points of COCO "
          "accuracy. YOLO26, the newest family, drops the distribution focal loss and can run without "
          "non-maximum suppression. We tested four of these models on our own footage before choosing "
          "({sec:deteval}), because COCO accuracy over 80 object classes says little about one class, "
          "people, seen from a ceiling camera."),
    ("table", "ullit", "Ultralytics detection models on COCO val at 640 pixels, from the Ultralytics documentation. Parameters in millions, floating-point operations (FLOPs) in billions.",
     ["Model", "mAP@[.5,.95]", "Params (M)", "FLOPs (B)"],
     [
         ["YOLOv8n", "37.3", "3.2", "8.7"],
         ["YOLOv8s", "44.9", "11.2", "28.6"],
         ["YOLOv8m", "50.2", "25.9", "78.9"],
         ["YOLO11n", "39.5", "2.6", "6.5"],
         ["YOLO11s", "47.0", "9.4", "21.6"],
         ["YOLO11m", "51.5", "20.1", "68.1"],
         ["YOLO26n", "40.9", "2.4", "5.5"],
         ["YOLO26s", "48.6", "9.5", "20.9"],
         ["YOLO26m", "53.1", "20.4", "68.4"],
     ], [1.6, 1.5, 1.5, 1.6]),
    ("p", "Person detection has its own benchmarks, and their evaluation rules mattered to us more than "
          "their leaderboards. The Caltech benchmark [@caltech] has about 250,000 annotated frames filmed "
          "from a car and introduced the \"reasonable\" setting: only pedestrians at least 50 pixels tall "
          "with at least 65 % of the body visible are evaluated. CityPersons [@citypersons] added ignore regions. "
          "They mark places where the labeller could not decide if somebody is there, and things that "
          "only look like people: a figure on a poster, a statue, a mannequin, a reflection in a window. "
          "A detection in such a region is not counted as a mistake. "
          "CrowdHuman [@crowdhuman] targets crowds, with 22.6 people per image on average and separate "
          "boxes for the head, the visible part and the full body. A shop has all three difficulties at "
          "once: small people at the back of an aisle, mannequins and posters of people, and crowding at "
          "the tills. Our detection protocol in {sec:deteval} borrows the first idea directly: people "
          "below a minimum height are treated as ignore regions and neither help nor hurt the score."),
    ("p", "Detectors are compared by average precision. A detection counts as correct when its IoU with "
          "a ground-truth box is at least a threshold; AP@0.5 uses the threshold 0.5, and the stricter "
          "COCO measure averages over thresholds from 0.5 to 0.95. Our proposal set its target in AP@0.5, "
          "which is the usual choice for pedestrians, where the exact fit of the box matters less than "
          "finding the person."),

    ("h2", "Multi-Object Tracking", "littrack"),
    ("p", "A tracker joins the detections of successive frames into one track per person. The dominant "
          "approach is tracking by detection: detect in every frame, then associate. SORT [@sort] did this "
          "with a Kalman filter that predicts where each track will be and the Hungarian method to match "
          "predictions to detections by overlap; it ran at 260 Hz and showed that a good detector matters "
          "more than a clever tracker. Its weakness is identity switches when people cross. DeepSORT "
          "[@deepsort] added an appearance embedding to the association and cut identity switches on MOT16 "
          "from 1,423 to 781. FairMOT [@fairmot] trained detection and appearance features in one "
          "network."),
    ("p", "ByteTrack [@bytetrack] made an observation that changed our own pipeline. Trackers usually "
          "throw away detections below a confidence threshold, but a person who is half hidden behind a "
          "shelf produces exactly such a weak box. ByteTrack first matches the confident boxes, and then "
          "matches the remaining tracks to the weak boxes in a second step, so the track continues "
          "through the occlusion while weak boxes that match nothing are still discarded. This works only "
          "if the detector is run with a low threshold, a detail our FYP-I prototype got wrong: it "
          "filtered at 0.5 before the tracker, which removed the very boxes the second step needs. "
          "OC-SORT [@ocsort] corrects the Kalman filter's drift during occlusion using the last "
          "observations, StrongSORT [@strongsort] rebuilt DeepSORT with modern parts, and BoT-SORT "
          "[@botsort] adds camera-motion compensation and an optional Re-ID cue."),
    ("table", "trklit", "Published results of trackers on the MOT17 test set, as reported in each paper. Speeds are on different hardware and include different parts of the pipeline.",
     ["Tracker", "MOTA", "IDF1", "HOTA", "FPS"],
     [
         ["FairMOT [@fairmot]", "73.7", "72.3", "not reported", "25.9"],
         ["ByteTrack [@bytetrack]", "80.3", "77.3", "63.1", "29.6"],
         ["OC-SORT [@ocsort]", "78.0", "77.5", "63.2", "association only"],
         ["StrongSORT [@strongsort]", "78.3", "78.5", "63.5", "7.5"],
         ["BoT-SORT [@botsort]", "80.6", "79.5", "64.6", "6.6"],
         ["BoT-SORT with Re-ID [@botsort]", "80.5", "80.2", "65.0", "4.5"],
     ], [2.2, 0.9, 0.9, 1.1, 1.1]),
    ("p", "Table {tab:trklit} shows how close these methods are on the MOT17 benchmark "
          "[@mot16; @motchallenge]: about two points of HOTA separate the simplest from the most elaborate, "
          "while the speed differs by a factor of six. For a system that must run several cameras on one "
          "GPU, that argues for ByteTrack, which needs no second network. We still compared ByteTrack with "
          "BoT-SORT, with and without Re-ID, on our own sequences ({sec:trackeval}), because MOT17 is "
          "street footage and the ranking need not carry over."),
    ("p", "Three measures are used in such tables, and they answer different questions. Multiple object "
          "tracking accuracy (MOTA), from the CLEAR MOT metrics [@clear], counts missed people, false "
          "boxes and identity switches against the number of ground-truth boxes, so it mostly reflects the "
          "detector. The identity F1 score (IDF1) [@idf1] asks how much of each person's time is covered "
          "by one consistent track, which is what matters for dwell time and journeys. Higher order "
          "tracking accuracy (HOTA) [@hota] balances detection and association in one figure. Our proposal "
          "set its target in MOTA; we report all three, computed with the reference implementation "
          "TrackEval [@trackeval]."),
    ("h3", "Tracking across cameras"),
    ("p", "Following people across several cameras is a harder problem with fewer public datasets. "
          "DukeMTMC [@idf1], recorded with eight cameras on a university campus, was the standard for "
          "years, but according to press reports it was taken offline in 2019 after questions about how such data was being used, "
          "and we did not use it. Its history is a reminder that video of people is personal data even "
          "when it is collected for research. WILDTRACK [@wildtrack] has seven overlapping cameras over a "
          "square with about 20 people per frame, and the EPFL sequences [@epfl] show a few people in a "
          "laboratory from four calibrated cameras. MMPTrack [@mmptrack] recorded five indoor "
          "environments, one of them a retail set-up, with overlapping calibrated cameras that capture "
          "colour and depth; the depth stream was used to produce the labels."),
    ("p", "The annual AI City Challenge has a multi-camera people tracking track that is the closest "
          "published benchmark to our task. In 2023 it covered 129 cameras in a real warehouse and six "
          "synthetic environments, and the best team reached an IDF1 of 0.9536 [@aic23]. In 2024 the data "
          "became fully synthetic with 953 cameras, the metric changed to HOTA on 3D positions, and the "
          "best score was 71.94 [@aic24]. Those systems are built for that task: they use camera "
          "calibration, process the whole video offline and combine several large models. They show what "
          "is possible with calibrated cameras and unlimited time, which is not the situation of a shop "
          "PC. We used the synthetic store scene that NVIDIA published from this line of data [@nvidia] "
          "as one of our test sets."),

    ("h2", "Person Re-identification", "litreid"),
    ("p", "Re-identification (Re-ID) decides whether two image crops show the same person, without "
          "using the face. A network maps each crop to a vector, and two crops of one person should be "
          "close. Models are compared by Rank-1 accuracy, the share of query images whose nearest gallery "
          "image shows the same person, and by mean average precision over the whole ranked list. Table "
          "{tab:reiddata} lists the datasets the field uses."),
    ("table", "reiddata", "Person Re-ID datasets, as described in the papers that introduced them.",
     ["Dataset", "Identities", "Boxes", "Cameras", "Scene"],
     [
         ["Market-1501 [@market]", "1,501", "32,668", "6", "In front of a campus supermarket"],
         ["DukeMTMC-reID [@dukereid]", "1,812", "36,411", "8", "University campus (withdrawn)"],
         ["MSMT17 [@msmt]", "4,101", "126,441", "15", "Campus, 12 outdoor and 3 indoor cameras"],
         ["CUHK03 [@cuhk03]", "1,360", "13,164", "6", "University campus"],
     ], [1.7, 0.9, 0.9, 0.8, 1.9]),
    ("p", "Early deep models used a general image classifier as the backbone. PCB [@pcb] split the "
          "feature map into horizontal stripes so that the head, the torso and the legs each get their own "
          "descriptor, and MGN [@mgn] combined global and part features at several granularities. Luo et "
          "al. [@bot] showed that a plain ResNet-50 with a handful of training tricks (warm-up, random "
          "erasing, label smoothing, a batch-normalisation neck) matches these designs, and their recipe "
          "became the usual baseline. Most recipes combine a classification loss with label smoothing "
          "[@labelsmooth] and a batch-hard triplet loss [@triplet], which for each image pulls the "
          "farthest image of the same person closer and pushes the nearest image of another person away; "
          "batches are built from P identities with K images each so that such pairs exist. Circle loss "
          "[@circle] covers both kinds of loss with one formula. Later work moved to transformers (TransReID [@transreid]) "
          "and to vision-language pretraining (CLIP-ReID [@clipreid]). Table {tab:reidlit} gives the "
          "published results on Market-1501."),
    ("table", "reidlit", "Published Re-ID results on Market-1501, trained and tested on Market-1501, as reported in each paper.",
     ["Method", "Year", "Backbone", "Rank-1 (%)", "mAP (%)"],
     [
         ["PCB with RPP [@pcb]", "2018", "ResNet-50, part stripes", "93.8", "81.6"],
         ["MGN [@mgn]", "2018", "ResNet-50, multi-branch", "95.7", "86.9"],
         ["Bag of Tricks [@bot]", "2019", "ResNet-50", "94.5", "85.9"],
         ["OSNet [@osnet]", "2019", "OSNet x1.0, 2.2 M parameters", "94.8", "84.9"],
         ["AGW [@agw]", "2022", "ResNet-50 with attention", "95.1", "87.8"],
         ["TransReID [@transreid]", "2021", "Vision transformer", "95.0", "88.2"],
         ["CLIP-ReID [@clipreid]", "2023", "CLIP ResNet-50", "95.7", "89.8"],
     ], [1.7, 0.6, 2.1, 0.9, 0.9]),
    ("p", "Two things in this table shaped our choice. The first is that the methods are within two "
          "points of Rank-1 of each other; the benchmark is close to saturated. The second is OSNet "
          "[@osnet]. It reaches comparable accuracy with 2.2 million parameters, roughly a tenth of a "
          "ResNet-50, because each of its blocks mixes features of several receptive field sizes and can "
          "therefore see both a logo on a shirt and the overall build of a person. For a system that "
          "embeds many crops per second next to a detector on the same GPU, model size is the deciding factor."),
    ("h3", "The domain gap"),
    ("p", "The numbers in Table {tab:reidlit} hold only when the model is tested on the cameras it was "
          "trained on. A deployed system never is. Table {tab:xdomain} shows what happens otherwise, using "
          "the figures published with the torchreid library [@torchreid; @zoo] and by Luo et al. [@bot]. "
          "The same OSNet that scores 94.2 % Rank-1 on Market-1501 after training on Market-1501 scores "
          "66.6 % when it was trained on MSMT17 instead, and mAP falls by more than half. The "
          "Bag-of-Tricks model drops from 94.5 % to 47.4 % when trained on the Duke data, and the authors "
          "note that random erasing, a trick that helps within one dataset, makes the cross-dataset result "
          "worse. Wei et al. give the most extreme example: a model trained on CUHK03 reached a Rank-1 of "
          "2.0 % on another dataset [@msmt]."),
    ("table", "xdomain", "The domain gap in Re-ID. Results on Market-1501 when the model was trained on Market-1501 itself and when it was trained on another dataset.",
     ["Model", "Trained on", "Rank-1 (%)", "mAP (%)", "Source"],
     [
         ["OSNet x1.0", "Market-1501", "94.2", "82.6", "[@zoo]"],
         ["OSNet x1.0", "MSMT17", "66.6", "37.5", "[@zoo]"],
         ["OSNet-AIN x1.0", "MSMT17", "70.1", "43.3", "[@zoo; @osnetain]"],
         ["ResNet-50", "Market-1501", "87.9", "70.4", "[@zoo]"],
         ["ResNet-50", "MSMT17", "46.3", "22.8", "[@zoo]"],
         ["Bag of Tricks", "Market-1501", "94.5", "85.9", "[@bot]"],
         ["Bag of Tricks", "DukeMTMC-reID", "47.4", "21.4", "[@bot]"],
     ], [1.5, 1.4, 1.0, 0.9, 1.4]),
    ("p", "OSNet-AIN [@osnetain] was designed for this problem. It inserts instance normalisation into "
          "some layers, which removes part of the style of a particular camera (its colour cast and "
          "contrast) from the features, and it lets an architecture search decide where those layers go. "
          "Trained on MSMT17, it reaches 70.1 % Rank-1 on Market-1501 without seeing a single Market "
          "image, the best cross-domain row of the table. That is the model we started from. It also set "
          "our expectations. Our proposal promised a Rank-1 above 0.70 on Market-1501, which is easy for "
          "a model trained on Market-1501 and, as this table shows, at the very top of what the published "
          "cross-domain models reach. We return to this in {sec:ft}."),
    ("p", "A second lesson of this literature is that a Re-ID benchmark is not a deployed system. The "
          "benchmark ranks a gallery for each query and asks whether the right person is near the top. A "
          "live system must instead make a yes-or-no decision for every new track, against a gallery that "
          "grows all day, and a wrong \"yes\" merges two people for good. That needs a threshold, and "
          "the right threshold depends on the cameras. Assigning several new tracks to known identities "
          "at once is an assignment problem that the Hungarian method [@kuhn] solves optimally. For the "
          "threshold on unlabelled footage we found no standard recipe in the papers we read, and it "
          "became the part of the system where we did the most work of our own ({sec:reidimpl}). Testing "
          "cross-camera linking also needs identities that are consistent across cameras, as in the EPFL "
          "sequences [@epfl] and the NVIDIA store scene [@nvidia]; the CAVIAR shopping-centre sequences "
          "[@caviar] have two synchronised views but label people separately in each view."),

    ("h2", "Vector Search", "litvec"),
    ("p", "Searching for the stored embeddings nearest to a query is exact but slow if every vector is "
          "compared. Approximate methods give up a little recall for a large gain in speed. FAISS [@faiss] "
          "is the best-known library, and hierarchical navigable small world (HNSW) graphs [@hnsw] are the "
          "most widely used index: each vector is linked to a few neighbours on several layers, and a "
          "search walks greedily from a coarse layer down to the finest one. The ANN-Benchmarks project "
          "[@annbench] compares such indexes by recall against queries per second."),
    ("p", "pgvector [@pgvector] adds a vector column type and an HNSW index to PostgreSQL. Its defaults "
          "are 16 links per node, a candidate list of 64 while building and 40 while searching. We chose "
          "it over a separate vector database for a plain reason: the embeddings then live in the same "
          "database as the tracks and alerts they belong to, inside the same transactions and the same "
          "backup, and the project has one service fewer to run. At the size of a shop, some thousands to "
          "a few hundred thousand vectors, a dedicated engine would bring no benefit that we could "
          "measure ({sec:searcheval})."),

    ("h2", "Crowd Counting", "litcrowd"),
    ("p", "Counting people by detecting each one works while they stand apart. In a dense crowd most "
          "bodies are hidden, and detection-based counts fall short. The answer of the literature is to "
          "regress a density map whose integral is the count. MCNN [@mcnn] used three columns of filters "
          "of different sizes for heads at different distances, CSRNet [@csrnet] used dilated convolutions "
          "for a larger field of view, DM-Count [@dmcount] trained by matching distributions instead of "
          "pixel-wise densities, and P2PNet [@p2pnet] predicts head points directly. Table {tab:crowdlit} "
          "shows their mean absolute error (MAE) on the ShanghaiTech benchmark, where Part A has dense "
          "crowds and Part B has street scenes."),
    ("table", "crowdlit", "Published crowd counting results on ShanghaiTech, mean absolute error in people per image, as reported in each paper.",
     ["Method", "Year", "Part A MAE", "Part B MAE"],
     [
         ["MCNN [@mcnn]", "2016", "110.2", "26.4"],
         ["CSRNet [@csrnet]", "2018", "68.2", "10.6"],
         ["DM-Count [@dmcount]", "2020", "59.7", "7.4"],
         ["P2PNet [@p2pnet]", "2021", "52.74", "6.25"],
     ], [2.2, 1.0, 1.5, 1.5]),
    ("p", "The benchmark closest to a shop is the Mall dataset [@mall]: 2,000 frames from one "
          "shopping-centre camera with every head marked, more than 60,000 annotations in total. Its "
          "authors reported an MAE of 3.15 people per frame with regression on hand-made features, after "
          "training on the first 800 frames of that same camera. We did not train a density model. Our "
          "crowd module counts confirmed tracks inside a zone, which is the detection-based approach the "
          "literature warns about, and {sec:crowd} shows that the warning is justified: the count is "
          "reliable for a handful of people and falls behind as the scene fills."),

    ("h2", "Facial Expression and Demographics", "litface"),
    ("p", "FER-2013 [@fer2013] has 35,887 grey-scale faces of 48 by 48 pixels in seven expression "
          "classes. Its labels are noisy: the dataset paper estimates human accuracy at 65 % plus or "
          "minus 5, the contest winner reached 71.2 %, and a tuned VGG network later reached 73.28 % "
          "[@khaireddin]. AffectNet [@affectnet] is a larger set collected from the web with eight "
          "classes. The HSEmotion models [@hsemotion; @emotieff] are EfficientNet networks trained on "
          "AffectNet; the model family we use reports about 61 % accuracy on AffectNet's eight classes "
          "and about 65 % on seven. For age band and gender we use the FairFace model [@fairface], "
          "trained on 108,501 faces balanced across seven race groups; its authors report about 94 % "
          "gender accuracy and about 60 % age-band accuracy on their own test data."),
    ("p", "These numbers come from frontal, well-lit faces that fill the image. A face in shop CCTV is "
          "small, seen from above and often turned away, so we expected lower accuracy and measured it "
          "({sec:emoeval}). There are also two deeper objections that no amount of accuracy removes. "
          "Barrett et al. [@barrett] reviewed the psychological evidence and concluded that facial "
          "movements do not reliably reveal a person's emotional state: how people express an emotion "
          "varies with culture and situation, and the same expression can mean different things. An "
          "\"emotion\" label from a camera is at best a description of the face. Buolamwini and Gebru "
          "[@gendershades] showed that commercial gender classifiers had error rates of up to 34.7 % for "
          "darker-skinned women against at most 0.8 % for lighter-skinned men. A single average accuracy "
          "can hide such a gap. For both reasons these modules are optional in our system, switched on "
          "per camera, reported only as aggregates, and evaluated per group."),

    ("h2", "Fire and Smoke Detection", "litfire"),
    ("p", "Smoke detectors on the ceiling react when smoke reaches them; a camera can see a fire across "
          "a hall. Muhammad et al. [@muhammad] applied convolutional neural networks (CNNs) to fire in "
          "surveillance video and framed the trade-off that still holds: accuracy against the computing time "
          "and memory that a surveillance network can spare. D-Fire [@dfire] provides more than 21,000 labelled images, of which 9,838 "
          "contain neither fire nor smoke, a useful share of negatives. The FIRESENSE database [@firesense] "
          "has fixed-camera videos, 11 with flames and 16 without. Recent work mostly adapts YOLO "
          "detectors; YOLOFM, for example, reports a precision of 94.9 % and a recall of 94.8 % on its "
          "authors' own dataset [@yolofm]."),
    ("p", "Results like that last one are hard to carry over, because each paper tests on its own data "
          "and the difficult cases differ by setting. In a shop the difficult cases are not forest haze or "
          "sunsets but red and orange packaging, warm spot lighting and shiny floors. We therefore "
          "measured our fire model on the D-Fire test split and also built a negative set from shelf "
          "photographs of SKU-110K [@sku110k] and from store video, both for training and for testing "
          "({sec:fire})."),

    ("h2", "Video Synopsis", "litsyn"),
    ("p", "A day of CCTV contains a few minutes of activity. Video synopsis, introduced by Rav-Acha, "
          "Pritch and Peleg [@ravacha; @pritch], shortens it without dropping events: each moving object "
          "is cut out as a space-time \"tube\", and the tubes are shifted in time so that objects from "
          "different moments move through the scene together over a static background. Objects are found "
          "by background subtraction, commonly with the MOG2 Gaussian mixture model [@mog2], and the "
          "shifts are chosen by minimising an energy that penalises collisions between tubes and changes "
          "in their order. Baskurt and Samet survey the many variants [@baskurt]. The idea became a "
          "product, BriefCam, which Chapter 3 describes."),
    ("p", "How much a video can be shortened depends on how busy it is, since tubes that would collide "
          "cannot be shown together. Li et al. [@liseam] report condensation ratios for three standard "
          "clips and three methods (Table {tab:synlit}). The same tube rearrangement method reaches 2.34 "
          "to 1 on a busy atrium and 12.40 to 1 on a quiet overpass. Our proposal set a target of 10 to 1 "
          "for all footage, and this table told us in advance that a busy shopping-centre corridor might "
          "not reach it ({sec:synopsis})."),
    ("table", "synlit", "Published condensation ratios (original length to synopsis length) for three clips, from Li et al. [@liseam].",
     ["Method", "Atrium", "Highway", "Overpass"],
     [
         ["Ribbon carving", "1.05 to 1.14", "2.95 to 8.06", "2.02 to 2.87"],
         ["Tube rearrangement", "2.34", "11.21", "12.40"],
         ["Seam carving (Li et al.)", "4.95", "17.71", "25.81"],
     ], [2.2, 1.3, 1.3, 1.4]),

    ("h2", "Security of Logs and Data", "litsec"),
    ("p", "An audit log is only useful if the people it records cannot edit it. Haber and Stornetta "
          "[@haber] proposed linking each time-stamped document to the hash of the previous one, so that "
          "changing one record breaks every later link. Schneier and Kelsey [@schneier] applied the idea "
          "to audit logs on a machine that may later be taken over: each entry is chained to the one "
          "before with a keyed hash, so an attacker who captures the machine cannot alter or delete the "
          "entries written before the capture without detection. Crosby and Wallach [@crosby] replaced the chain with a Merkle tree, which lets an "
          "auditor check a single entry with a proof of logarithmic size. A shop's log has thousands of "
          "entries, not billions, so we use the simpler chain with a keyed-hash message authentication "
          "code over SHA-256 (HMAC-SHA256) [@hmac] and verify it in full."),
    ("p", "The remaining building blocks are standards. Data at rest uses the Advanced Encryption "
          "Standard in Galois/Counter Mode (AES-GCM) [@gcm], which both encrypts the data and "
          "authenticates it, with HMAC-based key derivation (HKDF) [@hkdf]. Sessions use JSON Web Tokens [@jwt] and "
          "passwords are hashed with bcrypt [@bcrypt]. For what to protect against we used the OWASP "
          "Top 10 [@owasp] as a checklist; its 2021 edition puts broken access control first and lists "
          "cryptographic failures, security misconfiguration, logging failures and server-side request "
          "forgery, several of which our FYP-I code had in some form. Our password handling follows the NIST "
          "digital identity guidelines [@nist63b] in four points: a minimum length (the guideline requires eight characters, we require ten), "
          "no composition rules, no forced periodic change, and rate limiting of failed attempts."),
    ("h3", "Adversarial attacks on detectors"),
    ("p", "Neural networks can be fooled by changes to the input that a person would not notice. The "
          "fast gradient sign method (FGSM) [@fgsm] takes one step in the direction that increases the "
          "loss most; projected gradient descent (PGD) [@pgd] repeats small steps and is the standard "
          "strong attack. Both assume the attacker can change pixels directly, which in a shop would mean "
          "having already broken into the camera or the network. The physical threat is different: Thys "
          "et al. [@patch] printed a patch of about 40 cm that, held in front of the body, reduced the "
          "person recall of a YOLOv2 detector from 100 % to 26.46 % on their test set. As a cheap defence, "
          "re-compressing the image with JPEG removes part of a small perturbation [@jpegdef], although "
          "it fails as perturbations grow, and the SHIELD system built on it reports eliminating up "
          "to 94 % of black-box and 98 % of grey-box attacks [@shield]. The Adversarial Robustness Toolbox (ART) [@art] implements the "
          "attacks and can wrap Ultralytics models, so we could attack the detector we deploy and test "
          "the JPEG defence on it ({sec:adv})."),

    ("h2", "Privacy and Legal Context", "litlaw"),
    ("p", "A system that follows people through a shop processes personal data, and the law treats some "
          "of what it could do as sensitive. Under the European Union's General Data Protection "
          "Regulation, Article 9 prohibits, with exceptions, the processing of \"biometric data for the "
          "purpose of uniquely identifying a natural person\" [@gdpr]. Face recognition falls under it. "
          "An appearance embedding that links a visitor across cameras for the length of a visit and is "
          "not tied to a name is a less clear case, and we do not claim to settle it; we designed for the "
          "cautious reading by keeping no faces, no names and a short retention period."),
    ("p", "The EU's Artificial Intelligence Act [@aiact] is more specific about two of our optional "
          "modules. It prohibits the use of systems that infer emotions in workplaces and educational "
          "institutions, except for medical or safety reasons, lists emotion "
          "recognition and biometric categorisation by sensitive attributes among high-risk uses, and "
          "requires that people exposed to an emotion recognition or biometric categorisation system be "
          "told that it is operating. Emotion recognition on shoppers is therefore not banned in the EU, "
          "but the same camera also sees the shop's staff, for whom it would be. Pakistan, where this "
          "project was built, has no general data protection act in force at the time of writing; a "
          "Personal Data Protection Bill has been drafted but not passed, and privacy rests on Article 14 "
          "of the Constitution, the Prevention of Electronic Crimes Act 2016 and a few laws for single "
          "sectors such as banking [@pkdp]. We are not "
          "lawyers, and Chapter 8 lists what a shop would need to check before using these modules."),

    ("h2", "Retail Analytics from Video", "litretail"),
    ("p", "Compared with tracking or Re-ID, published work on analysing shoppers from video is thin, "
          "mostly because shops do not release footage. Liu, Gu and Kamijo recognised what customers do "
          "at a shelf from surveillance video and later extended the work towards marketing analysis "
          "[@liu2015; @liu2017]. Liciotti et al. built a network of depth cameras looking straight down "
          "to recognise interactions between shoppers and shelves [@liciotti], and Paolanti et al. "
          "modelled and forecast how customers move through a store [@paolanti]. Generosi et al. "
          "described a deep-learning system that tracks customers and analyses their behaviour in a shop "
          "[@generosi], the published design closest to ours in spirit. The MERL Shopping dataset "
          "[@merl] has 106 two-minute videos of people at a shelf, filmed from above for action detection, "
          "and the AI City Challenge has run a track on automated checkout, with synthetic product images "
          "for training and real checkout video for testing [@aic23]."),
    ("p", "Two patterns stand out. Much of this work uses overhead or depth cameras installed for the "
          "purpose, which makes people easy to separate but is not what a shop already has. And the "
          "papers we found each report one function on a private dataset, so there is no shared "
          "benchmark for queue waiting time or shelf dwell against which we could compare. For lack of "
          "one we evaluate those functions through their parts (detection, tracking, zone logic under "
          "test) and say plainly that queue accuracy is not validated ({sec:evalch}). Public shop footage "
          "with ground truth is rare; the UCF-Crime clips [@ucfcrime] we show in the demonstration are "
          "real store CCTV, but they have no person annotations."),

    ("h2", "Summary and Research Gap", "litgap"),
    ("p", "Every building block we need exists in the literature, with public code and trained models. "
          "What we did not find, in the papers or in our own prototype, is the glue between them, and "
          "four gaps in particular:"),
    ("bullets", [
        "<b>From ranking to decision.</b> Re-ID papers report ranking accuracy on a closed gallery. A live system needs an accept-or-reject rule for each new track, and the literature we read gives little guidance on choosing its threshold for cameras without labels.",
        "<b>The domain gap is the normal case.</b> Published accuracy assumes training and test data from the same cameras. Table {tab:xdomain} shows drops of 28 to 47 points of Rank-1 otherwise, and a shop's cameras are always \"otherwise\".",
        "<b>Definitions.</b> When does a track count as a visitor, when does standing near a shelf become a visit, when does a queue wait start? Papers on retail analytics define these per paper, if at all, yet every displayed number depends on them.",
        "<b>Trust in the output.</b> Benchmarks measure models. We found almost nothing on making sure that the numbers a deployed dashboard shows come from measurements, or on protecting the logs of such a system from its own administrators.",
    ]),
    ("p", "The rest of this report is our attempt at that glue. Table {tab:choices} lists the methods we "
          "took from the literature and why."),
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
