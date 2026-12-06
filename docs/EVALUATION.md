# Evaluation

How every success criterion from the FYP-I proposal is measured, on which
data, and what was measured. The same numbers appear on the **Evaluation**
page of the dashboard (`/evaluation`), which reads them through
`GET /api/evaluation/summary`.

Rules the scripts follow:

- A criterion without a result shows **Not measured**. No script writes a
  placeholder or estimated number, and a run that fails or is skipped writes
  nothing.
- A missed target is recorded as measured and marked **Fail**.
- Each result JSON records the model file and its sha256, imgsz and
  thresholds, the hardware, the git commit (with a dirty flag), the frozen
  dataset manifest and its hash, the run time and the peak memory.

## Results

Measured on the **demo PC** (RTX 3060 Ti 8 GB, Ryzen 5 5600, 16 GB, Windows 11, torch 2.15 + CUDA 13.2)
on 16 Nov 2026, with the shipped configuration (`yolo11m.pt@960` for people, fine-tuned
`osnet_ain_x1_0_omnitrack.pth` for Re-ID). They replace the CPU-only laptop numbers of 14 Nov.
Source files: `eval/results/*.json`; full report: `docs/report/FINAL_REPORT.pdf`.

**Proposal criteria: 5 pass, 4 fail, 1 not measured, 1 reported without a target.**

| Criterion | Target | Measured (GPU) | Result | Dataset and notes |
| --- | --- | --- | --- | --- |
| Person detection, AP@0.5 | > 0.85 | **0.8734** | Pass | `yolo11m@960`, 487 CAVIAR frames, 1,169 GT boxes. Max recall 0.951; at conf 0.5 precision 0.925 / recall 0.747. 28.1 ms per frame (3 Dec rerun). YOLO26n, measured on the same frames, scores AP@0.5 0.830 at 640 / 0.803 at 960 with recall at 0.5 of 0.648 / 0.613, so it is not used. |
| Re-ID, Rank-1 on Market-1501 | > 0.70 | **0.7007** | Pass (by 0.001) | Stock MSMT17 weights, cross-domain (never trained on Market). 3,368 queries / 15,913 gallery. Rank-5 0.840, Rank-10 0.884, mAP 0.433. The fine-tuned model scores Rank-1 0.919 / mAP 0.782, but in-domain (trained on Market's train split) — see Re-ID fine-tuning below. |
| Search latency, p95 (top-10 over 100k) | < 100 ms | **4.06 ms** | Pass | pgvector 0.8.6 HNSW, 100k × 512-d. p50 2.82 ms, p99 4.74 ms. Recall@10 vs exact 0.972. |
| Audit tamper detection | 1.0 | **1.0** | Pass | 1,000-entry HMAC chain; 100 trials × 7 attack types (mutate, forge, delete, insert, swap, truncate, downgrade). |
| Fire precision / false-positive rate | > 0.90 / < 0.05 | **0.920** / 0.060 | Pass / Fail (FPR by 0.010) | New model `fire-smoke-omnitrack.pt` (yolo11s fine-tuned with hard negatives, see Fire fine-tuning below). D-Fire test subset (1,436 images) at the app's alarm gate 0.5: recall 0.60, AP@0.5 fire 0.61 / smoke 0.55. App alarm rule on the fire-free CAVIAR eval half (0.48 h): 0 false alarms per hour. Store clips (never trained on): the fire clip alarms at 11.5 s, 0 false alarms on the 4 fire-free clips. |
| Crowd level accuracy | > 0.85 | 0.144 | Fail | Mall, 500 frames. Count MAE 16.26, bias −16.26 (mean 31 people): detector-based counting misses most heads in this dense, high-angle, low-res scene. A density-map counter is the known fix. |
| Emotion, FER-2013 accuracy | > 0.70 | 0.5599 | Fail | All 7,178 test faces; strict 8-way 0.553, macro recall 0.523. Cross-dataset (model trained on AffectNet). |
| Synopsis compression | ≥ 10× | 4.38× | Fail | 24.2 min of CAVIAR corridor video → 5.5 min. 100% of the 491 activity tubes kept (642 filtered as noise). The corridor is busy almost all the time; the target assumes long, sparse footage. |
| Throughput, 4 × 720p | ≥ 20 FPS / camera | **20.6 FPS** | Pass | Slowest of 4 live 1280×720 feeds with every model on (detection, tracking, Re-ID, fire, product, emotion), `PROCESSING_FPS=30`. Was 14.85 FPS: one inference thread ran every model in turn, so detection queued behind specialists (~21 ms). Now detection, Re-ID embedding and specialists run on separate CUDA-stream workers, detect batches are coalesced to all 4 cameras, specialists are batched across cameras on a time cadence (fire every 0.5 s), and letterboxing runs on the GPU (bit-identical to OpenCV for 16:9 frames; CAVIAR AP@0.5 0.8735 on both paths, `eval/detect_gpu_gate.py`). GPU 64 % busy, 74 °C. The shipped default stays `PROCESSING_FPS=6`. |
| Checkout queue ±1 | MAE ≤ 1 | — | Not measured | Needs hand-annotated checkout clips in `eval/annotations/checkout/`. Live queue analytics do run (demo: median wait 30 s, P90 53 s, 14 served). |
| Adversarial robustness | (report) | PGD retention 0.047 | Reported | COCO person subset (50 images, 249 people). Clean AP 0.826 → FGSM 0.535 → PGD 0.038 at L∞ 8/255. JPEG q75 defence restores PGD AP to 0.576; median 3×3 to 0.403. |

**Additional measurements (no proposal target).**

| Measurement | Value | Notes |
| --- | --- | --- |
| Tracking on CAVIAR | IDF1 **0.793**, HOTA 0.682, MOTA 0.737 | Shipped GPU config (`yolo11m@960` + ByteTrack), 39 ID switches. |
| Store scene: detection | AP@0.5 **0.948** | NVIDIA synthetic retail store, 15 cameras, 43,225 GT boxes. |
| Store scene: cross-camera Re-ID | Rank-1 **0.993**, AUC 0.999 | 31 shoppers, true cross-camera ids, 1,170 queries. At `REID_T_MATCH` 0.72: 99.1 % accepted at 99.5 % precision. |
| Re-ID, CAVIAR hold-out (store domain) | AUC **0.967**, TAR@1%FAR 0.644 | Shipped fine-tuned model. At `REID_T_MATCH=0.72`: TAR 0.438, FAR 0.0021. |
| Demographics, FairFace | gender **0.944**, age ±1 band 0.966 | 10,954 faces; lowest group gender accuracy 0.900 (Black). |

**Re-ID fine-tuning** (`eval/results/reid_finetune.json`, `backend/scripts/train_reid.py`, 30 epochs on the GPU,
epoch 26 chosen on separate CAVIAR validation sequences). Hold-out sequences were never used for training or selection.

| | Stock MSMT17 | Fine-tuned | Change |
| --- | --- | --- | --- |
| CAVIAR hold-out AUC | 0.922 | 0.967 | +0.045 |
| CAVIAR hold-out TAR@1%FAR | 0.463 | 0.648 | +0.185 |
| Market-1501 Rank-1 (in-domain after training) | 0.710 | 0.919 | +0.209 |
| Market-1501 mAP | 0.442 | 0.782 | +0.340 |

Both switch conditions held, so the app now uses `osnet_ain_x1_0_omnitrack.pth` with `REID_T_MATCH=0.72`
(moved by the change in the 1%-FAR threshold, 0.691 → 0.663). Methods used: fp16 mixed precision, threaded
prefetched augmentation, 1-epoch head warm-up, domain-balanced P×K batches (4 of 16 identities from CAVIAR),
EMA weights, gradient clipping, warm-up + cosine LR, validation-based checkpoint selection.

**Fire fine-tuning** (`backend/scripts/prepare_fire_data.py`, `backend/scripts/train_fire.py`, `eval/results/fire_finetune.json`).
The old `fire-smoke.pt` (YOLOv8n, Roboflow data) raised alarms on red/yellow shelf packaging and corridor glare.
`yolo11s` was fine-tuned for 40 epochs on a D-Fire TRAIN subset (3,882 fire/smoke + 1,857 background images) plus hard
negatives: 400 SKU-110K retail-shelf photos and 591 frames from the even-indexed half of the CAVIAR sequences. D-Fire
test, the odd-indexed CAVIAR half and every store clip were never used for training. Both models were scored by the same
`eval/fire.py` (old model kept in `eval/results/fire_old_model.json`):

| Held-out test | Old `fire-smoke.pt` | New `fire-smoke-omnitrack.pt` |
| --- | --- | --- |
| D-Fire precision / recall / FPR @ 0.5 | 0.804 / 0.277 / 0.078 | **0.920 / 0.600 / 0.060** |
| D-Fire AP@0.5 fire / smoke | 0.27 / 0.10 | **0.61 / 0.55** |
| CAVIAR eval half, app alarm rule | 8.3 false alarms / h | **0 / h** |
| Store: shelf-aisle clip (packaging) | 1 false alarm | **0** |
| Store: fire clip | alarm at 23.5 s | alarm at **11.5 s** |

Fire also runs only on feeds where **Fire & smoke watch** is ticked (per-feed `specialists`), so a feed without it can never raise a fire alert.

**Cross-camera Re-ID** (`eval/reid_crossview.py`, 18 hand-linked cross-view pairs in `eval/annotations/caviar_crossview.json`).
On CAVIAR's corridor ↔ shop-front pair, appearance alone separates people moderately (test pair AUC 0.90, Rank-1 0.86),
but the front view is small and blurred: at ≥ 90 % precision only 14 % of handovers can be accepted (`T_match` 0.69,
in-sample), and the leave-one-sequence-out precision is 0.64. The cross-camera gate is therefore left at `T_match`
(no hand-lowering). CAVIAR's published ground-plane points are two per-view frames, not one shared frame, so floor fusion
could not be set up for this pair. A second training run that stopped treating a sequence's two views as different people
(`reid_finetune_v2.json`) was not better (hold-out AUC 0.968 vs 0.967, cross-view AUC 0.889 vs 0.896) and was not shipped.

**Store scene and tracker A/B** (`eval/retail_store.py`, `eval/fetch_nvidia_retail.py`). NVIDIA PhysicalAI-SmartSpaces
`MTMC_Tracking_2024/test/scene_071` is a synthetic (Omniverse) supermarket with 15 usable 1080p cameras and one id per
shopper across all cameras (CC-BY-4.0). The first 120 s of every camera were run at the app's 6 fps through the app's
detector, tracker and Re-ID. Cross-camera Re-ID is near-perfect on these clear views (Rank-1 0.993), which confirms
CAVIAR's weak result comes from its tiny, blurred front camera, not the method.

Tracker A/B on identical detections (only the association differs):

| Tracker | CAVIAR IDF1 / HOTA / ID sw. | Store IDF1 / HOTA / ID sw. | Per-frame cost |
| --- | --- | --- | --- |
| ByteTrack (shipped default) | **0.793** / **0.682** / **39** | 0.556 / 0.577 / 535 | 1× |
| BoT-SORT | 0.787 / 0.678 / 51 | 0.570 / 0.586 / 513 | ≈ 1× |
| BoT-SORT + app Re-ID features | 0.789 / 0.678 / 51 | **0.578** / **0.593** / **494** | ≈ 2× (one embedding per detection) |

ByteTrack stays the default (best on real CCTV, cheapest). BoT-SORT is offered per feed (Add feed → Tracker) for
crowded aisles, without per-detection Re-ID so the 4-camera throughput budget holds. NVIDIA's DeepStream trackers
(NvDCF / NvDeepSORT) run only inside Linux/Jetson GStreamer pipelines and were not evaluated.

**Re-ID on unseen video** (`eval/reid_unseen_video.py`, EPFL multi-camera "laboratory", 4 people, 2 overlapping cameras,
never used for tuning, no topology configured):

| Version | Identities (ideal 4) | Seen on both cameras |
| --- | --- | --- |
| Before (topology default blocked unknown camera pairs) | 19 | 0 |
| Unknown camera pairs may overlap | 11 | 7 |
| + per-camera self-calibration (shipped) | **9** | **6** |

Per-camera self-calibration: two tracks confirmed in the same frames for ≥ 1 s are different people, so their similarity
distribution is a label-free negative set for that camera. Its 99th percentile reproduces the hand-calibrated CAVIAR value
(0.663 on TwoEnterShop1 vs 0.663 from GT). Each camera's gate becomes max(`REID_T_MATCH`, q99 + 0.057) once it has 50 such
pairs: confusable footage (EPFL: q99 0.87–0.94) gets a stricter gate, and the gate is never lowered.

The per-class recall and the confusion matrix for emotion are in `docs/report/FIGURES.md`.

## Run evaluations on the PC

All evaluations and the report figures are run on the demo PC (RTX 3060 Ti, Ryzen 5 5600,
16 GB). Do not run them on the dev laptop. One command, from the repo root in PowerShell:

```powershell
.\scripts\start-infra.ps1                                  # Postgres + Redis (search_latency needs pgvector)
powershell -ExecutionPolicy Bypass -File eval\run_all_pc.ps1 -Install   # first time: installs eval\requirements.txt
powershell -ExecutionPolicy Bypass -File eval\run_all_pc.ps1            # later runs
```

`eval\run_all_pc.ps1`:
- uses `backend\.venv\Scripts\python.exe`;
- checks that CUDA is visible, and warns and pauses if it is not;
- runs the steps below, cheapest first;
- logs each step to `eval\results\logs\<step>.log` and writes `eval\results\<id>.json`;
- writes a summary to `eval\results\logs\summary.txt`.

A step whose data or service is missing is skipped and named in the summary, and it writes
no result. A failed step does not stop the run. Use `-Only reid,caviar`, `-Skip throughput`
or `-Threads 6` to change what runs.

The times below are rough estimates, not measurements. The paths are under
`backend\storage\`, which is not in git: copy it from the dev box, or fetch the public sets
with `python eval\fetch_datasets.py fer2013 market1501 dfire`.

| # | Step | Script | Time (GPU) | Needs |
| --- | --- | --- | --- | --- |
| 1 | detect | `eval/detect.py` | 3–6 min | `datasets\caviar` (videos and GT xml); the weights `yolo11m.pt`, `yolo11s.pt` and `yolov8n.pt` |
| 2 | track | `eval/track.py` | 5–10 min | `datasets\caviar`; TrackEval |
| 3 | reid | `eval/reid.py` | 2–4 min | `datasets\market1501` |
| 4 | caviar | `eval/reid_caviar.py` | 2–5 min | `datasets\caviar_reid_crops`, or `datasets\caviar` to build it. If `osnet_ain_x1_0_omnitrack.pth` exists, it measures the shipped weights and the fine-tuned ones. |
| 5 | crowd | `eval/crowd.py` | 2–4 min | `datasets\mall\mall_dataset` |
| 6 | emotion | `eval/emotion.py` | 1–3 min | `datasets\fer2013` |
| 7 | demographics | `eval/demographics.py` | 2–5 min | `datasets\fairface\validation-0.25.parquet` (copy it from the dev box) |
| 8 | fire | `eval/fire.py` | 8–15 min | `datasets\dfire`, plus `datasets\caviar` as no-fire footage |
| 9 | synopsis | `eval/synopsis.py` | 10–20 min | `datasets\caviar` (about 24 min of corridor video) |
| 10 | search_latency | `eval/search_latency.py` | 5–10 min | Postgres with pgvector on port 5432, and `backend\.env` |
| 11 | throughput | `eval/throughput.py` | about 3 min | The backend running on `http://localhost:8000` with 4 file cameras (720p clips) streaming. Otherwise this step is skipped: start the cameras, then run `-Only throughput,report_figures`. |
| 12 | adversarial | `eval/adversarial.py --images 50` | 3–8 min | `datasets\coco_val2017_person` (downloads the 500-image COCO subset if it is missing); ART |
| 13 | report_figures | `eval/report_figures.py` | 2–4 min | The results above. Writes `docs\report\figures\*.png` and `docs\report\FIGURES.md` |

After the run, replace the table in [Results](#results) with the new numbers and remove
the "CPU-only" label. `report_figures.py` is the only step that draws figures. It leaves out
any metric that has no result file, and it lists those in "Not generated yet" in
`FIGURES.md`.

Re-ID fine-tuning (`backend/scripts/train_reid.py`, see `docs/REID_TRAINING.md`) is
separate and runs first. It writes `eval/results/reid_finetune.json`, which
`report_figures.py` turns into a before-and-after chart.

## How to run single scripts

```bash
cd OmniTrack
uv pip install --python backend/.venv/bin/python -r eval/requirements.txt   # TrackEval + ART, eval only

python eval/fetch_datasets.py fer2013      # ~39 MB
python eval/fetch_datasets.py market1501   # ~110 MB
python eval/fetch_datasets.py dfire        # ~200 MB (frozen 1-in-3 subset of the test split)

export OMNITRACK_ML_LOCK=/tmp/omnitrack-ml.lock   # serialises heavy jobs on a small machine
backend/.venv/bin/python eval/detect.py
backend/.venv/bin/python eval/track.py
backend/.venv/bin/python eval/reid.py
backend/.venv/bin/python eval/reid_caviar.py      # Re-ID on held-out CAVIAR store sequences
backend/.venv/bin/python eval/search_latency.py   # needs Postgres (reads settings.DATABASE_URL)
backend/.venv/bin/python eval/fire.py
backend/.venv/bin/python eval/crowd.py
backend/.venv/bin/python eval/emotion.py
backend/.venv/bin/python eval/demographics.py     # FairFace validation parquet
backend/.venv/bin/python eval/synopsis.py
backend/.venv/bin/python eval/audit_chain.py
backend/.venv/bin/python eval/adversarial.py
backend/.venv/bin/python eval/checkout.py          # needs eval/annotations/checkout/*.json
backend/.venv/bin/python eval/throughput.py --url http://localhost:8000   # backend running, 4 cameras live
backend/.venv/bin/python eval/report_figures.py   # charts + qualitative panels -> docs/report/
```

Every script writes `eval/results/<id>.json`; the targets live only in
`eval/criteria.json`. Datasets go to `backend/storage/datasets/<name>/`
(git-ignored); every downloaded file is sha256-checked against a pinned
Hugging Face revision.

Each script freezes its sample on first run into `eval/manifests/<name>.json`
(the list of items plus an `items_sha256`). Later runs reuse it and refuse a
manifest that was edited by hand; `--refreeze` builds a new one. Commit the
manifests, not the images.

Pure helpers (AP, IoU, manifest freezing, the fire k-of-n rule, Re-ID
ranking) are unit-tested in `backend/tests/test_eval_helpers.py`.

## Method per criterion

| Criterion | Script | Method |
| --- | --- | --- |
| Person detection mAP@0.5 > 85% | `eval/detect.py` | Every 150th frame of both CAVIAR views of all 26 sequences (487 frames, 1,169 GT boxes, empty frames kept). The detector runs as the pipeline does (person class, NMS IoU 0.6) at conf 0.001 for the full PR curve; COCO 101-point AP. GT boxes under 24 px tall are ignore regions (Caltech/CityPersons protocol). Each shipped configuration is measured: `yolo11m.pt@960` (GPU) and `yolo11s.pt@640` (CPU), plus `yolo11s@960` and the old `yolov8n@640` baseline. |
| Tracking (no target) | `eval/track.py` | TrackEval HOTA / CLEAR / Identity on a frozen set of CAVIAR sequences (both views). Detector plus the app's own `PersonTracker`; only confirmed tracks are scored, because those are what the app shows and counts. Same ignore rule as detection. The `phase1` preset (shipped CPU config) is compared with the pre-remediation `baseline` preset. |
| Re-ID Rank-1 > 70% | `eval/reid.py` | Market-1501 standard protocol: 3,368 queries against 15,913 gallery images, same-camera same-ID gallery images excluded, no re-ranking or flip. The shipped extractor (`osnet_ain_x1_0`, MSMT17 weights, cosine distance) was never trained on Market-1501, so this is a cross-domain number. |
| Search < 100 ms | `eval/search_latency.py` | 100,000 L2-normalised 512-d embeddings (identity centres plus noisy views) in a session-private TEMP table with the app's HNSW cosine index; 1,000 top-10 queries with the app's query shape. Latency is client-side wall clock including the round trip. Recall@10 is checked against exact search. App tables are not touched. |
| Fire precision > 90%, FPR < 5% | `eval/fire.py` | D-Fire test split (frozen 1-in-3 subset): image-level precision, recall and FPR at the shipped confidence 0.5, plus box AP@0.5 per class. CAVIAR footage (no fire) is scanned at the pipeline's fire cadence to give false alarms per hour for the instant rule and for the k-of-n confirmation rule. |
| Crowd level accuracy > 85% | `eval/crowd.py` | Mall dataset frames (every head annotated inside the ROI). The detector counts people whose head point falls in the ROI; levels come from the app's `CrowdDensityEstimator`. Reports level accuracy, count MAE / RMSE and bias. |
| Checkout queue ±1 | `eval/checkout.py` | Hand-annotated clips (`eval/annotations/checkout/*.json`: video, lane box, people in the lane per second). Detector, tracker and the app's `CheckoutAnalytics` run as in the pipeline; the result is the MAE against the annotations. |
| Emotion > 70% on FER-2013 | `eval/emotion.py` | All 7,178 FER-2013 test faces through the app's own preprocessing and the shipped HSEmotion `enet_b0_8_best_afew.onnx` (AffectNet). Primary: argmax over the 7 shared classes. Strict: 8-way, where "contempt" counts as wrong. |
| Synopsis ≥ 10× | `eval/synopsis.py` | The app's `VideoSynopsis` on one long clip: by default all CAVIAR corridor-camera sequences joined (about 24 min, the longest same-camera footage available). Pass `--video` for a recording of 30 min or more. Reports the compression ratio and the share of activity tubes kept. |
| Audit tamper detection 100% | `eval/audit_chain.py` | A 1,000-entry chain built with `app.security.audit_chain`. 100 trials each of mutate, forge with a guessed key, delete, insert, swap, truncate and downgrade-to-legacy. The clean chain must verify. |
| 20+ FPS (4 × 720p) | `eval/throughput.py` | Run on the demo machine with the backend streaming 4 cameras. Polls `GET /api/pipeline/health` and takes the median processed FPS per camera over the window; the primary number is the slowest camera. It never starts cameras itself. |
| Re-ID in the store domain (no target) | `eval/reid_caviar.py` | The ground-truth person crops of the CAVIAR sequences that `train_reid.py` holds out, so they are never trained on. Pairs are taken within each sequence. A positive pair is the same identity at least 3 s apart; a negative pair is two different identities. Reports ROC AUC, TAR at 1% FAR, and the accept rates at `REID_T_MATCH`. CAVIAR ids are per view, so FAR is slightly pessimistic. |
| Demographics (no target) | `eval/demographics.py` | FairFace validation split (0.25 padding). Reports gender accuracy, age band (exact and ±1), per-race-group accuracy and the largest gap, a 32 px low-resolution subset, and latency per face. |
| Adversarial robustness (no target) | `eval/adversarial.py` | COCO val2017 images with people (official annotations, the first 50 by id), run through `app.security.adversarial_eval.run_detector_robustness_eval`: white-box ART FGSM and PGD at L∞ 8/255 with 10 PGD steps, with and without JPEG and median-filter defences. The primary number is PGD AP@0.5 divided by clean AP@0.5. A run that did not complete is not recorded. |

## Datasets

| Dataset | Used for | Source | Licence |
| --- | --- | --- | --- |
| CAVIAR (INRIA / shopping centre, 26 two-view sequences with GT) | detection, tracking, Re-ID (hold-out crops), fire negatives, synopsis | https://homepages.inf.ed.ac.uk/rbf/CAVIARDATA1/ | Free for research with the acknowledgement "EC Funded CAVIAR project/IST 2001 37540" |
| Mall dataset (Chen et al., BMVC 2012) | crowd | https://personal.ie.cuhk.edu.hk/~ccloy/downloads_mall_dataset.html | Research use, cite the paper |
| Market-1501 (Zheng et al., ICCV 2015) | Re-ID | fetched by `fetch_datasets.py` (pinned revision) | Research only, do not redistribute |
| FER-2013 (ICML 2013 challenge) | emotion | fetched by `fetch_datasets.py` (pinned revision) | Research use |
| D-Fire (Venâncio et al., 2022) | fire | fetched by `fetch_datasets.py` (pinned revision) | CC0 per the authors' repository |
| FairFace validation, 0.25 padding (Kärkkäinen & Joo, 2021) | demographics | pinned parquet in `backend/storage/datasets/fairface/` | CC BY 4.0 |
| COCO val2017, person subset (Lin et al., 2014) | adversarial, qualitative detection figure | `LibreYOLO/coco-val2017-mini500` on Hugging Face, downloaded by `app.security.adversarial_eval` | Annotations CC BY 4.0; images under Flickr terms |
| NVIDIA PhysicalAI-SmartSpaces retail scene_071 | store-scene evaluation, tracker A/B, demo | `eval/fetch_nvidia_retail.py` | CC BY 4.0 |
| EPFL multi-camera "laboratory" | Re-ID on unseen video | `eval/fetch_datasets.py epfl` | Research use (CVLab-EPFL) |

Every dataset lives under `backend/storage/datasets/` (not in git); demo footage under
`backend/storage/demo_videos/`. The full catalogue, with sizes and fetch commands, is
[DATASETS.md](DATASETS.md).

## Not yet measured

- **Checkout queue ±1** (`checkout.json`): needs hand-annotated checkout clips in
  `eval/annotations/checkout/` (people in the lane per second). `store/queue-1.mp4` is the natural clip to annotate.
- **Cross-view Re-ID precision** (plan item 103): needs 20–30 identities labelled across both CAVIAR views.
- **Floor-fusion double-count rate** (plan item 105): needs measured floor points clicked in Setup → Zones → Floor calibration.
