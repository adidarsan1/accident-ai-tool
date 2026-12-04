"""Deterministic post-processing of the Gemini extraction.

Gemini does the reading; these pure functions double-check the legal rules
(grievous -> 125(b), fatal -> 106(1), closing line, missing fields) so the
officer sees a warning even when the model slips.
"""

from __future__ import annotations

import re

from config import STATEMENT_CLOSING_LINE
from schemas import CaseExtraction, CaseType, InjuryNature

_GRIEVOUS_KEYWORDS = (
    "grievous", "fracture", "dislocation", "surgery", "orif",
    "எலும்பு முறிவு", "கொடுங்காயம்", "அறுவை",
)
_CLOSING_MARKERS = ("தெரிவித்துக் கொண்டேன்", "தெரிவித்துக்கொண்டேன்")
_TOKEN_STRIP = ".,;:!?()[]{}\"'“”‘’-–—/"


def is_blank(value: str) -> bool:
    """True for empty strings and '______' style placeholders."""
    return not value.replace("_", "").replace(".", "").strip()


def _is_tamil(ch: str) -> bool:
    return "\u0B80" <= ch <= "\u0BFF"


def _is_allowed(ch: str) -> bool:
    return (
        ch.isascii()
        or _is_tamil(ch)
        or ch in "\u200c\u200d\u00a0₹°×–—‘’“”…•→"
    )


def find_script_glitches(text: str) -> list[str]:
    """Words with foreign-script letters or Tamil+Latin letters fused together.

    Catches model glitches such as 'দিনமான' (Bengali) or 'மேற்கack' that
    would corrupt the text when pasted into CCTNS.
    """
    glitches: list[str] = []
    # Hyphenated legal suffixes such as "BNS-ன்" or "நிலை-I" are valid, so each
    # hyphen-separated part is checked on its own.
    for raw in text.replace("-", " ").split():
        token = raw.strip(_TOKEN_STRIP)
        if not token:
            continue
        foreign = any(not _is_allowed(ch) for ch in token)
        # "BNS-ன்" / "நிலை-I" are valid: only flag Tamil+Latin fused in one part.
        fused = any(
            any(_is_tamil(ch) for ch in part)
            and any(ch.isascii() and ch.isalpha() for ch in part)
            for part in re.split(r"[-–/]", token)
        )
        if foreign or fused:
            glitches.append(token)
    return list(dict.fromkeys(glitches))


def detect_case_type(sections: str, medical_text: str = "") -> CaseType:
    """Infer the RTA case type from FIR sections and medical findings."""
    normalized = sections.replace(" ", "").lower()
    if "106(1)" in normalized or "304a" in normalized:
        return CaseType.FATAL
    if "125(b)" in normalized:
        return CaseType.NON_FATAL_GRIEVOUS
    medical = medical_text.lower()
    if any(keyword in medical for keyword in _GRIEVOUS_KEYWORDS):
        return CaseType.NON_FATAL_GRIEVOUS
    if "125(a)" in normalized or "281" in normalized:
        return CaseType.NON_FATAL_SIMPLE
    return CaseType.UNKNOWN


def suggest_altered_sections(fir_sections: str, case_type: CaseType) -> str:
    """Return altered sections for a grievous case, or '' when none needed."""
    if case_type != CaseType.NON_FATAL_GRIEVOUS:
        return ""
    if "125(b)" in fir_sections.replace(" ", ""):
        return ""
    altered = re.sub(r"125\s*\(\s*a\s*\)", "125(b)", fir_sections)
    return altered if altered != fir_sections else ""


def effective_sections(fir_sections: str, altered_sections: str) -> str:
    """Sections to print on the charge sheet: altered ones take precedence."""
    return altered_sections.strip() or fir_sections.strip()


def statement_has_closing(paragraphs: list[str]) -> bool:
    if not paragraphs:
        return False
    tail = paragraphs[-1]
    return any(marker in tail for marker in _CLOSING_MARKERS)


def ensure_closing_line(paragraphs: list[str]) -> list[str]:
    """Return a new paragraph list that ends with the mandatory closing line."""
    if statement_has_closing(paragraphs):
        return list(paragraphs)
    return [*paragraphs, STATEMENT_CLOSING_LINE]


def collect_warnings(extraction: CaseExtraction) -> list[str]:
    """Combine model warnings with rule-based checks (no duplicates)."""
    meta = extraction.case_metadata
    warnings = list(meta.missing_fields_warnings)

    for index, accused in enumerate(meta.accused, start=1):
        label = accused.name or f"எதிரி {index}"
        if is_blank(accused.age):
            warnings.append(f"{label}: வயது (age) CD-ல் இல்லை")
        if is_blank(accused.arrest_date):
            warnings.append(f"{label}: கைது / பிணை தேதி (arrest date) CD-ல் இல்லை")
        if is_blank(accused.driving_licence_no):
            warnings.append(f"{label}: ஓட்டுநர் உரிம எண் (DL No.) இல்லை")
    if not meta.accused:
        warnings.append("எதிரி விபரம் எதுவும் கண்டறியப்படவில்லை (No accused found)")

    if meta.injury_nature == InjuryNature.GRIEVOUS and not (
        meta.altered_sections or "125(b)" in meta.fir_sections.replace(" ", "")
    ):
        warnings.append("Grievous injury found but section not altered to 125(b) BNS")
    if meta.case_type == CaseType.FATAL and "106(1)" not in effective_sections(
        meta.fir_sections, meta.altered_sections
    ).replace(" ", ""):
        warnings.append("Fatal case but 106(1) BNS not found in sections")

    for statement in extraction.statements:
        if not statement_has_closing(statement.statement_paragraphs):
            warnings.append(
                f"{statement.witness_no} {statement.name_age}: closing line missing "
                "(auto-added)"
            )

    warnings.extend(_glitch_warnings(extraction))
    return list(dict.fromkeys(w.strip() for w in warnings if w.strip()))


def _glitch_warnings(extraction: CaseExtraction) -> list[str]:
    sources = [
        (f"{s.witness_no} {s.name_age}", " ".join([s.name_age, s.meta_line, *s.statement_paragraphs]))
        for s in extraction.statements
    ]
    sheet = extraction.charge_sheet
    sources.append(("Charge sheet", " ".join(
        [sheet.subject, *sheet.accused_particulars, *sheet.charge_paragraphs]
    )))
    return [
        f"{label}: corrupted text (foreign script / mixed letters) — fix: {', '.join(found)}"
        for label, text in sources
        if (found := find_script_glitches(text))
    ]


def normalize_extraction(extraction: CaseExtraction) -> CaseExtraction:
    """Return a corrected copy: closing lines + section alteration applied."""
    meta = extraction.case_metadata
    altered = meta.altered_sections or suggest_altered_sections(
        meta.fir_sections, meta.case_type
    )
    statements = [
        s.model_copy(update={"statement_paragraphs": ensure_closing_line(s.statement_paragraphs)})
        for s in extraction.statements
    ]
    return extraction.model_copy(
        update={
            "case_metadata": meta.model_copy(update={"altered_sections": altered}),
            "statements": statements,
        }
    )
