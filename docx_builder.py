"""SakalBharathi .docx generator.

Every run gets explicit w:rFonts ascii/hAnsi/cs/eastAsia = SakalBharathi so
Tamil vowel signs survive copy-paste into CCTNS.
"""

from __future__ import annotations

import io

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from case_logic import effective_sections
from config import TAMIL_FONT, StationConfig
from schemas import CaseExtraction

NAVY = RGBColor(0x1F, 0x2A, 0x56)
MUTED = RGBColor(0x59, 0x5F, 0x6B)
NAVY_HEX = "1F2A56"
ROW_ALT_HEX = "F2F2F2"
BODY_PT = 12
LINE_SPACING = 1.25


# ---------------------------------------------------------------- font helpers
def _set_rfonts(r_pr: OxmlElement, font: str = TAMIL_FONT) -> None:
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        r_fonts.set(qn(attr), font)


def _set_cs_size(r_pr: OxmlElement, points: float) -> None:
    sz_cs = r_pr.find(qn("w:szCs"))
    if sz_cs is None:
        sz_cs = OxmlElement("w:szCs")
        r_pr.append(sz_cs)
    sz_cs.set(qn("w:val"), str(int(points * 2)))


def style_run(
    run: Run,
    size: float = BODY_PT,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
) -> Run:
    run.font.name = TAMIL_FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    r_pr = run._element.get_or_add_rPr()
    _set_rfonts(r_pr)
    _set_cs_size(r_pr, size)
    if bold:
        r_pr.append(OxmlElement("w:bCs"))
    return run


def _apply_default_fonts(document: Document) -> None:
    """Set SakalBharathi on Normal + docDefaults so new text inherits it."""
    for style_name in ("Normal", "Table Grid"):
        try:
            style = document.styles[style_name]
        except KeyError:
            continue
        style.font.name = TAMIL_FONT
        style.font.size = Pt(BODY_PT)
        _set_rfonts(style.element.get_or_add_rPr())
    doc_defaults = document.styles.element.find(qn("w:docDefaults"))
    if doc_defaults is not None:
        rpr_default = doc_defaults.find(qn("w:rPrDefault"))
        if rpr_default is not None:
            r_pr = rpr_default.find(qn("w:rPr"))
            if r_pr is not None:
                _set_rfonts(r_pr)


# ----------------------------------------------------------- paragraph helpers
def add_text(
    document_or_cell: Document | _Cell,
    text: str,
    size: float = BODY_PT,
    bold: bool = False,
    italic: bool = False,
    color: RGBColor | None = None,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.JUSTIFY,
    space_after: float = 6,
    first_line_indent: float | None = None,
) -> Paragraph:
    paragraph = document_or_cell.add_paragraph()
    paragraph.alignment = align
    fmt = paragraph.paragraph_format
    fmt.line_spacing = LINE_SPACING
    fmt.space_after = Pt(space_after)
    if first_line_indent is not None:
        fmt.first_line_indent = Cm(first_line_indent)
    style_run(paragraph.add_run(text), size=size, bold=bold, italic=italic, color=color)
    return paragraph


def add_labelled(document: Document, label: str, value: str) -> Paragraph:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing = LINE_SPACING
    paragraph.paragraph_format.space_after = Pt(6)
    style_run(paragraph.add_run(f"{label} "), bold=True, color=NAVY)
    style_run(paragraph.add_run(value))
    return paragraph


def _bottom_border(paragraph: Paragraph, color_hex: str = NAVY_HEX) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("w:val", "single"), ("w:sz", "12"), ("w:space", "4"),
                       ("w:color", color_hex)):
        bottom.set(qn(key), value)
    borders.append(bottom)
    p_pr.append(borders)


def section_heading(document: Document, text: str) -> Paragraph:
    paragraph = add_text(
        document, text, size=14, bold=True, color=NAVY,
        align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10,
    )
    _bottom_border(paragraph)
    return paragraph


def page_break(document: Document) -> None:
    style_run(document.add_paragraph().add_run()).add_break(WD_BREAK.PAGE)


def _shade(cell: _Cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill_hex)
    tc_pr.append(shading)


def _cell_text(cell: _Cell, text: str, bold: bool = False,
               color: RGBColor | None = None) -> None:
    paragraph = cell.paragraphs[0]
    for run in list(paragraph.runs):
        run._element.getparent().remove(run._element)
    paragraph.paragraph_format.line_spacing = 1.15
    style_run(paragraph.add_run(text), size=11, bold=bold, color=color)


# ------------------------------------------------------------------- sections
def _header_block(document: Document, data: CaseExtraction, station: StationConfig) -> None:
    meta = data.case_metadata
    sections = effective_sections(meta.fir_sections, meta.altered_sections)
    district = meta.district or station.district
    ps_name = meta.ps_name or station.police_station
    add_text(document, f"தமிழ்நாடு காவல்துறை - {district}", size=15, bold=True,
             color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    add_text(document, ps_name, size=12, bold=True, color=NAVY,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    line = add_text(
        document, f"குற்ற எண். {meta.crime_no}/{meta.year}  —  சட்டப்பிரிவு: {sections}",
        size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12,
    )
    if meta.altered_sections and meta.altered_sections != meta.fir_sections:
        line = add_text(
            document, f"(FIR: {meta.fir_sections} → மாற்றம்: {meta.altered_sections})",
            size=10, italic=True, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER,
        )
    _bottom_border(line)


def _statements(document: Document, data: CaseExtraction) -> None:
    section_heading(document, "பகுதி - I : பிரிவு 180(3) BNSS -ன் கீழ் சாட்சிகளின் வாக்குமூலங்கள்")
    for statement in data.statements:
        add_text(document, f"{statement.witness_no}  {statement.name_age}", size=13,
                 bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.LEFT, space_after=2)
        if statement.role_title:
            add_text(document, statement.role_title, size=11, bold=True, color=NAVY,
                     align=WD_ALIGN_PARAGRAPH.LEFT, space_after=2)
        if statement.meta_line:
            add_text(document, statement.meta_line, size=10, italic=True, color=MUTED,
                     align=WD_ALIGN_PARAGRAPH.LEFT, space_after=6)
        for paragraph_text in statement.statement_paragraphs:
            add_text(document, paragraph_text, first_line_indent=1.25)
        add_text(document, "", space_after=8)


def _memo(document: Document, data: CaseExtraction) -> None:
    section_heading(document, "பகுதி - II : சாட்சிகள் பட்டியல் (MEMO OF EVIDENCE)")
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    headers = ("வ.எண்", "சாட்சியின் பெயர் மற்றும் முகவரி", "எதை நிரூபிக்க விசாரிக்கப்படுகிறார்")
    widths = (Cm(2.0), Cm(8.0), Cm(7.0))
    for cell, header, width in zip(table.rows[0].cells, headers, widths):
        _cell_text(cell, header, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        _shade(cell, NAVY_HEX)
        cell.width = width
    for index, entry in enumerate(data.memo_of_evidence):
        cells = table.add_row().cells
        values = (entry.witness_no, entry.name_and_address, entry.facts_to_prove)
        for cell, value, width in zip(cells, values, widths):
            _cell_text(cell, value)
            cell.width = width
            if index % 2 == 1:
                _shade(cell, ROW_ALT_HEX)


def _charge_sheet(document: Document, data: CaseExtraction, station: StationConfig) -> None:
    sheet = data.charge_sheet
    section_heading(document, "பகுதி - III : இறுதி அறிக்கை (CHARGE SHEET / FINAL REPORT U/S 193 BNSS)")
    add_labelled(document, "அனுப்புநர்:", sheet.sender or station.io_name_rank)
    add_labelled(document, "பெறுநர்:", sheet.recipient or station.magistrate_court)
    add_text(document, sheet.subject, bold=True)
    add_text(document, "குற்றம் சாட்டப்பட்டவர் விபரம்:", bold=True, color=NAVY,
             align=WD_ALIGN_PARAGRAPH.LEFT)
    for line in sheet.accused_particulars:
        add_text(document, line, first_line_indent=1.0)
    add_text(document, "குற்றச்சாட்டு விபரம்:", bold=True, color=NAVY,
             align=WD_ALIGN_PARAGRAPH.LEFT)
    for paragraph_text in sheet.charge_paragraphs:
        add_text(document, paragraph_text, first_line_indent=1.25)
    add_text(document, "", space_after=18)
    add_labelled(document, "இடம்:", sheet.place)
    add_labelled(document, "தேதி:", sheet.date_placeholder)
    add_text(document, "காவல் நிலைய அதிகாரி / புலன் விசாரணை அதிகாரி", bold=True,
             align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=2)
    add_text(document, station.io_name_rank, align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=2)
    add_text(document, station.police_station, size=11, align=WD_ALIGN_PARAGRAPH.RIGHT)


def build_docx(data: CaseExtraction, station: StationConfig) -> bytes:
    """Render the full three-part document and return .docx bytes."""
    document = Document()
    section = document.sections[0]
    section.orientation = WD_ORIENT.PORTRAIT
    section.page_height, section.page_width = Cm(29.7), Cm(21.0)
    for side in ("left_margin", "right_margin"):
        setattr(section, side, Cm(2.0))
    for side in ("top_margin", "bottom_margin"):
        setattr(section, side, Cm(1.8))
    _apply_default_fonts(document)

    _header_block(document, data, station)
    _statements(document, data)
    page_break(document)
    _memo(document, data)
    page_break(document)
    _charge_sheet(document, data, station)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def docx_filename(data: CaseExtraction) -> str:
    meta = data.case_metadata
    crime = "".join(ch for ch in meta.crime_no if ch.isalnum()) or "XX"
    year = "".join(ch for ch in meta.year if ch.isdigit()) or "2026"
    return f"Cr_No_{crime}_{year}_Statements_and_Chargesheet.docx"
