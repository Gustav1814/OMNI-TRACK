# Datasets and demo footage

Everything here lives under `backend/storage/` on the machine that runs the app. None of it is in git:
together it is several GB, and some licences forbid redistribution. Every item can be fetched again
with the commands below, and every evaluation records the exact files it used (frozen manifests in
`eval/manifests/`, sha256 in each `eval/results/*.json`).

```powershell
backend\.venv\Scripts\python eval\fetch_datasets.py all     # CAVIAR, Mall, FairFace, FER-2013, Market-1501, D-Fire, EPFL
backend\.venv\Scripts\python eval\fetch_nvidia_retail.py    # NVIDIA supermarket scene (3 GB)
backend\.venv\Scripts\python eval\fetch_datasets.py firesense  # demo fire clip (keeps 2.6 MB of a 594 MB archive)
backend\.venv\Scripts\python eval\fetch_datasets.py ucf_store  # 7 real store-CCTV demo clips (96 MB)
```

## Layout

```
backend/storage/
  datasets/       benchmarks for training and evaluation (never shown as the demo store)
  demo_videos/    only what the jury demo plays
    real_store/     real store CCTV (UCF-Crime)
    store_nvidia/   synthetic supermarket cameras (hard links into datasets/nvidia_retail, no extra disk)
    store/          the team's own clips
    fire/           real CCTV flames (from FIRESENSE)
    SOURCES.md      what each demo clip shows and which demo scene uses it
```

## Datasets (`backend/storage/datasets/`)

| Folder | Dataset | Used for | Size | Fetch | Licence |
| --- | --- | --- | --- | --- | --- |
| `caviar/` | CAVIAR shopping centre, 26 two-view sequences with ground truth | Detection, tracking, Re-ID hold-out, fire negatives, synopsis, golden-clip test | 581 MB | `fetch_datasets.py caviar` | Research use, acknowledge "EC Funded CAVIAR project/IST 2001 37540" |
| `caviar_reid_crops/` | Person crops cut from CAVIAR ground truth | Re-ID training and hold-out eval | 47 MB | Built automatically by `scripts/train_reid.py` | As CAVIAR |
| `market1501/` | Market-1501 (query, gallery, train) | Re-ID benchmark and fine-tuning | 80 MB | `fetch_datasets.py market1501` | Research only, do not redistribute |
| `mall/` | Mall dataset, 2,000 frames with head annotations | Crowd density | 89 MB | `fetch_datasets.py mall` | Research use, cite Chen et al. 2012 |
| `fer2013/` | FER-2013 public test split (the train split is fetched only by the experimental `scripts/train_emotion.py`) | Emotion | 37 MB (186 MB with train) | `fetch_datasets.py fer2013` | Research use |
| `fairface/` | FairFace validation, 0.25 padding | Demographics | 60 MB | `fetch_datasets.py fairface` | CC BY 4.0 |
| `dfire/` | D-Fire test split (1-in-3 subset) | Fire and smoke | 102 MB | `fetch_datasets.py dfire` | CC0 |
| `coco_val2017_person/` | COCO val2017, 50 person images | Adversarial robustness | 10 MB | Downloaded by `eval/adversarial.py` | Annotations CC BY 4.0, images Flickr terms |
| `epfl/` | EPFL multi-camera "laboratory", 4 people, 2 cameras | Re-ID on unseen video | 197 MB | `fetch_datasets.py epfl` | Research use (CVLab-EPFL) |
| `nvidia_retail/` | NVIDIA PhysicalAI-SmartSpaces retail `scene_071`: synthetic supermarket, 15 cameras, 31 shoppers, cross-camera ids | Store-scene evaluation, tracker A/B, demo store | 3.1 GB | `fetch_nvidia_retail.py` | CC BY 4.0 |
| (not kept) | UCF-Crime, "Shoplifting" class (real store CCTV) | Source of the 7 `demo_videos/real_store/` clips | 96 MB kept (archive 103 GB, never downloaded whole) | `fetch_datasets.py ucf_store` | Research use, cite Sultani et al. 2018 |
| (not kept) | FIRESENSE fire videos (Zenodo record 836749) | Source of the demo fire clip; only that clip is kept, in `demo_videos/fire/` | 2.6 MB kept (archive 594 MB, deleted) | `fetch_datasets.py firesense` | CC BY 4.0 |

The fire fine-tuning set (`fire_train/`, about 0.45 GB) is not kept: `backend/scripts/prepare_fire_data.py`
rebuilds it from D-Fire train, SKU-110K and the CAVIAR train half.

## Demo footage (`backend/storage/demo_videos/`)

Real footage first. The recorded jury demo (`backend/scripts/record_demo.py`) uses only real clips.

| File | Shows | Demo use |
| --- | --- | --- |
| `real_store/grocery_aisle_shelves.mp4` | Real ceiling CCTV down a grocery aisle | Shelf dwell (recorded demo) |
| `real_store/store_entrance_doors.mp4` | Real CCTV facing a shop's glass doors | Footfall entry line (recorded demo) |
| `real_store/phone_store_counter_crowd.mp4` | Real phone-shop counter, up to 8 people | Crowd and counter zones |
| `real_store/clothing_store_aisle.mp4` | Real clothing-store aisle | Tracking, dwell |
| `real_store/clothing_store_counter.mp4` | Real clothing-store till | Counter / service time |
| `real_store/electronics_store_counter.mp4` | Real electronics-shop counter (CAM05) | Counter, tracking |
| `real_store/store_floor_entrance.mp4` | Real shop floor by the door | Tracking, footfall |
| `../datasets/epfl/4p-c0.avi` + `4p-c1.avi` | Real room, 4 people, 2 overlapping cameras | Cross-camera Re-ID (recorded demo) |
| `../datasets/caviar/...` | Real shopping-centre corridor, 2 views | Video synopsis (recorded demo); Re-ID (weak cross-view, see EVALUATION.md) |
| `store_nvidia/entrance_cam0638.mp4` | Supermarket doors and trolleys | Footfall (entry line) |
| `store_nvidia/aisles_cam0641.mp4` | Shelves and aisle | Live view, shelf dwell, cross-camera Re-ID (camera A) |
| `store_nvidia/floor_cam0647.mp4` | Shop floor near the tills | Cross-camera Re-ID (camera B) |
| `store_nvidia/checkout_cam0645.mp4` | Three checkout lanes | Queue length and wait time |
| `store_nvidia/backroom_cam0640.mp4` | Staff-only storage room | Restricted-area intrusion alert |
| `store_nvidia/overview_cam0635.mp4` | Wide view of the shop floor | Crowd density, heatmap |
| `store/queue-1.mp4` | Real checkout CCTV | Queue analytics on real footage |
| `store/in-out-traffic.mp4` | Real street entrance | Entry-line counting |
| `store/product-detection.mp4` | Hand-held shelf walk | Product detection |
| `store/fire-room.mp4`, `store/queue-2.mp4` | Real home camera, short queue | Extra fire / queue clips |
| `fire/yard_cctv_fire.avi` | Real fixed surveillance camera, small outdoor fire with smoke (FIRESENSE posVideo6, 26 s) | Live fire alarm; the fire model scores 0.58-0.90 on nearly every frame |

The recorded demo's fire scene uses `store/fire-room.mp4` instead: its first seconds have no flames, so when the
clip loops the alarm visibly clears. An indoor kitchen-fire clip from FIRESENSE (posVideo2) was tried and left out:
the fire model stays mostly below the 0.5 alarm threshold on it, so it would not raise an alarm.

The `real_store/` clips are real in-store CCTV from the UCF-Crime "Shoplifting" class (Sultani et al., CVPR 2018,
research use): 320x240, 30 fps, 0.5-1.4 min each, timestamps burned in. They were picked on a contact sheet for a
clear store view, and the person detector finds the shoppers on them (median confidence 0.66-0.91 on 20 sampled
frames per clip). `python eval/fetch_datasets.py ucf_store` reads just these 7 clips out of the 103 GB archive.

The `store_nvidia/` supermarket cameras are synthetic (Omniverse renders), which the report states. They are kept
for the store-scene evaluation (every shopper's identity is known) and as optional extra demo cameras.
