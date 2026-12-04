import pytest

from config import DEFAULT_STATION, POLICE_CLOSING_LINE, STATEMENT_CLOSING_LINE
from gemini_extractor import ExtractionError, make_doc, mime_type_for
from prompts import SYSTEM_INSTRUCTION, build_user_prompt
from text_export import build_txt, split_paragraphs, statement_text

pytestmark = pytest.mark.unit


def test_paragraph_roundtrip():
    paras = ["ஒன்று", "இரண்டு\nதொடர்ச்சி"]
    assert split_paragraphs(statement_text(paras)) == paras
    assert split_paragraphs("a\r\n\r\n\r\nb") == ["a", "b"]


def test_build_txt_contains_sections(extraction):
    txt = build_txt(extraction)
    assert "குற்ற எண். 45/2026" in txt
    assert "சா.2 | டாக்டர்" in txt


def test_system_instruction_has_mandatory_rules():
    assert STATEMENT_CLOSING_LINE in SYSTEM_INSTRUCTION
    assert "Mechanical Defect" in SYSTEM_INSTRUCTION
    assert "நான்குமால்" in SYSTEM_INSTRUCTION
    assert POLICE_CLOSING_LINE in SYSTEM_INSTRUCTION
    assert "NEVER invent" in SYSTEM_INSTRUCTION


def test_user_prompt_includes_station_and_override():
    prompt = build_user_prompt(DEFAULT_STATION, "Add alteration report", "FATAL", ["fir.pdf"])
    assert DEFAULT_STATION.io_name_rank in prompt
    assert "FATAL" in prompt and "fir.pdf" in prompt and "Add alteration report" in prompt
    assert "Auto-detect" in build_user_prompt(DEFAULT_STATION, "", "AUTO", [])


def test_mime_and_validation():
    assert mime_type_for("CD.PDF") == "application/pdf"
    assert mime_type_for("a.jpeg") == "image/jpeg"
    with pytest.raises(ExtractionError):
        mime_type_for("notes.docx")
    with pytest.raises(ExtractionError):
        make_doc("empty.pdf", b"")
    assert make_doc("x.png", b"\x89PNG").mime_type == "image/png"


def test_station_config_is_immutable():
    updated = DEFAULT_STATION.with_updates(district_en="TRICHY")
    assert updated.district_en == "TRICHY"
    assert DEFAULT_STATION.district_en == "THANJAVUR"
