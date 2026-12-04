"""Second Gemini pass that rewrites only text with mixed-script glitches.

Flash models sometimes put Hindi / Malayalam / Armenian letters, or Latin
letters, inside Tamil words ("समीपத்தில்", "நானikகிறேன்"). Those break when
pasted into CCTNS. This module collects just the affected passages, asks
Gemini to rewrite the bad words in proper Tamil, and accepts a fix only if:

* the fixed text has no glitches left,
* every number (dates, times, AR/Reg. Nos., vehicle digits) is unchanged,
* the length stays within 25% of the original.

Anything that fails a check, or any API error, keeps the original text, so
the officer still sees the warning. The draft is never lost.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Callable, Sequence

from google.genai import types
from pydantic import BaseModel

from case_logic import find_script_glitches
from schemas import CaseExtraction

logger = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]

_MAX_LENGTH_CHANGE = 0.25
REPAIR_TIMEOUT_SECONDS = 60  # repair is optional; never keep the officer waiting long
MAX_REPAIR_MODELS = 2
_NUMBER_RE = re.compile(r"\d+")

REPAIR_INSTRUCTION = """
You repair Tamil Nadu Police legal drafts. Each item contains Tamil text in which
the listed words are corrupted: they contain letters from another script
(Devanagari, Malayalam, Bengali, Armenian, Arabic ...) or English letters fused
inside a Tamil word.

For each item return fixed_text that is IDENTICAL to the input text except that
each listed bad word is replaced by the correct Tamil word that fits the
sentence. Rules:
- Change nothing else: keep every other word, number, name, date, time, vehicle
  number, section of law and punctuation exactly as given.
- Do not add or remove facts, words or sentences.
- Translate the MEANING of a foreign-script word into common modern Tamil used in
  police statements; do not just transliterate its sound (e.g. Hindi "समीप" /
  Malayalam "സമീപ" = near -> "அருகில்", not "சமீபத்தில்", which means "recently").
- Output only proper Unicode Tamil for the replaced words.
- Return every item id exactly once.
""".strip()


class RepairItem(BaseModel):
    id: str
    fixed_text: str


class RepairResult(BaseModel):
    items: list[RepairItem]


# ----------------------------------------------------------------- addressing
def _passages(data: CaseExtraction) -> dict[str, str]:
    """Every free-text field of the draft, keyed by a stable id."""
    found: dict[str, str] = {}
    for i, s in enumerate(data.statements):
        found[f"s{i}.name"] = s.name_age
        found[f"s{i}.role"] = s.role_title
        found[f"s{i}.meta"] = s.meta_line
        for j, para in enumerate(s.statement_paragraphs):
            found[f"s{i}.p{j}"] = para
    for i, m in enumerate(data.memo_of_evidence):
        found[f"m{i}.name"] = m.name_and_address
        found[f"m{i}.facts"] = m.facts_to_prove
    sheet = data.charge_sheet
    found["cs.subject"] = sheet.subject
    for j, line in enumerate(sheet.accused_particulars):
        found[f"cs.a{j}"] = line
    for j, para in enumerate(sheet.charge_paragraphs):
        found[f"cs.p{j}"] = para
    return found


def find_glitched_passages(data: CaseExtraction) -> dict[str, list[str]]:
    """id -> bad words, for every passage that needs repair."""
    return {
        key: bad
        for key, text in _passages(data).items()
        if (bad := find_script_glitches(text))
    }


def apply_fixes(data: CaseExtraction, fixes: dict[str, str]) -> CaseExtraction:
    """Return a new CaseExtraction with the given passage ids replaced."""
    if not fixes:
        return data

    def pick(key: str, original: str) -> str:
        return fixes.get(key, original)

    statements = [
        s.model_copy(update={
            "name_age": pick(f"s{i}.name", s.name_age),
            "role_title": pick(f"s{i}.role", s.role_title),
            "meta_line": pick(f"s{i}.meta", s.meta_line),
            "statement_paragraphs": [
                pick(f"s{i}.p{j}", p) for j, p in enumerate(s.statement_paragraphs)
            ],
        })
        for i, s in enumerate(data.statements)
    ]
    memo = [
        m.model_copy(update={
            "name_and_address": pick(f"m{i}.name", m.name_and_address),
            "facts_to_prove": pick(f"m{i}.facts", m.facts_to_prove),
        })
        for i, m in enumerate(data.memo_of_evidence)
    ]
    sheet = data.charge_sheet
    charge = sheet.model_copy(update={
        "subject": pick("cs.subject", sheet.subject),
        "accused_particulars": [
            pick(f"cs.a{j}", a) for j, a in enumerate(sheet.accused_particulars)
        ],
        "charge_paragraphs": [
            pick(f"cs.p{j}", p) for j, p in enumerate(sheet.charge_paragraphs)
        ],
    })
    return data.model_copy(
        update={"statements": statements, "memo_of_evidence": memo, "charge_sheet": charge}
    )


# ----------------------------------------------------------------- validation
def is_safe_fix(original: str, fixed: str) -> bool:
    """Accept a rewrite only if it is clean and changed no facts."""
    if not fixed.strip() or find_script_glitches(fixed):
        return False
    if Counter(_NUMBER_RE.findall(original)) != Counter(_NUMBER_RE.findall(fixed)):
        return False
    change = abs(len(fixed) - len(original)) / max(len(original), 1)
    return change <= _MAX_LENGTH_CHANGE


# ------------------------------------------------------------------ Gemini call
def _build_request(glitched: dict[str, list[str]], passages: dict[str, str]) -> str:
    blocks = [
        f"### id: {key}\nbad words: {', '.join(bad)}\ntext:\n{passages[key]}"
        for key, bad in glitched.items()
    ]
    return "Repair these items:\n\n" + "\n\n".join(blocks)


def _ask_gemini(client, model: str, request: str) -> RepairResult:
    response = client.models.generate_content(
        model=model,
        contents=request,
        config=types.GenerateContentConfig(
            system_instruction=REPAIR_INSTRUCTION,
            response_mime_type="application/json",
            response_schema=RepairResult,
            temperature=0.0,
            http_options=types.HttpOptions(
                timeout=REPAIR_TIMEOUT_SECONDS * 1000,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        ),
    )
    if isinstance(response.parsed, RepairResult):
        return response.parsed
    return RepairResult.model_validate_json(response.text or '{"items": []}')


def repair_script_glitches(
    client,
    models: Sequence[str],
    data: CaseExtraction,
    progress: ProgressFn = lambda _msg: None,
) -> tuple[CaseExtraction, int, int]:
    """Return (repaired_data, passages_fixed, passages_still_broken).

    Never raises for API problems: the unrepaired draft is returned instead.
    """
    glitched = find_glitched_passages(data)
    if not glitched:
        return data, 0, 0
    passages = _passages(data)
    word_count = sum(len(bad) for bad in glitched.values())
    progress(f"Repairing {word_count} mixed-script word(s) in {len(glitched)} passage(s)...")
    request = _build_request(glitched, passages)

    result: RepairResult | None = None
    for model in list(dict.fromkeys(models))[:MAX_REPAIR_MODELS]:
        try:
            result = _ask_gemini(client, model, request)
            break
        except Exception as exc:  # noqa: BLE001 - repair is best effort
            logger.warning("Script repair failed with %s: %s", model, exc)
    if result is None:
        progress("Automatic repair unavailable; flagged words are listed in the checklist.")
        return data, 0, len(glitched)

    fixes = {
        item.id: item.fixed_text
        for item in result.items
        if item.id in glitched and is_safe_fix(passages[item.id], item.fixed_text)
    }
    repaired = apply_fixes(data, fixes)
    remaining = len(glitched) - len(fixes)
    progress(f"Repaired {len(fixes)} passage(s); {remaining} left for manual check.")
    return repaired, len(fixes), remaining
