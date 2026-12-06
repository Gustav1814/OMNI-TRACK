r"""Build the FYP-II final report (FAST-NUCES 2026 format) as an editable .docx.

Re-runnable from docs/report/source. Content lives in content.py and ch_*.py; this file only lays it out.

    python build.py [--repo "C:/Projects/Omni Track"] [--shots-dir <demo_recording/<run>/screenshots>]
                    [--out docs/report/FYP2_Final_Report_OmniTrack.docx]
    powershell -File export_pdf.ps1 -Docx <abs .docx> -Pdf <abs .pdf>   # Word updates TOC/lists, writes the PDF
    python render.py <pdf> <out_dir> grid|all|1,2,3                     # page previews for proofreading
    python diagrams.py diagrams                                         # redraw the five diagrams

Dependencies: python-docx, pymupdf, Pillow and matplotlib. Do NOT install them into backend/.venv.
On another machine make a separate environment, for example
    python -m venv .report-venv
    .report-venv\Scripts\pip install python-docx pymupdf pillow matplotlib
and run build.py / render.py with that interpreter. On the PC where the report was first built the two
packages python-docx and pymupdf sit in a scratch folder ("pylib") and the backend venv supplies Pillow and
matplotlib. Set the REPORT_PYLIB environment variable to point at such a folder; the default path below is
tried and silently skipped when it does not exist.

Markup inside text blocks:
    [@key] or [@a;@b]   IEEE citation, numbered by first appearance
    {fig:key} {tab:key} {lst:key} figure / table / listing number (e.g. 4.1)
    {sec:key}           "Section 4.2" for a heading that carries a key
Block kinds (content.BLOCKS): h1 h2 h3 p bullets fig table code pagebreak refs. An h1 whose third item is a
letter ("A") starts an appendix; a "code" block copies its lines from the repository file at build time, so
a listing can never drift from the code.
    <b>..</b> <i>..</i> bold / italic
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PYLIB = os.environ.get(
    "REPORT_PYLIB",
    r"C:\Users\zeera\AppData\Local\Temp\claude\2807be3624b28799\10da95a6-9332-43f6-bbff-0c4f5369c859\scratchpad\pylib")
if os.path.isdir(PYLIB):
    sys.path.append(PYLIB)  # appended, so it never shadows packages of the interpreter running this script
sys.path.insert(0, str(HERE))

from docx import Document  # noqa: E402
from docx.enum.section import WD_SECTION  # noqa: E402
from docx.enum.style import WD_STYLE_TYPE  # noqa: E402
from docx.enum.table import WD_TABLE_ALIGNMENT  # noqa: E402
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Inches, Mm, Pt, RGBColor  # noqa: E402
from PIL import Image  # noqa: E402

import content as C  # noqa: E402

TEXT_W_IN = 8.27 - 1.25 - 1.0  # A4 minus margins
BANNED = [r"\bdelve", r"\brobust\b", r"\bseamless", r"\bleverag", r"cutting-edge", r"state-of-the-art",
          r"fast-paced world", r"it is worth noting", r"plays a crucial role", "\u2014"]


# ───────────────────────────── low-level helpers ─────────────────────────────
def set_rfonts(rpr, name):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.insert(0, rf)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), name)


def style_font(style, name, size, bold=None, italic=None, small_caps=None, color=RGBColor(0, 0, 0)):
    style.font.name = name
    set_rfonts(style.element.get_or_add_rPr(), name)
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    if small_caps is not None:
        style.font.small_caps = small_caps
    style.font.color.rgb = color


def run_font(run, name=None, size=None, bold=None, italic=None, small_caps=None, caps=None):
    if name:
        run.font.name = name
        set_rfonts(run._element.get_or_add_rPr(), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if small_caps is not None:
        run.font.small_caps = small_caps
    if caps is not None:
        run.font.all_caps = caps
    return run


def add_field(paragraph, instr, placeholder=""):
    def fld(t):
        e = OxmlElement("w:fldChar")
        e.set(qn("w:fldCharType"), t)
        if t == "begin":
            e.set(qn("w:dirty"), "true")
        return e

    r = paragraph.add_run()
    r._r.append(fld("begin"))
    r = paragraph.add_run()
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r._r.append(it)
    r = paragraph.add_run()
    r._r.append(fld("separate"))
    paragraph.add_run(placeholder)
    r = paragraph.add_run()
    r._r.append(fld("end"))
    if instr.startswith("TOC"):
        # Word leaves this paragraph's mark after the generated entries. Keep it 1 pt tall so that a
        # list which fills its page does not push an empty line (and a blank page) after it.
        pf = paragraph.paragraph_format
        pf.space_before = pf.space_after = Pt(0)
        pf.line_spacing = Pt(1)
        ppr = paragraph._p.get_or_add_pPr()
        rpr = ppr.find(qn("w:rPr"))
        if rpr is None:
            rpr = OxmlElement("w:rPr")
            ppr.append(rpr)
        for tag in ("w:sz", "w:szCs"):
            e = OxmlElement(tag)
            e.set(qn("w:val"), "2")
            rpr.append(e)


def page_number_format(section, fmt, start=None):
    sp = section._sectPr
    pg = sp.find(qn("w:pgNumType"))
    if pg is None:
        pg = OxmlElement("w:pgNumType")
        sp.append(pg)
    pg.set(qn("w:fmt"), fmt)
    if start is not None:
        pg.set(qn("w:start"), str(start))


def footer_page_number(section):
    ft = section.footer
    ft.is_linked_to_previous = False
    p = ft.paragraphs[0]
    p.text = ""
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_field(p, "PAGE", "1")
    for r in p.runs:
        run_font(r, "Times New Roman", 11)


def shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), hex_fill)
    tcPr.append(sh)


def row_flags(row, header=False):
    trPr = row._tr.get_or_add_trPr()
    cs = OxmlElement("w:cantSplit")
    trPr.append(cs)
    if header:
        h = OxmlElement("w:tblHeader")
        trPr.append(h)


def cell_margins(table, top=40, bottom=40, left=80, right=80):
    tblPr = table._tbl.tblPr
    m = OxmlElement("w:tblCellMar")
    for side, v in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        m.append(e)
    tblPr.append(m)


def no_borders(table):
    tblPr = table._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "nil")
        b.append(e)
    tblPr.append(b)


def keep_table_together(table):
    rows = table.rows
    for r in rows[:-1]:
        for c in r.cells:
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True


# ───────────────────────────── document styles ─────────────────────────────
def setup_styles(doc):
    st = doc.styles
    normal = st["Normal"]
    style_font(normal, "Times New Roman", 12)
    pf = normal.paragraph_format
    pf.line_spacing = 1.5
    pf.space_after = Pt(6)
    pf.space_before = Pt(0)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf.widow_control = True

    h1 = st["Heading 1"]
    style_font(h1, "Cambria", 18, bold=False, small_caps=True)
    h1.paragraph_format.page_break_before = True
    h1.paragraph_format.space_before = Pt(0)
    h1.paragraph_format.space_after = Pt(18)
    h1.paragraph_format.line_spacing = 1.15
    h1.paragraph_format.keep_with_next = True
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    h2 = st["Heading 2"]
    style_font(h2, "Georgia", 13, bold=True)
    h2.paragraph_format.space_before = Pt(14)
    h2.paragraph_format.space_after = Pt(6)
    h2.paragraph_format.line_spacing = 1.15
    h2.paragraph_format.keep_with_next = True
    h2.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    h3 = st["Heading 3"]
    style_font(h3, "Georgia", 12, bold=True, italic=False)
    h3.paragraph_format.space_before = Pt(10)
    h3.paragraph_format.space_after = Pt(4)
    h3.paragraph_format.line_spacing = 1.15
    h3.paragraph_format.keep_with_next = True
    h3.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    fh = st.add_style("Front Heading", WD_STYLE_TYPE.PARAGRAPH)
    fh.base_style = normal
    style_font(fh, "Cambria", 18, small_caps=True)
    fh.paragraph_format.space_before = Pt(0)
    fh.paragraph_format.space_after = Pt(18)
    fh.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    fh.paragraph_format.line_spacing = 1.15

    for name, base_font, size, bold in (("Figure Caption", "Times New Roman", 11, False),
                                         ("Table Caption", "Times New Roman", 11, False)):
        s = st.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
        s.base_style = normal
        style_font(s, base_font, size, bold=bold)
        s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        s.paragraph_format.line_spacing = 1.15
        s.paragraph_format.space_before = Pt(4)
        s.paragraph_format.space_after = Pt(12) if name == "Figure Caption" else Pt(4)
    st["Table Caption"].paragraph_format.keep_with_next = True
    lc = st.add_style("Listing Caption", WD_STYLE_TYPE.PARAGRAPH)
    lc.base_style = normal
    style_font(lc, "Times New Roman", 11)
    lc.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    lc.paragraph_format.line_spacing = 1.15
    lc.paragraph_format.space_before = Pt(8)
    lc.paragraph_format.space_after = Pt(3)
    lc.paragraph_format.keep_with_next = True
    code = st.add_style("Code", WD_STYLE_TYPE.PARAGRAPH)
    code.base_style = normal
    style_font(code, "Consolas", 7.5)
    code.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    code.paragraph_format.line_spacing = 1.0
    code.paragraph_format.space_before = Pt(0)
    code.paragraph_format.space_after = Pt(0)
    code.paragraph_format.left_indent = Inches(0.08)
    code.paragraph_format.right_indent = Inches(0.05)
    code.paragraph_format.widow_control = False
    ppr = code.element.get_or_add_pPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), "F3F3F3")
    ppr.append(sh)
    fn = st.add_style("Figure Note", WD_STYLE_TYPE.PARAGRAPH)
    fn.base_style = normal
    style_font(fn, "Times New Roman", 10, color=RGBColor(0x33, 0x33, 0x33))
    fn.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fn.paragraph_format.line_spacing = 1.1
    fn.paragraph_format.space_before = Pt(1)
    fn.paragraph_format.space_after = Pt(12)
    fn.paragraph_format.left_indent = Inches(0.3)
    fn.paragraph_format.right_indent = Inches(0.3)
    normal.paragraph_format.space_after = Pt(4)

    tt = st.add_style("Table Text", WD_STYLE_TYPE.PARAGRAPH)
    tt.base_style = normal
    style_font(tt, "Times New Roman", 10)
    tt.paragraph_format.line_spacing = 1.0
    tt.paragraph_format.space_after = Pt(0)
    tt.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    bl = st["List Bullet"]
    style_font(bl, "Times New Roman", 12)
    bl.paragraph_format.line_spacing = 1.5
    bl.paragraph_format.space_after = Pt(2)
    bl.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    ref = st.add_style("Reference", WD_STYLE_TYPE.PARAGRAPH)
    ref.base_style = normal
    style_font(ref, "Times New Roman", 10.5)
    ref.paragraph_format.line_spacing = 1.0
    ref.paragraph_format.space_after = Pt(4)
    ref.paragraph_format.left_indent = Inches(0.45)
    ref.paragraph_format.first_line_indent = Inches(-0.45)
    ref.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

    # TOC entry styles (Word's built-in names are lower-case "toc N")
    for lvl, font, size, bold, indent in ((1, "Georgia", 12, True, 0.0), (2, "Times New Roman", 11.5, False, 0.3),
                                          (3, "Times New Roman", 11, False, 0.0)):
        s = st.add_style(f"TOC {lvl}", WD_STYLE_TYPE.PARAGRAPH)
        s.element.find(qn("w:name")).set(qn("w:val"), f"toc {lvl}")
        if s.element.get(qn("w:customStyle")) is not None:
            del s.element.attrib[qn("w:customStyle")]  # a built-in style, so Word's TOC field uses it
        s.base_style = normal
        style_font(s, font, size, bold=bold)
        s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        s.paragraph_format.line_spacing = 1.15 if lvl < 3 else 1.0
        s.paragraph_format.space_before = Pt(6 if lvl == 1 else 0)
        s.paragraph_format.space_after = Pt(3 if lvl < 3 else 2)
        s.paragraph_format.left_indent = Inches(indent)
        s.paragraph_format.tab_stops.add_tab_stop(Inches(TEXT_W_IN - 0.02), alignment=2, leader=1)  # right, dots


# ───────────────────────────── markup resolution ─────────────────────────────
class Ctx:
    def __init__(self):
        self.cites: dict[str, int] = {}
        self.figs: dict[str, str] = {}
        self.tabs: dict[str, str] = {}
        self.lsts: dict[str, str] = {}
        self.secs: dict[str, str] = {}
        self.tmp: Path = HERE / "out"

    def cite(self, keys):
        nums = []
        for k in keys:
            k = k.strip().lstrip("@")
            if k not in C.REFS:
                raise KeyError(f"unknown reference key {k!r}")
            if k not in self.cites:
                self.cites[k] = len(self.cites) + 1
            nums.append(self.cites[k])
        return ", ".join(f"[{n}]" for n in nums)

    def resolve(self, text):
        text = re.sub(r"\[(@[^\]]+)\]", lambda m: self.cite(m.group(1).split(";")), text)
        text = re.sub(r"\{fig:([\w-]+)\}", lambda m: self.figs[m.group(1)], text)
        text = re.sub(r"\{tab:([\w-]+)\}", lambda m: self.tabs[m.group(1)], text)
        text = re.sub(r"\{lst:([\w-]+)\}", lambda m: self.lsts[m.group(1)], text)
        text = re.sub(r"\{sec:([\w-]+)\}", lambda m: self.secs[m.group(1)], text)
        return text


def check_style(text, where):
    for pat in BANNED:
        if re.search(pat, text, flags=re.I):
            raise ValueError(f"banned phrase {pat!r} in {where}: {text[:120]}")


def add_rich(paragraph, text, size=None, font=None):
    """Add text with <b>/<i> markup to a paragraph."""
    text = re.sub(r'"([^"]*)"', r"“\1”", text)  # typographic double quotes
    text = re.sub(r"(?<=\w)'(?=\w)|(?<=s)'(?=\s)", "’", text)  # apostrophes
    for part in re.split(r"(<b>.*?</b>|<i>.*?</i>)", text):
        if not part:
            continue
        if part.startswith("<b>"):
            r = paragraph.add_run(part[3:-4])
            r.bold = True
        elif part.startswith("<i>"):
            r = paragraph.add_run(part[3:-4])
            r.italic = True
        else:
            r = paragraph.add_run(part)
        if size or font:
            run_font(r, font, size)


# ───────────────────────────── front matter ─────────────────────────────
def cover(doc, repo, logo):
    def para(text="", size=12, font="Times New Roman", bold=False, after=0, before=0, caps=False):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.line_spacing = 1.15
        if text:
            run_font(p.add_run(text), font, size, bold=bold, caps=caps)
        return p

    p = para(before=30)
    p.add_run().add_picture(str(logo), width=Inches(1.58))
    para(C.TITLE, size=19.5, font="Georgia", bold=True, before=26, after=26)
    para("PROJECT SUPERVISOR", size=12, font="Georgia", bold=True, after=4)
    para(C.SUPERVISOR, size=12, after=36)
    para("PROJECT TEAM", size=12, font="Georgia", bold=True, after=4)
    t = doc.add_table(rows=len(C.TEAM), cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    no_borders(t)
    for i, (name, rid) in enumerate(C.TEAM):
        for j, txt in enumerate((name, rid)):
            c = t.cell(i, j)
            c.width = Inches(1.9 if j == 0 else 1.1)
            cp = c.paragraphs[0]
            cp.paragraph_format.space_after = Pt(2)
            cp.paragraph_format.line_spacing = 1.15
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            run_font(cp.add_run(txt), "Times New Roman", 12)
    para(C.DEGREE_LINE, size=10, before=10, after=0).paragraph_format.line_spacing = 1.5
    para("FAST SCHOOL OF COMPUTING", size=12, before=46, after=4)
    para("NATIONAL UNIVERSITY OF COMPUTER AND EMERGING SCIENCES", size=10, after=4)
    para("KARACHI CAMPUS", size=10, after=4)
    para(C.MONTH_YEAR, size=10, after=0)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def approval(doc):
    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(30)
    t = doc.add_table(rows=2 + len(C.TEAM), cols=3)
    t.style = doc.styles["Table Grid"]
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    widths = (Inches(1.45), Inches(1.65), Inches(1.0))

    def put(r, c, txt, align=WD_ALIGN_PARAGRAPH.CENTER):
        cell = t.cell(r, c)
        p = cell.paragraphs[0]
        p.alignment = align
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.line_spacing = 1.0
        run_font(p.add_run(txt), "Times New Roman", 12)

    sup = t.cell(0, 1).merge(t.cell(0, 2))
    put(0, 0, "Project Supervisor")
    put(0, 1, C.SUPERVISOR)
    team_label = t.cell(1, 0).merge(t.cell(len(C.TEAM), 0))
    put(1, 0, "Project Team")
    for i, (name, rid) in enumerate(C.TEAM):
        put(1 + i, 1, name, WD_ALIGN_PARAGRAPH.LEFT)
        put(1 + i, 2, rid, WD_ALIGN_PARAGRAPH.RIGHT)
    last = 1 + len(C.TEAM)
    t.cell(last, 1).merge(t.cell(last, 2))
    put(last, 0, "Submission Date")
    put(last, 1, C.SUBMISSION_DATE)
    for row in t.rows:
        for i, c in enumerate(row.cells):
            c.width = widths[min(i, 2)]
    _ = (sup, team_label)

    # as in the template: no rules between the team members, nor between a name and its roll number
    def cell_border(cell, **sides):
        tcPr = cell._tc.get_or_add_tcPr()
        b = OxmlElement("w:tcBorders")
        for side, val in sides.items():
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), val)
            b.append(e)
        tcPr.append(b)

    n = len(C.TEAM)
    for i in range(n):
        r = 1 + i
        vert = {"top": "nil"} if i > 0 else {}
        if i < n - 1:
            vert["bottom"] = "nil"
        cell_border(t.cell(r, 1), right="nil", **vert)
        cell_border(t.cell(r, 2), left="nil", **vert)

    for _i in range(5):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Inches(0.1)
    run_font(p.add_run(C.SUPERVISOR), "Georgia", 12, bold=True)
    run_font(p.add_run("        ______________________________"), "Times New Roman", 12)
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.55)
    run_font(p.add_run("Supervisor"), "Georgia", 12, bold=True)
    for _i in range(7):
        doc.add_paragraph()
    for txt, size in (("FAST SCHOOL OF COMPUTING", 12), ("NATIONAL UNIVERSITY OF COMPUTER AND EMERGING SCIENCES", 10),
                      ("KARACHI CAMPUS", 10)):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.15
        run_font(p.add_run(txt), "Times New Roman", size)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    # page 3 of the template is intentionally blank
    doc.add_paragraph()


def front_heading(doc, text, new_page=False):
    p = doc.add_paragraph(style="Front Heading")
    if new_page:
        p.paragraph_format.page_break_before = True
    p.add_run(text)
    return p


# ───────────────────────────── body blocks ─────────────────────────────
def chapter_label(b, n):
    """(label, next chapter count) for an h1 block: "3" for a chapter, "A" for an appendix, None if unnumbered."""
    mark = b[2] if len(b) > 2 else False
    if isinstance(mark, str):
        return mark, n
    if mark:
        return str(n + 1), n + 1
    return None, n


def number_pass(ctx: Ctx):
    n = 0
    ch = None
    nfig = ntab = nlst = 0
    h2 = h3 = 0
    for b in C.BLOCKS:
        kind = b[0]
        if kind == "h1":
            label, n = chapter_label(b, n)
            if label is not None:
                ch = label
                nfig = ntab = nlst = 0
                h2 = h3 = 0
                if len(b) > 3:
                    ctx.secs[b[3]] = ("Appendix " if isinstance(b[2], str) else "Chapter ") + ch
        elif kind == "h2":
            h2 += 1
            h3 = 0
            if len(b) > 2:
                ctx.secs[b[2]] = f"Section {ch}.{h2}"
        elif kind == "h3":
            h3 += 1
            if len(b) > 2:
                ctx.secs[b[2]] = f"Section {ch}.{h2}.{h3}"
        elif kind == "fig":
            nfig += 1
            ctx.figs[b[1]] = f"{ch}.{nfig}"
        elif kind == "table":
            ntab += 1
            ctx.tabs[b[1]] = f"{ch}.{ntab}"
        elif kind == "code":
            nlst += 1
            ctx.lsts[b[1]] = f"{ch}.{nlst}"


def make_pair(a: Path, b: Path, out: Path) -> Path:
    """Two screenshots side by side with (a) / (b) labels under each, as one image."""
    from PIL import ImageDraw, ImageFont
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    # drop the left navigation sidebar (about 8 % of the 1600 px UI) so the page content is larger;
    # only when that strip really is the light sidebar (the focus view has video there instead)
    from PIL import ImageStat

    def drop_sidebar(im):
        x = round(im.width * 0.078)
        st = ImageStat.Stat(im.crop((0, round(im.height * 0.15), x, round(im.height * 0.85))).convert("L"))
        return im.crop((x, 0, im.width, im.height)) if st.mean[0] > 225 and st.stddev[0] < 30 else im

    ia, ib = drop_sidebar(ia), drop_sidebar(ib)
    h = min(ia.height, ib.height)
    ia = ia.resize((round(ia.width * h / ia.height), h))
    ib = ib.resize((round(ib.width * h / ib.height), h))
    gap, lab = 40, 70
    canvas = Image.new("RGB", (ia.width + ib.width + gap, h + lab), "white")
    canvas.paste(ia, (0, 0))
    canvas.paste(ib, (ia.width + gap, 0))
    d = ImageDraw.Draw(canvas)
    for x0, x1 in ((0, ia.width), (ia.width + gap, ia.width + gap + ib.width)):
        d.rectangle([x0, 0, x1 - 1, h - 1], outline=(150, 150, 150), width=2)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/times.ttf", 44)
    except OSError:
        font = ImageFont.load_default()
    for label, x0, w in (("(a)", 0, ia.width), ("(b)", ia.width + gap, ib.width)):
        tw = d.textlength(label, font=font)
        d.text((x0 + (w - tw) / 2, h + 12), label, fill="black", font=font)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


def resolve_image(spec, repo, shots, diagrams, tmp: Path):
    if spec[0] == "pair":
        a, b = shots / spec[1], shots / spec[2]
        for p in (a, b):
            if not p.is_file():
                raise FileNotFoundError(p)
        return make_pair(a, b, tmp / f"pair_{Path(spec[1]).stem}__{Path(spec[2]).stem}.png")
    root, rel = spec
    base = {"repo": repo, "shots": shots, "diag": diagrams}[root]
    p = base / rel
    if not p.is_file():
        raise FileNotFoundError(p)
    return p


def split_caption(text):
    """Short title (goes into the List of Figures) and the remaining detail."""
    m = re.search(r"(?<=[A-Za-z0-9)\]\"%])\.\s+(?=[A-Z(])", text)
    if not m:
        return text.rstrip("."), ""
    return text[:m.start()], text[m.end():]


def add_figure(doc, ctx, key, spec, caption, width_in, max_h_in, repo, shots, diagrams):
    path = resolve_image(spec, repo, shots, diagrams, ctx.tmp)
    w, h = Image.open(path).size
    width = min(width_in, TEXT_W_IN, max_h_in * w / h)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0
    p.add_run().add_picture(str(path), width=Inches(width))
    text = ctx.resolve(caption)
    check_style(text, f"caption {key}")
    title, detail = split_caption(text)
    cp = doc.add_paragraph(style="Figure Caption")
    r = cp.add_run(f"Figure {ctx.figs[key]}: ")
    r.bold = True
    add_rich(cp, title)
    if detail:
        cp.paragraph_format.keep_with_next = True
        cp.paragraph_format.space_after = Pt(0)
        dp = doc.add_paragraph(style="Figure Note")
        add_rich(dp, detail)


def add_table(doc, ctx, key, caption, header, rows, widths, font_size=10):
    cp = doc.add_paragraph(style="Table Caption")
    text = ctx.resolve(caption)
    check_style(text, f"table caption {key}")
    title, detail = split_caption(text)  # short title goes into the List of Tables, detail under the table
    r = cp.add_run(f"Table {ctx.tabs[key]}: ")
    r.bold = True
    add_rich(cp, title)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = doc.styles["Table Grid"]
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    cell_margins(t)
    total = sum(widths)
    scale = min(1.0, TEXT_W_IN / total)
    for ri, row in enumerate([header] + rows):
        tr = t.rows[ri]
        row_flags(tr, header=(ri == 0))
        for ci, val in enumerate(row):
            c = tr.cells[ci]
            c.width = Inches(widths[ci] * scale)
            p = c.paragraphs[0]
            p.style = doc.styles["Table Text"]
            txt = ctx.resolve(str(val))
            check_style(txt, f"table {key}")
            if ri == 0:
                rr = p.add_run(txt)
                rr.bold = True
                run_font(rr, size=font_size)
                shade(c, "D9D9D9")
            else:
                add_rich(p, txt, size=font_size)
    if len(rows) <= 9:  # longer tables may break across pages; their header row repeats
        keep_table_together(t)
    if detail:
        for c in t.rows[-1].cells:  # keep the source note on the same page as the table's last row
            for p in c.paragraphs:
                p.paragraph_format.keep_with_next = True
        dp = doc.add_paragraph(style="Figure Note")
        dp.paragraph_format.space_before = Pt(3)
        add_rich(dp, detail)
        return
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)
    sp.paragraph_format.line_spacing = 1.0


def add_heading(doc, ctx, level, text, label, counters):
    """counters = [chapter label or None, h2 count, h3 count]."""
    if level == 1:
        counters[0], counters[1], counters[2] = label, 0, 0
        if label is None:
            title = text
        elif label.isdigit():
            title = f"{label}  {text}"
        else:
            title = f"Appendix {label}  {text}"
    elif level == 2:
        counters[1] += 1
        counters[2] = 0
        title = f"{counters[0]}.{counters[1]}  {text}"
    else:
        counters[2] += 1
        title = f"{counters[0]}.{counters[1]}.{counters[2]}  {text}"
    check_style(title, "heading")
    doc.add_paragraph(title, style=f"Heading {level}")


def read_code(repo: Path, rel: str, segments):
    """Lines of ``rel`` between each (start, end) pair of marker substrings, inclusive, dedented together.

    A marker is a substring of the first / last line wanted; the search for each segment starts where the
    previous one ended. Segments are joined by a "# ..." line. Raises when a marker is missing, so a listing
    breaks the build instead of silently showing stale code.
    """
    import textwrap
    src = (repo / rel).read_text(encoding="utf-8").splitlines()
    out, pos = [], 0
    for k, (start, end) in enumerate(segments):
        def hit(marker, line):  # "^text" = the whole line (trailing space ignored), else a substring
            return line.rstrip() == marker[1:] if marker.startswith("^") else marker in line

        i = next((n for n in range(pos, len(src)) if hit(start, src[n])), None)
        if i is None:
            raise ValueError(f"listing marker {start!r} not found in {rel}")
        j = next((n for n in range(i, len(src)) if hit(end, src[n])), None)
        if j is None:
            raise ValueError(f"listing end marker {end!r} not found in {rel}")
        chunk = textwrap.dedent("\n".join(src[i:j + 1])).splitlines()
        if k:
            out.append("# ...")
        out += chunk
        pos = j + 1
    while out and not out[-1].strip():
        out.pop()
    return out


def add_code(doc, ctx, key, rel, segments, caption, repo):
    lines = read_code(repo, rel, segments)
    text = ctx.resolve(caption)
    check_style(text, f"listing caption {key}")
    title, detail = split_caption(text)
    cp = doc.add_paragraph(style="Listing Caption")
    r = cp.add_run(f"Listing {ctx.lsts[key]}: ")
    r.bold = True
    add_rich(cp, title)
    for n, line in enumerate(lines):
        p = doc.add_paragraph(style="Code")
        p.add_run(line if line else " ")
        if n == 0:
            p.paragraph_format.space_before = Pt(3)
        if n < min(4, len(lines) - 1):  # the caption never sits alone at the foot of a page
            p.paragraph_format.keep_with_next = True
    dp = doc.add_paragraph(style="Figure Note")
    dp.paragraph_format.space_before = Pt(3)
    dp.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    dp.paragraph_format.left_indent = Inches(0.08)
    add_rich(dp, (detail + " " if detail else "") + f"Source: {rel} ({len(lines)} lines shown).")
    return len(lines)


def body(doc, ctx, repo, shots, diagrams):
    counters = [None, 0, 0]
    nchap = 0
    code_lines = 0
    for b in C.BLOCKS:
        kind = b[0]
        if kind == "h1":
            label, nchap = chapter_label(b, nchap)
            add_heading(doc, ctx, 1, b[1], label, counters)
        elif kind == "h2":
            add_heading(doc, ctx, 2, b[1], None, counters)
        elif kind == "h3":
            add_heading(doc, ctx, 3, b[1], None, counters)
        elif kind == "code":
            _, key, rel, segments, caption = b[:5]
            code_lines += add_code(doc, ctx, key, rel, segments, caption, repo)
        elif kind == "p":
            text = ctx.resolve(b[1])
            check_style(text, "paragraph")
            p = doc.add_paragraph()
            add_rich(p, text)
        elif kind == "bullets":
            for item in b[1]:
                text = ctx.resolve(item)
                check_style(text, "bullet")
                p = doc.add_paragraph(style="List Bullet")
                add_rich(p, text)
        elif kind == "fig":
            _, key, spec, caption, width = b[:5]
            max_h = b[5] if len(b) > 5 else 7.2
            add_figure(doc, ctx, key, spec, caption, width, max_h, repo, shots, diagrams)
        elif kind == "table":
            _, key, caption, header, rows, widths = b[:6]
            fs = b[6] if len(b) > 6 else 10
            add_table(doc, ctx, key, caption, header, rows, widths, fs)
        elif kind == "pagebreak":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif kind == "refs":
            add_heading(doc, ctx, 1, "References", None, counters)
            order = sorted(ctx.cites.items(), key=lambda kv: kv[1])
            unused = [k for k in C.REFS if k not in ctx.cites]
            if unused:
                print("note: references defined but not cited (left out):", ", ".join(unused))
            for key, n in order:
                p = doc.add_paragraph(style="Reference")
                p.add_run(f"[{n}]\t")
                add_rich(p, re.sub(r'"([^"]*)"', "“\\1”", C.REFS[key]))  # typographic quotes
                p.paragraph_format.tab_stops.add_tab_stop(Inches(0.45))
        else:
            raise ValueError(kind)
    print("listing lines:", code_lines)


# ───────────────────────────── main ─────────────────────────────
def newest_shots(repo: Path) -> Path:
    runs = sorted((repo / "backend/storage/demo_recording").glob("*/screenshots"))
    if not runs:
        raise FileNotFoundError("no demo_recording/*/screenshots folder")
    return runs[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="C:/Projects/Omni Track")
    ap.add_argument("--shots-dir", default=None, help="screenshots folder of a demo recording (default: newest)")
    ap.add_argument("--diagrams", default=str(HERE / "diagrams"))
    ap.add_argument("--logo", default=str(HERE / "tpl" / "nu_logo.png"))
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    repo = Path(a.repo)
    shots = Path(a.shots_dir) if a.shots_dir else newest_shots(repo)
    out = Path(a.out) if a.out else repo / "docs/report/FYP2_Final_Report_OmniTrack.docx"
    print("screenshots:", shots)

    doc = Document()
    setup_styles(doc)
    s1 = doc.sections[0]
    s1.page_width, s1.page_height = Mm(210), Mm(297)
    s1.left_margin, s1.right_margin = Inches(1.25), Inches(1.0)
    s1.top_margin, s1.bottom_margin = Inches(1.0), Inches(1.0)
    s1.footer_distance = Inches(0.5)
    page_number_format(s1, "lowerRoman", 1)

    ctx = Ctx()
    number_pass(ctx)

    cover(doc, repo, Path(a.logo))
    approval(doc)

    # Section 2: abstract, contents, lists (roman numbers continue from the cover pages)
    s2 = doc.add_section(WD_SECTION.NEW_PAGE)
    footer_page_number(s2)
    page_number_format(s2, "lowerRoman")
    front_heading(doc, "Abstract")
    for para in C.ABSTRACT:
        text = ctx.resolve(para)
        check_style(text, "abstract")
        p = doc.add_paragraph()
        add_rich(p, text)
    words = sum(len(re.findall(r"\b\w[\w.-]*\b", p)) for p in C.ABSTRACT)
    print("abstract words:", words)
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    run_font(p.add_run("Keywords: "), bold=True)
    p.add_run(C.KEYWORDS)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    front_heading(doc, "Contents")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_after = Pt(0)
    run_font(p.add_run("Page"), "Georgia", 12, bold=True)
    p = doc.add_paragraph()
    add_field(p, 'TOC \\o "1-2" \\h \\z \\u', "Right-click and choose Update Field to build the table of contents.")
    front_heading(doc, "List of Figures", True)
    p = doc.add_paragraph()
    add_field(p, 'TOC \\h \\z \\t "Figure Caption,3"', "Update this field to list the figures.")
    front_heading(doc, "List of Tables", True)
    p = doc.add_paragraph()
    add_field(p, 'TOC \\h \\z \\t "Table Caption,3"', "Update this field to list the tables.")
    if ctx.lsts:
        front_heading(doc, "List of Listings", True)
        p = doc.add_paragraph()
        add_field(p, 'TOC \\h \\z \\t "Listing Caption,3"', "Update this field to list the code listings.")
    if getattr(C, "ABBREVIATIONS", None):
        front_heading(doc, "List of Abbreviations", True)
        t = doc.add_table(rows=len(C.ABBREVIATIONS), cols=2)
        no_borders(t)
        t.autofit = False
        for i, (ab, meaning) in enumerate(sorted(C.ABBREVIATIONS, key=lambda x: x[0].lower())):
            for j, (txt, w) in enumerate(((ab, 1.25), (meaning, TEXT_W_IN - 1.25))):
                c = t.cell(i, j)
                c.width = Inches(w)
                cp = c.paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                cp.paragraph_format.space_after = Pt(1)
                cp.paragraph_format.line_spacing = 1.15
                rr = cp.add_run(txt)
                run_font(rr, "Times New Roman", 11, bold=(j == 0))

    # Section 3: chapters, arabic numbers from 1
    s3 = doc.add_section(WD_SECTION.NEW_PAGE)
    footer_page_number(s3)
    page_number_format(s3, "decimal", 1)
    body(doc, ctx, repo, shots, Path(a.diagrams))

    # section 1 (cover, approval, blank page) carries no visible page number. Use doc.sections[0]: after
    # add_section() the handle s1 points at the document's last sectPr (the chapters), not the first section.
    first = doc.sections[0]
    first.footer.is_linked_to_previous = False
    for p in first.footer.paragraphs:
        p.text = ""

    core = doc.core_properties
    core.title = "OmniTrack AI: FYP-II Final Report"
    core.author = "Zeerak Shahzad, Asad Arif, Hassaan Akhtar"
    core.subject = "Final Year Project II report, FAST-NUCES Karachi"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    print("figures:", len(ctx.figs), "tables:", len(ctx.tabs), "listings:", len(ctx.lsts),
          "references:", len(ctx.cites))
    print("wrote", out)


if __name__ == "__main__":
    main()
