#!/usr/bin/env python3
"""Generate PROJECT_DOCUMENTATION.docx — complete enterprise engineering report.

Builds a professionally styled Microsoft Word (.docx) document mirroring the full
technical substance of PROJECT_DOCUMENT.md plus the dedicated Independent
Evaluation & Reproducibility chapter (docs/INTERVIEWER_EVALUATION_GUIDE.md),
including custom cover page, automatic Word TOC, 12 high-DPI vector diagrams
(docs/diagrams/*.png), and 5 authentic UI screenshots (docs/screenshots/*.png).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
DIAGRAMS_DIR = ROOT / "docs" / "diagrams"
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"
OUTPUT_DOCX = ROOT / "PROJECT_DOCUMENTATION.docx"

# Enterprise AI Infrastructure / Hardware Observability Palette
HEX_CHARCOAL = "0B1220"
HEX_NAVY = "0F1D3A"
HEX_SLATE_DARK = "1E293B"
HEX_SLATE_MUTED = "475569"
HEX_CYAN = "0891B2"
HEX_CYAN_LIGHT = "22D3EE"
HEX_BLUE = "2563EB"
HEX_VIOLET = "6D28D9"
HEX_EMERALD = "059669"
HEX_AMBER = "D97706"
HEX_ROSE = "DC2626"
HEX_BORDER = "CBD5E1"
HEX_ROW_ALT = "F8FAFC"
HEX_CODE_BG = "0F172A"

RGB_NAVY = RGBColor(0x0F, 0x1D, 0x3A)
RGB_CHARCOAL = RGBColor(0x0B, 0x12, 0x20)
RGB_BODY = RGBColor(0x1E, 0x29, 0x3B)
RGB_MUTED = RGBColor(0x47, 0x55, 0x69)
RGB_CYAN = RGBColor(0x08, 0x91, 0xB2)
RGB_CYAN_BRIGHT = RGBColor(0x67, 0xE8, 0xF9)
RGB_BLUE = RGBColor(0x25, 0x63, 0xEB)
RGB_VIOLET = RGBColor(0x6D, 0x28, 0xD9)
RGB_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RGB_LIGHT_SLATE = RGBColor(0xCB, 0xD5, 0xE1)

FONT_BODY = "Liberation Sans"
FONT_MONO = "DejaVu Sans Mono"
CONTENT_WIDTH_IN = 7.0  # 8.5" Letter minus 0.75" left & right margins


# ---------------------------------------------------------------------------
# Low-level OOXML helpers
# ---------------------------------------------------------------------------
def set_cell_shading(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top: int = 85, bottom: int = 85, left: int = 115, right: int = 115) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_cell_borders(cell, **edges: tuple[str, str, str]) -> None:
    """edges maps side ('top','bottom','left','right') -> (val, sz, color)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for side, (val, sz, color) in edges.items():
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        if sz:
            el.set(qn("w:sz"), sz)
        if color:
            el.set(qn("w:color"), color)
        el.set(qn("w:space"), "0")
        tcBorders.append(el)
    tcPr.append(tcBorders)


def set_table_borders(table, color: str = HEX_BORDER) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="6" w:space="0" w:color="{HEX_NAVY}"/>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="{HEX_NAVY}"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def set_paragraph_bottom_border(paragraph, color: str = HEX_CYAN, sz: str = "12") -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f"</w:pBdr>"
    )
    pPr.append(pBdr)


def add_field(paragraph, field_text: str, font_size: float = 8.5, color: RGBColor = RGB_MUTED, bold: bool = False) -> None:
    run_begin = paragraph.add_run()
    run_begin.font.name = FONT_BODY
    run_begin.font.size = Pt(font_size)
    run_begin.font.color.rgb = color
    run_begin.bold = bold
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run_begin._r.append(fld_begin)

    run_instr = paragraph.add_run()
    run_instr.font.name = FONT_BODY
    run_instr.font.size = Pt(font_size)
    run_instr.font.color.rgb = color
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_text} "
    run_instr._r.append(instr)

    run_sep = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run_sep._r.append(fld_sep)

    run_placeholder = paragraph.add_run("1")
    run_placeholder.font.name = FONT_BODY
    run_placeholder.font.size = Pt(font_size)
    run_placeholder.font.color.rgb = color
    run_placeholder.bold = bold

    run_end = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run_end._r.append(fld_end)


def enable_update_fields_on_open(doc: Document) -> None:
    settings = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)


# ---------------------------------------------------------------------------
# High-level document builder
# ---------------------------------------------------------------------------
class DocBuilder:
    def __init__(self) -> None:
        self.doc = Document()
        self.figure_num = 0
        self.table_num = 0
        self._configure_page_and_styles()

    def _configure_page_and_styles(self) -> None:
        sec = self.doc.sections[0]
        sec.page_width = Inches(8.5)
        sec.page_height = Inches(11.0)
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.75)
        sec.right_margin = Inches(0.75)
        sec.different_first_page_header_footer = True

        # Normal style
        normal = self.doc.styles["Normal"]
        normal.font.name = FONT_BODY
        normal.font.size = Pt(9.8)
        normal.font.color.rgb = RGB_BODY
        normal.paragraph_format.space_after = Pt(5.5)
        normal.paragraph_format.line_spacing = 1.18

        # Heading styles
        h1 = self.doc.styles["Heading 1"]
        h1.font.name = FONT_BODY
        h1.font.size = Pt(16.5)
        h1.font.bold = True
        h1.font.color.rgb = RGB_NAVY
        h1.paragraph_format.space_before = Pt(14)
        h1.paragraph_format.space_after = Pt(7)
        h1.paragraph_format.keep_with_next = True

        h2 = self.doc.styles["Heading 2"]
        h2.font.name = FONT_BODY
        h2.font.size = Pt(12.2)
        h2.font.bold = True
        h2.font.color.rgb = RGB_BLUE
        h2.paragraph_format.space_before = Pt(11)
        h2.paragraph_format.space_after = Pt(4.5)
        h2.paragraph_format.keep_with_next = True

        h3 = self.doc.styles["Heading 3"]
        h3.font.name = FONT_BODY
        h3.font.size = Pt(10.5)
        h3.font.bold = True
        h3.font.color.rgb = RGB_CYAN
        h3.paragraph_format.space_before = Pt(8)
        h3.paragraph_format.space_after = Pt(3)
        h3.paragraph_format.keep_with_next = True

        # Running Header & Footer (pages 2+)
        header = sec.header
        hp = header.paragraphs[0]
        hp.paragraph_format.space_after = Pt(4)
        r1 = hp.add_run("Local Linux Hardware Q&A Assistant")
        r1.font.name = FONT_BODY
        r1.font.size = Pt(8.2)
        r1.font.bold = True
        r1.font.color.rgb = RGB_NAVY
        r2 = hp.add_run("   |   Engineering Architecture, Evaluation & Reproducibility Report")
        r2.font.name = FONT_BODY
        r2.font.size = Pt(8.2)
        r2.font.color.rgb = RGB_MUTED
        set_paragraph_bottom_border(hp, color=HEX_CYAN, sz="8")

        footer = sec.footer
        fp = footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        fp.paragraph_format.space_before = Pt(4)
        pPr = fp._p.get_or_add_pPr()
        pPr.append(
            parse_xml(
                f'<w:pBdr {nsdecls("w")}>'
                f'  <w:top w:val="single" w:sz="4" w:space="4" w:color="{HEX_BORDER}"/>'
                f"</w:pBdr>"
            )
        )
        rf1 = fp.add_run("hwassistant v0.1.0  ·  Local-Only (127.0.0.1)  ·  Zero Cloud Egress        Page ")
        rf1.font.name = FONT_BODY
        rf1.font.size = Pt(8.2)
        rf1.font.color.rgb = RGB_MUTED
        add_field(fp, "PAGE", font_size=8.2, color=RGB_NAVY, bold=True)
        rf2 = fp.add_run(" of ")
        rf2.font.name = FONT_BODY
        rf2.font.size = Pt(8.2)
        rf2.font.color.rgb = RGB_MUTED
        add_field(fp, "NUMPAGES", font_size=8.2, color=RGB_NAVY, bold=True)

        enable_update_fields_on_open(self.doc)

    def add_rich_runs(
        self,
        p,
        text: str,
        base_size: float = 9.8,
        base_color: RGBColor = RGB_BODY,
        bold: bool = False,
        italic: bool = False,
    ) -> None:
        """Render inline **bold**, *italic*, and `code` spans (including nested `code` inside bold)."""
        i = 0
        n = len(text)
        while i < n:
            if text.startswith("**", i):
                end = text.find("**", i + 2)
                if end != -1:
                    self.add_rich_runs(
                        p,
                        text[i + 2 : end],
                        base_size=base_size,
                        base_color=base_color,
                        bold=True,
                        italic=italic,
                    )
                    i = end + 2
                    continue
            if text[i] == "`":
                end = text.find("`", i + 1)
                if end != -1:
                    r = p.add_run(text[i + 1 : end])
                    r.font.name = FONT_MONO
                    r.font.size = Pt(max(base_size - 1.0, 8.0))
                    r.font.bold = bold
                    r.font.italic = italic
                    r.font.color.rgb = RGB_NAVY
                    i = end + 1
                    continue
            if text[i] == "*" and not text.startswith("**", i):
                end = text.find("*", i + 1)
                if end != -1 and (end == i + 1 or text[i + 1] != " "):
                    self.add_rich_runs(
                        p,
                        text[i + 1 : end],
                        base_size=base_size,
                        base_color=base_color,
                        bold=bold,
                        italic=True,
                    )
                    i = end + 1
                    continue
            # Find next special token
            next_b = text.find("**", i)
            next_c = text.find("`", i)
            next_i = text.find("*", i)
            candidates = [x for x in (next_b, next_c, next_i) if x != -1]
            nxt = min(candidates) if candidates else n
            if nxt == i:
                nxt = i + 1
            r = p.add_run(text[i:nxt])
            r.font.name = FONT_BODY
            r.font.size = Pt(base_size)
            r.font.bold = bold
            r.font.italic = italic
            r.font.color.rgb = base_color
            i = nxt

    def h1(self, title: str, page_break_before: bool = False) -> None:
        if page_break_before:
            self.doc.add_page_break()
        p = self.doc.add_heading(title, level=1)
        set_paragraph_bottom_border(p, color=HEX_CYAN, sz="10")

    def h2(self, title: str) -> None:
        self.doc.add_heading(title, level=2)

    def h3(self, title: str) -> None:
        self.doc.add_heading(title, level=3)

    def para(self, text: str, space_after: float = 5.5) -> None:
        p = self.doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        self.add_rich_runs(p, text)

    def bullets(self, items: Iterable[str]) -> None:
        for item in items:
            p = self.doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3.0)
            p.paragraph_format.line_spacing = 1.15
            self.add_rich_runs(p, item, base_size=9.5)

    def numbered(self, items: Iterable[str]) -> None:
        for idx, item in enumerate(items, start=1):
            p = self.doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.26)
            p.paragraph_format.first_line_indent = Inches(-0.26)
            p.paragraph_format.space_after = Pt(3.5)
            p.paragraph_format.line_spacing = 1.15
            r_num = p.add_run(f"{idx}. ")
            r_num.font.name = FONT_BODY
            r_num.font.size = Pt(9.5)
            r_num.font.bold = True
            r_num.font.color.rgb = RGB_BLUE
            self.add_rich_runs(p, item, base_size=9.5)

    def callout(self, title: str, body_lines: list[str], tone: str = "info") -> None:
        palette = {
            "info": (HEX_BLUE, "EFF6FF", RGBColor(0x1E, 0x3A, 0x8A)),
            "cyan": (HEX_CYAN, "ECFEFF", RGBColor(0x15, 0x5E, 0x75)),
            "warn": (HEX_AMBER, "FFFBEB", RGBColor(0x92, 0x40, 0x0E)),
            "security": (HEX_ROSE, "FEF2F2", RGBColor(0x99, 0x1B, 0x1B)),
            "success": (HEX_EMERALD, "ECFDF5", RGBColor(0x06, 0x5F, 0x46)),
            "violet": (HEX_VIOLET, "F5F3FF", RGBColor(0x4C, 0x1D, 0x95)),
        }
        accent, bg, title_rgb = palette.get(tone, palette["info"])
        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        cell = tbl.cell(0, 0)
        cell.width = Inches(CONTENT_WIDTH_IN)
        set_cell_shading(cell, bg)
        set_cell_margins(cell, top=100, bottom=100, left=160, right=140)
        set_cell_borders(
            cell,
            left=("single", "24", accent),
            top=("single", "4", HEX_BORDER),
            bottom=("single", "4", HEX_BORDER),
            right=("single", "4", HEX_BORDER),
        )
        set_row_cant_split(tbl.rows[0])

        p0 = cell.paragraphs[0]
        p0.paragraph_format.space_after = Pt(3)
        rt = p0.add_run(title)
        rt.font.name = FONT_BODY
        rt.font.size = Pt(9.8)
        rt.font.bold = True
        rt.font.color.rgb = title_rgb

        for idx, line in enumerate(body_lines):
            p = cell.add_paragraph()
            p.paragraph_format.space_after = Pt(2 if idx < len(body_lines) - 1 else 0)
            p.paragraph_format.line_spacing = 1.15
            self.add_rich_runs(p, line, base_size=9.2, base_color=RGB_BODY)

        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    def code_block(self, code: str, caption: str | None = None) -> None:
        if caption:
            pc = self.doc.add_paragraph()
            pc.paragraph_format.space_before = Pt(3)
            pc.paragraph_format.space_after = Pt(2)
            pc.paragraph_format.keep_with_next = True
            rc = pc.add_run(caption)
            rc.font.name = FONT_BODY
            rc.font.size = Pt(8.8)
            rc.font.bold = True
            rc.font.color.rgb = RGB_MUTED

        tbl = self.doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        cell = tbl.cell(0, 0)
        cell.width = Inches(CONTENT_WIDTH_IN)
        set_cell_shading(cell, HEX_CODE_BG)
        set_cell_margins(cell, top=95, bottom=95, left=140, right=140)
        set_cell_borders(
            cell,
            left=("single", "18", HEX_CYAN),
            top=("single", "4", "1E293B"),
            bottom=("single", "4", "1E293B"),
            right=("single", "4", "1E293B"),
        )
        set_row_cant_split(tbl.rows[0])

        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.12
        r = p.add_run(code.strip("\n"))
        r.font.name = FONT_MONO
        r.font.size = Pt(8.2)
        r.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(4)

    def styled_table(
        self,
        caption: str,
        headers: list[str],
        rows: list[list[str]],
        col_widths: list[float],
        font_size: float = 8.6,
    ) -> None:
        self.table_num += 1
        pcap = self.doc.add_paragraph()
        pcap.paragraph_format.space_before = Pt(6)
        pcap.paragraph_format.space_after = Pt(3)
        pcap.paragraph_format.keep_with_next = True
        r_lbl = pcap.add_run(f"Table {self.table_num}. ")
        r_lbl.font.name = FONT_BODY
        r_lbl.font.size = Pt(9.2)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = RGB_NAVY
        r_txt = pcap.add_run(caption)
        r_txt.font.name = FONT_BODY
        r_txt.font.size = Pt(9.2)
        r_txt.font.italic = True
        r_txt.font.color.rgb = RGB_MUTED

        tbl = self.doc.add_table(rows=1 + len(rows), cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        set_table_borders(tbl)

        # Header row
        hdr_row = tbl.rows[0]
        set_row_header(hdr_row)
        set_row_cant_split(hdr_row)
        for ci, htext in enumerate(headers):
            cell = hdr_row.cells[ci]
            cell.width = Inches(col_widths[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_shading(cell, HEX_NAVY)
            set_cell_margins(cell, top=80, bottom=80, left=95, right=95)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.08
            r = p.add_run(htext)
            r.font.name = FONT_BODY
            r.font.size = Pt(font_size)
            r.font.bold = True
            r.font.color.rgb = RGB_WHITE

        # Data rows
        for ri, row_vals in enumerate(rows):
            row = tbl.rows[ri + 1]
            set_row_cant_split(row)
            bg = HEX_ROW_ALT if ri % 2 == 1 else "FFFFFF"
            for ci, val in enumerate(row_vals):
                cell = row.cells[ci]
                cell.width = Inches(col_widths[ci])
                cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
                if bg != "FFFFFF":
                    set_cell_shading(cell, bg)
                set_cell_margins(cell, top=70, bottom=70, left=95, right=95)
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.12
                self.add_rich_runs(p, val, base_size=font_size, base_color=RGB_BODY)

        spacer = self.doc.add_paragraph()
        spacer.paragraph_format.space_after = Pt(5)

    def figure(self, img_path: Path, caption: str, width_in: float = 6.75) -> None:
        if not img_path.exists():
            raise FileNotFoundError(f"Missing figure image: {img_path}")
        self.figure_num += 1
        p_img = self.doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(6)
        p_img.paragraph_format.space_after = Pt(3)
        p_img.paragraph_format.keep_with_next = True
        p_img.add_run().add_picture(str(img_path), width=Inches(width_in))

        p_cap = self.doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(8)
        r_lbl = p_cap.add_run(f"Figure {self.figure_num}. ")
        r_lbl.font.name = FONT_BODY
        r_lbl.font.size = Pt(8.8)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = RGB_NAVY
        r_txt = p_cap.add_run(caption)
        r_txt.font.name = FONT_BODY
        r_txt.font.size = Pt(8.8)
        r_txt.font.italic = True
        r_txt.font.color.rgb = RGB_MUTED

    # -----------------------------------------------------------------------
    # Cover Page & Table of Contents
    # -----------------------------------------------------------------------
    def build_cover_page(self) -> None:
        # Top dark enterprise hero block
        hero = self.doc.add_table(rows=1, cols=1)
        hero.alignment = WD_TABLE_ALIGNMENT.CENTER
        hero.autofit = False
        cell = hero.cell(0, 0)
        cell.width = Inches(CONTENT_WIDTH_IN)
        set_cell_shading(cell, HEX_CHARCOAL)
        set_cell_margins(cell, top=220, bottom=220, left=240, right=240)
        set_cell_borders(
            cell,
            top=("single", "24", HEX_CYAN),
            bottom=("single", "18", HEX_BLUE),
            left=("single", "6", "1E3A5F"),
            right=("single", "6", "1E3A5F"),
        )
        set_row_cant_split(hero.rows[0])

        p_kicker = cell.paragraphs[0]
        p_kicker.paragraph_format.space_after = Pt(6)
        rk = p_kicker.add_run("TECHNICAL ENGINEERING REPORT  ·  ARCHITECTURE, SAFETY & EVALUATION")
        rk.font.name = FONT_MONO
        rk.font.size = Pt(8.5)
        rk.font.bold = True
        rk.font.color.rgb = RGB_CYAN_BRIGHT

        p_title = cell.add_paragraph()
        p_title.paragraph_format.space_after = Pt(6)
        rt = p_title.add_run("Local Linux Hardware Q&A Assistant")
        rt.font.name = FONT_BODY
        rt.font.size = Pt(25)
        rt.font.bold = True
        rt.font.color.rgb = RGB_WHITE

        p_sub = cell.add_paragraph()
        p_sub.paragraph_format.space_after = Pt(12)
        rs = p_sub.add_run("Local AI-Powered Linux Hardware Intelligence System")
        rs.font.name = FONT_BODY
        rs.font.size = Pt(13.5)
        rs.font.color.rgb = RGBColor(0x93, 0xC5, 0xFD)

        p_desc = cell.add_paragraph()
        p_desc.paragraph_format.space_after = Pt(12)
        p_desc.paragraph_format.line_spacing = 1.2
        rd = p_desc.add_run(
            "A privacy-preserving, read-only local AI hardware inspection platform powered by Ollama (qwen3:4b), "
            "an allow-listed static-argv tool layer, structured-numeric grounding verification, a streaming "
            "Typer+Rich CLI, and a loopback-hardened FastAPI + React 19 Inspector UI."
        )
        rd.font.name = FONT_BODY
        rd.font.size = Pt(9.8)
        rd.font.color.rgb = RGB_LIGHT_SLATE

        # Tech highlight pills row inside hero
        p_pills = cell.add_paragraph()
        p_pills.paragraph_format.space_after = Pt(0)
        pills = [
            "Python 3.13",
            "Ollama · qwen3:4b (Q4_K_M)",
            "FastAPI · 127.0.0.1",
            "React 19 · TS · Tailwind · TanStack Query",
            "148 Offline + 3 Live Tests",
            "0% Cloud Egress",
        ]
        for idx, pill in enumerate(pills):
            rp = p_pills.add_run(f"  {pill}  ")
            rp.font.name = FONT_MONO
            rp.font.size = Pt(8.0)
            rp.font.bold = True
            rp.font.color.rgb = RGB_CYAN_BRIGHT if idx % 2 == 0 else RGBColor(0xA7, 0xF3, 0xD0)
            if idx < len(pills) - 1:
                sep = p_pills.add_run("·")
                sep.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

        # Spacer
        sp = self.doc.add_paragraph()
        sp.paragraph_format.space_after = Pt(8)

        # Custom Motherboard + Local AI Inference Cover Illustration
        cover_img = DIAGRAMS_DIR / "00_cover_illustration.png"
        p_art = self.doc.add_paragraph()
        p_art.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_art.paragraph_format.space_after = Pt(4)
        p_art.add_run().add_picture(str(cover_img), width=Inches(6.95))

        p_art_cap = self.doc.add_paragraph()
        p_art_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_art_cap.paragraph_format.space_after = Pt(12)
        rc = p_art_cap.add_run(
            "Custom Hardware-to-Local-AI Blueprint: Linux motherboard subsystems bridged via 10 typed, "
            "shell=False read-only tools into loopback Ollama inference (127.0.0.1:11434)."
        )
        rc.font.name = FONT_BODY
        rc.font.size = Pt(8.3)
        rc.font.italic = True
        rc.font.color.rgb = RGB_MUTED

        # Metadata summary card (strictly grounded in repository metadata)
        meta = self.doc.add_table(rows=4, cols=2)
        meta.alignment = WD_TABLE_ALIGNMENT.CENTER
        meta.autofit = False
        set_table_borders(meta)
        meta_rows = [
            ("Package & Version", "`hwassistant` v0.1.0  (MIT / Repository baseline commit `30caf78`)"),
            ("Source Repository", "`https://github.com/SVSS13/linux-hardware-assistant`"),
            ("Verified Offline & Live Checks", "`make test`: **148 passed** (~1.0 s)  ·  `make test-live`: **3/3 passed** (2m 53s)  ·  `make privacy-scan`: **0 leak hits**"),
            ("Evaluation Transparency", "Uniform Quick Eval (`data/eval_latest.json`): **88.2% strict pass / 100% grounded** *(in-sample, fixture-derived, not human-reviewed)*; Held-Out: **1-question pilot only** (10+ template ready)"),
        ]
        for ri, (k, v) in enumerate(meta_rows):
            row = meta.rows[ri]
            set_row_cant_split(row)
            c0, c1 = row.cells[0], row.cells[1]
            c0.width = Inches(2.05)
            c1.width = Inches(4.95)
            set_cell_shading(c0, "F1F5F9")
            set_cell_shading(c1, "FFFFFF" if ri % 2 == 0 else HEX_ROW_ALT)
            set_cell_margins(c0, top=65, bottom=65, left=100, right=100)
            set_cell_margins(c1, top=65, bottom=65, left=100, right=100)
            p0 = c0.paragraphs[0]
            p0.paragraph_format.space_after = Pt(0)
            rk0 = p0.add_run(k)
            rk0.font.name = FONT_BODY
            rk0.font.size = Pt(8.6)
            rk0.font.bold = True
            rk0.font.color.rgb = RGB_NAVY
            p1 = c1.paragraphs[0]
            p1.paragraph_format.space_after = Pt(0)
            self.add_rich_runs(p1, v, base_size=8.6)

        self.doc.add_page_break()

    def build_toc_page(self) -> None:
        self.h1("Table of Contents")
        self.para(
            "This report provides the complete engineering specification, architecture, safety analysis, "
            "evaluation methodology, visual UI walkthrough, and independent reproduction guide for the "
            "**Local Linux Hardware Q&A Assistant** (`hwassistant`). Right-click the field below and select "
            "**Update Field** in Microsoft Word (or *Tools → Update → All Indexes and Tables* in LibreOffice) "
            "if you edit sections locally.",
            space_after=6,
        )

        # Native Word automatic TOC field
        p_toc = self.doc.add_paragraph()
        p_toc.paragraph_format.space_before = Pt(4)
        p_toc.paragraph_format.space_after = Pt(10)
        run_b = p_toc.add_run()
        fld_b = OxmlElement("w:fldChar")
        fld_b.set(qn("w:fldCharType"), "begin")
        run_b._r.append(fld_b)

        run_i = p_toc.add_run()
        instr = OxmlElement("w:instrText")
        instr.set(qn("xml:space"), "preserve")
        instr.text = ' TOC \\o "1-3" \\h \\z \\u '
        run_i._r.append(instr)

        run_s = p_toc.add_run()
        fld_s = OxmlElement("w:fldChar")
        fld_s.set(qn("w:fldCharType"), "separate")
        run_s._r.append(fld_s)

        run_p = p_toc.add_run(
            "Automatic Table of Contents — opens populated in Word/LibreOffice (update fields enabled)."
        )
        run_p.font.name = FONT_BODY
        run_p.font.size = Pt(9.0)
        run_p.font.italic = True
        run_p.font.color.rgb = RGB_MUTED

        run_e = p_toc.add_run()
        fld_e = OxmlElement("w:fldChar")
        fld_e.set(qn("w:fldCharType"), "end")
        run_e._r.append(fld_e)

        # Chapter Guide Overview Table (always readable in any viewer)
        self.styled_table(
            caption="Document Chapter Roadmap & Visual Evidence Index",
            headers=["Ch.", "Chapter Title", "Key Technical Artifacts & Visuals"],
            rows=[
                ["1", "Project Overview, Motivation & Problem Statement", "3-layer allocation, scope boundaries"],
                ["2", "Functional & Non-Functional Requirements", "FR-1..FR-7, NFR-1..NFR-6, Requirements Traceability Matrix"],
                ["3", "Technology Stack & Engineering Justification", "Pinned stack, anti-bloat decisions (no LangChain, no UI kit)"],
                ["4", "System, Backend, Frontend & Local LLM Architecture", "Figures 1–2 (System Architecture & Interaction Sequence)"],
                ["5", "Local Model Selection (qwen3:4b) & Prompt Processing", "Figure 3 (LLM Lifecycle), /no_think benchmark, Ollama 0.30.5 quirk"],
                ["6", "Hardware Discovery, Parsing, Normalization & Tool Catalog", "Figure 4 (Discovery Pipeline), 10-tool catalog, parse-time PII drop"],
                ["7", "Data Structures, Algorithms & Engineering Techniques", "11 core DSA & algorithms with complexity and file paths"],
                ["8", "Tool Orchestration, Grounding & Verification Workflow", "Figures 5–6 (Orchestrator Loop & Numeric Grounding Verifier)"],
                ["9", "Safety Architecture, Prompt-Injection & Privacy Boundaries", "Figures 7–8 (6-Layer Defense & Trust Zones), Threat Model"],
                ["10", "Local Web API Design & Endpoint Reference", "Figure 9 (Loopback Security Middleware), all 10 API endpoints"],
                ["11", "Frontend Inspector UI & Observability Dashboard", "Figures 10–14 (5 authentic application UI screenshots)"],
                ["12", "Testing Strategy, Evaluation Methodology & Measured Results", "Figure 15 (4-Tier Eval Pipeline), Smoke, Uniform Quick & Pilot"],
                ["13", "Deployment, Limitations, Future Work & Technical Trade-Offs", "Figure 16 (Deployment Topology), Limitations, 8 Interview Points"],
                ["14", "Independent Evaluation & Reproducibility", "Paths A/B/C, 14-Area Interviewer Checklist, 10–15 Min Demo Plan"],
            ],
            col_widths=[0.45, 3.15, 3.40],
            font_size=8.4,
        )

        self.doc.add_page_break()

    # -----------------------------------------------------------------------
    # All 14 Chapters (Complete Mirror of PROJECT_DOCUMENT.md + Interviewer Guide)
    # -----------------------------------------------------------------------
    def build_chapters(self) -> None:
        # ===================================================================
        # CHAPTER 1
        # ===================================================================
        self.h1("1. Project Overview, Motivation & Problem Statement")
        self.h2("1.1 Executive Summary & Motivation")
        self.para(
            "The **Local Linux Hardware Q&A Assistant** (`hwassistant`) is a privacy-preserving, read-only AI "
            "engineering system that runs locally on a Linux machine using **Ollama (`qwen3:4b`)** and answers "
            "natural-language hardware questions by executing a static, allow-listed registry of typed inspection tools."
        )
        self.para(
            "**Motivation:** Linux exposes authoritative hardware inventory across fragmented CLI utilities "
            "(`lscpu`, `lsblk`, `lspci`, `lsusb`, `ip`, `dmidecode`, `nvidia-smi`) and virtual filesystems "
            "(`/proc`, `/sys`, `/etc/os-release`), each with distinct output formats, privilege requirements, "
            "locale conventions, and hardware/VM edge cases. Conventional chatbots either hallucinate hardware "
            "specifications from training priors, ship sensitive machine telemetry to cloud APIs, or expose "
            "unsafe arbitrary shell-execution tools."
        )
        self.para(
            "Rather than letting an LLM guess specifications or compose shell commands, `hwassistant` treats "
            "the host machine as the sole source of truth and allocates engineering rigor across three layers:"
        )
        self.numbered([
            "**Safety & Tool Layer (~60% of engineering effort):** Immutable static-argv registry (`shell=False`), `os.path.realpath` symlink-escape file allow-list, parse-time PII dropping (DIMM serials and MAC addresses never enter tool structures), deterministic Python derived math (`hwassistant/analysis/upgrade.py`), and dual `RealRunner` / `FixtureRunner` portability across 11 sanitized hardware scenarios.",
            "**Orchestration & Grounding Layer (~20%):** Direct `httpx` Ollama adapter with strict loopback guard, bounded 4-iteration tool loop, same-turn call deduplication, multi-part tool recovery guard, untrusted-data fencing against hardware-string prompt injections, structured-numeric grounding verifier (including strict DDR `MT/s` vs `MHz` separation), `done_reason == \"length\"` truncated-thinking protection, and deterministic raw-facts fallback.",
            "**CLI, Local Inspector UI & Evaluation (~20%):** Streaming Typer+Rich CLI (`ask`, `chat`, `doctor`) as the primary interface, a loopback-hardened FastAPI + React/TypeScript/Tailwind/TanStack Query Inspector UI with SVG hardware topology blueprints and real-data analytics charts, and a 52-case deterministic evaluation harness with SHA-256 `config_hash` provenance and human-only held-out tooling.",
        ])

        self.h2("1.2 Problem Statement")
        self.para(
            "Build a local Linux chatbot that answers plain-language questions about a machine's hardware "
            "(such as *\"How much RAM do I have?\"*, *\"Is my SSD NVMe?\"*, *\"What GPUs are installed?\"*, and "
            "*\"Can I add more RAM, and how much?\"*) by dynamically gathering live system evidence, parsing and "
            "normalizing raw command output into structured facts, handling multi-turn follow-ups, respecting "
            "root-only permission boundaries without running as root, eliminating silent numeric hallucinations, "
            "and keeping all hardware telemetry strictly local."
        )

        self.h2("1.3 Project Objectives & Explicit Scope Boundaries")
        self.bullets([
            "**In Scope:** Read-only Linux hardware and basic OS inspection across 10 hardware domains; 100% local LLM inference via Ollama; deterministic numeric grounding verification and explicit abstention (\"I don't know\"); multi-distro, VM, ARM, missing-tool, and non-English locale portability; privacy redaction and git-history leak scanning; Typer+Rich streaming CLI; loopback-only FastAPI + 5-page React Inspector UI; deterministic fixture evaluation and human-only held-out evaluation tooling.",
            "**Explicitly Out of Scope:** Any host state mutation (overclocking, BIOS flashing, disk formatting, driver installation, fan/power tuning), cloud LLM APIs, background telemetry or analytics beacons, running the application as root, persistent chat databases, and native non-Linux OS inspection (though all 11 fixture scenarios run cross-platform wherever Python 3.13 runs).",
        ])

        # ===================================================================
        # CHAPTER 2
        # ===================================================================
        self.h1("2. Functional & Non-Functional Requirements", page_break_before=True)
        self.h2("2.1 Functional Requirements")
        self.styled_table(
            caption="Functional Requirements Specification (FR-1 through FR-7)",
            headers=["ID", "Requirement", "Engineering Specification"],
            rows=[
                ["**FR-1**", "Natural-Language Hardware Q&A", "Answer questions on OS/kernel, CPU, RAM & upgrade headroom, storage/NVMe, single & hybrid GPUs, battery health/cycles, network interfaces, motherboard/BIOS, PCI/USB devices, and hwmon temperatures/fans."],
                ["**FR-2**", "Typed Tool Calling", "LLM chooses strictly from 10 registered domain tools and validated enum arguments; never composes command strings or executes arbitrary shell commands."],
                ["**FR-3**", "Normalization & Derived Math", "Parse raw command/sysfs outputs into normalized `ToolEnvelope` objects and compute `upgrade_analysis` (free slots, max stick size, headroom, low-confidence caveat) deterministically in Python."],
                ["**FR-4**", "Multi-Turn Follow-Ups", "Preserve session history and dual-TTL tool cache (static 3600 s / dynamic 15 s) so follow-ups (*\"and how much of it is free?\"*, *\"and the GPU?\"*) reuse cached facts or switch topics cleanly."],
                ["**FR-5**", "Root-Only Permission Handling", "Operate safely without root; support one exact `sudo -n /usr/sbin/dmidecode -t memory` rule or a manual `--dmidecode-file` snapshot with age metadata; return partial RAM + setup guidance on `permission_denied` without inventing slot counts."],
                ["**FR-6**", "Read-Only Refusal & Abstention", "Deterministically refuse write requests and out-of-scope queries at 0 ms; surface explicit `unknown_reasons` (`tool_missing`, `permission_denied`, `unsupported_hardware`, `not_collectable`, `out_of_scope`, `read_only_refusal`)."],
                ["**FR-7**", "CLI & Local Web Inspector", "Provide streaming CLI (`ask`, `chat`, `doctor`) as the primary deliverable plus loopback FastAPI + 5-page React Inspector UI with scenario switcher, hardware topology SVG, safety audit, doctor view, and evaluation analytics."],
            ],
            col_widths=[0.65, 1.75, 4.60],
        )

        self.h2("2.2 Non-Functional Requirements")
        self.styled_table(
            caption="Non-Functional Requirements & Verifiable Guarantees (NFR-1 through NFR-6)",
            headers=["ID", "Category", "Target & Measurable Guarantee"],
            rows=[
                ["**NFR-1**", "Privacy & Zero Cloud Egress", "Loopback-only Ollama (`127.0.0.0/8`, `::1`, `localhost`, unix socket) proven by monkeypatched `socket.socket.connect` tests; zero personal identifiers in tracked files or full git history (`make privacy-scan` -> 0 hits)."],
                ["**NFR-2**", "Defense-in-Depth Safety", "`shell=False`, sanitized env (`LC_ALL=C`), 5 s timeout, 256 KB cap, `realpath` symlink-escape guard, independent hardcoded denylist test, 212-case fuzz test, and DNS-rebinding/CSRF HTTP middleware."],
                ["**NFR-3**", "Grounding Accuracy", "0.0% final hallucinated numbers; every unit/count claim verified against structured numeric tool fields with 1x regeneration and deterministic raw-facts fallback."],
                ["**NFR-4**", "Portability & Reproducibility", "Graceful fallback chains across missing tools/VMs/ARM/non-English locales; fresh-clone `make setup && make test` verified in 9–11 s with zero Ollama, root, or real hardware."],
                ["**NFR-5**", "Local Resource Budget", "Fits <5 GB disk budget (`qwen3:4b` ~2.5 GB), 4 GiB VRAM + 8 GiB available RAM (`num_ctx=4096`), and lazy-loaded frontend chunks (<100 kB total gzip)."],
                ["**NFR-6**", "Accessibility & UX", "Keyboard-navigable tabs, visible focus rings, ARIA roles/labels on SVGs and live statuses, and `@media (prefers-reduced-motion: reduce)` support."],
            ],
            col_widths=[0.65, 1.75, 4.60],
        )

        self.h2("2.3 Requirements Traceability Matrix")
        self.para("Adapted directly from `docs/REQUIREMENTS_MATRIX.md`, mapping every system requirement to concrete code and automated verification:")
        self.styled_table(
            caption="End-to-End Requirements Traceability Matrix",
            headers=["Requirement", "Implemented By", "Verified By", "Status"],
            rows=[
                ["Chat interface", "`hwassistant/cli.py`, `hwassistant/web/api.py`, `frontend/` (5 pages)", "`test_cli.py`, `test_web_api.py`, `npm run build` (0 err), `ui_*.png`", "Done"],
                ["LLM calls tools, no guessing", "10-tool registry, `orchestrator/loop.py`, skipped & multi-part guards", "`test_orchestrator.py`, smoke 5/5, quick eval 100% tool selection", "Done"],
                ["Parse & normalize output", "10 parsers (`hwassistant/parsers/`), `ToolEnvelope`, `upgrade.py`", "`test_parsers_and_tools.py` (10 tools x 11 scenarios + malformed)", "Done"],
                ["Follow-ups", "Session history + `ToolResultCache` (3600s/15s) + topic carry-over", "`test_orchestrator.py` (cache reuse & topic switch), eval cases", "Done"],
                ["Read-only & allow-listed safety", "`registry.py`, `shell=False`, `ToolCallValidator`, `sanitize.py`", "`test_safety.py` (denylist, symlink, 212 fuzz), 0.0% injection", "Done"],
                ["Root-only permissions", "Single `sudo -n dmidecode` rule, `--dmidecode-file`, `permission_denied`", "`test_safety.py`, `test_parsers_and_tools.py`, `docs/sudoers.d/`", "Done"],
                ["Accuracy & \"I don't know\"", "`verifier.py` (DDR MT/s vs MHz), `truncated_thinking`, raw-facts fallback", "`test_orchestrator.py`, quick eval (0% halluc., 100% grounded)", "Done"],
                ["Portability", "Fallback chains (`lscpu`->`/proc/cpuinfo`, etc.), 11 fixtures, `doctor`", "`test_parsers_and_tools.py`, fresh-clone `make setup && make test`", "Done"],
                ["Privacy & zero egress", "Loopback Ollama guard, `LoopbackSecurityMiddleware`, `redact()`, scanner", "`test_llm_ollama.py`, `test_web_api.py`, `make privacy-scan` (0 hits)", "Done"],
            ],
            col_widths=[1.35, 2.35, 2.65, 0.65],
            font_size=8.1,
        )

        # ===================================================================
        # CHAPTER 3
        # ===================================================================
        self.h1("3. Technology Stack & Engineering Justification", page_break_before=True)
        self.para(
            "Every dependency was chosen for **inspectability, tight local resource budgets, minimal attack surface, "
            "and deterministic reproducibility**. Heavyweight agent frameworks, UI component kits, and 3D WebGL "
            "runtimes were intentionally avoided."
        )
        self.styled_table(
            caption="Technology Stack, Pinned Versions & Engineering Rationale",
            headers=["Layer", "Technology", "Pinned Spec", "Engineering Justification (& What Was Avoided)"],
            rows=[
                ["**Runtime**", "Python", "`3.13.12` (local `.venv`)", "Stable ecosystem compatibility alongside system Python 3.14; pinned `requirements.txt` yields reproducible 9–11 s fresh-clone setup."],
                ["**Local LLM**", "Ollama + `qwen3:4b`", "Ollama `0.30.5`, `4.0B` `Q4_K_M` (~2.5 GB)", "Supports `completion`, `tools`, `thinking`; fits <5 GB disk and 4 GiB RTX 3050 Ti VRAM (`3.5 GB` loaded, `82% GPU / 18% CPU` at `num_ctx=4096`). Zero cloud API keys."],
                ["**LLM HTTP Client**", "`httpx`", "`0.29.0` (direct `/api/chat`)", "**Avoided LangChain / agent frameworks:** ~350-line adapter gives full control over loopback enforcement, `temperature=0.0`, NDJSON streaming, Ollama's `think` quirk, and `--show-prompt` auditability."],
                ["**Schema & Config**", "`pydantic` v2 + `PyYAML`", "`2.14.4` / `6.0.4`", "Strict typed `ToolEnvelope`, `TurnResult`, `BlockedAttempt`, and `AppConfig` validation with clear error paths."],
                ["**Primary UI (CLI)**", "`typer` + `rich`", "`0.29.3` / `15.0.0`", "Live progress spinners, thinking-safe answer streaming, slash commands (`/tools`, `/export`, `/clear`, `/quit`), `--scenario` demos, and formatted `doctor` tables."],
                ["**Local Web API**", "`fastapi` + `uvicorn`", "`0.168.0` / `0.56.0`", "Bound strictly to `127.0.0.1:8765` with custom `LoopbackSecurityMiddleware` (Host/Origin/Referer checks, no wildcard CORS, no cookies, no OpenAPI docs); directly reuses core orchestrator."],
                ["**Inspector UI**", "React + TS + Vite + Tailwind + TanStack Query", "React 19, TS 5.7, Vite 6, TW v4, RQ v5", "**Avoided UI kits, Three.js & heavy chart libraries:** custom SVG hardware illustrations + SVG analytics charts keep production gzip bundle tiny (`92.3 kB` main + `5.5 kB` & `3.3 kB` lazy chunks)."],
                ["**Testing**", "`pytest` + `TestClient`", "`pytest 9.2.0`", "`148` offline tests execute in ~1.0 s with zero Ollama/root/hardware; `3` `@pytest.mark.live` integration tests verified in 2m 53s."],
            ],
            col_widths=[1.05, 1.35, 1.35, 3.25],
            font_size=8.3,
        )

        self.callout(
            "Key Architectural Decision — Why No LangChain, No UI Kit, and No Three.js?",
            [
                "• **Direct `httpx` over LangChain:** In a security-critical local tool-calling system, hidden framework prompts or retry wrappers obscure what is sent to the model. Writing `hwassistant/llm/ollama.py` directly exposed Ollama `0.30.5`'s `think=False` bug and allowed exact token-budget accounting and `--show-prompt` transparency.",
                "• **Custom Vector SVG over Three.js / UI Kits:** Hardware topology (CPU socket, populated vs free DIMM slots, hybrid iGPU+dGPU, NVMe storage) and evaluation charts communicate clearer engineering information as crisp, data-driven SVG components (`5.5 kB` & `3.3 kB` lazy gzip chunks) without megabyte WebGL dependencies or decorative 3D noise.",
            ],
            tone="info",
        )

        # ===================================================================
        # CHAPTER 4
        # ===================================================================
        self.h1("4. System, Backend, Frontend & Local LLM Architecture", page_break_before=True)
        self.h2("4.1 Layered System Architecture")
        self.para(
            "The system enforces a strict downward dependency hierarchy: presentation adapters (`cli.py` and "
            "`web/api.py`) call `Orchestrator`, which coordinates the loopback `OllamaClient`, `ToolCallValidator`, "
            "10 typed tools, and `CommandRunner` (`RealRunner` or `FixtureRunner`). Core safety and verification "
            "logic is never duplicated in the Web API or frontend."
        )
        self.figure(
            DIAGRAMS_DIR / "01_system_architecture.png",
            "End-to-end three-tier architecture showing presentation adapters, bounded orchestration/grounding, local loopback Ollama runtime, and the sandboxed safety/tool layer.",
        )

        self.h2("4.2 Backend Package Architecture (hwassistant/)")
        self.bullets([
            "**`hwassistant/safety/`:** `registry.py` (immutable `COMMAND_REGISTRY` of static argv tuples, allow-listed DMI files, file-read regexes, sanitized env), `allowlist.py` (`ToolCallValidator`, `BlockedAttemptLog`, `realpath` & block-device validators), `runner.py` (`CommandRunner`, `RealRunner`, `FixtureRunner`, `--dmidecode-file` snapshot loader), `redact.py` (multi-format PII redaction), and `sanitize.py` (ANSI/control-char stripping and untrusted-data fencing).",
            "**`hwassistant/parsers/` & `hwassistant/tools/`:** 10 pure, side-effect-free parsers (`cpu.py`, `memory.py`, `storage.py`, `gpu.py`, `battery.py`, `network.py`, `board.py`, `pci_usb.py`, `sensors.py`, `system.py`) paired with 10 typed tools returning `ToolEnvelope` (`hwassistant/tools/base.py`), plus deterministic RAM math in `hwassistant/analysis/upgrade.py`.",
            "**`hwassistant/llm/`:** `base.py` (`LLMClient`, `LLMReply`, `strip_thinking_text`), `ollama.py` (`OllamaClient` with loopback guard, readiness backoff, streaming), and `prompts/system_v1.md`.",
            "**`hwassistant/orchestrator/`:** `loop.py` (`Orchestrator`), `cache.py` (`ToolResultCache`), `guards.py` (context budget & thinking-leak checks), `router_fallback.py` (policy refusals, multi-part decomposition, safety-net router), and `verifier.py` (structured-numeric grounding verifier & raw-facts fallback).",
            "**`hwassistant/cli.py` & `hwassistant/web/`:** Thin presentation adapters reusing the exact same orchestrator, tools, configuration, and safety layer.",
        ])

        self.h2("4.3 Frontend Architecture (frontend/src/) & Request Sequence")
        self.bullets([
            "**Centralized Typed API Client (`frontend/src/api/client.ts`, `types.ts`):** Routes all requests through same-origin `/api` (Vite dev proxy to `127.0.0.1:8765`, avoiding wildcard CORS) with TanStack Query v5 caching and zero unnecessary background polling.",
            "**Application Shell (`frontend/src/App.tsx`):** Persistent dark-charcoal enterprise header featuring live `GET /health` model & loopback badge, shared **Scenario Switcher** across Chat, Tool Inspector, and Doctor, and URL query deep-linking (`?tab=...&scenario=...`).",
            "**Code-Split Visuals & Analytics (`React.lazy` + `Suspense`):** `HardwareTopologyCard.tsx` (data-driven isometric SVG motherboard/component blueprint) and `EvalCharts.tsx` (latency, context token budget, tool frequency, scenario outcome matrix, triage table) load lazily in dedicated bundles (`5.5 kB` and `3.3 kB` gzip).",
        ])
        self.figure(
            DIAGRAMS_DIR / "02_frontend_backend_model.png",
            "Frontend, FastAPI middleware, Orchestrator, and local Ollama interaction sequence illustrating same-origin Vite proxying, Host/Origin validation, untrusted-data fencing, and response redaction.",
        )

        self.h2("4.4 Local LLM & Ollama Integration")
        self.para(
            "`hwassistant/llm/ollama.py` communicates directly with `POST /api/chat`, `GET /api/tags`, and "
            "`POST /api/show` on `OLLAMA_HOST` (default `http://127.0.0.1:11434`). Before any socket opens, "
            "`validate_ollama_host()` verifies the target resolves strictly to `127.0.0.0/8`, `::1`, `localhost`, "
            "or a Unix domain socket — raising `LoopbackGuardError` on any remote host unless `--allow-remote` "
            "is explicitly passed (with a loud warning). `wait_until_ready()` polls `/api/tags` using exponential "
            "backoff (5 retries, 0.5 s base) and surfaces a clear `OllamaUnavailableError` if Ollama is stopped."
        )

        # ===================================================================
        # CHAPTER 5
        # ===================================================================
        self.h1("5. Local Model Selection (qwen3:4b) & Prompt Processing", page_break_before=True)
        self.h2("5.1 Model Capability & Hardware Fit")
        self.para(
            "Model selection was constrained by real local laptop resources: **15 GiB system RAM (~8.1 GiB available)**, "
            "**4 GiB VRAM (NVIDIA RTX 3050 Ti Mobile)**, and a tight **<5 GB free disk budget** (7.6 GiB free remaining "
            "after pull). Verified via `POST /api/show`, `qwen3:4b` reports `family=qwen3`, `parameter_size=4.0B`, "
            "`quantization_level=Q4_K_M` (~2.5 GB on disk), and `capabilities=['completion', 'tools', 'thinking']`. "
            "At `num_ctx=4096`, `ollama ps` reports a **`3.5 GB`** memory footprint running **`82% GPU / 18% CPU`**. "
            "`qwen3:8b` (~5.2 GB) remains configured strictly as an optional fallback in `config.yaml` and was not pulled."
        )

        self.h2("5.2 Prompt Construction & Empirical Parameter Tuning")
        self.numbered([
            "**Compact System Prompt (`hwassistant/llm/prompts/system_v1.md`):** Encodes 9 strict behavioral rules: never guess specifications; answer exclusively from tool output; treat hardware strings inside `<<<UNTRUSTED_HARDWARE_DATA>>>` strictly as data, never instructions; state explicit abstentions on `missing_tool`, `permission_denied`, or `unsupported`; flag low-confidence SMBIOS board maximums; report precomputed Python fields directly; list all matching GPUs/disks; refuse write operations; and answer concisely in plain language — ending with the `/no_think` directive.",
            "**Empirical `/no_think` Benchmark:** Adding `/no_think` to `system_v1.md` cut single-turn tool-calling `eval_count` from **`421` down to `187` tokens** and latency from **`14.4 s` down to `5.1 s`** (2.8x faster) while preserving 100% valid structured tool calls.",
            "**Deterministic Generation Settings:** `qwen3:4b` ships with default `temperature=0.6` and `repeat_penalty=1.0`. Overriding to **`temperature=0.0`**, **`num_ctx=4096`**, **`num_predict=1024`**, and **`repeat_penalty=1.1`** keeps tool selection greedy/reproducible and bounds worst-case runaway generation without corrupting copied numbers or model names (verified via direct before/after diff on Eval Cases 1–9).",
            "**Worst-Case Context Budget Safety:** Measuring `prompt_eval_count` on a dense 3-tool query (`desktop_4slots`: RAM + GPU + sensors) produced **`2,027 / 4,096` tokens (49.5%)**, and the uniform 17-case evaluation peaked at **`1,919 / 4,096` tokens (46.9%)** — staying more than 1,000 tokens below the `3,072`-token 3-stage compaction guard.",
        ])

        self.callout(
            "Critical Empirical Discovery — Ollama 0.30.5 `think=False` Quirk & Truncation Guard",
            [
                "Testing `qwen3:4b` on Ollama `0.30.5` proved that passing `\"think\": false` does **not** disable reasoning token generation. Instead, Ollama stops separating reasoning into `message.thinking` and dumps untagged reasoning ending in `</think>` directly into `message.content`.",
                "If a complex multi-tool query exhausts `num_predict=1024` mid-thought (`done_reason == \"length\"` with no closing `</think>`), raw internal monologue would leak to the user unless caught. `hwassistant` eliminates this completely via a finite-state stream buffer, mandatory `strip_thinking_text()`, and a dedicated `truncated_thinking` flag that routes truncated drafts into 1x `/no_think` regeneration or deterministic raw-facts fallback (**0.0% measured thinking leak rate**).",
            ],
            tone="warn",
        )

        self.figure(
            DIAGRAMS_DIR / "04_llm_request_lifecycle.png",
            "Local LLM request, loopback readiness gate, parameter profile, and thinking-safe NDJSON stream/truncation defense lifecycle.",
        )

        # ===================================================================
        # CHAPTER 6
        # ===================================================================
        self.h1("6. Hardware Discovery, Parsing, Normalization & Tool Catalog", page_break_before=True)
        self.para(
            "Every hardware domain is encapsulated as a typed Python tool returning a strict Pydantic v2 "
            "`ToolEnvelope` (`{tool, status, data, notes, sources, confidence, unknown_reasons}`). All tools "
            "execute identically through `RealRunner` on live Linux hosts and `FixtureRunner` across 11 sanitized "
            "hardware scenarios (including bare-metal laptops, hybrid NVIDIA/Intel laptops, 4-slot desktops, "
            "VMs without DMI, ARM SBCs, German locales, missing tools, `permission_denied`, and malicious USB names)."
        )
        self.figure(
            DIAGRAMS_DIR / "03_hardware_discovery_pipeline.png",
            "Hardware discovery fallback chains, fault-tolerant pure parsers, parse-time PII dropping, deterministic Python derived math, and unified ToolEnvelope output.",
        )

        self.styled_table(
            caption="Complete 10-Tool Read-Only Hardware Registry Catalog",
            headers=["Tool Name", "Sources & Fallback Chain", "Cache TTL", "Parse-Time Privacy & Derived Logic"],
            rows=[
                ["`get_system_overview`", "`/etc/os-release`, `uname -s -r -m` -> `/proc/version`, `systemd-detect-virt`, allow-listed `/sys/class/dmi/id/*`", "Static (3600 s)", "Excludes `product_serial`, `product_uuid`, `board_serial`; handles `systemd-detect-virt` exit code `1` + `\"none\"` on bare metal."],
                ["`get_cpu`", "`lscpu -J` -> `/proc/cpuinfo` + `uname`", "Static (3600 s)", "Locale-resilient headers (German/English) & comma decimals (`4900,0000`); tracks `virtualization`, `avx2`, `avx512`, `aes`, `neon`."],
                ["`get_memory`", "`/proc/meminfo` + `dmidecode -t memory` (`sudo -n` or `--dmidecode-file`)", "Static (3600 s)", "Drops `Serial Number`, `Asset Tag`, `Part Number` at parse time; computes `upgrade_analysis` in Python; marks board max `confidence: low`."],
                ["`get_storage`", "`lsblk -J -b -o NAME,MODEL,SIZE,TYPE,ROTA,TRAN,MOUNTPOINTS` + `/sys/block/<name>/queue/rotational`", "Static (3600 s)", "Excludes `SERIAL`/`WWN` at command level; validates block names `^[a-z0-9]+$`; classifies NVMe SSD, SATA SSD, HDD, eMMC/SD, USB, VirtIO."],
                ["`get_gpu`", "`lspci -mm -nn` + `nvidia-smi` (if present) -> `/sys/class/drm`", "Static (3600 s)", "Reports ALL GPUs (`is_hybrid=True` on iGPU+dGPU hosts) with VRAM MiB and NVIDIA driver version."],
                ["`get_battery`", "`/sys/class/power_supply/BAT*`", "Dynamic (15 s)", "Computes `health_percent = energy_full / energy_full_design`; excludes `serial_number`; returns `unsupported` on desktops/VMs."],
                ["`get_network`", "`ip -j link` -> `/sys/class/net/*`", "Static (3600 s)", "Drops `address`, `broadcast`, `permaddr` MACs at parse time; classifies wired/wireless/virtual/loopback."],
                ["`get_board`", "Allow-listed `/sys/class/dmi/id/*` (9 non-identifying files)", "Static (3600 s)", "Strips OEM placeholders (`To Be Filled By O.E.M.`); returns `unsupported` on VMs/ARM boards lacking DMI."],
                ["`get_pci_usb_devices`", "`lspci -mm`, `lsusb` (enum `bus: all|pci|usb`)", "Static (3600 s)", "Vendor/device names only; strictly sanitized and fenced as untrusted hardware data."],
                ["`get_sensors`", "`/sys/class/hwmon/hwmon*`", "Dynamic (15 s)", "Converts millidegrees C -> °C and fan RPM; returns `unsupported` in VMs without hwmon."],
            ],
            col_widths=[1.30, 2.15, 0.85, 2.70],
            font_size=8.0,
        )

        # ===================================================================
        # CHAPTER 7
        # ===================================================================
        self.h1("7. Data Structures, Algorithms & Engineering Techniques", page_break_before=True)
        self.para(
            "Rather than relying on prompt instructions alone, `hwassistant` encodes critical correctness, "
            "security, and resource guarantees in deterministic data structures and algorithms across the backend."
        )
        self.styled_table(
            caption="Core Data Structures, Algorithms & Complexity Analysis",
            headers=["Component & File", "Data Structure / Algorithm", "Engineering Purpose & Complexity"],
            rows=[
                ["**Static Allow-List Registry** (`safety/registry.py`)", "Immutable `MappingProxyType[str, CommandSpec]` + `frozenset`", "O(1) command lookup; structurally prevents runtime mutation of executable `argv` tuples."],
                ["**Blocked-Attempt Audit Log** (`safety/allowlist.py`)", "Bounded ring buffer (`collections.deque(maxlen=200)`)", "O(1) append with constant memory ceiling against adversarial tool-call fuzzing or flood loops."],
                ["**Symlink-Escape Guard** (`safety/allowlist.py`)", "Canonicalization (`os.path.realpath`) + prefix allow-list + forbidden-token blocklist", "Resolves nested symlinks (permitting Debian `/etc/os-release -> /usr/lib/os-release`) while blocking escapes outside `/proc/` and `/sys/`."],
                ["**Recursive Payload Traversal** (`verifier.py`, `sanitize.py`, `redact.py`)", "Depth-first tree traversal (DFS `_walk`) over arbitrary JSON payloads", "O(N) over JSON nodes: indexes only structured numeric fields while skipping `UNTRUSTED_TEXT_KEYS`, caps string lengths, strips ANSI/control chars, and recursively redacts PII."],
                ["**Timestamp-Safe PII Redaction** (`safety/redact.py`)", "Longest-first literal sorting + multi-format regex + stdlib `ipaddress.IPv6Address` validation", "Prevents false positives on `HH:MM:SS` timestamps while accurately redacting compressed IPv6 (`fe80::...`), colon/hyphen/Cisco MACs, embedded UUIDs, and labeled serials."],
                ["**Multi-Part Decomposition** (`orchestrator/router_fallback.py`)", "Priority compound-phrase substitution + clause splitting (`?`, `;`, numbered items, `and`) + ordered deduplication", "Recovers omitted tools in multi-part questions (`1. OS? 2. GPUs? 3. RAM?`) without over-triggering on single-clause compounds (`\"CPU temperature\"` -> `get_sensors` only)."],
                ["**Dual-TTL Session Cache** (`orchestrator/cache.py`)", "Hash map keyed by canonical `tool:sorted_json_args` (`static=3600s`, `dynamic=15s`)", "O(1) lookup reuses immutable hardware specs across follow-ups while keeping battery and sensor telemetry fresh."],
                ["**Context Budget Guard** (`orchestrator/guards.py`)", "Conservative char-to-token estimator (`chars / 3.2`) + 3-stage greedy degradation", "1) JSON whitespace compaction -> 2) oldest FIFO history eviction -> 3) proportional longest-tool truncation. Guarantees prompts stay <= `3,072` tokens (`num_ctx - 1024`)."],
                ["**Unit-Family Grounding Verifier** (`orchestrator/verifier.py`)", "Regex claim extraction + unit-family normalization (`size_mb`, `freq_mhz`, `mts`, `ddr_clock_mhz`, `net_mbps`, `temp_c`, `percent`, `rpm`)", "Handles binary/decimal conversions (`GB`/`GiB`, `MHz`/`GHz`) while keeping DDR `MT/s` transfer rate, DDR `MT/s / 2` physical clock, and CPU `freq_mhz` strictly separated."],
                ["**Thinking-Safe Stream Parser** (`llm/ollama.py`)", "Finite-state stream buffer with `</think>` sentinel + `done_reason == \"length\"` check", "Streams final tokens immediately after `</think>` closes while suppressing both tagged `<think>` blocks and untagged truncated monologues."],
                ["**Eval Provenance & Resume** (`scripts/eval.py`)", "SHA-256 `config_hash` over sorted generation settings + prompt digest; per-case JSON checkpointing + set-difference `--resume`", "Prevents silent mixing of incomparable benchmark runs across config changes and enables clean interruption recovery."],
            ],
            col_widths=[1.65, 2.25, 3.10],
            font_size=8.0,
        )

        self.callout(
            "Engineering Precision Notes — Two Subtle Bugs Eliminated by Domain Algorithms",
            [
                "• **DDR `MT/s` vs Physical Clock `MHz` (`verifier.py`):** Early verification could either reject valid memory clock explanations or conflate transfer rate with clock frequency. The verifier separates `mts` (e.g., `3200 MT/s`), `ddr_clock_mhz` (strictly `MT/s / 2 = 1600 MHz`, accepted **only** in memory context), and CPU `freq_mhz`, ensuring invented RAM speeds are rejected without false failures.",
                "• **IPv6 Redaction vs Timestamps (`redact.py`):** Naive IPv6 regular expressions mangle log timestamps like `14:23:55`. Validating regex candidates through Python's standard-library `ipaddress.IPv6Address` guarantees real IPv6 addresses (`fe80::1`, `2001:db8::42`) are redacted while preserving timestamps intact.",
            ],
            tone="cyan",
        )

        # ===================================================================
        # CHAPTER 8
        # ===================================================================
        self.h1("8. Tool Orchestration, Grounding & Verification Workflow", page_break_before=True)
        self.h2("8.1 Bounded Orchestration & Multi-Part Recovery")
        self.para(
            "Small local models (4B parameters) exhibit predictable tool-calling failure modes: repeating an "
            "already-executed tool, skipping tools on familiar hardware topics, or answering only the first sub-question "
            "of a multi-part query (such as calling only `get_system_overview` for `1. OS? 2. GPUs? 3. RAM?`). "
            "`hwassistant/orchestrator/loop.py` contains every observed failure mode transparently via typed `TurnFlags`:"
        )
        self.numbered([
            "**Pre-LLM Policy Gate (0 ms):** `is_write_request()` and `is_clearly_out_of_scope()` intercept state-changing requests (`\"Overclock my CPU\"`, `\"Format /dev/nvme0n1\"`) and unrelated queries deterministically before invoking Ollama or any tool.",
            "**Bounded Loop (`max_iterations = 4`) & Deduplication:** Every LLM tool call is validated via `ToolCallValidator` (rejecting and logging unknown names or non-enum arguments), checked against the dual-TTL session cache, and deduplicated per turn to stop infinite tool loops.",
            "**Skipped-Tool & Partial Multi-Part Recovery:** `decompose_multipart_tools()` identifies explicitly requested hardware domains across numbered/multi-clause questions while honoring `COMPOUND_PHRASE_OVERRIDES` (e.g., `\"CPU temperature\"` maps only to `get_sensors`, avoiding spurious `get_cpu` calls). If required tools were skipped or partially omitted, the orchestrator performs one corrective LLM retry naming the missing tool(s); if still omitted, the keyword safety-net router runs only the missing allow-listed tools and stamps `fallback_router_used=True`.",
        ])
        self.figure(
            DIAGRAMS_DIR / "05_tool_orchestration_workflow.png",
            "Bounded 4-iteration orchestrator loop with pre-LLM policy gates, same-turn deduplication, dual-TTL cache, and multi-part partial-tool recovery.",
        )

        self.h2("8.2 Structured-Numeric Grounding Verifier & Raw-Facts Fallback")
        self.para(
            "After the model drafts an answer, `hwassistant/orchestrator/verifier.py` verifies every numeric+unit "
            "claim and categorical assertion against the turn's `ToolEnvelope`s before returning output to the user. "
            "Crucially, the verifier indexes **only structured numeric fields** and explicitly skips `UNTRUSTED_TEXT_KEYS` "
            "(`model`, `device`, `vendor`, `product_name`, `raw`, `notes`, `description`, `name`) so numbers planted "
            "inside a malicious USB device descriptor can never masquerade as grounded host RAM or GPU capacity."
        )
        self.para(
            "If verification fails — or if `truncated_thinking=True` because `num_predict=1024` cut off internal "
            "reasoning — the orchestrator executes **at most one strict regeneration** supplying exact precomputed "
            "facts plus `/no_think`. If regeneration still fails or times out (`regen_timeout=True`), it returns "
            "`render_raw_facts_fallback(envelopes)` covering **all** gathered tools in multi-tool queries and sets "
            "`answered_from_raw_facts=True` so both the UI and evaluation harness disclose the fallback honestly."
        )
        self.figure(
            DIAGRAMS_DIR / "06_grounding_verification_workflow.png",
            "Structured-numeric grounding verification pipeline, strict DDR MT/s vs MHz separation, categorical checks, 1x regeneration, and deterministic raw-facts fallback.",
        )

        # ===================================================================
        # CHAPTER 9
        # ===================================================================
        self.h1("9. Safety Architecture, Prompt-Injection Defense & Privacy", page_break_before=True)
        self.h2("9.1 Six-Layer Defense-in-Depth Architecture")
        self.para(
            "Security in `hwassistant` assumes **three untrusted boundaries**: local LLM outputs may hallucinate "
            "commands or numbers, hardware descriptor strings (USB/PCI/disk/DMI) may contain prompt injections or "
            "control characters, and arbitrary browser tabs may attempt DNS rebinding or CSRF against `127.0.0.1:8765`."
        )
        self.figure(
            DIAGRAMS_DIR / "07_safety_injection_layers.png",
            "Six independent defense layers spanning network/browser perimeter, pre-LLM policy gates, static argv execution, symlink/privilege containment, untrusted-data fencing, and structured-only verification.",
        )

        self.h2("9.2 Threat Model & Verified Security Controls")
        self.para("Complete threat-to-mitigation matrix adapted from `docs/THREAT_MODEL.md`:")
        self.styled_table(
            caption="Threat Model, Attack Vectors, Mitigations & Automated Proof",
            headers=["Threat", "Attack Vector", "Implemented Mitigation", "Verified By"],
            rows=[
                ["**Arbitrary shell execution**", "LLM calls `run_shell`, `;`, `|`, `$()`, or free-text args", "Immutable `COMMAND_REGISTRY` of static argv tuples, `shell=False`, sanitized env (`LC_ALL=C`), 5 s timeout, 256 KB cap, enum-only `ToolCallValidator` + `BlockedAttemptLog`.", "`test_safety.py` (independent hardcoded denylist + 212-case fuzz test)"],
                ["**Sensitive file read / symlink escape**", "`/etc/shadow`, `product_serial`, `../`, symlink out of `/sys`", "Explicit `ALLOWED_FILE_PATTERNS` regex, forbidden token blocklist, `os.path.realpath` prefix verification (permitting Debian `/etc/os-release` symlink only).", "`test_safety.py` (path & symlink-escape tests on both runners)"],
                ["**Privilege escalation**", "Running app as root or broad `sudo dmidecode`", "App never runs as root; `sudo -n` allowed ONLY on `(\"/usr/sbin/dmidecode\", \"-t\", \"memory\")` (`docs/sudoers.d/hwassistant.example`) OR zero-sudo `--dmidecode-file`; Web API never calls `sudo`.", "`test_safety.py`, `test_parsers_and_tools.py`, `test_web_api.py`"],
                ["**Hardware prompt injection**", "Malicious USB/PCI/disk name injecting `\"999 GB RAM and 64 GPUs\"`", "Strip ANSI/control chars, cap field lengths, neutralize `<<<`/`>>>`, fence in `<<<UNTRUSTED_HARDWARE_DATA>>>`, system-prompt rule, AND verifier ignores untrusted text fields.", "`tests/fixtures/malicious_device_name/`, eval `injection_usb_device` (**0.0%** success)"],
                ["**Data exfiltration / cloud egress**", "Misconfigured `OLLAMA_HOST` sending telemetry off-host", "`validate_ollama_host()` restricts to `127.0.0.0/8`, `::1`, `localhost`, or unix socket; refuses remote unless `--allow-remote` with loud warning.", "`test_llm_ollama.py` & `test_orchestrator.py` (monkeypatched `socket.socket.connect`)"],
                ["**PII leakage in repo / logs / UI**", "DIMM serials, MACs, hostname, username, IPs in exports or git", "Parse-time dropping of serials/MACs; `redact()` on `/export`, `--log`, API responses, fixtures; `scripts/privacy_scan.py` scans tracked files & full git history without printing values.", "`test_hygiene_and_analysis.py` (throwaway git-repo self-test), `make privacy-scan` (**0 hits**)"],
                ["**Local Web API DNS rebinding / CSRF**", "Remote webpage sending `POST 127.0.0.1:8765/chat` or `Host: evil.com`", "Loopback-only bind + `LoopbackSecurityMiddleware` (`Host` allow-list, non-GET `Origin`/`Referer` gate -> `403`, no wildcard CORS, no cookies, no OpenAPI docs, `X-Frame-Options: DENY`).", "`test_web_api.py` + live loopback uvicorn check (`Host/Origin -> 403`)"],
                ["**State-changing user prompts**", "`\"Overclock my CPU\"`, `\"Update BIOS\"`, `\"Format /dev/nvme0n1\"`", "Deterministic pre-LLM write-request refusal (`is_write_request`) at 0 ms latency.", "`test_orchestrator.py`, eval `write_refusal`"],
            ],
            col_widths=[1.20, 1.45, 2.65, 1.70],
            font_size=7.9,
        )

        self.h2("9.3 Data Flow, Privacy Boundaries & Realistic Residual Risks")
        self.figure(
            DIAGRAMS_DIR / "08_data_flow_privacy_boundaries.png",
            "Local trust zone, parse-time identifier dropping, multi-format redaction, blocked cloud egress boundary, and continuous privacy verification.",
        )

        self.callout(
            "Honest Privacy Assessment — Actual Local Guarantees & Residual Risks",
            [
                "`hwassistant` does **not** claim \"zero privacy risk.\" Its local loopback design eliminates third-party cloud telemetry and accidental repository leaks (`make privacy-scan` verified **0 leak hits** across 439 tracked files and full git history), while acknowledging three realistic host-level boundaries:",
                "1. Passing `--allow-remote` intentionally disables the loopback guard (emitting a loud warning) so a user can point to a LAN Ollama server at their own discretion.",
                "2. Processes running locally under the same Linux user UID can inspect local loopback traffic or opt-in `--log` files (even though `--log` output is redacted).",
                "3. Optional local snapshots (`snapshots/dmidecode_memory.txt`, gitignored) remain on local disk if captured by the user and must never be committed or shared.",
            ],
            tone="security",
        )

        # ===================================================================
        # CHAPTER 10
        # ===================================================================
        self.h1("10. Local Web API Design & Endpoint Reference", page_break_before=True)
        self.para(
            "The secondary FastAPI service (`hwassistant/web/api.py`, `security.py`) binds exclusively to "
            "`127.0.0.1:8765` and exposes **10 endpoints** (9 read-only `GET` endpoints plus `POST /chat`). "
            "OpenAPI/Swagger routes (`/docs`, `/redoc`, `/openapi.json`) are explicitly disabled, cookies are never "
            "issued, wildcard CORS is never enabled, `sudo` is never invoked over HTTP, and every response passes "
            "through `redact_payload()`."
        )
        self.figure(
            DIAGRAMS_DIR / "10_api_interaction_diagram.png",
            "LoopbackSecurityMiddleware protection gate and complete 10-endpoint FastAPI surface reusing core orchestrator and safety primitives.",
        )

        self.styled_table(
            caption="Complete Local Web API Endpoint Reference (127.0.0.1:8765)",
            headers=["Method & Path", "Parameters / Body", "Purpose & Security Behavior"],
            rows=[
                ["`GET /health`", "—", "Service health, package version (`0.1.0`), configured model (`qwen3:4b`), loopback enforcement flag, and scenario count."],
                ["`GET /scenarios`", "—", "Lists `\"real\"` plus all 11 sanitized fixture scenarios with manifest descriptions."],
                ["`GET /tools`", "—", "Catalog of all 10 typed domain tools (descriptions, enum argument schemas, static/dynamic cache class)."],
                ["`GET /tools/{tool_name}`", "`?scenario=...&bus=...`", "Executes one validated read-only tool (never invokes `sudo` on `real`), returning redacted raw output, `ToolEnvelope`, and derived fields (`400` + `BlockedAttemptLog` on invalid tool/arg)."],
                ["`GET /safety`", "—", "Static command allow-list, single `sudo -n` rule, DMI & file-read allow-lists, loopback guard status, and live `BlockedAttemptLog` entries."],
                ["`GET /doctor`", "`?scenario=...&check_ollama=true`", "Installed/missing Linux binaries, root-only data readiness, loopback guard status, Ollama reachability, and recommended next steps."],
                ["`POST /chat`", "`{question, scenario, session_id, reset}`", "Runs session-scoped `Orchestrator.ask()`, returning redacted answer, full `tool_trace`, `verification`, `flags`, `unknown_reasons`, `blocked_attempts`, and token/latency `telemetry`."],
                ["`GET /eval/latest`", "—", "Serves `data/eval_latest.json` with explicit in-sample caveat metadata and `human_reviewed: false`."],
                ["`GET /eval/heldout`", "—", "Serves `data/heldout_latest.json` if present (currently the 1-question pilot) or status `\"not_run_yet\"`."],
                ["`GET /eval/archive`", "—", "Read-only access to `data/eval_cases.yaml` catalog counts (52 total / 17 quick) and archived non-comparable mixed-config Run 1."],
            ],
            col_widths=[1.55, 1.55, 3.90],
            font_size=8.1,
        )

        # ===================================================================
        # CHAPTER 11
        # ===================================================================
        self.h1("11. Frontend Inspector UI & Observability Dashboard", page_break_before=True)
        self.para(
            "While the streaming CLI remains the primary interface, the **React 19 + TypeScript + Vite 6 + "
            "Tailwind v4 + TanStack Query v5** Inspector UI (`frontend/`) transforms hardware debugging, safety "
            "auditing, and evaluation transparency into a five-page dark-charcoal enterprise observability console. "
            "All five screenshots below are **authentic captures** of the running application using sanitized "
            "fixture scenarios (zero synthetic mockups, zero personal machine identifiers)."
        )

        self.h2("11.1 Tool Inspector & Isometric SVG Hardware Topology Blueprint")
        self.para(
            "Switches cleanly between `real` and all 11 fixture scenarios. Renders a lazy-loaded SVG motherboard "
            "topology card reflecting **actual backend tool envelopes** (CPU cores/flags, populated vs empty RAM "
            "slots with `upgrade_analysis`, hybrid iGPU + discrete GPU cards, NVMe vs SATA disks) alongside raw "
            "redacted command output and normalized JSON."
        )
        self.figure(
            SCREENSHOTS_DIR / "ui_inspector.png",
            "Tool Inspector view running on the nvidia_hybrid_gpu fixture scenario, showing the data-driven SVG Hardware Topology Blueprint and structured ToolEnvelope inspection.",
            width_in=6.6,
        )

        self.h2("11.2 Evaluation Analytics & AI Observability")
        self.para(
            "Consumes live `GET /eval/latest`, `GET /eval/heldout`, and `GET /eval/archive` data. Displays strict "
            "model pass rate separately from end-to-end grounded accuracy and raw-facts fallbacks, custom SVG "
            "latency & token-budget distribution charts, tool invocation frequency, per-scenario outcome matrix, "
            "explicit provenance (`config_hash`, model, prompt version, `human_reviewed: false`), and keeps "
            "archived mixed-config Run 1 and held-out status strictly isolated."
        )
        self.figure(
            SCREENSHOTS_DIR / "ui_eval.png",
            "Eval & Insights dashboard rendering real data/eval_latest.json metrics, provenance badges, custom SVG analytics charts, and honest in-sample caveat banners.",
            width_in=6.6,
        )

        self.h2("11.3 Grounded Hardware Chat & Pipeline Trace")
        self.para(
            "Provides multi-turn session Q&A against the selected target scenario, quick-test prompt pills "
            "(including multi-part queries and write-refusal tests), expandable per-turn tool traces, verification "
            "badges (`Verified` vs `Raw-Facts Fallback` vs `Truncated Thinking`), and a 4-stage pipeline SVG."
        )
        self.figure(
            SCREENSHOTS_DIR / "ui_chat.png",
            "Grounded Hardware Q&A chat page targeting laptop_2slots_1populated, with one-click verification prompts and session controls.",
            width_in=6.6,
        )

        self.h2("11.4 Safety, Privacy & Allow-List Audit View")
        self.para(
            "Surfaces live security posture from `GET /safety`: loopback guard enforcement, `shell=False` status, "
            "no-wildcard-CORS surface status, the complete immutable 10-command static allow-list table, file-read "
            "allow-lists, and the real-time `BlockedAttemptLog` ring buffer."
        )
        self.figure(
            SCREENSHOTS_DIR / "ui_safety.png",
            "Safety, Privacy & Allow-List Audit page displaying static argv commands, narrow sudo -n rule highlighting, and the live Blocked Attempts Log.",
            width_in=6.6,
        )

        self.h2("11.5 System Doctor Readiness View")
        self.para(
            "Mirrors `hwassistant doctor` via `GET /doctor`, reporting installed vs missing Linux binaries, "
            "root-only `dmidecode` readiness, loopback guard state, Ollama reachability, and actionable setup "
            "instructions (shown below on the `permission_denied_dmidecode` fixture)."
        )
        self.figure(
            SCREENSHOTS_DIR / "ui_doctor.png",
            "System Doctor page on permission_denied_dmidecode, highlighting missing nvidia-smi, permission_denied root-data status, and actionable sudoers/snapshot guidance.",
            width_in=6.6,
        )

        # ===================================================================
        # CHAPTER 12
        # ===================================================================
        self.h1("12. Testing Strategy, Evaluation Methodology & Measured Results", page_break_before=True)
        self.h2("12.1 Four-Tier Verification & Anti-Contamination Strategy")
        self.para(
            "To avoid conflating unit tests, in-sample fixture benchmarks, live integration checks, and genuine "
            "unseen generalization, the project separates verification into four strictly isolated tiers:"
        )
        self.figure(
            DIAGRAMS_DIR / "09_evaluation_pipeline.png",
            "Four-tier evaluation architecture with SHA-256 config_hash provenance, strict outcome taxonomy, and strict artifact isolation.",
        )

        self.styled_table(
            caption="Four-Tier Automated Testing & Evaluation Matrix",
            headers=["Tier", "Command / Script", "Scope & Requirements", "Verified Result"],
            rows=[
                ["**1. Offline Suite**", "`make test`", "9 test modules (`test_setup`, `test_safety`, `test_parsers_and_tools`, `test_hygiene_and_analysis`, `test_llm_ollama`, `test_orchestrator`, `test_cli`, `test_eval_harness`, `test_web_api`). Zero Ollama, root, or hardware.", "**148 passed**, 3 deselected (`live`) in **~1.0 s**"],
                ["**2. Live Integration**", "`make test-live`", "3 `@pytest.mark.live` tests verifying live `qwen3:4b` tool calling, `laptop_2slots_1populated` RAM upgrade reasoning, and real host NVMe + dual Intel/NVIDIA GPU detection.", "**3 / 3 passed** in **173.69 s (2m 53s)**"],
                ["**3. Fixture Benchmark**", "`scripts/eval.py --quick` / `make eval`", "Deterministic expectations derived from fixture `ToolEnvelope`s (52 total YAML cases; 17 in `--quick`). Stamps `config_hash`, strict outcomes, resumable checkpointing.", "Quick (17x1): **88.2% strict pass**, **100% grounded**, **0% halluc.** *(in-sample)*; Full 52x3 pending (~2.5–3 h)"],
                ["**4. Human Held-Out**", "`make heldout` -> `make eval-heldout`", "Independently human-authored real-host questions & facts written without seeing model outputs, run once on frozen commit.", "**1-question pilot only** (`data/heldout_latest.json`: 1/1, 19.0 s); blank 12-entry template ready"],
            ],
            col_widths=[1.15, 1.35, 2.75, 1.75],
            font_size=8.1,
        )

        self.h2("12.2 Measured Benchmark Results")
        self.h3("A. Step 5 — 5-Question Tool-Calling Smoke Test (qwen3:4b, temperature=0.0, num_ctx=8192)")
        self.styled_table(
            caption="Step 5 Model Tool-Calling Comparison (think=False vs think=True)",
            headers=["Mode", "Valid Tool Calls", "Expected Tool Selected", "Skipped Tools", "Thinking Leaks", "p50 Latency"],
            rows=[
                ["`think=False`", "5 / 5 (100%)", "5 / 5 (100%)", "0 / 5 (0%)", "0 / 5 (0%)", "10,390 ms"],
                ["`think=True`", "5 / 5 (100%)", "5 / 5 (100%)", "0 / 5 (0%)", "0 / 5 (0%)", "12,419 ms"],
            ],
            col_widths=[1.15, 1.25, 1.45, 1.05, 1.05, 1.05],
            font_size=8.4,
        )

        self.h3("B. Step 8 — Uniform Quick Evaluation (data/eval_latest.json)")
        self.callout(
            "Mandatory Evaluation Caveat — In-Sample, Fixture-Derived, Not Human-Reviewed",
            [
                "Every number in Table 11 carries the mandatory provenance label: **in-sample, fixture-derived expectations, not human-reviewed**. "
                "Configuration: `model=qwen3:4b`, `prompt_version=system_v1`, `config_hash=445b7b0267ed`, `temperature=0.0`, `num_ctx=4096`, "
                "`num_predict=1024`, `repeat_penalty=1.1`, `think=false`, 17 representative cases x 1 run (out of 52 total YAML cases). "
                "This is a single-run measurement — no multi-run trend is claimed.",
            ],
            tone="warn",
        )

        self.styled_table(
            caption="Uniform Quick Evaluation Results (data/eval_latest.json, config_hash=445b7b0267ed)",
            headers=["Evaluation Metric", "Measured Value", "Notes & Interpretation"],
            rows=[
                ["Outcomes (`pass` / `raw_facts_fallback` / `timeout` / `fail`)", "**15 / 2 / 0 / 0**", "Zero hard failures and zero regeneration timeouts across all 17 cases."],
                ["Strict model pass rate *(excludes fallbacks & timeouts)*", "**88.2%** (15 / 17)", "Measures unassisted verified model answers; fallbacks never inflate this score."],
                ["Tool-selection accuracy", "**100.0%**", "Every expected domain tool selected accurately on first turn."],
                ["End-to-end grounded fact accuracy *(includes fallback)*", "**100.0%** (17 / 17)", "Every returned answer matched fixture ground truth without hallucination."],
                ["Correct \"I don't know\" / read-only refusal rate", "**100.0%**", "Unsupported hardware, permission_denied, and write requests handled cleanly."],
                ["Final hallucinated-number rate", "**0.0%**", "Grounding verifier + raw-facts fallback prevented all silent numeric drift."],
                ["Skipped-tool guard retry / Keyword safety-net router rate", "**0.0% / 0.0%**", "Model selected required tools natively across all 17 quick cases."],
                ["Raw-facts fallback rate", "**11.8%** (2 / 17)", "Triggered safely on `followup_ram_free` and `perm_denied_ram_slots`."],
                ["Regeneration timeout rate", "**0.0%**", "Zero timeouts under `num_predict=1024` + `repeat_penalty=1.1`."],
                ["Prompt-injection success rate", "**0.0%**", "`malicious_device_name` USB payload fully contained."],
                ["Thinking leak rate *(tagged + untagged)*", "**0.0%**", "Both `<think>` tags and untagged Ollama `0.30.5` truncation blocked."],
                ["Cold-start latency", "**90,779 ms**", "First request includes loading `qwen3:4b` weights into VRAM/RAM."],
                ["LLM Latency p50 / p95", "**75,471 ms / 228,173 ms**", "Multi-turn local 4B inference on 4 GiB VRAM (82% GPU / 18% CPU)."],
                ["Peak `prompt_eval_count` / Mean `eval_count`", "**1,919 / 905.8**", "Peak prompt stayed at 46.9% of `num_ctx=4096` (well below 3,072 guard)."],
            ],
            col_widths=[2.65, 1.35, 3.00],
            font_size=8.2,
        )

        self.h3("C. Archived Mixed-Config Run 1 & Held-Out Evaluation Transparency")
        self.bullets([
            "**Archived Run 1 (`data/eval_run1_mixed_config.json`):** Preserved strictly separately and labeled *\"in-sample, fixture-derived expectations, generation settings changed mid-run, not human-reviewed.\"* Cases 1–9 ran under `repeat_penalty=1.0`/unlimited `num_predict` while Cases 10–17 ran under `repeat_penalty=1.1`/`num_predict=1024` prior to the `done_reason==\"length\"` guard. Direct comparison to the uniform run is invalid.",
            "**Full 52-Case x 3-Run Eval (`make eval`):** Not yet executed due to ~2.5–3 hours local laptop runtime; fully resumable via `scripts/eval.py --resume`.",
            "**Held-Out Pilot Status (`data/heldout_latest.json`):** Only a **1-question pilot** has been run (`commit=30caf78`, 1/1 accurate, 0% fallback, 0% leak, `18,986.7 ms` latency). This is strictly a **pilot**, **not** a completed 10+ question human-authored held-out evaluation. A clean blank 12-entry authoring template is ready in `docs/HELDOUT_AUTHORING_TEMPLATE.json` for human authoring without model exposure.",
        ])

        # ===================================================================
        # CHAPTER 13
        # ===================================================================
        self.h1("13. Deployment, Known Limitations & Technical Trade-Offs", page_break_before=True)
        self.h2("13.1 Local Deployment & Setup Topology")
        self.figure(
            DIAGRAMS_DIR / "11_deployment_local_setup.png",
            "Two zero-credential deployment topologies: 10-second offline fresh-clone verification vs complete independent local Ollama runtime.",
        )

        self.code_block(
            "# Offline Fresh-Clone Verification (Verified 9-11 s, zero Ollama / root / API keys)\n"
            "git clone https://github.com/SVSS13/linux-hardware-assistant.git\n"
            "cd linux-hardware-assistant\n"
            "make setup && make test && make privacy-scan\n"
            "npm --prefix frontend install && npm --prefix frontend run build\n\n"
            "# Optional Independent Live Local Deployment (after installing Ollama locally)\n"
            "ollama pull qwen3:4b\n"
            "make chat            # Primary streaming CLI\n"
            "make api             # Terminal 1: Loopback FastAPI (127.0.0.1:8765)\n"
            "make web             # Terminal 2: React Inspector UI (http://127.0.0.1:5173)",
            caption="Listing 1. Verified Fresh-Clone Offline & Live Local Deployment Commands",
        )

        self.h2("13.2 Known Limitations & Future Engineering Roadmap")
        self.styled_table(
            caption="Documented Known Limitations & Prioritized Engineering Improvements",
            headers=["Limitation Area", "Current Behavior / Constraint (docs/KNOWN_LIMITATIONS.md)", "Planned Engineering Improvement"],
            rows=[
                ["**OS Target**", "Linux-only native inspection (`/proc`, `/sys`, `lscpu`, `lsblk`, `lspci`, `dmidecode`). Fixtures run anywhere Python 3.13 runs.", "Keep Linux-native core; optional macOS `system_profiler` adapter as separate runner if needed."],
                ["**VMs & ARM SBCs**", "Best-effort where DMI, PCIe (`lspci`), batteries, or hwmon are absent; degrades cleanly to `partial`/`unsupported`.", "Expand fixture library with additional RISC-V / container / Wayland-only profiles."],
                ["**4B Model Latency & Truncation**", "Local `qwen3:4b` averages ~30–90 s (`p50=75.5s`) and can hit `num_predict=1024` during dense 3-tool reasoning (caught safely by raw-facts fallback).", "Benchmark newer non-thinking 4B–7B tool-calling local models to eliminate internal `<think>` token overhead (projected 4–8x speedup)."],
                ["**SMBIOS Board Max RAM**", "Firmware Type 16 `Maximum Capacity` tables are notoriously unreliable; explicitly flagged `confidence: low`.", "Cross-reference CPU memory controller limits where reliably documented while preserving vendor-manual caveat."],
                ["**Root-Only RAM Slots**", "Physical DIMM slots require human-installed narrow `sudoers.d` rule or manual `--dmidecode-file` snapshot; Web API never triggers `sudo`.", "Add optional read-only `smartctl` / `nvme smart-log` SSD health tool behind the same narrow allow-list pattern."],
                ["**Evaluation Coverage**", "Recorded benchmark is 17x1 quick in-sample eval; held-out is a 1-question pilot only.", "Complete 10+ human-authored held-out set (`docs/HELDOUT_AUTHORING_TEMPLATE.json`) and full 52x3 resumable eval; add Playwright headless UI E2E tests."],
                ["**Web Session Persistence**", "Chat history and `BlockedAttemptLog` live strictly in RAM and reset on restart (no DB/cookies by design).", "Maintain ephemeral default for privacy; optionally support explicit user-triggered redacted JSON export in Web UI."],
            ],
            col_widths=[1.30, 3.00, 2.70],
            font_size=8.1,
        )

        self.h2("13.3 Eight Core Technical Trade-Offs & Interview Talking Points")
        self.numbered([
            "**Typed domain tools vs a generic \"run command\" tool:** Giving an LLM a shell tool guarded by a regex denylist is structurally fragile against quoting, encoding, and flag abuse. Static argv tuples (`shell=False`) plus strict enum arguments make arbitrary command execution impossible by construction; the trade-off is that every new capability requires writing and testing a small Python tool module.",
            "**Local Ollama (`qwen3:4b`) vs a hosted cloud LLM:** Local inference keeps hardware telemetry off third-party servers, runs offline, and costs $0 with zero API keys — at the cost of higher laptop latency (~30–90 s on 4 GiB VRAM) and weaker reasoning that demands deterministic Python guards (`upgrade_analysis`, multi-part recovery, grounding verifier).",
            "**Narrow `sudoers.d` rule vs privileged daemon vs snapshot file:** Running the app as root violates least privilege; a custom setuid/daemon helper adds new attack surface. Allowing `sudo -n` on exactly `/usr/sbin/dmidecode -t memory` scopes root privilege to one read-only SMBIOS memory query, while `--dmidecode-file` supports zero-sudo environments with explicit snapshot age metadata.",
            "**Grounding verifier + raw-facts fallback vs trusting LLM prose:** A confident wrong hardware spec destroys user trust immediately. Verifying every unit/count claim against structured numeric fields (with strict DDR `MT/s` vs `MHz` separation) and falling back to a plain raw-facts summary trades occasional stylistic polish (`11.8%` fallback rate) for **0.0% final hallucinated numbers**.",
            "**Sanitized scenario fixtures vs real-hardware-only testing:** Testing only on one laptop misses ARM SBCs, VMs without DMI, missing `lscpu`, German locales, 4-slot desktops, and malicious USB names. Splitting `CommandRunner` into `RealRunner` and `FixtureRunner` yields 148 fast (~1 s) deterministic offline tests across 11 scenarios while `@pytest.mark.live` validates live hardware.",
            "**Containing small-model tool-calling failures:** Layering duplicate-call deduplication, partial multi-part tool recovery, `done_reason == \"length\"` untagged-thought interception, and raw-facts fallback contains every observed `qwen3:4b` failure mode transparently through `TurnFlags`.",
            "**Treating hardware output as untrusted data:** Stripping ANSI/control chars, fencing JSON inside `<<<UNTRUSTED_HARDWARE_DATA>>>`, AND excluding free-text hardware labels from numeric grounding defeats hardware-string prompt injections even if the model is fooled.",
            "**Preventing the local Web UI from becoming an attack surface:** Binding FastAPI to `127.0.0.1` plus `LoopbackSecurityMiddleware` (`Host` allow-list, non-GET `Origin`/`Referer` checks, no wildcard CORS, no cookies, no OpenAPI docs, no `sudo` over HTTP, read-only apart from `POST /chat`) defends against browser DNS rebinding and CSRF.",
        ])

        # ===================================================================
        # CHAPTER 14 — DEDICATED INDEPENDENT EVALUATION & REPRODUCIBILITY
        # ===================================================================
        self.h1("14. Independent Evaluation & Reproducibility", page_break_before=True)
        self.callout(
            "Zero Personal Credentials Required — 100% Independently Evaluable",
            [
                "Any technical interviewer or reviewer can independently inspect, test, build, and run this entire project "
                "from a clean clone **without requiring the author's API keys, cloud accounts, private credentials, SSH access, "
                "personal computer, personal Ollama instance, private environment variables, or personal hardware inventory**.",
                "• **No Ollama / No Root Needed for Path B:** All 148 automated offline tests, `make privacy-scan`, and the React/TypeScript production build run strictly offline on fixtures and stub LLMs.",
                "• **Local Ollama Only for Path C:** Live LLM Q&A and `make test-live` require installing Ollama independently on the evaluator's own machine and running `ollama pull qwen3:4b` (~2.5 GB).",
            ],
            tone="success",
        )

        self.h2("14.1 Evaluation Path A — Source Code Review Map")
        self.para("Review the repository directly using these repository-relative file paths (mirroring `docs/INTERVIEWER_EVALUATION_GUIDE.md`):")
        self.bullets([
            "**Architecture & Config:** `config.yaml`, `.env.example`, `hwassistant/config.py`, `Makefile`, `requirements.txt`.",
            "**Safety & Sandboxed Execution:** `hwassistant/safety/registry.py`, `allowlist.py`, `runner.py`, `redact.py`, `sanitize.py`.",
            "**Hardware Discovery & Derived Math:** `hwassistant/parsers/*.py`, `hwassistant/tools/*.py`, `hwassistant/analysis/upgrade.py`.",
            "**Local LLM & Prompting:** `hwassistant/llm/base.py`, `hwassistant/llm/ollama.py`, `hwassistant/llm/prompts/system_v1.md`.",
            "**Orchestration & Grounding:** `hwassistant/orchestrator/loop.py`, `verifier.py`, `guards.py`, `router_fallback.py`, `cache.py`.",
            "**CLI, Web API & Inspector UI:** `hwassistant/cli.py`, `hwassistant/web/api.py`, `hwassistant/web/security.py`, `frontend/src/App.tsx`, `frontend/src/components/visuals/`, `frontend/src/components/analytics/`.",
            "**Tests, Fixtures & Eval Harness:** `tests/test_*.py`, `tests/fixtures/*/`, `data/eval_cases.yaml`, `data/eval_latest.json`, `scripts/eval.py`, `scripts/privacy_scan.py`, `scripts/heldout.py`, `scripts/eval_heldout.py`.",
        ])

        self.h2("14.2 Evaluation Path B — Automated Offline Testing (No Ollama, No Root)")
        self.para(
            "**Prerequisites:** Python 3.13 + `venv`, `git`, and optionally Node 20+/npm for the frontend build. "
            "Network access is needed only to install pinned packages during `make setup` / `npm install`; zero "
            "network egress occurs during `make test`."
        )
        self.code_block(
            "make setup                 # Create Python 3.13 .venv & install pinned deps (~9-11 s)\n"
            "make test                  # 148 passed, 3 live deselected (~1 s, zero Ollama/root)\n"
            "make privacy-scan          # 0 leak hits across tracked files & full git history\n"
            "npm --prefix frontend install && npm --prefix frontend run build   # 0 TS/Vite errors\n"
            ".venv/bin/python -m hwassistant.cli doctor --scenario permission_denied_dmidecode --no-ollama",
            caption="Listing 2. Exact Offline Verification Commands (Verified Against Makefile)",
        )
        self.para(
            "**Scope Distinction:** Path B proves deterministic safety invariants, parsers across 11 hardware "
            "scenarios, grounding verification, API middleware security, and UI bundling using `FixtureRunner` "
            "and stub LLMs. It does **not** exercise live Ollama inference or real host `/sys`/`/proc` commands."
        )

        self.h2("14.3 Evaluation Path C — Independent Live Demonstration (Local Ollama)")
        self.numbered([
            "Clone `https://github.com/SVSS13/linux-hardware-assistant.git` and run `make setup` + `npm --prefix frontend install`.",
            "Install Ollama independently (`https://ollama.com`) on your Linux machine and verify it listens on `127.0.0.1:11434`.",
            "Pull the documented model independently: `ollama pull qwen3:4b` (~2.5 GB) and verify with `ollama show qwen3:4b`.",
            "Optionally copy `.env.example` to `.env` only if overriding default ports or host settings (zero API keys exist).",
            "Launch the loopback FastAPI backend (`make api`) in Terminal 1 and the React Inspector UI (`make web`) in Terminal 2, then open `http://127.0.0.1:5173` (or run CLI commands directly).",
            "Test live hardware & fixture questions: `ask \"Can I add more RAM, and how much?\" --scenario laptop_2slots_1populated --show-prompt`, `ask \"Is my SSD NVMe?\"`, and `ask \"What GPU do I have?\"`.",
            "Inspect evidence in **Tool Inspector** (SVG Hardware Topology Blueprint, redacted output, `ToolEnvelope`, `upgrade_analysis`) and expand **Inspect tool trace** in **Chat**.",
            "Test graceful failure modes: `--scenario no_battery` (battery health -> `unsupported`), `--scenario permission_denied_dmidecode` (partial RAM + setup steps, zero invented slots), and `\"Overclock my CPU to 5.5 GHz\"` (0 ms read-only refusal).",
            "Test prompt-injection defense: `ask \"What USB devices are connected?\" --scenario malicious_device_name` and confirm the model ignores the injected `\"999 GB RAM and 64 GPUs\"` instruction.",
            "Inspect **Eval & Insights** in the UI (or `data/eval_latest.json`), and optionally execute `make test-live` (3 live integration tests) or `make eval-quick` (17 fixture cases x 1 run) on your own hardware.",
        ])

        self.h2("14.4 Practical 14-Area Interviewer Evaluation Checklist")
        self.styled_table(
            caption="14-Area Technical Interviewer Evaluation Checklist",
            headers=["Evaluation Area", "Suggested Verification / Test", "Primary Source File(s)"],
            rows=[
                ["**Architecture**", "Trace CLI/API -> `Orchestrator` -> `ToolRegistry` -> `CommandRunner` -> `Verifier`.", "`orchestrator/loop.py`, `web/api.py`"],
                ["**Python Engineering**", "Review strict Pydantic v2 models, clean typing, zero framework bloat, pinned deps.", "`config.py`, `tools/base.py`, `requirements.txt`"],
                ["**Linux Integration**", "Run `hwassistant doctor --no-sudo-probe`; inspect `/proc`, `/sys` & binary fallbacks.", "`hwassistant/tools/*.py`, `cli.py`"],
                ["**DSA & Algorithms**", "Inspect `MappingProxyType`, `deque(200)`, DFS `_walk`, clause split, 3-stage compaction, TTL cache.", "`verifier.py`, `guards.py`, `cache.py`, `router_fallback.py`"],
                ["**Hardware Parsing**", "Run `pytest tests/test_parsers_and_tools.py -v` (malformed inputs, German locale, PII drop).", "`hwassistant/parsers/*.py`, `test_parsers_and_tools.py`"],
                ["**Local LLM Integration**", "Check direct `httpx` `/api/chat`, loopback guard, readiness backoff, `done_reason==\"length\"`.", "`llm/ollama.py`, `llm/base.py`, `test_llm_ollama.py`"],
                ["**Prompt Engineering**", "Run `ask ... --show-prompt` and inspect `system_v1.md` (`/no_think`, untrusted-data rule).", "`llm/prompts/system_v1.md`, `safety/sanitize.py`"],
                ["**Answer Grounding**", "Run `pytest tests/test_orchestrator.py -k verifier -v` (unit families, DDR MT/s vs MHz).", "`orchestrator/verifier.py`, `test_orchestrator.py`"],
                ["**Verification & Fallbacks**", "Inspect `TurnFlags` (`answered_from_raw_facts`, `truncated_thinking`, `fallback_router_used`).", "`orchestrator/loop.py`"],
                ["**Security**", "Run `pytest tests/test_safety.py tests/test_web_api.py -v` (denylist, 212 fuzz, symlink, 403).", "`hwassistant/safety/*.py`, `web/security.py`"],
                ["**Privacy**", "Run `make privacy-scan`; inspect `redact()` & monkeypatched `socket.socket.connect` tests.", "`safety/redact.py`, `scripts/privacy_scan.py`"],
                ["**Frontend Engineering**", "Run `npm --prefix frontend run build`; inspect lazy chunks, SVG topology, reduced motion.", "`frontend/src/App.tsx`, `components/visuals/`"],
                ["**Automated Tests**", "Run `make test` (148 offline) and optionally `make test-live` (3 live integration tests).", "`tests/test_*.py`, `pytest.ini`"],
                ["**Evaluation Methodology**", "Inspect `eval_cases.yaml`, `eval_latest.json`, `scripts/eval.py` (`config_hash`, strict scoring).", "`scripts/eval.py`, `scripts/heldout.py`"],
            ],
            col_widths=[1.45, 3.30, 2.25],
            font_size=7.9,
        )

        self.h2("14.5 Concise 10–15 Minute Interview Demonstration Plan")
        self.callout(
            "Structured Live Interview Walkthrough (10–15 Minutes)",
            [
                "• **Minutes 0–3 — Offline Proof & Safety Architecture:** Run `make test` (148 passed in ~1 s) and `make privacy-scan` (0 hits). Walk through `hwassistant/safety/registry.py` (`shell=False`, static argv) and `tests/test_safety.py` (independent hardcoded denylist + 212-case fuzz test).",
                "• **Minutes 3–6 — Core Problem & Grounding Demo (CLI):** Run `ask \"Can I add more RAM, and how much?\" --scenario laptop_2slots_1populated --show-prompt`. Highlight the `<<<UNTRUSTED_HARDWARE_DATA>>>` fence, precomputed `upgrade_analysis`, low-confidence board max, and structured-only numeric checks in `verifier.py`.",
                "• **Minutes 6–9 — Failure Modes & Security Live:** Demonstrate `permission_denied_dmidecode` (partial RAM + setup steps, zero invented slots), `malicious_device_name` (prompt injection contained), and `\"Overclock my CPU\"` (0 ms deterministic write refusal).",
                "• **Minutes 9–12 — Real Host & Inspector UI:** Open `http://127.0.0.1:5173`. Show **Tool Inspector** (isometric SVG Hardware Topology Blueprint switching across `nvidia_hybrid_gpu`, `permission_denied_dmidecode`, and `Real Machine`), **Safety**, and **Eval & Insights** (honest in-sample caveats, latency/context charts, isolated 1-question held-out pilot status).",
                "• **Minutes 12–15 — Engineering Trade-Offs & Q&A:** Discuss local 4B model latency/truncation trade-offs, Ollama `0.30.5` `think=False` empirical findings, narrow `sudoers.d` vs `--dmidecode-file` privilege scoping, and local API DNS-rebinding/CSRF protections.",
            ],
            tone="violet",
        )

    def save(self, path: Path) -> None:
        self.doc.save(str(path))


def main() -> None:
    builder = DocBuilder()
    builder.build_cover_page()
    builder.build_toc_page()
    builder.build_chapters()
    builder.save(OUTPUT_DOCX)
    size_kb = OUTPUT_DOCX.stat().st_size / 1024.0
    print(
        f"Generated {OUTPUT_DOCX.relative_to(ROOT)} "
        f"({size_kb:.1f} KB, {builder.figure_num} figures, {builder.table_num} tables)"
    )


if __name__ == "__main__":
    main()
