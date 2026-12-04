"""Tests for the mixed-script repair pass (Gemini faked, no network)."""

from types import SimpleNamespace

import pytest

from script_repair import (
    RepairItem,
    RepairResult,
    apply_fixes,
    find_glitched_passages,
    is_safe_fix,
    repair_script_glitches,
)
from tests.conftest import make_extraction

pytestmark = pytest.mark.unit

BAD_PARA = "15.03.2026 அன்று 19.45 மணிக்கு ரவுண்டானா समीपத்தில் விபத்து நடந்தது."
GOOD_PARA = "15.03.2026 அன்று 19.45 மணிக்கு ரவுண்டானா அருகில் விபத்து நடந்தது."
BAD_CHARGE = "எதிரி வாகனத்தை സമീപம் ஓட்டி வந்தார்."
GOOD_CHARGE = "எதிரி வாகனத்தை அருகில் ஓட்டி வந்தார்."


def glitched_extraction():
    data = make_extraction()
    statement = data.statements[0].model_copy(
        update={"statement_paragraphs": ["நான் வசித்து வருகிறேன்.", BAD_PARA]}
    )
    sheet = data.charge_sheet.model_copy(update={"charge_paragraphs": [BAD_CHARGE]})
    return data.model_copy(update={"statements": [statement], "charge_sheet": sheet})


class FakeClient:
    def __init__(self, items=None, fail_models=()):
        self.items, self.fail_models, self.calls = items or [], set(fail_models), []
        self.models = self

    def generate_content(self, model, contents, config):
        self.calls.append((model, contents))
        if model in self.fail_models:
            raise ConnectionError("down")
        return SimpleNamespace(parsed=RepairResult(items=self.items), text=None)


def test_find_glitched_passages():
    found = find_glitched_passages(glitched_extraction())
    assert found == {"s0.p1": ["समीपத்தில்"], "cs.p0": ["സമീപம்"]}


def test_apply_fixes_is_immutable():
    data = glitched_extraction()
    fixed = apply_fixes(data, {"s0.p1": GOOD_PARA})
    assert fixed.statements[0].statement_paragraphs[1] == GOOD_PARA
    assert data.statements[0].statement_paragraphs[1] == BAD_PARA


@pytest.mark.parametrize("fixed, ok", [
    (GOOD_PARA, True),
    (BAD_PARA, False),                                            # glitch still there
    (GOOD_PARA.replace("19.45", "18.45"), False),                 # a number changed
    (GOOD_PARA + " எதிரி அதிவேகமாக வந்தார் என்று சாட்சி கூறினார்.", False),  # facts added
    ("", False),
])
def test_is_safe_fix(fixed, ok):
    assert is_safe_fix(BAD_PARA, fixed) is ok


def test_repair_fixes_all_passages():
    client = FakeClient([RepairItem(id="s0.p1", fixed_text=GOOD_PARA),
                         RepairItem(id="cs.p0", fixed_text=GOOD_CHARGE)])
    repaired, fixed, left = repair_script_glitches(client, ["m1"], glitched_extraction())
    assert (fixed, left) == (2, 0)
    assert repaired.statements[0].statement_paragraphs[1] == GOOD_PARA
    assert repaired.charge_sheet.charge_paragraphs == [GOOD_CHARGE]
    assert find_glitched_passages(repaired) == {}
    assert "समीपத்தில்" in client.calls[0][1]  # bad word sent to Gemini


def test_unsafe_fix_is_rejected_and_kept():
    client = FakeClient([RepairItem(id="s0.p1", fixed_text=GOOD_PARA.replace("19.45", "9.45")),
                         RepairItem(id="unknown", fixed_text="x")])
    repaired, fixed, left = repair_script_glitches(client, ["m1"], glitched_extraction())
    assert (fixed, left) == (0, 2)
    assert repaired.statements[0].statement_paragraphs[1] == BAD_PARA


def test_falls_back_to_next_model_then_gives_up_gracefully():
    client = FakeClient([RepairItem(id="cs.p0", fixed_text=GOOD_CHARGE)], fail_models={"m1"})
    _, fixed, left = repair_script_glitches(client, ["m1", "m2"], glitched_extraction())
    assert (fixed, left) == (1, 1)
    assert [m for m, _ in client.calls] == ["m1", "m2"]

    down = FakeClient(fail_models={"m1", "m2"})
    data = glitched_extraction()
    repaired, fixed, left = repair_script_glitches(down, ["m1", "m2"], data)
    assert repaired is data and (fixed, left) == (0, 2)


def test_clean_draft_makes_no_call():
    client = FakeClient()
    data = make_extraction()
    assert repair_script_glitches(client, ["m1"], data) == (data, 0, 0)
    assert client.calls == []


def test_tries_at_most_two_models():
    down = FakeClient(fail_models={"m1", "m2", "m3"})
    repair_script_glitches(down, ["m1", "m2", "m3"], glitched_extraction())
    assert [m for m, _ in down.calls] == ["m1", "m2"]
