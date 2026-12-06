"""Report text: metadata, abstract, references. Chapters are in ch_*.py.

Every number in the chapters comes from docs/EVALUATION.md or eval/results/*.json
(the figures from docs/report/FIGURES.md, which is generated from those files).
"""
from ch_intro import BLOCKS as CH1
from ch_lit import BLOCKS as CH2
from ch_market import BLOCKS as CH3
from ch_req import BLOCKS as CH4
from ch_design import BLOCKS as CH5
from ch_impl import BLOCKS as CH6
from ch_eval import BLOCKS as CH7
from ch_discuss import BLOCKS as CH8_9
from ch_appx import BLOCKS as APPX
import refs_extra

TITLE = ("OMNITRACK AI: A SECURE AI-DRIVEN SUITE FOR MULTI-CAMERA RETAIL ANALYTICS AND BEHAVIORAL INTEGRITY")
SUPERVISOR = "Dr. Shahbaz Siddiqui"
TEAM = [("Zeerak Shahzad", "22K-4692"), ("Asad Arif", "22K-5147"), ("Hassaan Akhtar", "22K-4562")]
DEGREE_LINE = ("Submitted in partial fulfillment of the requirements for the degrees of Bachelor of Science in "
               "Computer Science and Bachelor of Science in Cyber Security.")
MONTH_YEAR = "December 2026"
SUBMISSION_DATE = "December ___, 2026"

ABSTRACT = [
    "Most shops record their floor with several CCTV cameras, but the footage is watched only after "
    "something goes wrong. OmniTrack AI is our attempt to turn those feeds into numbers a store manager can act on, "
    "while keeping the data trustworthy. The system detects people with a YOLO11 detector, follows them on each "
    "camera with ByteTrack, and links the same person across cameras with an OSNet-AIN re-identification model that "
    "we fine-tuned on Market-1501 and CAVIAR shopping-centre crops. Global identities are assigned by Hungarian "
    "matching under camera topology rules and a per-camera threshold that calibrates itself from people who are "
    "visible together. Analytics are computed only from confirmed tracks inside zones drawn by the operator: "
    "occupancy, shelf dwell, queue wait and service time, entry-line counts, restricted-area intrusions and fire or "
    "smoke alarms with encrypted evidence clips. A FastAPI backend stores embeddings in PostgreSQL with pgvector, "
    "keeps an HMAC-SHA256 tamper-evident audit log, encrypts alert evidence with AES-256-GCM, and serves a React "
    "dashboard. One rule runs through the whole project: when there is no data, the interface says so instead of "
    "showing an estimate.",
    "We measured every success criterion from our proposal with scripts that freeze their datasets and record the "
    "hardware and model used. On an RTX 3060 Ti PC, person detection reaches an AP@0.5 of 0.8734 on CAVIAR, "
    "the stock Re-ID model reaches Rank-1 0.7007 on Market-1501, a top-10 search over 100,000 embeddings takes 4.06 ms at the 95th "
    "percentile, and the slowest of four 720p cameras runs at 20.6 frames per second. The audit chain detected all "
    "700 tampering attempts. Four criteria were missed and we report them as measured: crowd-level accuracy (0.144), "
    "emotion accuracy (0.5599), synopsis compression (4.38x) and the fire false-positive rate (0.060). Checkout "
    "queue accuracy was not measured because we have no annotated checkout clips.",
]
KEYWORDS = ("retail video analytics, person re-identification, multi-object tracking, pgvector, "
            "tamper-evident audit log, CCTV")

REFS = {
    "redmon2016": 'J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, "You only look once: Unified, real-time object detection," in <i>Proc. IEEE Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2016, pp. 779–788.',
    "ultralytics": 'G. Jocher and J. Qiu, "Ultralytics YOLO11," version 11.0.0, 2024. [Online]. Available: https://github.com/ultralytics/ultralytics',
    "coco": 'T.-Y. Lin, M. Maire, S. Belongie, J. Hays, P. Perona, D. Ramanan, P. Dollár, and C. L. Zitnick, "Microsoft COCO: Common objects in context," in <i>Proc. European Conf. Computer Vision (ECCV)</i>, 2014, pp. 740–755.',
    "sort": 'A. Bewley, Z. Ge, L. Ott, F. Ramos, and B. Upcroft, "Simple online and realtime tracking," in <i>Proc. IEEE Int. Conf. Image Processing (ICIP)</i>, 2016, pp. 3464–3468.',
    "deepsort": 'N. Wojke, A. Bewley, and D. Paulus, "Simple online and realtime tracking with a deep association metric," in <i>Proc. IEEE Int. Conf. Image Processing (ICIP)</i>, 2017, pp. 3645–3649.',
    "bytetrack": 'Y. Zhang, P. Sun, Y. Jiang, D. Yu, F. Weng, Z. Yuan, P. Luo, W. Liu, and X. Wang, "ByteTrack: Multi-object tracking by associating every detection box," in <i>Proc. European Conf. Computer Vision (ECCV)</i>, 2022, pp. 1–21.',
    "botsort": 'N. Aharon, R. Orfaig, and B.-Z. Bobrovsky, "BoT-SORT: Robust associations multi-pedestrian tracking," arXiv:2206.14651, 2022.',
    "clear": 'K. Bernardin and R. Stiefelhagen, "Evaluating multiple object tracking performance: The CLEAR MOT metrics," <i>EURASIP J. Image and Video Processing</i>, vol. 2008, Art. no. 246309, 2008.',
    "idf1": 'E. Ristani, F. Solera, R. Zou, R. Cucchiara, and C. Tomasi, "Performance measures and a data set for multi-target, multi-camera tracking," in <i>Proc. ECCV Workshops</i>, 2016, pp. 17–35.',
    "hota": 'J. Luiten, A. Ošep, P. Dendorfer, P. Torr, A. Geiger, L. Leal-Taixé, and B. Leibe, "HOTA: A higher order metric for evaluating multi-object tracking," <i>Int. J. Computer Vision</i>, vol. 129, no. 2, pp. 548–578, 2021.',
    "trackeval": 'J. Luiten and A. Hoffhues, "TrackEval," 2020. [Online]. Available: https://github.com/JonathonLuiten/TrackEval',
    "market": 'L. Zheng, L. Shen, L. Tian, S. Wang, J. Wang, and Q. Tian, "Scalable person re-identification: A benchmark," in <i>Proc. IEEE Int. Conf. Computer Vision (ICCV)</i>, 2015, pp. 1116–1124.',
    "msmt": 'L. Wei, S. Zhang, W. Gao, and Q. Tian, "Person transfer GAN to bridge domain gap for person re-identification," in <i>Proc. IEEE/CVF Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2018, pp. 79–88.',
    "osnet": 'K. Zhou, Y. Yang, A. Cavallaro, and T. Xiang, "Omni-scale feature learning for person re-identification," in <i>Proc. IEEE/CVF Int. Conf. Computer Vision (ICCV)</i>, 2019, pp. 3701–3711.',
    "osnetain": 'K. Zhou, Y. Yang, A. Cavallaro, and T. Xiang, "Learning generalisable omni-scale representations for person re-identification," <i>IEEE Trans. Pattern Analysis and Machine Intelligence</i>, vol. 44, no. 9, pp. 5056–5069, 2022.',
    "torchreid": 'K. Zhou and T. Xiang, "Torchreid: A library for deep learning person re-identification in PyTorch," arXiv:1910.10093, 2019.',
    "bot": 'H. Luo, Y. Gu, X. Liao, S. Lai, and W. Jiang, "Bag of tricks and a strong baseline for deep person re-identification," in <i>Proc. IEEE/CVF Conf. Computer Vision and Pattern Recognition Workshops (CVPRW)</i>, 2019, pp. 1487–1495.',
    "triplet": 'A. Hermans, L. Beyer, and B. Leibe, "In defense of the triplet loss for person re-identification," arXiv:1703.07737, 2017.',
    "labelsmooth": 'C. Szegedy, V. Vanhoucke, S. Ioffe, J. Shlens, and Z. Wojna, "Rethinking the inception architecture for computer vision," in <i>Proc. IEEE Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2016, pp. 2818–2826.',
    "kuhn": 'H. W. Kuhn, "The Hungarian method for the assignment problem," <i>Naval Research Logistics Quarterly</i>, vol. 2, no. 1–2, pp. 83–97, 1955.',
    "epfl": 'F. Fleuret, J. Berclaz, R. Lengagne, and P. Fua, "Multicamera people tracking with a probabilistic occupancy map," <i>IEEE Trans. Pattern Analysis and Machine Intelligence</i>, vol. 30, no. 2, pp. 267–282, 2008.',
    "nvidia": 'NVIDIA, "Physical AI Smart Spaces dataset (nvidia/PhysicalAI-SmartSpaces)," Hugging Face. [Online]. Available: https://huggingface.co/datasets/nvidia/PhysicalAI-SmartSpaces (accessed Nov. 2026).',
    "caviar": 'EC Funded CAVIAR project/IST 2001 37540, "CAVIAR test case scenarios." [Online]. Available: https://homepages.inf.ed.ac.uk/rbf/CAVIAR/ (accessed Nov. 2026).',
    "faiss": 'J. Johnson, M. Douze, and H. Jégou, "Billion-scale similarity search with GPUs," <i>IEEE Trans. Big Data</i>, vol. 7, no. 3, pp. 535–547, 2021.',
    "hnsw": 'Y. A. Malkov and D. A. Yashunin, "Efficient and robust approximate nearest neighbor search using hierarchical navigable small world graphs," <i>IEEE Trans. Pattern Analysis and Machine Intelligence</i>, vol. 42, no. 4, pp. 824–836, 2020.',
    "pgvector": 'A. Kane, "pgvector: Open-source vector similarity search for Postgres." [Online]. Available: https://github.com/pgvector/pgvector',
    "mall": 'K. Chen, C. C. Loy, S. Gong, and T. Xiang, "Feature mining for localised crowd counting," in <i>Proc. British Machine Vision Conf. (BMVC)</i>, 2012, pp. 21.1–21.11.',
    "mcnn": 'Y. Zhang, D. Zhou, S. Chen, S. Gao, and Y. Ma, "Single-image crowd counting via multi-column convolutional neural network," in <i>Proc. IEEE Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2016, pp. 589–597.',
    "csrnet": 'Y. Li, X. Zhang, and D. Chen, "CSRNet: Dilated convolutional neural networks for understanding the highly congested scenes," in <i>Proc. IEEE/CVF Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2018, pp. 1091–1100.',
    "fer2013": 'I. J. Goodfellow et al., "Challenges in representation learning: A report on three machine learning contests," in <i>Proc. Int. Conf. Neural Information Processing (ICONIP)</i>, 2013, pp. 117–124.',
    "affectnet": 'A. Mollahosseini, B. Hasani, and M. H. Mahoor, "AffectNet: A database for facial expression, valence, and arousal computing in the wild," <i>IEEE Trans. Affective Computing</i>, vol. 10, no. 1, pp. 18–31, 2019.',
    "hsemotion": 'A. V. Savchenko, "Facial expression and attributes recognition based on multi-task learning of lightweight neural networks," in <i>Proc. IEEE 19th Int. Symp. Intelligent Systems and Informatics (SISY)</i>, 2021, pp. 119–124.',
    "fairface": 'K. Kärkkäinen and J. Joo, "FairFace: Face attribute dataset for balanced race, gender, and age for bias measurement and mitigation," in <i>Proc. IEEE/CVF Winter Conf. Applications of Computer Vision (WACV)</i>, 2021, pp. 1547–1557.',
    "dfire": 'P. V. A. B. de Venâncio, A. C. Lisboa, and A. V. Barbosa, "An automatic fire detection system based on deep convolutional neural networks for low-power, resource-constrained devices," <i>Neural Computing and Applications</i>, vol. 34, no. 18, pp. 15349–15368, 2022, doi: 10.1007/s00521-022-07467-z.',
    "muhammad": 'K. Muhammad, J. Ahmad, I. Mehmood, S. Rho, and S. W. Baik, "Convolutional neural networks based fire detection in surveillance videos," <i>IEEE Access</i>, vol. 6, pp. 18174–18183, 2018.',
    "firesense": 'N. Grammalidis, K. Dimitropoulos, and E. Cetin, "FIRESENSE database of videos for flame and smoke detection," Zenodo, 2017, doi: 10.5281/zenodo.836749.',
    "sku110k": 'E. Goldman, R. Herzig, A. Eisenschtat, J. Goldberger, and T. Hassner, "Precise detection in densely packed scenes," in <i>Proc. IEEE/CVF Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2019, pp. 5222–5231.',
    "ravacha": 'A. Rav-Acha, Y. Pritch, and S. Peleg, "Making a long video short: Dynamic video synopsis," in <i>Proc. IEEE Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2006, vol. 1, pp. 435–441.',
    "pritch": 'Y. Pritch, A. Rav-Acha, and S. Peleg, "Nonchronological video synopsis and indexing," <i>IEEE Trans. Pattern Analysis and Machine Intelligence</i>, vol. 30, no. 11, pp. 1971–1984, 2008.',
    "mog2": 'Z. Zivkovic, "Improved adaptive Gaussian mixture model for background subtraction," in <i>Proc. 17th Int. Conf. Pattern Recognition (ICPR)</i>, 2004, vol. 2, pp. 28–31.',
    "ucfcrime": 'W. Sultani, C. Chen, and M. Shah, "Real-world anomaly detection in surveillance videos," in <i>Proc. IEEE/CVF Conf. Computer Vision and Pattern Recognition (CVPR)</i>, 2018, pp. 6479–6488.',
    "schneier": 'B. Schneier and J. Kelsey, "Secure audit logs to support computer forensics," <i>ACM Trans. Information and System Security</i>, vol. 2, no. 2, pp. 159–176, 1999.',
    "hmac": 'H. Krawczyk, M. Bellare, and R. Canetti, "HMAC: Keyed-hashing for message authentication," RFC 2104, IETF, Feb. 1997.',
    "gcm": 'M. Dworkin, "Recommendation for block cipher modes of operation: Galois/Counter Mode (GCM) and GMAC," NIST Special Publication 800-38D, Nov. 2007.',
    "hkdf": 'H. Krawczyk and P. Eronen, "HMAC-based extract-and-expand key derivation function (HKDF)," RFC 5869, IETF, May 2010.',
    "jwt": 'M. Jones, J. Bradley, and N. Sakimura, "JSON Web Token (JWT)," RFC 7519, IETF, May 2015.',
    "bcrypt": 'N. Provos and D. Mazières, "A future-adaptable password scheme," in <i>Proc. USENIX Annual Technical Conf., FREENIX Track</i>, 1999, pp. 81–92.',
    "fgsm": 'I. J. Goodfellow, J. Shlens, and C. Szegedy, "Explaining and harnessing adversarial examples," in <i>Proc. Int. Conf. Learning Representations (ICLR)</i>, 2015.',
    "pgd": 'A. Madry, A. Makelov, L. Schmidt, D. Tsipras, and A. Vladu, "Towards deep learning models resistant to adversarial attacks," in <i>Proc. Int. Conf. Learning Representations (ICLR)</i>, 2018.',
    "art": 'M.-I. Nicolae et al., "Adversarial Robustness Toolbox v1.0.0," arXiv:1807.01069, 2018.',
    "fastapi": 'S. Ramírez, "FastAPI." [Online]. Available: https://github.com/fastapi/fastapi',
    "pytorch": 'A. Paszke et al., "PyTorch: An imperative style, high-performance deep learning library," in <i>Advances in Neural Information Processing Systems (NeurIPS)</i>, vol. 32, 2019, pp. 8024–8035.',
    "opencv": 'G. Bradski, "The OpenCV library," <i>Dr. Dobb\'s Journal of Software Tools</i>, 2000.',
    "gdpr": '"Regulation (EU) 2016/679 of the European Parliament and of the Council (General Data Protection Regulation)," <i>Official Journal of the European Union</i>, L 119, 2016.',
}

REFS.update(refs_extra.REFS)
ABBREVIATIONS = refs_extra.ABBREVIATIONS

BLOCKS = CH1 + CH2 + CH3 + CH4 + CH5 + CH6 + CH7 + CH8_9 + [("refs",)] + APPX
