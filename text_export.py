"""Plain-text export for fast pasting into CCTNS."""

from __future__ import annotations

from case_logic import effective_sections
from schemas import CaseExtraction

_RULE = "=" * 70


def build_txt(data: CaseExtraction) -> str:
    meta = data.case_metadata
    sheet = data.charge_sheet
    sections = effective_sections(meta.fir_sections, meta.altered_sections)
    lines: list[str] = [
        f"{meta.ps_name}",
        f"குற்ற எண். {meta.crime_no}/{meta.year}  U/s {sections}",
        _RULE,
        "பகுதி - I : பிரிவு 180(3) BNSS வாக்குமூலங்கள்",
        _RULE,
    ]
    for statement in data.statements:
        lines += ["", f"{statement.witness_no}  {statement.name_age}", statement.role_title,
                  statement.meta_line, ""]
        lines += [p for para in statement.statement_paragraphs for p in (para, "")]
    lines += ["", _RULE, "பகுதி - II : சாட்சிகள் பட்டியல் (MEMO OF EVIDENCE)", _RULE]
    for entry in data.memo_of_evidence:
        lines.append(f"{entry.witness_no} | {entry.name_and_address} | {entry.facts_to_prove}")
    lines += ["", _RULE, "பகுதி - III : இறுதி அறிக்கை (U/s 193 BNSS)", _RULE,
              f"அனுப்புநர்: {sheet.sender}", f"பெறுநர்: {sheet.recipient}", sheet.subject, "",
              "குற்றம் சாட்டப்பட்டவர் விபரம்:", *sheet.accused_particulars, "",
              "குற்றச்சாட்டு விபரம்:"]
    lines += [p for para in sheet.charge_paragraphs for p in (para, "")]
    lines += [f"இடம்: {sheet.place}", f"தேதி: {sheet.date_placeholder}"]
    return "\n".join(lines).strip() + "\n"


def statement_text(statement_paragraphs: list[str]) -> str:
    return "\n\n".join(p.strip() for p in statement_paragraphs if p.strip())


def split_paragraphs(text: str) -> list[str]:
    """Inverse of statement_text: blank-line separated blocks -> paragraphs."""
    blocks = [block.strip() for block in text.replace("\r\n", "\n").split("\n\n")]
    return [block for block in blocks if block]
