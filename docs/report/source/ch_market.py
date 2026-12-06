"""Chapter 3 (Existing Solutions).

Every product fact here was read on the vendor's or project's own page on 5 December 2026 (see the
reference list). Accuracy figures are vendor claims; where a page did not state something the table
says "not stated" (a dash); "no" is used only where the page itself says so.
"""

BLOCKS = [
    ("h1", "Existing Solutions", True, "market"),
    ("p", "Chapter 2 looked at published research. This chapter looks at what a shop can buy or download today, "
          "because a final year project that repeats an existing product has little value, and one that claims to "
          "beat products it has not examined has even less. We read the public product pages and documentation of "
          "the systems below on 5 December 2026 and checked them again on 6 December. We did not install or test any commercial product, so everything "
          "said about them is what the vendor states, and an accuracy figure quoted from a vendor is a claim "
          "and not a measurement. When a page did not mention a capability we write \"not stated\"; the vendor may "
          "still offer it."),
    ("p", "The systems fall into three groups: retail analytics products built around a sensor, video management "
          "and forensic search products, and open-source tools and developer platforms."),

    ("h2", "Retail Analytics Products"),
    ("p", "The best-known footfall products are built around the vendor's own ceiling sensor. RetailNext's Aurora "
          "is a single power-over-Ethernet device with stereo vision that analyses video on board and reports "
          "traffic, paths, dwell and engagement to a cloud platform; the vendor claims 95 to 99 % accuracy and "
          "states that no personally identifiable data is stored [@retailnext]. Sensormatic's ShopperTrak, a "
          "Johnson Controls product, counts traffic with overhead devices at entrances and claims up to 98 % "
          "accuracy [@shoppertrak]. V-Count's Nano AI is an overhead 3D stereo sensor that counts entries and "
          "exits, measures zones, dwell and heatmaps, estimates age band and gender on the device and claims up "
          "to 99 % accuracy at an indoor entrance line; its page states plainly that nobody is identified or "
          "re-identified [@vcount]. Xovis sells dual-lens 3D sensors with zone dwell time, queue waiting times "
          "and staff exclusion, and several sensors can be joined so that a visitor's path continues from one to "
          "the next [@xovis]. FootfallCam's 3D Pro2 counter is advertised with up to 99.9 % accuracy, and the "
          "company also offers to reuse a supermarket's existing cameras to measure queues and aisle "
          "performance [@footfallcam]."),
    ("p", "Two things stand out. First, the accuracy figures are high, but none of the pages we read describes "
          "the test method or data behind them (RetailNext mentions a manual audit at each installation without "
          "saying how it is done), and they describe counting by a sensor that looks down from above, in "
          "V-Count's case at an entrance line, which is a much easier problem than tracking people across a "
          "shop floor from a wall camera. "
          "Second, these products need new hardware over every door and area to be measured. Where sensors "
          "overlap, the vendors stitch one anonymous path across them; none of the pages describes "
          "recognising the same person again after a gap between cameras."),
    ("p", "Camera makers offer analytics inside the camera. AXIS Object Analytics runs on compatible Axis cameras "
          "at no extra cost and provides line crossing, crossline counting, time in area and occupancy in area "
          "[@axisoa]; the company's older store products, AXIS People Counter and AXIS Store Data Manager, have "
          "been discontinued. Dahua's retail solution lists people counting, heat maps, queue alerts and "
          "dwell-based reports [@dahua]. The Axis analytics run inside each camera, and only on Axis cameras; "
          "Dahua's page does not say which cameras its solution needs."),
    ("p", "A newer group works on the cameras a shop already has. Veesion detects theft gestures on existing "
          "CCTV and sends the clip to a phone, states that it analyses gestures and does not look at faces, "
          "and states that clips are encrypted in transit and at rest [@veesion]. Standard AI "
          "sells a shopper-analytics product that uses existing cameras, runs at the "
          "edge and states that it does not use facial recognition [@standardai]. Trax analyses shelf images "
          "for stock availability and pricing; its page describes no people analytics [@trax]. At the far end "
          "are checkout-free stores: Amazon's Just Walk Out combines specialised ceiling cameras with shelf "
          "weight sensors, gives each shopper a temporary code for one visit and states that it collects no "
          "biometrics [@jwo; @jwohow], and Zippin sells a checkout-free platform that it says is based on "
          "sensor fusion [@zippin]. Just Walk Out, at least, needs a store fitted out for it."),

    ("h2", "Video Management and Forensic Search"),
    ("p", "Video management systems record and replay camera feeds, and several add search. BriefCam is the "
          "closest commercial relative of two of our modules. It grew out of the video synopsis research at the "
          "Hebrew University of Jerusalem that we cite in Chapter 2 [@ravacha; @pritch], was acquired by Canon in "
          "2018 [@briefcampr] and is now sold as Milestone BriefCam. It works with existing cameras and offers video synopsis, "
          "search by attributes and appearance similarity across cameras, optional face recognition, people "
          "counting and heatmaps [@briefcam]. Milestone XProtect is an open-platform video management system "
          "that can run on premises; its feature list includes evidence lock, media database encryption with "
          "digital signing and tracking of user and administrator activity, and its analytics come from partner "
          "applications [@xprotect]. Avigilon Appearance Search, from Motorola Solutions, finds a person across "
          "cameras from a physical description such as clothing colour, hair colour, gender and age group [@avigilon]."),
    ("p", "Cloud camera vendors bundle hardware, storage and search. Verkada sells its own cameras with people "
          "analytics, face search and line-crossing alerts, encrypts video at rest and in transit, and is the "
          "only vendor we read that publishes list prices: 799 US dollars for one indoor dome camera, with a "
          "licence needed on top, and 599 dollars per device per year for an optional mobile data licence "
          "[@verkada; @verkadaprice]. Eagle Eye Networks works with existing ONVIF cameras, offers "
          "natural-language search and lists face matching [@eagleeye]. Rhombus offers occupancy insights and "
          "heat maps, lists face recognition, and presents smoke detection as a job for its environmental "
          "sensors, not for video [@rhombus]. We could not open the product pages of Hikvision and Genetec, so "
          "they are not compared here."),

    ("h2", "Open-Source Tools and Developer Platforms"),
    ("p", "Most of what OmniTrack AI is built from is open source, so the fair question is how far the open "
          "tools go by themselves. Ultralytics, whose detector we use, ships ready-made \"solutions\" for object "
          "counting, heatmaps and queue management. Its queue solution reports how many tracked people are in "
          "a drawn region on every frame; that is a queue length, and although the guide mentions wait times "
          "it describes no way of measuring them. Each solution takes one video source "
          "[@ulsolutions; @ulqueue]. Roboflow's Supervision library provides line zones, polygon zones, "
          "heatmap and blur annotators under the MIT licence [@supervision]. BoxMOT collects trackers such as "
          "BoT-SORT, StrongSORT and ByteTrack with Re-ID models for association, and its examples use a single "
          "video source [@boxmot]; torchreid, which we use, is a research library of Re-ID models "
          "[@torchreidrepo]. These are building blocks; none of their pages describes an application with user "
          "accounts, stored evidence or more than one camera."),
    ("p", "Frigate is a self-hosted recorder with local object detection, a zone editor, a review workflow and "
          "local face recognition [@frigate]; ZoneMinder is an open-source CCTV application "
          "[@zoneminder]. Both are recorders: their pages describe no counting, dwell or cross-camera "
          "tracking."),
    ("p", "The nearest publicly documented system to ours is NVIDIA's multi-camera tracking reference workflow, part of its "
          "Metropolis platform [@metropolis; @nvmtmc]. It tracks people across cameras and counts unique people "
          "by clustering Re-ID embeddings together with location and time, which is appearance-based like our "
          "approach. It needs a camera calibration file, which its documentation calls time-consuming to make, "
          "and it runs on a stack of Kafka, Elasticsearch, Logstash, Kibana, Triton and several microservices "
          "on NVIDIA GPUs; the page we read does not state its licence. The underlying DeepStream toolkit is built on GStreamer; its trackers can use "
          "Re-ID features within a stream, and its documentation notes that an object which leaves the frame "
          "for too long gets a new ID when it returns [@deepstream; @nvtracker]. Intel's DL Streamer is the "
          "equivalent for Intel hardware [@dlstreamer]. We could not run NVIDIA's trackers for a direct "
          "comparison because they run inside Linux or Jetson GStreamer pipelines and our GPU machine runs "
          "Windows; we did use the synthetic store scene from NVIDIA's dataset to test our own pipeline "
          "({sec:reideval})."),

    ("h2", "Feature Comparison"),
    ("p", "Table {tab:matrix} compares a representative system from each group with OmniTrack AI, capability by "
          "capability. \"Yes\" means the vendor's page states the capability; \"Part\" means it is stated with a "
          "limit that the cell gives; a dash means the pages we read did not state it. The OmniTrack column "
          "says what is implemented, and Chapter 7 says how well each part works, which for some rows is not "
          "well."),
    ("table", "matrix", "Capabilities of existing systems and OmniTrack AI. Sources: the vendor and project pages cited in this chapter, read on 5 and 6 December 2026; a dash means not stated on those pages.",
     ["Capability", "Sensor products (RetailNext, V-Count, Xovis)", "BriefCam", "NVIDIA multi-camera workflow", "Ultralytics solutions, Supervision", "OmniTrack AI"],
     [
         ["Works on existing CCTV", "No, own sensors", "Yes", "Yes, RTSP cameras", "Yes", "Yes"],
         ["Self-hosted, open code", "- (RetailNext: cloud platform)", "-", "Self-hosted; licence not stated", "Yes", "Yes"],
         ["People counting", "Yes", "Yes", "Unique people", "Yes", "Yes"],
         ["Dwell, zones, heatmap", "Yes", "Yes", "-", "Yes", "Yes"],
         ["Queue wait and service time", "Part (Xovis: waiting times)", "-", "-", "Queue length only", "Yes, not validated"],
         ["Same person across cameras", "Part: stitched paths under overlapping sensors", "Yes, appearance; faces optional", "Yes, needs calibration", "-", "Yes, by appearance; fragments"],
         ["Fire and smoke from video", "-", "-", "-", "-", "Yes, per feed"],
         ["Age, gender, emotion", "Age and gender (V-Count, Xovis)", "Attributes", "-", "-", "Optional, measured per group"],
         ["Video synopsis", "-", "Yes", "-", "-", "Yes, 4.38x measured"],
         ["Encrypted alert evidence", "-", "-", "-", "-", "Yes"],
         ["Tamper-evident audit log", "-", "-", "-", "-", "Yes"],
         ["Published test method", "-; claims of 95-99 %", "-", "Sample videos with a known count", "Model benchmarks (Ultralytics)", "Yes, scripts and data"],
     ], [1.3, 1.25, 0.85, 0.95, 0.95, 0.9], 8.5),

    ("h2", "Gaps and Positioning"),
    ("p", "From this review we draw five cautious observations. They describe the pages we read, and a product "
          "may do more than its page says."),
    ("bullets", [
        "<b>Hardware.</b> The dedicated counting products need the vendor's sensors. Products that reuse existing cameras each cover a narrower task: theft gestures, shopper counts, or forensic search.",
        "<b>Identity across cameras without faces.</b> Sensor vendors join anonymous paths only where sensors overlap, and one states that it does not re-identify. Appearance search across cameras exists in forensic products, which also offer face matching. The NVIDIA reference workflow does appearance Re-ID but needs calibrated cameras and a multi-service stack.",
        "<b>Open tools are parts.</b> Counting, zones, heatmaps, trackers and Re-ID models are all available for a single video. We found no open project that joins them into a multi-camera analytics application with alerts and evidence.",
        "<b>Integrity.</b> Cloud vendors state that video is encrypted, and Milestone lists encryption and signing. None of the pages describes a hash-chained audit log that an administrator cannot quietly edit.",
        "<b>Accuracy claims.</b> Figures such as \"up to 99 %\" are given without a dataset or protocol, so they cannot be checked or compared with ours.",
    ]),
    ("p", "OmniTrack AI is our attempt at the middle ground: one self-hosted application on a single PC that "
          "works on ordinary CCTV, links people across cameras by appearance and not by face, and treats the "
          "integrity of its numbers and its logs as a requirement. It does not compete with the commercial "
          "products on polish, scale or support, and its counting from a wall camera will not match a stereo "
          "sensor over a door. Its contribution is narrower: the glue between the open parts, and a measured, "
          "repeatable account of how well each part works, including the parts that fail. One licensing point "
          "limits reuse: the Ultralytics detector and tracker code we depend on is released under AGPL-3.0, with "
          "a paid licence for closed commercial use [@ullicense], so a shop could not ship our system as a closed "
          "product without that licence or a different detector."),
]
