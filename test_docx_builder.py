import io
import zipfile

import pytest
from docx import Document

from case_logic import normalize_extraction
from config import DEFAULT_STATION, TAMIL_FONT
from docx_builder import build_docx, docx_filename

pytestmark = pytest.mark.unit


@pytest.fixture
def docx_bytes(extraction):
    return build_docx(normalize_extraction(extraction), DEFAULT_STATION)


def test_docx_contains_all_three_parts(docx_bytes):
    text = "\n".join(p.text for p in Document(io.BytesIO(docx_bytes)).paragraphs)
    assert "பகுதி - I" in text
    assert "பகுதி - II" in text
    assert "பகுதி - III" in text
    assert "281, 125(b) BNS" in text


def test_every_run_has_sakalbharathi_rfonts(docx_bytes):
    document = Document(io.BytesIO(docx_bytes))
    runs = [r for p in document.paragraphs for r in p.runs]
    runs += [r for t in document.tables for row in t.rows for c in row.cells
             for p in c.paragraphs for r in p.runs]
    assert runs
    for run in runs:
        fonts = run._element.rPr.rFonts
        for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
            assert fonts.get(f"{{http://schemas.openxmlformats.org/wordprocessingml/2006/main}}{attr}") == TAMIL_FONT


def test_memo_table_has_header_and_rows(docx_bytes):
    table = Document(io.BytesIO(docx_bytes)).tables[0]
    assert len(table.rows) == 3
    assert table.rows[0].cells[0].text == "வ.எண்"
    xml = zipfile.ZipFile(io.BytesIO(docx_bytes)).read("word/document.xml").decode()
    assert 'w:fill="1F2A56"' in xml
    assert 'w:fill="F2F2F2"' in xml


def test_docx_filename(extraction):
    assert docx_filename(extraction) == "Cr_No_45_2026_Statements_and_Chargesheet.docx"
