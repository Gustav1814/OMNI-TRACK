"""Chapter 1 (Introduction)."""

BLOCKS = [
    ("h1", "Introduction", True, "intro"),
    ("p", "Most supermarkets and clothing shops already have several closed-circuit television (CCTV) "
          "cameras. They are bought for security, and in practice somebody looks at the recordings only "
          "after a theft or a complaint. The same footage holds information a store manager would like to "
          "have every day: how many people came in, where they stopped, how long they waited at the till, "
          "and whether anything dangerous is happening on the floor."),
    ("p", "OmniTrack AI is our attempt to get that information out of ordinary cameras. It takes camera "
          "streams, or recorded clips played as live feeds, finds and follows the people in them, links "
          "the same person across cameras without face recognition, and turns those tracks into store "
          "analytics, alerts and evidence. Because the system handles video of real people, and because "
          "the project also has to meet the requirements of the BS Cyber Security programme, a second goal from the start was that its data can be "
          "trusted: weak secrets stop the server from starting, alert evidence is encrypted, and "
          "administrative actions go into a tamper-evident audit chain."),

    ("h2", "Background and Motivation"),
    ("p", "Cameras are everywhere, and almost nobody watches them. A 2019 forecast by the analyst firm IHS Markit "
          "estimated about 770 million installed surveillance cameras and expected the number to pass one "
          "billion by 2021 [@ihs]. No shop can pay people to watch that much video, which is why software "
          "that watches it has become a market of its own: one market research firm puts video analytics "
          "at 13.45 billion US dollars in 2026 and expects 33.61 billion by 2031 [@mnm]. Such forecasts "
          "differ a great deal between publishers, so we read the figure only as a sign that the demand is "
          "real."),
    ("p", "Retailers have a direct reason to care. The National Retail Federation (NRF) reports that "
          "shrink, the retail term for lost stock, cost retailers in the United States 112.1 billion dollars "
          "in 2022, an average shrink rate of 1.6 % of sales, and that theft by staff and outsiders made up "
          "about 65 % of it [@nrfshrink]. In a later NRF survey "
          "the retailers who answered reported on average 93 % more shoplifting incidents per year in 2023 "
          "than in 2019 [@nrftheft]. These are survey averages from the retailers who took part, not "
          "national counts, but they explain the direction of spending: in a survey of 200 executives at "
          "large US retailers, about three in five said they already use artificial intelligence for loss "
          "prevention [@retaildive]. We found no comparable published figures for Pakistan."),
    ("p", "Loss is only half of the story. The questions a shop manager asks on a normal day are about "
          "service: when is the store full, which shelf do people stop at, how long is the queue at the "
          "tills at six in the evening. Large chains answer them with dedicated counting sensors over "
          "every door and with cloud services that are priced per camera per year (Chapter 3). A single "
          "shop with eight ordinary cameras and one computer in the back office has, as far as we could "
          "find, no simple option that it can run itself. That is the setting we built for."),

    ("h2", "Problem Statement"),
    ("p", "A person detector alone gives flickering boxes and double counts. A tracker fixes that within "
          "one camera, but the shopper still becomes a new person on every camera they walk into. Store "
          "cameras are mounted high, have low resolution and often overlap, so linking people by "
          "appearance is error-prone, and one wrong merge corrupts every number built on it. Analytics "
          "shown to a manager must also be honest: a dashboard that fills empty charts with plausible "
          "values cannot be told apart from one that shows real data."),
    ("p", "Our problem was therefore to build a multi-camera system that produces analytics only from "
          "measured person tracks, keeps one identity per person across cameras where the evidence "
          "supports it, raises alerts with evidence, protects its data and its audit trail against "
          "tampering, and then to measure each part on public datasets with ground truth."),

    ("h2", "Aims and Objectives"),
    ("p", "The aim in our FYP-I proposal was a secure, AI-driven multi-camera retail analytics platform "
          "with cryptographic data integrity. Its objectives, which we kept for FYP-II, were:"),
    ("bullets", [
        "real-time person detection and multi-object tracking with YOLO and ByteTrack;",
        "global re-identification (Re-ID) with torchreid across camera feeds;",
        "a video synopsis engine for long footage;",
        "vector search on pgvector with retrieval in under 100 ms;",
        "shelf engagement, crowd density and checkout analytics (queue, service time, throughput);",
        "fire and smoke detection with a custom-trained YOLO model;",
        "facial emotion recognition;",
        "a security pipeline with SHA-256 hashing for the audit trail and AES-256 encryption, and adversarial testing of the detector with the Adversarial Robustness Toolbox (ART);",
        "a React dashboard for all modules and the audit log.",
    ]),
    ("p", "The proposal also fixed eleven success criteria, ten of them with a numeric target, for "
          "example a detection mean average precision above 85 % or a search time under 100 ms. Chapter 4 lists them "
          "and Chapter 7 reports what we measured for each one, including the targets we missed and the "
          "one criterion we could not measure. In the implementation the plain SHA-256 chain of the "
          "proposal became a keyed one (HMAC-SHA-256), because an unkeyed chain can be recomputed by "
          "anyone who can edit the table."),

    ("h2", "Scope"),
    ("p", "The system works on people and zones only. We have no product catalogue and no sales data, so "
          "the proposal's \"top-selling products\" became \"most-engaged zones\", ranked by how many "
          "shoppers stop in a zone and for how long. A virtual-cart module from an earlier prototype is "
          "no longer shown in the interface because its cart events were simulated. Face recognition, "
          "watch lists, weapon detection and fall detection are out of scope. All footage comes from "
          "public datasets, one of which is a synthetic store, and from public CCTV clips played from "
          "files; we did not record in a real shop, and we explain in "
          "Chapter 8 what that means for our results."),

    ("h2", "From FYP-I to FYP-II"),
    ("p", "At the end of FYP-I our prototype showed boxes and charts on every page. When we checked it "
          "against the success criteria in November 2026, many of those numbers turned out not to be real. "
          "Analytics routes returned random values when they had no data. The emotion module labelled "
          "every face \"neutral\". Boxes from several models were merged into one person stream, so "
          "product and fire boxes were counted as people. The Re-ID model used ImageNet weights, which "
          "cannot tell people apart. Worst of all, an error in the frame loop was caught and logged on "
          "every frame, so every frame was silently discarded while the page kept showing the last "
          "result."),
    ("p", "None of this was visible in a demo, and that was the uncomfortable lesson. A dashboard that "
          "always shows something looks finished. We wrote the findings into a remediation plan with seven "
          "phases: stabilise the code, rebuild detection and tracking, do Re-ID properly, rebuild the "
          "analytics on track events, evaluate against the proposal's criteria, make the security claims "
          "true, and finally tests, demo and report. We then rebuilt the core around one rule: <b>no fake "
          "data</b>. A module without a measurement returns \"no_data\" and the page shows an empty state. "
          "Mock AI is disabled, and a missing model disables only its own feature."),

    ("h2", "Contributions"),
    ("p", "None of the models we use is our invention. What this project adds is the following."),
    ("bullets", [
        "<b>An integrated system.</b> One self-hosted application that joins detection, tracking, cross-camera Re-ID, zone analytics, alerts with encrypted evidence, video synopsis and search, and runs four 720p cameras on a single consumer GPU.",
        "<b>A cautious identity decision.</b> Global IDs are assigned by Hungarian matching under camera topology rules, with crop quality filters and a per-camera threshold that calibrates itself from people who are visible together, so that it adapts to new footage without labels (Chapters 5 and 6).",
        "<b>A Re-ID model adapted to shop CCTV.</b> OSNet-AIN fine-tuned on Market-1501 plus CAVIAR crops, with the demo sequences held out, and adopted only after it passed a rule we fixed before training.",
        "<b>Integrity as a requirement.</b> A keyed, hash-chained audit log with a signed anchor, encrypted evidence bound to its file name, and a route policy that is proved by a test over the live route table.",
        "<b>A repeatable evaluation.</b> One script per success criterion with frozen samples and recorded provenance. The measured results in Chapter 7 come from result files that these scripts regenerate, and the criteria we missed are reported as missed.",
    ]),

    ("h2", "Report Organisation"),
    ("p", "Chapter 2 reviews the research literature behind each module, with the published results we "
          "later compare ourselves against. Chapter 3 surveys the commercial and open-source systems a "
          "shop could use today. Chapter 4 gives the requirements and Chapter 5 the design. Chapter 6 "
          "describes the implementation and walks through the most important pieces of code. Chapter 7 "
          "reports testing and measured results for every success criterion. Chapter 8 discusses those "
          "results against published work and existing products, together with the limits and the ethical "
          "side of the system, and Chapter 9 concludes. The appendices hold the API reference, the "
          "configuration reference, the database schema, the test catalogue, a user manual, installation "
          "steps and the provenance of each evaluation result."),
]
