"""Draw the report's own diagrams (architecture, pipeline, Re-ID flow, ER, audit chain).

Usage: python diagrams.py <out_dir>
Black/grey boxes with one accent colour, 300 dpi PNG.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ACCENT = "#C8670A"
ACCENT_FILL = "#FBEBD9"
DARK = "#222222"
GREY = "#666666"
LIGHT = "#F2F2F2"
MID = "#DADADA"
plt.rcParams["font.family"] = "Arial"
plt.rcParams["font.size"] = 9


def box(ax, x, y, w, h, title, lines=(), fill=LIGHT, edge=DARK, accent=False, tsize=9.5, lsize=7.8, lw=1.0,
        align="center", round_=0.02):
    if accent:
        fill, edge = ACCENT_FILL, ACCENT
    p = FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={round_}", fc=fill, ec=edge, lw=lw)
    ax.add_patch(p)
    if lines:
        # title and body are offset from the box top in points, so spacing does not depend on axis scaling
        n = len(lines)
        body_pt = n * lsize * 1.35
        total_pt = tsize * 1.25 + 4 + body_pt
        fig = ax.figure
        h_pt = h / (ax.get_ylim()[1] - ax.get_ylim()[0]) * fig.get_figheight() * 72
        top_pad = max(4.0, (h_pt - total_pt) / 2)
        ax.annotate(title, (x + w / 2, y + h), xytext=(0, -top_pad), textcoords="offset points", ha="center",
                    va="top", fontsize=tsize, fontweight="bold", color=DARK)
        tx = x + w / 2 if align == "center" else x + 0.018
        ax.annotate("\n".join(lines), (tx, y + h), xytext=(0, -top_pad - tsize * 1.25 - 4), textcoords="offset points",
                    ha=align, va="top", fontsize=lsize, color=DARK, linespacing=1.35)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=tsize, fontweight="bold", color=DARK)
    return (x, y, w, h)


def arrow(ax, p, q, color=DARK, lw=1.1, style="-|>", ls="-", text=None, tpos=0.5, toff=(0, 0.015), tsize=7.2,
          rad=0.0):
    a = FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=10, color=color, lw=lw, linestyle=ls,
                        connectionstyle=f"arc3,rad={rad}", shrinkA=1, shrinkB=1)
    ax.add_patch(a)
    if text:
        mx = p[0] + (q[0] - p[0]) * tpos + toff[0]
        my = p[1] + (q[1] - p[1]) * tpos + toff[1]
        ax.text(mx, my, text, ha="center", va="bottom", fontsize=tsize, color=GREY,
                bbox=dict(fc="white", ec="none", pad=0.6))


def canvas(w_in, h_in, xlim=1.0, ylim=1.0):
    fig = plt.figure(figsize=(w_in, h_in))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, xlim)
    ax.set_ylim(0, ylim)
    ax.axis("off")
    return fig, ax


def save(fig, out, name):
    fig.savefig(out / name, dpi=300, facecolor="white")
    plt.close(fig)


# ─────────────────────────────────────────────────────────────────────────────
def architecture(out):
    fig, ax = canvas(7.2, 7.6, 1.0, 1.06)
    # Frontend
    box(ax, 0.04, 0.89, 0.92, 0.15, "Browser: React + Vite single-page dashboard",
        ["Overview  |  Live feeds  |  Incidents (alerts, evidence, fire)  |  Floor (heatmap, footfall, rush hours, queues, shelves)",
         "Shoppers (mood, audience)  |  Journeys (Re-ID)  |  Highlights (synopsis)  |  Cameras & zones  |  System (security, activity log, account)"],
        lsize=7.4)
    arrow(ax, (0.30, 0.89), (0.30, 0.835), text="REST /api/* (JWT)", tpos=0.5, toff=(0.0, -0.01))
    arrow(ax, (0.55, 0.89), (0.55, 0.835), text="WebSocket /ws/*", toff=(0.0, -0.01))
    arrow(ax, (0.78, 0.835), (0.78, 0.89), text="MJPEG live stream", toff=(0.0, -0.01))

    # Backend frame
    p = FancyBboxPatch((0.02, 0.255), 0.96, 0.575, boxstyle="round,pad=0,rounding_size=0.02", fc="white", ec=DARK, lw=1.3)
    ax.add_patch(p)
    ax.text(0.5, 0.815, "FastAPI backend (Python 3.12, async SQLAlchemy, Alembic)", ha="center", va="top",
            fontsize=10, fontweight="bold")
    box(ax, 0.04, 0.705, 0.92, 0.085, "Middleware and route policy",
        ["Tracing  |  security headers (CSP, nosniff, no-store)  |  per-IP rate limit  |  deny-by-default role policy (writes need admin)"],
        lsize=7.4)
    box(ax, 0.04, 0.585, 0.92, 0.105, "Routers (/api/...)",
        ["auth  cameras  detection  reid  zones  zone analytics (shelf, crowd, checkout, fire, emotion, vibe, demographics)",
         "alerts  evidence  export  footage  synopsis  security + audit  setup  evaluation  pipeline health"], lsize=7.4)
    box(ax, 0.04, 0.275, 0.44, 0.295, "Processing pipeline (per camera)",
        ["stream manager: newest frame only",
         "inference workers (own CUDA streams):",
         "  detect  |  embed  |  specialists",
         "YOLO11m person detector -> ByteTrack",
         "OSNet-AIN Re-ID -> Track Coordinator",
         "zone analytics engine (foot points)",
         "fire / emotion / product: selected feeds",
         "evidence recorder (frame ring buffer)"], accent=True, align="left", lsize=7.6)
    box(ax, 0.50, 0.425, 0.46, 0.145, "Security package",
        ["JWT access + rotating refresh tokens, bcrypt",
         "AES-256-GCM at rest  |  HMAC-SHA256 audit chain",
         "input safety (SSRF, paths, model names)",
         "startup secrets check  |  ART adversarial eval"], align="left", lsize=7.6)
    box(ax, 0.50, 0.275, 0.46, 0.135, "Services",
        ["persistence (1 Hz event flush)  |  event bus",
         "export (CSV / JSON / ZIP)  |  video synopsis jobs",
         "DB maintenance: retention, evidence quota"], align="left", lsize=7.6)

    # Infra row
    box(ax, 0.02, 0.03, 0.22, 0.17, "Cameras", ["RTSP / HTTP(S)", "(allow-listed)", "local video files"], lsize=7.6)
    box(ax, 0.27, 0.03, 0.24, 0.17, "PostgreSQL 16", ["+ pgvector 0.8", "HNSW cosine index", "(Docker)"], lsize=7.6)
    box(ax, 0.54, 0.03, 0.19, 0.17, "Redis", ["rate limits", "track streams", "(Docker)"], lsize=7.6)
    box(ax, 0.76, 0.03, 0.22, 0.17, "Storage", ["encrypted evidence", "snapshots and clips", "footage, eval JSON"], lsize=7.6)
    arrow(ax, (0.13, 0.20), (0.13, 0.275), text="frames", toff=(0, -0.022))
    arrow(ax, (0.39, 0.275), (0.39, 0.20), style="<|-|>", text="SQL + vectors", toff=(0, -0.022))
    arrow(ax, (0.635, 0.275), (0.635, 0.20), style="<|-|>")
    arrow(ax, (0.87, 0.275), (0.87, 0.20), style="<|-|>")
    save(fig, out, "fig_architecture.png")


# ─────────────────────────────────────────────────────────────────────────────
def pipeline(out):
    fig, ax = canvas(7.2, 7.0, 1.0, 1.0)
    c0, c1, c2, cw = 0.02, 0.37, 0.72, 0.26
    bh = 0.115
    r1, r2, r3, r4, r5 = 0.865, 0.665, 0.465, 0.265, 0.03
    cam = box(ax, c0, r1, cw, bh, "Camera reader thread", ["decodes at PROCESSING_FPS,", "keeps only the newest frame"])
    task = box(ax, c1, r1, cw, bh, "Camera task (asyncio)", ["one per camera; a failure", "affects only that camera"])
    det = box(ax, c2, r1, cw, bh, "Detect worker", ["YOLO11m @960, person class,", "conf 0.1, batched across cameras"], accent=True)
    arrow(ax, (c0 + cw, r1 + bh / 2), (c1, r1 + bh / 2))
    arrow(ax, (c1 + cw, r1 + 0.08), (c2, r1 + 0.08), text="frame", toff=(0, 0.004))
    arrow(ax, (c2, r1 + 0.03), (c1 + cw, r1 + 0.03), text="boxes", toff=(0, -0.038))

    trk = box(ax, c1, r2, cw, bh, "ByteTrack (per camera)", ["tentative -> confirmed (3 hits)", "-> occluded -> lost (3 s buffer)"], accent=True)
    arrow(ax, (c1 + cw / 2, r1), (c1 + cw / 2, r2 + bh))
    spec = box(ax, c2, r2, cw, bh, "Specialist worker", ["fire every 0.5 s, faces every 1 s,", "only on feeds that select them"], fill="white")
    arrow(ax, (c1 + cw - 0.02, r1), (c2 + 0.04, r2 + bh), ls="--", color=GREY, text="frame", toff=(0.015, 0.0))

    reid = box(ax, c0, r2, cw, bh, "Re-ID step", ["crop quality gate,", "best 8 crops per frame"])
    arrow(ax, (c1, r2 + bh / 2), (c0 + cw, r2 + bh / 2), text="confirmed", toff=(0, 0.004))
    emb = box(ax, c0, r3, cw, bh, "Embed worker", ["OSNet-AIN x1.0 (fine-tuned),", "512-d, L2-normalised"], accent=True)
    arrow(ax, (c0 + cw / 2, r2), (c0 + cw / 2, r3 + bh), text="crops", toff=(0.04, -0.03))
    coord = box(ax, c0, r4, cw, bh, "Track Coordinator", ["tracklets, Hungarian matching,", "topology, self-calibration"], accent=True)
    arrow(ax, (c0 + cw / 2, r3), (c0 + cw / 2, r4 + bh), text="embeddings", toff=(0.06, -0.03))

    zone = box(ax, c1, r3, cw, bh, "Zone analytics engine", ["foot point in polygon: crowd,", "dwell, queue, lines, restricted"])
    arrow(ax, (c1 + cw / 2, r2), (c1 + cw / 2, r3 + bh), text="confirmed tracks", toff=(0.0, -0.025))
    arrow(ax, (c0 + cw, r4 + bh / 2), (c1 + 0.03, r3), text="global IDs", toff=(0.01, -0.02))
    arrow(ax, (c2 + 0.05, r2), (c1 + cw - 0.02, r3 + bh), text="fire hits, faces", toff=(0.03, -0.01))

    ring = box(ax, c2, r4, cw, bh, "Frame ring buffer", ["8 frames/s per camera,", "150 MB shared RAM budget"], fill="white")
    arrow(ax, (c1 + cw, r3 + 0.03), (c2 + 0.012, r5 + bh + 0.04), text="alerts", toff=(0.0, 0.0))

    disp = box(ax, c0, r5, cw, bh + 0.04, "Dispatcher (4 Hz)", ["results to WebSocket viewers;", "embeddings to pgvector", "(HNSW cosine)"])
    pers = box(ax, c1, r5, cw, bh + 0.04, "Event persister (1 Hz)", ["zone_events, zone_samples,", "fire_incidents, emotion", "aggregates -> PostgreSQL"])
    evid = box(ax, c2, r5, cw, bh + 0.04, "Evidence recorder", ["snapshot + clip around the", "alert, AES-256-GCM", "encrypted on disk"])
    arrow(ax, (c0 + cw / 2, r4), (c0 + cw / 2, r5 + bh + 0.04))
    arrow(ax, (c1 + cw / 2, r3), (c1 + cw / 2, r5 + bh + 0.04), text="events", toff=(0.0, 0.03))
    arrow(ax, (c2 + cw / 2, r4), (c2 + cw / 2, r5 + bh + 0.04), text="pre/post frames", toff=(0.0, -0.005))
    save(fig, out, "fig_pipeline.png")


# ─────────────────────────────────────────────────────────────────────────────
def reid_flow(out):
    fig, ax = canvas(7.2, 7.4, 1.0, 1.0)
    bw = 0.56
    x0 = 0.04
    ys = [0.885, 0.745, 0.605, 0.445, 0.265, 0.075]
    B = []
    B.append(box(ax, x0, ys[0], bw, 0.095, "1. Confirmed track crop", ["only tracks with 3 or more matched detections"]))
    B.append(box(ax, x0, ys[1], bw, 0.11, "2. Crop quality gate", ["confidence >= 0.6, height >= min(128 px, frac x frame h),",
                                                             "w/h 0.25-0.6, not on the frame edge, IoU < 0.3 with others"], accent=True))
    B.append(box(ax, x0, ys[2], bw, 0.11, "3. Tracklet feature", ["mean of the 5 best-quality embeddings, L2-normalised;",
                                                            "ready at 5 crops, or 2 crops after 3 s"]))
    B.append(box(ax, x0, ys[3], bw, 0.13, "4. Fusion (calibrated, overlapping cameras)", ["foot points within 0.75 m on the floor plane for >= 1 s",
                                                                                   "and appearance similarity >= 0.5 -> same global ID"]))
    B.append(box(ax, x0, ys[4], bw, 0.15, "5. Hungarian assignment", ["cost = 1 - cosine similarity to each candidate identity",
                                                                "feasible only if sim >= camera gate and the topology",
                                                                "transit window allows it; expected arrival: cost - 0.1"], accent=True))
    B.append(box(ax, x0, ys[5], bw, 0.13, "6. Track lost: guarded update", ["tracklet added as a new view only if sim >= T_update (0.85);",
                                                                     "at most 8 views per identity; vectors to pgvector"]))
    for a, b in zip(B[:-1], B[1:]):
        arrow(ax, (x0 + bw / 2, a[1]), (x0 + bw / 2, b[1] + b[3]))
    # right side notes
    box(ax, 0.66, 0.745, 0.31, 0.205, "Rejected crops", ["never embedded; counted by", "reason on the Journeys page:", "too_small, low_conf, aspect,", "edge, occluded"], fill="white", edge=GREY)
    arrow(ax, (x0 + bw, 0.80), (0.66, 0.84), color=GREY, ls="--")
    box(ax, 0.66, 0.40, 0.31, 0.30, "Per-camera gate", ["gate = max(T_match, q99 + 0.057)",
                                                         "T_match = 0.72 (CAVIAR 1 % FAR)",
                                                         "q99: 99th percentile similarity of",
                                                         "track pairs seen together in the",
                                                         "same frames (certainly different",
                                                         "people), after 50 such pairs;", "never lowers the gate"], fill="white", edge=ACCENT, lw=1.3)
    arrow(ax, (0.66, 0.45), (x0 + bw, 0.36), color=ACCENT)
    box(ax, 0.66, 0.07, 0.31, 0.27, "Outcome per tracklet", ["fusion  ->  existing ID", "match   ->  existing ID",
                                                               "handoff ->  expected ID", "none     ->  new PERSON-nnnnn", "",
                                                               "The ID stays fixed for the", "life of the local track."], fill="white", edge=GREY, align="center")
    arrow(ax, (x0 + bw, 0.31), (0.66, 0.25), color=GREY)
    save(fig, out, "fig_reid_flow.png")


# ─────────────────────────────────────────────────────────────────────────────
def er_diagram(out):
    fig, ax = canvas(7.4, 8.4, 1.0, 1.08)
    ax.set_ylim(-0.06, 1.08)

    def ent(x, y, name, cols, w=0.215, accent=False):
        rh = 0.0215
        h = 0.034 + rh * len(cols)
        edge = ACCENT if accent else DARK
        ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0,rounding_size=0.006", fc="white", ec=edge, lw=1.1))
        ax.add_patch(FancyBboxPatch((x, y - 0.03), w, 0.03, boxstyle="round,pad=0,rounding_size=0.006",
                                    fc=ACCENT_FILL if accent else MID, ec=edge, lw=1.1))
        ax.text(x + w / 2, y - 0.015, name, ha="center", va="center", fontsize=8.3, fontweight="bold")
        for i, c in enumerate(cols):
            ax.text(x + 0.008, y - 0.034 - rh * i - rh / 2, c, ha="left", va="center", fontsize=6.7, color=DARK)
        return dict(x=x, y=y, w=w, h=h, cx=x + w / 2, top=y, bot=y - h, l=x, r=x + w)

    users = ent(0.05, 1.06, "users", ["PK id", "username, email (unique)", "hashed_password (bcrypt)", "role: admin | operator | viewer",
                                       "token_version", "failed_login_attempts, locked_until"])
    rt = ent(0.05, 0.84, "refresh_tokens", ["PK id", "jti (unique), family_id", "FK user_id -> users", "expires_at, revoked_at", "replaced_by_jti"])
    audit = ent(0.05, 0.64, "audit_logs", ["PK id", "event_type, description", "user_id (no FK)", "encrypted_metadata (AES-GCM)",
                                            "previous_hash, current_hash", "hash_alg (hmac-sha256)"], accent=True)
    acks = ent(0.05, 0.40, "alert_acks", ["PK id", "source, source_id", "FK acknowledged_by -> users", "acknowledged_at, note"])
    evid = ent(0.05, 0.22, "evidence_items", ["PK id", "source, source_id, event_uid", "camera_id, track_id", "kind: snapshot | thumb | clip",
                                              "path, encrypted, bytes", "expires_at"])

    cams = ent(0.39, 1.06, "cameras", ["PK id", "name, stream_url", "location, zone", "resolution, fps", "camera_type, is_active"], accent=True)
    zones = ent(0.39, 0.84, "zones", ["PK id", "FK camera_id -> cameras", "name, zone_type", "points (normalised polygon)",
                                      "capacity, lane, config"])
    zev = ent(0.39, 0.64, "zone_events", ["PK id", "FK zone_id -> zones", "camera_id, event_type, ts", "track_id, global_id",
                                          "duration_s, value, payload", "event_uid"])
    zs = ent(0.39, 0.42, "zone_samples", ["PK id", "FK zone_id -> zones", "ts, count, raw_count", "occupancy_pct, level"])
    emo = ent(0.39, 0.26, "emotion_aggregates", ["PK id", "FK zone_id -> zones", "bucket_start (5 min)", "counts, sentiment, dominant"])
    fire = ent(0.39, 0.10, "fire_incidents", ["PK id", "incident_key (unique)", "camera_id, status", "started_at, cleared_at, peak_conf"], w=0.215)

    det = ent(0.765, 1.06, "detections", ["PK id", "FK camera_id -> cameras", "track_id, global_id", "bbox, confidence, zone"])
    emb = ent(0.765, 0.88, "embeddings", ["PK id", "FK detection_id, camera_id", "track_id, global_id", "vector(512) HNSW cosine",
                                          "model_version, timestamp"], accent=True)
    rid = ent(0.765, 0.68, "reid_identities", ["PK global_id", "centroid vector(512)", "n_views, first/last_seen", "FK last_camera_id"])
    links = ent(0.765, 0.51, "camera_links", ["PK id", "FK from_camera_id, to_camera_id", "min_s, max_s, overlapping"])
    cal = ent(0.765, 0.37, "camera_calibrations", ["PK/FK camera_id", "homography (3x3)", "points, rmse_m"])
    demo = ent(0.765, 0.25, "demographic_snapshots", ["PK id", "FK camera_id", "track_id, global_id", "age_band, gender, sample_count"])
    tv = ent(0.765, 0.10, "track_visits", ["PK id", "camera_id, track_id", "global_id, first/last_seen"])

    def link(a, b, pa, pb, dashed=False, rad=0.0):
        arrow(ax, pa, pb, color=GREY if dashed else DARK, ls="--" if dashed else "-", style="-|>", lw=0.9, rad=rad)

    link(rt, users, (rt["cx"], rt["top"]), (users["cx"], users["bot"]))
    link(acks, users, (acks["l"], acks["top"] - 0.015), (users["l"], users["bot"] + 0.015), rad=-0.12)
    link(audit, users, (audit["r"] - 0.02, audit["top"]), (users["r"] - 0.02, users["bot"]), dashed=True)
    link(zones, cams, (zones["cx"], zones["top"]), (cams["cx"], cams["bot"]))
    link(zev, zones, (zev["cx"], zev["top"]), (zones["cx"], zones["bot"]))
    link(zs, zones, (zs["l"] + 0.01, zs["top"]), (zones["l"] + 0.01, zones["bot"]), rad=-0.3)
    link(emo, zones, (emo["r"] - 0.01, emo["top"]), (zones["r"] - 0.01, zones["bot"]), rad=0.35)
    link(det, cams, (det["l"], det["top"] - 0.05), (cams["r"], cams["top"] - 0.05))
    link(emb, det, (emb["cx"], emb["top"]), (det["cx"], det["bot"]))
    link(emb, cams, (emb["l"], emb["top"] - 0.04), (cams["r"], cams["top"] - 0.09))
    link(rid, cams, (rid["l"], rid["top"] - 0.03), (cams["r"], cams["bot"] + 0.02))
    link(links, cams, (links["l"], links["top"] - 0.03), (cams["r"], cams["bot"] + 0.01))
    link(cal, cams, (cal["l"], cal["top"] - 0.03), (cams["r"] - 0.03, cams["bot"]))
    link(demo, cams, (demo["l"], demo["top"] - 0.03), (cams["r"] - 0.06, cams["bot"]))
    link(evid, zev, (evid["r"], evid["top"] - 0.04), (zev["l"], zev["bot"] + 0.02), dashed=True)
    link(evid, fire, (evid["r"], evid["bot"] + 0.03), (fire["l"], fire["top"] - 0.03), dashed=True)
    link(acks, zev, (acks["r"], acks["top"] - 0.03), (zev["l"], zev["bot"] + 0.05), dashed=True)

    ax.plot([0.05, 0.10], [-0.04, -0.04], color=DARK, lw=0.9)
    ax.text(0.105, -0.04, "foreign key (child -> parent)", va="center", fontsize=6.8)
    ax.plot([0.42, 0.47], [-0.04, -0.04], color=GREY, lw=0.9, ls="--")
    ax.text(0.475, -0.04, "logical link, no FK (history outlives the row)", va="center", fontsize=6.8)
    save(fig, out, "fig_er.png")


# ─────────────────────────────────────────────────────────────────────────────
def audit_chain(out):
    fig, ax = canvas(7.2, 2.5, 1.0, 0.43)
    ax.set_ylim(0.03, 0.40)
    xs = [0.02, 0.27, 0.52]
    for i, x in enumerate(xs):
        n = ["k-1", "k", "k+1"][i]
        box(ax, x, 0.20, 0.21, 0.18, f"audit row {n}", ["event, user, time, IP", "metadata (AES-GCM)", f"previous_hash = h({['k-2','k-1','k'][i]})",
                                                         f"current_hash = h({n})"], lsize=7.0)
    for a, b in zip(xs[:-1], xs[1:]):
        arrow(ax, (a + 0.21, 0.29), (b, 0.29))
    ax.text(0.39, 0.06, "h(k) = HMAC-SHA256( AUDIT_HMAC_KEY,  canonical_json(row k)  ||  h(k-1) )",
            ha="center", fontsize=8.5, color=DARK, bbox=dict(fc=LIGHT, ec=GREY, pad=4))
    box(ax, 0.79, 0.20, 0.19, 0.18, "signed tail anchor", ["file outside the DB:", "last id, last hash,", "HMAC over both"], accent=True, lsize=7.0)
    arrow(ax, (0.73, 0.29), (0.79, 0.29), color=ACCENT, ls="--")
    ax.text(0.885, 0.145, "detects deletion of\nthe newest rows", ha="center", va="top", fontsize=6.8, color=GREY)
    save(fig, out, "fig_audit_chain.png")


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    architecture(out)
    pipeline(out)
    reid_flow(out)
    er_diagram(out)
    audit_chain(out)
    print("diagrams written to", out)
