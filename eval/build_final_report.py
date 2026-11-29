"""Build the final evaluation report (HTML + PDF) for the FYP jury from measured data only.

Every number in the report is read from a file; nothing is estimated. A criterion with no
result file is shown as "Not measured". Inputs:

  eval/criteria.json                     proposal targets (the only place targets live)
  eval/results/<id>.json                 one per criterion, written by eval/*.py
  eval/results/reid_finetune.json        Re-ID before/after, written by backend/scripts/train_reid.py
  docs/EVALUATION.md                     method text per criterion, "Not yet measured" reasons
  docs/report/figures/index.json + PNGs  figures drawn by eval/report_figures.py (reused, not redrawn)
  CLAUDE.md                              "Known gaps" (limitations)
  <demo-dir>/scenes.json + screenshots   system walkthrough (optional)

Outputs (self-contained, images embedded):

  docs/report/FINAL_REPORT.html
  docs/report/FINAL_REPORT.pdf           rendered by Playwright with the system Edge (headless)

Run from the repo root:

  backend\\.venv\\Scripts\\python eval\\build_final_report.py
  backend\\.venv\\Scripts\\python eval\\build_final_report.py --demo-dir backend/storage/demo_recording/<timestamp>
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "eval" / "results"
CRITERIA = REPO / "eval" / "criteria.json"
EVAL_MD = REPO / "docs" / "EVALUATION.md"
CLAUDE_MD = REPO / "CLAUDE.md"
REPORT_DIR = REPO / "docs" / "report"
FIG_INDEX = REPORT_DIR / "figures" / "index.json"
DEMO_ROOT = REPO / "backend" / "storage" / "demo_recording"
OUT_HTML = REPORT_DIR / "FINAL_REPORT.html"
OUT_PDF = REPORT_DIR / "FINAL_REPORT.pdf"

# qualitative panel group -> report section (default: strip the "q_" prefix)
QUAL_TO_SECTION = {"q_reid": "reid_caviar"}
OPS = {">": ">", ">=": "≥", "<": "<", "<=": "≤"}

esc = html.escape


# =============================================================================== reading inputs
def read_json(path: Path) -> Any | None:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        print(f"warning: could not read {rel(path)}: {exc}", file=sys.stderr)
        return None


def rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(p)


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def mtime_str(p: Path) -> str:
    return dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")


def git_head() -> dict[str, Any]:
    def g(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=REPO, capture_output=True, text=True, timeout=10).stdout.strip()

    try:
        return {"commit": g("rev-parse", "HEAD") or None, "branch": g("rev-parse", "--abbrev-ref", "HEAD") or None,
                "dirty": bool(g("status", "--porcelain", "--untracked-files=no"))}
    except Exception:  # noqa: BLE001 - git missing must not stop the report
        return {"commit": None, "branch": None, "dirty": None}


def load_results(criteria: list[dict]) -> dict[str, dict]:
    out = {}
    for c in criteria:
        r = read_json(RESULTS / f"{c['id']}.json")
        if isinstance(r, dict):
            out[c["id"]] = r
    return out


def parse_md_table(text: str, heading: str) -> list[list[str]]:
    """Rows (cells) of the first markdown table under `## heading`."""
    m = re.search(rf"^##\s+{re.escape(heading)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return []
    rows = []
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line.startswith("|") or re.match(r"^\|[\s\-|:]+\|$", line):
            continue
        rows.append([c.strip() for c in line.strip("|").split("|")])
    return rows[1:] if rows else []  # drop header


def eval_md_methods(text: str) -> dict[str, str]:
    """script path -> method text, from the 'Method per criterion' table."""
    out = {}
    for row in parse_md_table(text, "Method per criterion"):
        if len(row) >= 3:
            script = row[1].strip("` ")
            out[script] = row[2]
    return out


def eval_md_not_measured(text: str) -> dict[str, str]:
    """result id -> reason text, from the 'Not yet measured' bullet list."""
    m = re.search(r"^##\s+Not yet measured\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    if not m:
        return {}
    bullets, cur = [], None
    for line in m.group(1).splitlines():
        if line.startswith("- "):
            cur = line[2:].strip()
            bullets.append(cur)
        elif line.startswith("  ") and bullets:
            bullets[-1] += " " + line.strip()
    out = {}
    for b in bullets:
        for rid in re.findall(r"`(\w+)\.json`", b):
            out[rid] = b
    return out


def known_gaps(text: str) -> list[str]:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if "Known gaps" in line:
            items: list[str] = []
            for nxt in lines[i + 1:]:
                s = nxt.strip()
                if not s or not nxt.startswith(" "):
                    break
                if s.startswith("- "):
                    items.append(s[2:])
                elif items:
                    items[-1] += " " + s
            return items
    return []


# =============================================================================== formatting
def md_inline(s: str) -> str:
    """Escape, then render `code`, **bold** and *italic* from the markdown docs."""
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*([^*]+)\*(?![*\w])", r"<em>\1</em>", s)
    return s


def num(v: Any) -> str:
    if v is None:
        return "–"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:,.4f}".rstrip("0").rstrip(".") if abs(v) < 1e6 else f"{v:,.0f}"
    if isinstance(v, (list, tuple)):
        return ", ".join(num(x) for x in v)
    return str(v)


def fmt_unit(v: float | None, unit: str | None) -> str:
    if v is None:
        return "–"
    if unit == "ratio":
        return f"{100 * v:.2f}%"
    if unit == "ms":
        return f"{v:g} ms"
    if unit == "x":
        return f"{v:g}×"
    if unit == "fps":
        return f"{v:g} FPS"
    if unit == "people":
        return f"{v:g} people"
    return f"{v:g} {unit or ''}".strip()


def fmt_target(c: dict) -> str:
    if c.get("target") is None:
        return "no numeric target"
    t = f"{c['metric']} {OPS.get(c['op'], c['op'])} {fmt_unit(c['target'], c.get('unit'))}"
    sec = c.get("secondary")
    if sec and sec.get("target") is not None:
        t += f"; {sec['metric']} {OPS.get(sec['op'], sec['op'])} {fmt_unit(sec['target'], c.get('unit'))}"
    return t


def passes(v: float | None, target: float | None, op: str | None) -> bool | None:
    if v is None or target is None or not op:
        return None
    return {">": v > target, ">=": v >= target, "<": v < target, "<=": v <= target}[op]


def short_cpu(s: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)", "", s or "unknown CPU")).strip()


def utc(s: str | None) -> str:
    m = re.match(r"(\d{4}-\d\d-\d\d)T(\d\d:\d\d)", s or "")
    return f"{m.group(1)} {m.group(2)} UTC" if m else (s or "–")


def device_label(r: dict | None, long: bool = True) -> str:
    if not r:
        return "–"
    hw = r.get("hardware") or {}
    dev = str(hw.get("device") or "")
    note = ((r.get("metrics") or {}).get("hardware_note")) if isinstance(r.get("metrics"), dict) else None
    if dev.startswith("cuda"):
        s = f"GPU · {hw.get('gpu') or dev}"
    elif dev == "cpu":
        s = f"CPU · {short_cpu(hw.get('cpu'))}"
    elif hw.get("gpu"):
        s = f"host with GPU {hw['gpu']} (device not recorded)"
    else:
        s = f"device not recorded (host CPU {short_cpu(hw.get('cpu'))})"
    if long and hw.get("os"):
        s += f" · {hw['os']}"
    if note:
        s += f" · {note}"
    return s


def badge(status: str) -> str:
    cls = {"PASS": "pass", "FAIL": "fail", "NOT MEASURED": "nm", "REPORTED": "rep"}[status]
    label = {"PASS": "Pass", "FAIL": "Fail", "NOT MEASURED": "Not measured", "REPORTED": "Reported"}[status]
    return f'<span class="badge {cls}">{label}</span>'


def table(head: list[str], rows: list[list[Any]], cls: str = "", raw: bool = False) -> str:
    """raw=True: cells are already HTML."""
    if not rows:
        return ""
    cell = (lambda x: str(x)) if raw else (lambda x: esc(num(x)))
    th = "".join(f"<th>{esc(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{cell(x)}</td>" for x in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def kv_table(pairs: list[tuple[str, Any]]) -> str:
    pairs = [(k, v) for k, v in pairs if v is not None and v != {} and v != []]
    if not pairs:
        return ""
    body = "".join(f"<tr><th>{esc(k)}</th><td>{esc(num(v))}</td></tr>" for k, v in pairs)
    return f'<table class="kv"><tbody>{body}</tbody></table>'


def img_tag(path: Path, alt: str) -> str:
    data = base64.b64encode(path.read_bytes()).decode()
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f'<img src="data:{mime};base64,{data}" alt="{esc(alt)}">'


# =============================================================================== evaluation of a criterion
def assess(c: dict, r: dict | None) -> dict:
    """Status from the result's value against the target in criteria.json (the authority)."""
    if not r or r.get("status") != "measured":
        why = None if not r else f"result file has status '{r.get('status')}'"
        return {"status": "NOT MEASURED", "value": None, "why": why, "flag": None}
    prim = r.get("primary") or {}
    v = prim.get("value")
    if v is None:
        return {"status": "NOT MEASURED", "value": None, "why": "result file has no primary value", "flag": None}
    if c.get("target") is None:
        return {"status": "REPORTED", "value": v, "why": None, "flag": None}
    ok = passes(v, c["target"], c.get("op"))
    sec_c, sec_v = c.get("secondary"), (r.get("secondary") or {}).get("value")
    if sec_c:
        sok = passes(sec_v, sec_c.get("target"), sec_c.get("op"))
        ok = None if sok is None else bool(ok and sok)
    if ok is None:
        return {"status": "NOT MEASURED", "value": v, "why": "secondary metric missing", "flag": None}
    status = "PASS" if ok else "FAIL"
    flag = None
    if r.get("passed") is not None and bool(r["passed"]) != ok:
        flag = ("the pass flag stored in the result file differs; this report recomputes it against the "
                "current target in eval/criteria.json")
    return {"status": status, "value": v, "sec_value": sec_v, "why": None, "flag": flag}


def measured_text(c: dict, r: dict | None, a: dict) -> str:
    if a["status"] == "NOT MEASURED":
        return "not measured"
    s = fmt_unit(a["value"], c.get("unit"))
    if c.get("secondary") and a.get("sec_value") is not None:
        s += f"; {c['secondary']['metric']} {fmt_unit(a['sec_value'], c.get('unit'))}"
    return s


def dataset_text(c: dict, r: dict | None, short: bool = False) -> str:
    if r and r.get("status") == "measured":
        d = r.get("dataset") or {}
        s = d.get("name") or "–"
        if not short and d.get("split"):
            s += f" — {d['split']}"
        if d.get("n_items"):
            s += f" (n = {num(d['n_items'])})"
        return s
    return f"planned: {c.get('dataset') or '–'}"


# =============================================================================== key numbers per criterion
def key_numbers(rid: str, r: dict) -> str:
    """Tables of the most relevant measured numbers, straight from the result file."""
    m = r.get("metrics") or {}
    try:
        fn = KEY_FUNCS.get(rid)
        if fn:
            out = fn(m, r)
            if out:
                return out
    except Exception as exc:  # noqa: BLE001 - an unexpected schema falls back to the generic view
        print(f"warning: {rid}: key-number view failed ({exc}); using the generic view", file=sys.stderr)
    return generic_metrics(m)


def generic_metrics(m: dict) -> str:
    pairs = []
    for k, v in m.items():
        if isinstance(v, (int, float, str, bool)) or v is None:
            pairs.append((k, v))
        elif isinstance(v, list) and v and all(isinstance(x, (int, float, str)) for x in v):
            pairs.append((k, v))
        elif isinstance(v, dict):
            for k2, v2 in v.items():
                if isinstance(v2, (int, float, str, bool)):
                    pairs.append((f"{k}.{k2}", v2))
    return kv_table(pairs[:40])


def k_detection(m: dict, r: dict) -> str:
    vs = m.get("variants") or ([m["primary"]] if m.get("primary") else [])
    rows = [[f"{v.get('model')} @{v.get('imgsz')}" + (" (primary)" if i == 0 else ""), v.get("ap50"),
             v.get("max_recall"), v.get("precision_at_conf0.5"), v.get("recall_at_conf0.5"), v.get("n_frames"),
             v.get("n_gt_boxes"), v.get("ms_per_frame")] for i, v in enumerate(vs)]
    return table(["Detector", "AP@0.5", "Max recall", "Precision @0.5", "Recall @0.5", "Frames", "GT boxes",
                  "ms / frame"], rows)


def k_tracking(m: dict, r: dict) -> str:
    ps = m.get("presets") or ([m["primary"]] if m.get("primary") else [])
    rows = [[f"{p.get('preset')} ({p.get('model')} @{p.get('imgsz')}, conf {p.get('conf')})", p.get("HOTA"),
             p.get("MOTA"), p.get("IDF1"), p.get("IDSW"), p.get("DetA"), p.get("AssA"), p.get("ms_per_frame")]
            for p in ps]
    return table(["Preset", "HOTA", "MOTA", "IDF1", "ID switches", "DetA", "AssA", "ms / frame"], rows)


def k_reid(m: dict, r: dict) -> str:
    return kv_table([("Rank-1", m.get("rank1")), ("Rank-5", m.get("rank5")), ("Rank-10", m.get("rank10")),
                     ("mAP", m.get("mAP")), ("Queries (valid)", m.get("n_valid_queries")),
                     ("Gallery images", m.get("n_gallery")), ("ms per crop", m.get("ms_per_crop"))])


def k_reid_caviar(m: dict, r: dict) -> str:
    out = kv_table([("ROC AUC", m.get("auc")), ("TAR at 1% FAR", m.get("tar_at_1pct_far")),
                    ("Threshold at 1% FAR", m.get("thr_at_1pct_far")), ("REID_T_MATCH", m.get("t_match")),
                    ("TAR at REID_T_MATCH", m.get("tar_at_t_match")), ("FAR at REID_T_MATCH", m.get("far_at_t_match")),
                    ("Median similarity, same person", m.get("same_median")),
                    ("Median similarity, different person", m.get("diff_median")),
                    ("Positive pairs", m.get("pos_pairs")), ("Negative pairs", m.get("neg_pairs"))])
    vs = m.get("variants") or {}
    if len(vs) > 1:
        out += "<p class='sub'>All weights measured in this run (first = primary):</p>" + table(
            ["Weights", "AUC", "TAR@1%FAR", "TAR @T_MATCH", "FAR @T_MATCH", "ms / crop"],
            [[w, v.get("auc"), v.get("tar_at_1pct_far"), v.get("tar_at_t_match"), v.get("far_at_t_match"),
              v.get("ms_per_crop")] for w, v in vs.items()])
    return out


def k_search_latency(m: dict, r: dict) -> str:
    return kv_table([("p50", f"{m['p50_ms']} ms" if m.get("p50_ms") is not None else None),
                     ("p95", f"{m['p95_ms']} ms" if m.get("p95_ms") is not None else None),
                     ("p99", f"{m['p99_ms']} ms" if m.get("p99_ms") is not None else None),
                     ("mean", f"{m['mean_ms']} ms" if m.get("mean_ms") is not None else None),
                     ("Recall@10 vs exact search", m.get("recall_at_10_vs_exact")),
                     ("Stored vectors", m.get("n_vectors")), ("Queries", m.get("n_queries")), ("k", m.get("k")),
                     ("Dimensions", m.get("dim")), ("Index", m.get("index")), ("ef_search", m.get("ef_search")),
                     ("Index used by the plan", m.get("uses_index")), ("Postgres", m.get("postgres")),
                     ("pgvector", m.get("pgvector"))])


def k_fire(m: dict, r: dict) -> str:
    d = m.get("dfire") or {}
    ops = d.get("operating_points") or []
    out = table(["Confidence", "Precision", "Recall", "FPR", "TP", "FP", "FN", "TN"],
                [[o.get("conf"), o.get("precision"), o.get("recall"), o.get("fpr"), o.get("tp"), o.get("fp"),
                  o.get("fn"), o.get("tn")] for o in ops])
    out += kv_table([("Box AP@0.5, fire", d.get("ap50_fire")), ("Box AP@0.5, smoke", d.get("ap50_smoke")),
                     ("Images (positive / negative)", f"{d.get('n_images')} ({d.get('n_positive')} / {d.get('n_negative')})"
                      if d.get("n_images") is not None else None),
                     ("ms per image", d.get("ms_per_image"))])
    cav = m.get("caviar_negatives") or {}
    if cav:
        out += "<p class='sub'>No-fire store video (CAVIAR): every alarm is false.</p>" + kv_table([
            ("Video hours scanned", cav.get("video_hours")), ("Scans", cav.get("n_scans")),
            ("False alarms per hour, instant rule", cav.get("false_alarms_instant_per_hour")),
            ("False alarms per hour, k-of-n rule", cav.get("false_alarms_k_of_n_per_hour")),
            ("k-of-n rule", cav.get("rule"))])
    return out


def k_crowd(m: dict, r: dict) -> str:
    vs = m.get("variants") or ([m["primary"]] if m.get("primary") else [])
    out = table(["Detector", "Level accuracy", "Count MAE", "Count RMSE", "Count bias", "GT mean count", "Frames",
                 "ms / frame"],
                [[f"{v.get('model')} @{v.get('imgsz')}" + (" (primary)" if i == 0 else ""), v.get("level_accuracy"),
                  v.get("count_mae"), v.get("count_rmse"), v.get("count_bias"), v.get("gt_mean_count"),
                  v.get("n_frames"), v.get("ms_per_frame")] for i, v in enumerate(vs)])
    sup = m.get("gt_level_support") or {}
    if sup:
        out += kv_table([("Ground-truth frames per level", ", ".join(f"{k} {v}" for k, v in sup.items())),
                         ("Capacity", m.get("capacity")),
                         ("Level thresholds (people)", ", ".join(f"{k} {v}" for k, v in (m.get("thresholds") or {}).items()))])
    return out


def k_checkout(m: dict, r: dict) -> str:
    out = kv_table([("Queue-length MAE", m.get("queue_mae")), ("Annotated points", m.get("n_points"))])
    pc = m.get("per_clip") or {}
    if pc:
        out += table(["Clip", "Points", "MAE"], [[k, v.get("n_points"), v.get("mae")] for k, v in pc.items()])
    return out


def k_emotion(m: dict, r: dict) -> str:
    out = kv_table([("7-class accuracy", m.get("accuracy_7class")), ("Strict 8-way accuracy", m.get("accuracy_strict_8way")),
                    ("Macro recall", m.get("macro_recall")), ("Faces", m.get("n_images")),
                    ("ms per face", m.get("ms_per_face"))])
    rec, sup = m.get("per_class_recall") or {}, m.get("class_support") or {}
    if rec:
        out += table(["Class", "Recall", "Test faces"], [[k, v, sup.get(k)] for k, v in rec.items()])
    return out


def k_demographics(m: dict, r: dict) -> str:
    gap = m.get("max_gap_between_race_groups") or {}
    lat = m.get("cpu_latency") or m.get("latency") or {}
    out = kv_table([("Gender accuracy", m.get("gender_accuracy")), ("Age band, exact", m.get("age_exact")),
                    ("Age band, ±1 band", m.get("age_within_1")), ("Faces", m.get("n_faces")),
                    ("Largest gap between groups, gender", gap.get("gender_accuracy")),
                    ("Largest gap between groups, age exact", gap.get("age_exact")),
                    ("ms per face (batch 1)", lat.get("ms_per_face_batch1")),
                    ("ms per face (batched)", lat.get("ms_per_face_batched"))])
    g = m.get("per_race_group") or {}
    if g:
        out += table(["Group (FairFace label)", "n", "Gender acc.", "Age exact", "Age ±1"],
                     [[k, v.get("n"), v.get("gender_accuracy"), v.get("age_exact"), v.get("age_within_1")]
                      for k, v in g.items()])
    lr = m.get("cctv_like_lowres") or {}
    if lr.get("lowres"):
        sub = f" ({lr['subset']})" if lr.get("subset") else ""
        out += f"<p class='sub'>Faces downscaled to {esc(num(lr.get('face_width_px')))} px{esc(sub)}:</p>"
        out += table(["Input", "Gender acc.", "Age exact", "Age ±1"],
                     [[name, s.get("gender_accuracy"), s.get("age_exact"), s.get("age_within_1")]
                      for name, s in (("native resolution", lr.get("native_same_subset") or {}), ("low resolution", lr["lowres"]))])
    return out


def k_synopsis(m: dict, r: dict) -> str:
    return kv_table([("Compression ratio", m.get("compression_ratio")),
                     ("Original duration (s)", m.get("original_duration")),
                     ("Synopsis duration (s)", m.get("synopsis_duration")),
                     ("Original frames", m.get("original_frames")), ("Synopsis frames", m.get("synopsis_frames")),
                     ("Activity tubes detected", m.get("tubes_detected")), ("Tubes kept", m.get("tubes_kept")),
                     ("Tubes preserved", m.get("tubes_preserved")), ("Tubes dropped", m.get("tubes_dropped")),
                     ("Tubes preserved (%)", m.get("tubes_preserved_pct"))])


def k_audit_chain(m: dict, r: dict) -> str:
    out = kv_table([("Overall detection rate", m.get("detection_rate")), ("Clean chain verifies", m.get("clean_chain_valid")),
                    ("Entries", m.get("entries")), ("Trials per attack", m.get("trials_per_attack")),
                    ("Total tamper attempts", m.get("total_attempts"))])
    pa = m.get("per_attack") or {}
    if pa:
        out += table(["Attack", "Detection rate"], [[k, v] for k, v in pa.items()])
    return out


def k_throughput(m: dict, r: dict) -> str:
    pc = m.get("per_camera") or {}
    out = kv_table([("Slowest camera, median FPS", m.get("min_camera_median_fps")), ("Cameras", m.get("n_cameras")),
                    ("Window (s)", m.get("window_s")), ("Hardware note", m.get("hardware_note"))])
    if pc:
        out += table(["Camera", "Median FPS", "Min FPS"], [[k, v.get("median_fps"), v.get("min_fps")] for k, v in pc.items()])
    return out


def k_adversarial(m: dict, r: dict) -> str:
    conds = [c for c in ("clean", "fgsm", "pgd") if isinstance(m.get(c), dict)]
    rows = [["no defence"] + [m[c].get("ap50") for c in conds]]
    for name, res in (m.get("defences") or {}).items():
        rows.append([name] + [(res.get(c) or {}).get("ap50") for c in conds])
    out = table(["Person AP@0.5"] + [c.upper() if c != "clean" else "clean" for c in conds], rows)
    p = m.get("params") or {}
    out += kv_table([("Retention under PGD (PGD AP / clean AP)", m.get("detection_retention_pgd")),
                     ("Retention under FGSM", m.get("detection_retention_fgsm")),
                     ("L∞ budget (/255)", p.get("eps_255")), ("PGD steps", p.get("pgd_steps")),
                     ("ART version", m.get("art_version"))])
    return out


KEY_FUNCS = {"detection": k_detection, "tracking": k_tracking, "reid": k_reid, "reid_caviar": k_reid_caviar,
             "search_latency": k_search_latency, "fire": k_fire, "crowd": k_crowd, "checkout": k_checkout,
             "emotion": k_emotion, "demographics": k_demographics, "synopsis": k_synopsis,
             "audit_chain": k_audit_chain, "throughput": k_throughput, "adversarial": k_adversarial}


# =============================================================================== figures
class Figures:
    def __init__(self) -> None:
        idx = read_json(FIG_INDEX) or {}
        self.entries: dict[str, dict] = idx.get("entries") or {}
        self.gaps: dict[str, str] = idx.get("gaps") or {}
        self.counter = 0
        self.used: list[str] = []
        self.stale: list[str] = []

    def for_section(self, sid: str) -> list[tuple[str, dict]]:
        out = []
        for name, e in self.entries.items():
            g = e.get("group", "")
            sec = QUAL_TO_SECTION.get(g, g[2:] if g.startswith("q_") else g)
            if sec == sid:
                out.append((name, e))
        out.sort(key=lambda kv: kv[1].get("group", "").startswith("q_"))  # charts first, index order kept
        return out

    def render(self, sid: str) -> str:
        parts = []
        for name, e in self.for_section(sid):
            path = REPORT_DIR / e.get("file", f"figures/{name}")
            if not path.is_file():
                continue
            self.counter += 1
            self.used.append(name)
            warn = self._stale_note(path, e)
            parts.append(
                f'<figure>{img_tag(path, name)}<figcaption><b>Figure {self.counter}.</b> {md_inline(e.get("caption", ""))}'
                f'<span class="src">Data: {esc(e.get("dataset", ""))}. Source: <code>{esc(e.get("source", ""))}</code>; '
                f'drawn by <code>eval/report_figures.py</code> on {esc(e.get("generated", "?"))}.</span>'
                + (f'<span class="warn">{esc(warn)}</span>' if warn else "") + "</figcaption></figure>")
        return "".join(parts)

    def _stale_note(self, png: Path, e: dict) -> str | None:
        for src in re.findall(r"eval/results/\w+\.json", e.get("source", "")):
            p = REPO / src
            if not p.is_file():
                self.stale.append(png.name)
                return f"Note: the source file {src} no longer exists; rerun eval/report_figures.py."
            if p.stat().st_mtime > png.stat().st_mtime + 60:
                self.stale.append(png.name)
                return (f"Note: {src} is newer than this figure, so the figure may show older numbers than the "
                        "tables; rerun eval/report_figures.py.")
        return None


# =============================================================================== sections
def section_title_page(head: dict, results: dict[str, dict], ft: dict | None, demo: dict, today: str) -> str:
    machines: dict[tuple, list[str]] = {}
    for rid, r in results.items():
        hw = r.get("hardware") or {}
        key = (hw.get("cpu"), hw.get("gpu"), hw.get("os"), hw.get("ram_gb"))
        machines.setdefault(key, []).append(f"{rid}.json ({device_label(r, long=False).split(' · ')[0]})")
    mrows = [[short_cpu(cpu), gpu or "none recorded", os_ or "–", f"{ram} GB" if ram else "–", ", ".join(sorted(v))]
             for (cpu, gpu, os_, ram), v in machines.items()]
    if ft:
        dev = (ft.get("train") or {}).get("device")
        mrows.append(["not recorded in the file", "–", "–", "–", f"reid_finetune.json (training device: {dev or 'not recorded'})"])
    commit = head.get("commit") or "unknown"
    return f"""
<section class="title-page">
  <p class="kicker">Final-year project · evaluation report</p>
  <h1>OmniTrack AI</h1>
  <p class="subtitle">Retail store analytics from CCTV video: person detection and tracking, cross-camera
  re-identification, zones and queues, fire and smoke, emotion and demographics, video synopsis and a
  tamper-evident audit trail.</p>
  <table class="kv meta"><tbody>
    <tr><th>Report generated</th><td>{esc(today)}</td></tr>
    <tr><th>Code version</th><td><code>{esc(commit[:12])}</code> on branch <code>{esc(str(head.get('branch')))}</code>{' (working tree has uncommitted changes)' if head.get('dirty') else ''}</td></tr>
    <tr><th>Result files</th><td>{len(results)} criterion results in <code>eval/results/</code>{'; Re-ID fine-tune result present' if ft else '; no Re-ID fine-tune result yet'}</td></tr>
    <tr><th>Demo recording</th><td>{esc(demo['summary'])}</td></tr>
  </tbody></table>
  <h3>Hardware that produced the numbers</h3>
  <p class="sub">As recorded inside each result file. A result measured on CPU is labelled CPU wherever it appears.</p>
  {table(["CPU", "GPU", "OS", "RAM", "Results measured there"], mrows) if mrows else "<p>No result files yet.</p>"}
  <p class="rule"><b>Data rule.</b> Every number in this report is read from a file in the repository, named next
  to it. Nothing is estimated or filled in: a criterion without a result file is shown as <i>Not measured</i>.</p>
</section>"""


def toc(criteria: list[dict]) -> str:
    items = ["<li><a href='#summary'>Executive summary</a></li>", "<li><a href='#results'>Results per criterion</a><ol>"]
    items += [f"<li><a href='#c-{c['id']}'>{esc(c['title'])}</a></li>" for c in criteria]
    items += ["</ol></li>", "<li><a href='#finetune'>Re-ID fine-tuning</a></li>",
              "<li><a href='#walkthrough'>System walkthrough</a></li>", "<li><a href='#limitations'>Limitations</a></li>",
              "<li><a href='#repro'>Reproducibility</a></li>"]
    return f"<nav class='toc'><h2>Contents</h2><ol>{''.join(items)}</ol></nav>"


def summary_rows(cs: list[dict], results: dict, assessed: dict) -> list[list[str]]:
    rows = []
    for c in cs:
        r, a = results.get(c["id"]), assessed[c["id"]]
        rows.append([
            f"<a href='#c-{c['id']}'>{esc(c['title'])}</a><div class='sub'>{esc(c['criterion'])}</div>",
            esc(fmt_target(c)),
            esc(measured_text(c, r, a)),
            esc(dataset_text(c, r, short=True)),
            esc(device_label(r, long=False)) if a["status"] != "NOT MEASURED" else "–",
            badge(a["status"]),
        ])
    return rows


def section_summary(criteria: list[dict], results: dict, assessed: dict, ft: dict | None) -> str:
    prop = [c for c in criteria if "not in the proposal" not in c["criterion"].lower()]
    extra = [c for c in criteria if c not in prop]
    counts = {s: sum(1 for c in prop if assessed[c["id"]]["status"] == s) for s in ("PASS", "FAIL", "NOT MEASURED", "REPORTED")}
    head = ["Criterion", "Target", "Measured", "Dataset", "Device", "Result"]
    ft_line = ("present: see <a href='#finetune'>Re-ID fine-tuning</a>" if ft else
               "not measured yet (<code>eval/results/reid_finetune.json</code> does not exist)")
    return f"""
<section id="summary" class="part">
  <h2>Executive summary</h2>
  <p>The project proposal made {len(prop)} measurable promises. Against them: <b>{counts['PASS']} pass</b>,
  <b>{counts['FAIL']} fail</b>, <b>{counts['REPORTED']} reported</b> (no numeric target) and
  <b>{counts['NOT MEASURED']} not measured</b> yet. Targets come from <code>eval/criteria.json</code>; each
  measured value comes from <code>eval/results/&lt;id&gt;.json</code>.</p>
  <h3>Proposal criteria</h3>
  {table(head, summary_rows(prop, results, assessed), cls="summary", raw=True)}
  <h3>Additional measurements (not in the proposal)</h3>
  {table(head, summary_rows(extra, results, assessed), cls="summary", raw=True)}
  <p class="sub">Re-ID fine-tuning on the GPU: {ft_line}.</p>
</section>"""


def section_criterion(c: dict, r: dict | None, a: dict, methods: dict, nm_reasons: dict, figs: Figures) -> str:
    rid = c["id"]
    method = methods.get(c.get("script", ""))
    parts = [f"<section class='crit' id='c-{rid}'>",
             f"<h3>{esc(c['title'])} {badge(a['status'])}</h3>",
             f"<p class='crit-line'><b>Criterion.</b> {esc(c['criterion'])}. <b>Target:</b> {esc(fmt_target(c))}.</p>"]
    if method:
        parts.append(f"<p><b>Method.</b> {md_inline(method)} <span class='sub'>(from docs/EVALUATION.md)</span></p>")
    else:
        parts.append(f"<p><b>Method.</b> <code>{esc(c.get('script', ''))}</code>; no method text found in docs/EVALUATION.md.</p>")
    if a["status"] == "NOT MEASURED":
        reason = a.get("why") or f"no result file eval/results/{rid}.json"
        parts.append(f"<div class='nm-box'><b>Not measured.</b> {esc(reason)}.")
        if rid in nm_reasons and not r:
            parts.append(f" {md_inline(nm_reasons[rid])}")
        parts.append(f" Planned dataset: {esc(c.get('dataset') or '–')}.</div>")
    else:
        d = r.get("dataset") or {}
        parts.append(f"<p><b>Dataset.</b> {esc(dataset_text(c, r))}."
                     + (f" Licence: {esc(d['license'])}." if d.get("license") else "")
                     + (f" Frozen manifest <code>{esc(d['manifest'])}</code> (items sha256 {esc(str(d.get('manifest_sha256'))[:12])}…)." if d.get("manifest") else "")
                     + "</p>")
        res = f"<b>{esc(c['metric'])} = {esc(fmt_unit(a['value'], c.get('unit')))}</b>"
        if c.get("secondary") and a.get("sec_value") is not None:
            res += f", <b>{esc(c['secondary']['metric'])} = {esc(fmt_unit(a['sec_value'], c.get('unit')))}</b>"
        res += f" against target {esc(fmt_target(c))}" if c.get("target") is not None else " (no numeric target)"
        parts.append(f"<p class='result-line'><b>Result.</b> {res}, measured on {esc(device_label(r))}.</p>")
        if a.get("flag"):
            parts.append(f"<p class='warn'>Note: {esc(a['flag'])}.</p>")
        parts.append(key_numbers(rid, r))
    parts.append(figs.render(rid))
    if r and r.get("status") == "measured":
        notes = r.get("notes") or []
        if notes:
            parts.append("<p class='sub-h'>Notes recorded with the result</p><ul class='notes'>"
                         + "".join(f"<li>{md_inline(n)}</li>" for n in notes) + "</ul>")
        mdl, g = r.get("model") or {}, r.get("git") or {}
        prov = [("Result file", f"eval/results/{rid}.json"), ("Script / command", f"{r.get('script')} — {r.get('command')}"),
                ("Model", mdl.get("name")), ("Model sha256", (mdl.get("sha256") or "")[:16] + "…" if mdl.get("sha256") else None),
                ("Input size", mdl.get("imgsz") or mdl.get("input")),
                ("Measured on", device_label(r)),
                ("Commit", f"{str(g.get('commit'))[:12]} ({g.get('branch')}{', uncommitted changes' if g.get('dirty') else ''})"),
                ("Run at", utc(r.get("created_at"))), ("Duration (s)", r.get("duration_s")),
                ("Peak memory (MB)", r.get("peak_rss_mb"))]
        parts.append("<details open class='prov'><summary>Provenance</summary>" + kv_table(prov) + "</details>")
    parts.append("</section>")
    return "".join(parts)


def section_finetune(ft: dict | None, ft_path: Path, results: dict, figs: Figures) -> str:
    head = "<section id='finetune' class='part'><h2>Re-ID fine-tuning</h2>"
    intro = ("<p>Stock OSNet-AIN (MSMT17 weights) is fine-tuned on Market-1501 train plus CAVIAR train sequences by "
             "<code>backend/scripts/train_reid.py</code>. The CAVIAR hold-out sequences (the cross-camera demo clips) "
             "are never trained on or used to pick a checkpoint; a separate set of CAVIAR validation sequences picks "
             "the epoch. Rule from <code>docs/REID_TRAINING.md</code>: use the new weights only if <b>both</b> AUC "
             "and TAR at 1% FAR improve on the CAVIAR hold-out.</p>")
    if not ft:
        return (head + intro + "<div class='nm-box'><b>Not measured yet.</b> <code>eval/results/reid_finetune.json</code> "
                "does not exist: the GPU training run has not finished. Before/after numbers will appear here when it "
                "does.</div>" + figs.render("reid_finetune") + "</section>")
    b, a = ft.get("before") or {}, ft.get("after") or {}
    rows = []
    for ds, label, keys in (("market1501", "Market-1501 (test protocol)", [("Rank-1", "rank1"), ("mAP", "mAP")]),
                            ("caviar_holdout", "CAVIAR hold-out", [("ROC AUC", "auc"), ("TAR at 1% FAR", "tar_at_1pct_far"),
                                                                   ("Threshold at 1% FAR", "thr_at_1pct_far"),
                                                                   ("Median sim., same person", "same_median"),
                                                                   ("Median sim., different person", "diff_median")])):
        for name, k in keys:
            bv, av = (b.get(ds) or {}).get(k), (a.get(ds) or {}).get(k)
            if bv is None and av is None:
                continue
            delta = f"{av - bv:+.4f}" if isinstance(bv, (int, float)) and isinstance(av, (int, float)) else "–"
            rows.append([label, name, num(bv) if bv is not None else "not measured",
                         num(av) if av is not None else "not measured", delta])
    cb, ca = b.get("caviar_holdout") or {}, a.get("caviar_holdout") or {}
    if all(isinstance(x.get(k), (int, float)) for x in (cb, ca) for k in ("auc", "tar_at_1pct_far")):
        both = ca["auc"] > cb["auc"] and ca["tar_at_1pct_far"] > cb["tar_at_1pct_far"]
        verdict = ("<p class='result-line'><b>Switch rule met:</b> AUC and TAR at 1% FAR both improved on the CAVIAR hold-out.</p>"
                   if both else "<p class='result-line'><b>Switch rule not met:</b> AUC and TAR at 1% FAR did not both "
                   "improve on the CAVIAR hold-out, so the stock weights stay.</p>")
    else:
        verdict = "<p class='warn'>The before or after CAVIAR hold-out score is missing, so the switch rule cannot be checked.</p>"
    tr = ft.get("train") or {}
    settings = [("Architecture", ft.get("arch")), ("Initial weights", ft.get("init")), ("Output weights", ft.get("weights"))]
    settings += [(k.replace("_", " "), v) for k, v in tr.items() if k != "val_history"]
    hist = tr.get("val_history") or []
    rc = results.get("reid_caviar")
    rc_line = ""
    if rc and rc.get("status") == "measured":
        vs = list(((rc.get("metrics") or {}).get("variants") or {}).keys())
        if vs:
            rc_line = (f"<p class='sub'><code>eval/results/reid_caviar.json</code> measured these weights (first = "
                       f"<code>REID_WEIGHTS_PATH</code> at run time): {esc(', '.join(vs))}.</p>")
    return (head + intro + table(["Dataset", "Metric", f"Before ({Path(str(ft.get('init') or 'initial weights')).name})", "After fine-tuning",
                                "Change"], rows) + verdict
            + rc_line + figs.render("reid_finetune")
            + f"<h3>Training settings</h3><p class='sub'>From <code>{rel(ft_path)}</code> (file written {mtime_str(ft_path)}). "
              f"Selected epoch: <b>{esc(num(tr.get('selected_epoch')))}</b>.</p>" + kv_table(settings)
            + ("<h3>Validation history (checkpoint selection)</h3>"
               + table(["Epoch", "Val TAR at 1% FAR", "Val AUC"], [[h.get("epoch"), h.get("tar_at_1pct_far"), h.get("auc")] for h in hist])
               if hist else "")
            + ("<ul class='notes'>" + "".join(f"<li>{md_inline(n)}</li>" for n in ft.get("notes") or []) + "</ul>")
            + "</section>")


def load_demo(arg: str | None) -> dict:
    """Find and validate the demo recording folder. Never invents scenes."""
    if arg:
        d = Path(arg)
        if not d.is_absolute():
            d = (Path.cwd() / d) if (Path.cwd() / d).exists() else REPO / d
        if not d.is_dir():
            raise SystemExit(f"--demo-dir {arg}: folder not found")
    else:
        subs = [p for p in DEMO_ROOT.iterdir() if p.is_dir()] if DEMO_ROOT.is_dir() else []
        if not subs:
            return {"dir": None, "scenes": [], "summary": f"not recorded yet (no folder in {rel(DEMO_ROOT)})"}
        d = max(subs, key=lambda p: p.stat().st_mtime)
    scenes = read_json(d / "scenes.json")
    if not isinstance(scenes, list):
        return {"dir": d, "scenes": [], "summary": f"{rel(d)} has no readable scenes.json"}
    return {"dir": d, "scenes": [s for s in scenes if isinstance(s, dict)],
            "summary": f"{rel(d)} ({len(scenes)} scenes)"}


def mmss(v: Any) -> str:
    if not isinstance(v, (int, float)):
        return "?"
    return f"{int(v) // 60:02d}:{int(v) % 60:02d}"


def section_walkthrough(demo: dict) -> str:
    head = "<section id='walkthrough' class='part'><h2>System walkthrough</h2>"
    if not demo["scenes"]:
        return (head + f"<div class='nm-box'><b>Demo not recorded yet.</b> {esc(demo['summary'])}. Scenes are read from "
                f"<code>backend/storage/demo_recording/&lt;timestamp&gt;/scenes.json</code> once the demo has been recorded "
                "on the demo PC.</div></section>")
    d: Path = demo["dir"]
    parts = [head, f"<p>Screenshots from the recorded demo in <code>{esc(rel(d))}</code>. Captions and on-screen numbers are "
                   "copied from <code>scenes.json</code>, as shown by the running app.</p>"]
    for i, s in enumerate(demo["scenes"], 1):
        shot = s.get("screenshot")
        img = "<p class='warn'>No screenshot listed for this scene.</p>"
        if shot:
            p = (d / shot).resolve()
            if not p.is_relative_to(d.resolve()):
                img = f"<p class='warn'>Screenshot path {esc(shot)} points outside the demo folder; not embedded.</p>"
            elif p.is_file():
                img = img_tag(p, s.get("title") or shot)
            else:
                img = f"<p class='warn'>Screenshot file {esc(shot)} is missing.</p>"
        when = (f"Recording {mmss(s.get('t_start_s'))}–{mmss(s.get('t_end_s'))} · "
                if isinstance(s.get("t_start_s"), (int, float)) else "")
        nums = s.get("numbers") or {}
        ntab = (table(["On screen", "Value"], [[k, v] for k, v in nums.items()]) if isinstance(nums, dict) and nums else "")
        parts.append(f"<div class='scene'><h3>{i}. {esc(str(s.get('title') or s.get('id') or 'Scene'))}</h3>"
                     f"<figure>{img}<figcaption>{esc(str(s.get('caption') or ''))}"
                     f"<span class='src'>{esc(when)}scene id {esc(str(s.get('id')))}</span></figcaption></figure>{ntab}</div>")
    parts.append("</section>")
    return "".join(parts)


def section_limitations(criteria: list[dict], results: dict, assessed: dict, gaps: list[str], figs: Figures,
                        demo: dict, ft: dict | None) -> str:
    parts = ["<section id='limitations' class='part'><h2>Limitations</h2>"]
    failed = [c for c in criteria if assessed[c["id"]]["status"] == "FAIL"]
    if failed:
        parts.append("<h3>Criteria that missed their target</h3><ul>")
        for c in failed:
            r, a = results[c["id"]], assessed[c["id"]]
            notes = " ".join(r.get("notes") or [])
            parts.append(f"<li><b>{esc(c['title'])}</b>: measured {esc(measured_text(c, r, a))} against "
                         f"{esc(fmt_target(c))} on {esc(device_label(r, long=False))}."
                         + (f" <span class='sub'>Recorded notes: {md_inline(notes)}</span>" if notes else "") + "</li>")
        parts.append("</ul>")
    nm = [c for c in criteria if assessed[c["id"]]["status"] == "NOT MEASURED"]
    if nm or not ft:
        parts.append("<h3>Not measured</h3><ul>")
        parts += [f"<li><b>{esc(c['title'])}</b> (<code>eval/results/{c['id']}.json</code> missing)</li>" for c in nm]
        if not ft:
            parts.append("<li><b>Re-ID fine-tuning</b> (<code>eval/results/reid_finetune.json</code> missing)</li>")
        parts.append("</ul>")
    by_host: dict[str, list[str]] = {}
    for c in criteria:
        r = results.get(c["id"])
        if r and assessed[c["id"]]["status"] != "NOT MEASURED" and str((r.get("hardware") or {}).get("device") or "") == "cpu":
            hw = r.get("hardware") or {}
            by_host.setdefault(f"{short_cpu(hw.get('cpu'))} ({hw.get('os') or 'OS not recorded'})", []).append(c["title"])
    if by_host:
        parts.append("<h3>Numbers measured on CPU</h3><p>These results were measured without a GPU. Accuracy does not "
                     "depend on the device, but speeds (ms per frame, FPS, latency) do.</p><ul>"
                     + "".join(f"<li><b>{esc(h)}</b>: {esc(', '.join(t))}</li>" for h, t in by_host.items()) + "</ul>")
    if gaps:
        parts.append("<h3>Known gaps</h3><p class='sub'>From the project notes (CLAUDE.md).</p><ul>"
                     + "".join(f"<li>{md_inline(g)}</li>" for g in gaps) + "</ul>")
    if figs.stale:
        parts.append("<h3>Figures</h3><p>These figures are older than their result files and may show earlier "
                     f"numbers than the tables: {esc(', '.join(sorted(set(figs.stale))))}. Rerun "
                     "<code>eval/report_figures.py</code>.</p>")
    if not demo["scenes"]:
        parts.append("<h3>Demo</h3><p>The system walkthrough has no screenshots yet: the demo has not been recorded.</p>")
    parts.append("</section>")
    return "".join(parts)


def section_repro(criteria: list[dict], results: dict, ft_path: Path, ft: dict | None, head: dict) -> str:
    inv = []
    for c in criteria:
        r = results.get(c["id"])
        p = RESULTS / f"{c['id']}.json"
        if r:
            g = r.get("git") or {}
            inv.append([f"eval/results/{c['id']}.json", utc(r.get("created_at")), device_label(r, long=False),
                        f"{str(g.get('commit'))[:10]}{'*' if g.get('dirty') else ''}", sha256_file(p)[:12]])
    if ft:
        inv.append([rel(ft_path), f"file written {mtime_str(ft_path)}", f"train device {(ft.get('train') or {}).get('device')}",
                    "not recorded", sha256_file(ft_path)[:12]])
    cmds = r"""# Demo PC (Windows, PowerShell), from the repository root
.\scripts\start-infra.ps1                                   # Postgres (pgvector) + Redis in Docker
powershell -ExecutionPolicy Bypass -File eval\run_all_pc.ps1 -Install   # first time only
powershell -ExecutionPolicy Bypass -File eval\run_all_pc.ps1            # every eval, then report figures

# Re-ID fine-tuning (GPU), from backend\ -- see docs/REID_TRAINING.md
.venv\Scripts\python scripts\train_reid.py --epochs 30 --p 16 --k 4

# Figures and this report, from the repository root
backend\.venv\Scripts\python eval\report_figures.py
backend\.venv\Scripts\python eval\build_final_report.py [--demo-dir backend/storage/demo_recording/<timestamp>]"""
    return f"""
<section id="repro" class="part">
  <h2>Reproducibility</h2>
  <p>Every evaluation script freezes its sample into <code>eval/manifests/&lt;name&gt;.json</code> (with an items
  sha256), and every result file records the model file and its sha256, the input size, the hardware, the git commit
  and the exact command. <code>eval/run_all_pc.ps1</code> runs all evaluations cheapest first, logs each step to
  <code>eval/results/logs/</code>, and a step whose data or service is missing writes no result.</p>
  <pre>{esc(cmds)}</pre>
  <h3>Result files used in this report</h3>
  <p class="sub">* = measured on a working tree with uncommitted changes. This report was built at commit
  <code>{esc(str(head.get('commit'))[:12])}</code>.</p>
  {table(["File", "Written", "Device", "Commit", "sha256 (first 12)"], inv) or "<p>No result files yet.</p>"}
</section>"""


# =============================================================================== page
CSS = """
:root { --ink:#1b1d21; --ink2:#5a5f69; --line:#dfe2e6; --soft:#f4f6f8; --accent:#1f5f8b;
        --pass:#1d7a3a; --fail:#b3261e; }
@page { size: A4; margin: 16mm 15mm 18mm; }
* { box-sizing: border-box; }
html { background: #fff; }
body { font-family: "Segoe UI", system-ui, -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif;
       color: var(--ink); background: #fff; font-size: 10pt; line-height: 1.45; margin: 0 auto; max-width: 820px;
       padding: 24px 16px; }
h1 { font-size: 30pt; margin: 0 0 6px; color: var(--accent); letter-spacing: -0.5px; }
h2 { font-size: 16pt; color: var(--accent); border-bottom: 2px solid var(--accent); padding-bottom: 4px;
     margin: 0 0 12px; break-after: avoid; }
h3 { font-size: 12pt; margin: 18px 0 6px; break-after: avoid; display: flex; align-items: center; gap: 8px; }
p { margin: 6px 0; }
a { color: var(--accent); text-decoration: none; }
code { font-family: Consolas, "Cascadia Mono", Menlo, monospace; font-size: 8.8pt; background: var(--soft);
       padding: 0 3px; border-radius: 3px; word-break: break-word; }
pre { background: var(--soft); border: 1px solid var(--line); padding: 10px 12px; font-size: 8.4pt;
      white-space: pre-wrap; border-radius: 4px; break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 10px; font-size: 8.8pt; break-inside: auto; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th, td { text-align: left; padding: 4px 6px; border-bottom: 1px solid var(--line); vertical-align: top; }
thead th { background: var(--soft); color: var(--ink2); font-weight: 600; border-bottom: 1px solid #c9ced4; }
table.kv { width: auto; min-width: 60%; }
table.kv th { font-weight: 600; color: var(--ink2); width: 42%; background: none; }
table.summary td:first-child { width: 26%; }
table.summary td:last-child { white-space: nowrap; }
.sub { color: var(--ink2); font-size: 8.6pt; }
.kicker { text-transform: uppercase; letter-spacing: 1.5px; color: var(--ink2); font-size: 9pt; margin-top: 40px; }
.subtitle { font-size: 12pt; color: var(--ink2); max-width: 620px; margin-bottom: 22px; }
.title-page { break-after: page; }
.title-page table.meta { margin: 18px 0; }
.rule { margin-top: 20px; padding: 10px 12px; border-left: 3px solid var(--accent); background: var(--soft); }
.toc { break-after: page; }
.toc ol { padding-left: 20px; } .toc li { margin: 2px 0; }
.part { break-before: page; }
.crit { border-top: 1px solid var(--line); padding-top: 4px; margin-top: 14px; }
.crit:first-of-type { border-top: none; }
.badge { display: inline-block; font-size: 8pt; font-weight: 700; padding: 1px 7px; border-radius: 10px;
         border: 1px solid currentColor; line-height: 1.5; letter-spacing: .2px; }
.badge.pass { color: var(--pass); } .badge.fail { color: var(--fail); }
.badge.nm { color: var(--ink2); border-style: dashed; } .badge.rep { color: var(--accent); }
.result-line { background: var(--soft); padding: 6px 10px; border-radius: 4px; }
.nm-box { border: 1px dashed #b9bec5; padding: 8px 12px; border-radius: 4px; color: var(--ink2); margin: 8px 0; }
.warn { color: #8a5a00; font-size: 8.6pt; display: block; }
figure { margin: 12px 0; break-inside: avoid; }
figure img { max-width: 100%; max-height: 120mm; display: block; margin: 0 auto; border: 1px solid var(--line); }
figcaption { font-size: 8.6pt; color: var(--ink); margin-top: 4px; }
figcaption .src { display: block; color: var(--ink2); margin-top: 2px; }
.sub-h { font-weight: 600; margin-top: 10px; }
ul.notes { margin: 4px 0 8px; padding-left: 18px; font-size: 8.8pt; color: var(--ink2); }
details.prov summary { cursor: pointer; font-weight: 600; color: var(--ink2); font-size: 9pt; }
details.prov table { font-size: 8pt; }
.scene { break-inside: avoid; }
@media print { body { max-width: none; padding: 0; } a { color: var(--ink); } details.prov summary { list-style: none; } }
"""


def build_html(args: argparse.Namespace) -> str:
    crit_doc = read_json(CRITERIA)
    if not crit_doc or "criteria" not in crit_doc:
        raise SystemExit(f"{rel(CRITERIA)} missing or unreadable")
    criteria: list[dict] = crit_doc["criteria"]
    results = load_results(criteria)
    assessed = {c["id"]: assess(c, results.get(c["id"])) for c in criteria}
    ft_path = RESULTS / "reid_finetune.json"
    ft = read_json(ft_path)
    ft = ft if isinstance(ft, dict) else None
    md = EVAL_MD.read_text(encoding="utf-8") if EVAL_MD.is_file() else ""
    methods, nm_reasons = eval_md_methods(md), eval_md_not_measured(md)
    gaps = known_gaps(CLAUDE_MD.read_text(encoding="utf-8")) if CLAUDE_MD.is_file() else []
    demo = load_demo(args.demo_dir)
    head = git_head()
    figs = Figures()
    today = dt.date.today().strftime("%d %B %Y")

    prop = [c for c in criteria if "not in the proposal" not in c["criterion"].lower()]
    ordered = prop + [c for c in criteria if c not in prop]
    body = [section_title_page(head, results, ft, demo, today), toc(ordered),
            section_summary(criteria, results, assessed, ft),
            "<section id='results' class='part'><h2>Results per criterion</h2>"
            "<p>One section per criterion: proposal criteria first, then the additional measurements. Each gives the "
            "method, the dataset, the measured numbers, the figures and where the numbers come from.</p>"]
    body += [section_criterion(c, results.get(c["id"]), assessed[c["id"]], methods, nm_reasons, figs) for c in ordered]
    body.append("</section>")
    body.append(section_finetune(ft, ft_path, results, figs))
    body.append(section_walkthrough(demo))
    body.append(section_limitations(ordered, results, assessed, gaps, figs, demo, ft))
    body.append(section_repro(ordered, results, ft_path, ft, head))
    unused = [n for n, e in figs.entries.items() if n not in figs.used and e.get("group") != "summary"]
    if unused:
        print(f"note: figures not placed in any section: {unused}")
    print("status: " + ", ".join(f"{k}={v['status']}" for k, v in assessed.items()))
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<title>OmniTrack Evaluation Report</title>"
            f"<style>{CSS}</style></head><body>{''.join(body)}</body></html>")


def render_pdf(html_path: Path, pdf_path: Path) -> None:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    footer = ("<div style='font-family:Segoe UI,Arial,sans-serif;font-size:7.5px;color:#5a5f69;width:100%;"
              "padding:0 15mm;display:flex;justify-content:space-between'><span>OmniTrack AI · Final evaluation report"
              "</span><span><span class='pageNumber'></span> / <span class='totalPages'></span></span></div>")
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        try:
            page = browser.new_page()
            page.goto(html_path.as_uri(), wait_until="load")
            page.emulate_media(media="print")
            page.pdf(path=str(pdf_path), format="A4", print_background=True, display_header_footer=True,
                     header_template="<span></span>", footer_template=footer,
                     margin={"top": "16mm", "bottom": "18mm", "left": "15mm", "right": "15mm"})
        finally:
            browser.close()


def pdf_page_count(path: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page(?!s)", path.read_bytes()))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--demo-dir", default=None,
                    help="demo recording folder with scenes.json (default: newest folder in backend/storage/demo_recording)")
    ap.add_argument("--no-pdf", action="store_true", help="write the HTML only")
    ap.add_argument("--out-dir", type=Path, default=None, help="write FINAL_REPORT.* here instead of docs/report/")
    ap.add_argument("--results-dir", type=Path, default=None, help="read result JSON from here instead of eval/results/")
    args = ap.parse_args()
    global RESULTS
    if args.results_dir:
        RESULTS = args.results_dir.resolve()
    out_html, out_pdf = OUT_HTML, OUT_PDF
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out_html, out_pdf = args.out_dir / OUT_HTML.name, args.out_dir / OUT_PDF.name
    doc = build_html(args)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    print(f"wrote {rel(out_html)} ({out_html.stat().st_size / 1024:.0f} KB)")
    if args.no_pdf:
        return
    try:
        render_pdf(out_html, out_pdf)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"PDF rendering failed ({type(exc).__name__}: {exc}); the HTML is at {rel(out_html)}")
    print(f"wrote {rel(out_pdf)} ({out_pdf.stat().st_size / 1024:.0f} KB, {pdf_page_count(out_pdf)} pages)")


if __name__ == "__main__":
    main()
