import pytest

from case_logic import (
    collect_warnings, detect_case_type, effective_sections, ensure_closing_line,
    normalize_extraction, suggest_altered_sections,
)
from config import STATEMENT_CLOSING_LINE
from schemas import CaseType, InjuryNature
from tests.conftest import make_extraction

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("sections, medical, expected", [
    ("281, 125(a), 106(1) BNS", "", CaseType.FATAL),
    ("281, 125(b) BNS", "", CaseType.NON_FATAL_GRIEVOUS),
    ("281, 125(a) BNS", "X-ray shows fracture of left tibia", CaseType.NON_FATAL_GRIEVOUS),
    ("281, 125(a) BNS", "எலும்பு முறிவு", CaseType.NON_FATAL_GRIEVOUS),
    ("281, 125(a) BNS", "abrasion 2x1 cm, simple", CaseType.NON_FATAL_SIMPLE),
    ("", "", CaseType.UNKNOWN),
])
def test_detect_case_type(sections, medical, expected):
    assert detect_case_type(sections, medical) == expected


def test_suggest_altered_sections_grievous():
    assert suggest_altered_sections("281, 125 (a) BNS", CaseType.NON_FATAL_GRIEVOUS) == "281, 125(b) BNS"


def test_suggest_altered_sections_noop_cases():
    assert suggest_altered_sections("281, 125(a) BNS", CaseType.NON_FATAL_SIMPLE) == ""
    assert suggest_altered_sections("281, 125(b) BNS", CaseType.NON_FATAL_GRIEVOUS) == ""


def test_effective_sections_prefers_altered():
    assert effective_sections("281, 125(a) BNS", " 281, 125(b) BNS ") == "281, 125(b) BNS"
    assert effective_sections("281, 125(a) BNS", "") == "281, 125(a) BNS"


def test_ensure_closing_line_does_not_mutate():
    original = ["para"]
    result = ensure_closing_line(original)
    assert original == ["para"]
    assert result == ["para", STATEMENT_CLOSING_LINE]
    assert ensure_closing_line(result) == result


def test_normalize_applies_alteration_and_closing(extraction):
    normalized = normalize_extraction(extraction)
    assert normalized.case_metadata.altered_sections == "281, 125(b) BNS"
    assert normalized.statements[0].statement_paragraphs[-1] == STATEMENT_CLOSING_LINE
    # original untouched
    assert extraction.case_metadata.altered_sections == ""
    assert len(extraction.statements[0].statement_paragraphs) == 1


def test_collect_warnings_flags_missing_fields(extraction):
    warnings = collect_warnings(extraction)
    joined = " | ".join(warnings)
    assert "வயது" in joined
    assert "arrest date" in joined
    assert "125(b)" in joined
    assert "closing line missing" in joined


def test_collect_warnings_fatal_without_106():
    data = make_extraction(case_type=CaseType.FATAL, injury_nature=InjuryNature.FATAL)
    assert any("106(1)" in w for w in collect_warnings(data))


def test_collect_warnings_deduplicates():
    data = make_extraction(missing_fields_warnings=["X", "X", " "])
    assert collect_warnings(data).count("X") == 1


@pytest.mark.parametrize("text, expected", [
    ("சம்பவ দিনமான 15.03.2026 அன்று", ["দিনமான"]),
    ("கிழக்கிலிருந்து மேற்கack சென்று", ["மேற்கack"]),
    ("உடأக புகார்", ["உடأக"]),
    ("TN 49 BK 4521 Hero Splendor வாகனத்தில் (Fracture) 281, 125(b) BNS.", []),
    ("“அதிவேகமாக” — 62% பிரேக் திறன்.", []),
    ("281, 125(b) BNS-லிருந்து நிலை-I 125(b)-ன் கீழ்", []),
    ("என்பscribed", ["என்பscribed"]),
    ("125(b) BNS-ன் கீழ் நிலை-I ஆய்வாளர் FIR-ஐ", []),
    ("நானikகிறேன் சான்றளிக்கվելது", ["நானikகிறேன்", "சான்றளிக்கվելது"]),
])
def test_find_script_glitches(text, expected):
    from case_logic import find_script_glitches
    assert find_script_glitches(text) == expected


def test_placeholder_counts_as_missing():
    from case_logic import is_blank
    assert is_blank("______") and is_blank("") and is_blank(" __ ")
    assert not is_blank("42")


def test_collect_warnings_flags_placeholder_age_and_glitches():
    from schemas import AccusedDetails
    data = make_extraction()
    accused = data.case_metadata.accused[0].model_copy(update={"age": "______"})
    data = data.model_copy(update={
        "case_metadata": data.case_metadata.model_copy(update={"accused": [accused]}),
        "statements": [data.statements[0].model_copy(update={
            "statement_paragraphs": ["மேற்கack சென்றேன்."]})],
    })
    joined = " | ".join(collect_warnings(data))
    assert "வயது" in joined
    assert "corrupted text" in joined and "மேற்கack" in joined
