"""TN Police CD -> 180(3) BNSS Statements & Charge Sheet generator (Streamlit)."""

from __future__ import annotations

import io
import logging

import pandas as pd
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from case_logic import collect_warnings, effective_sections, normalize_extraction
from docx_builder import build_docx, docx_filename
from gemini_extractor import ExtractionError, UploadedDoc, extract_case, make_doc
from schemas import CaseExtraction, ChargeSheet, MemoEntry
from text_export import build_txt, split_paragraphs, statement_text
from ui_sidebar import SidebarSettings, render_sidebar

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="TN Police – CD to 180(3) BNSS & Charge Sheet",
    page_icon="🚔",
    layout="wide",
)

STATE_RESULT = "extraction"
STATE_GEN = "generation_id"
STATE_MODEL = "model_used"


# ------------------------------------------------------------------ uploads
def _page_count(doc: UploadedDoc) -> str:
    if doc.mime_type != "application/pdf":
        return "image"
    try:
        return f"{len(PdfReader(io.BytesIO(doc.data)).pages)} pages"
    except (PdfReadError, ValueError) as exc:
        logger.warning("Could not read PDF %s: %s", doc.name, exc)
        return "unreadable PDF"


def render_uploads() -> list[UploadedDoc]:
    files = st.file_uploader(
        "📂 Upload Case Diary files — one combined CD PDF, or separate FIR, AR, WC, PMR, "
        "MVI Form AIR, Rough Sketch, Observation Mahazar (PDF / JPG / PNG)",
        type=["pdf", "jpg", "jpeg", "png"],
        accept_multiple_files=True,
    )
    docs: list[UploadedDoc] = []
    rows: list[dict[str, str]] = []
    for file in files or []:
        try:
            doc = make_doc(file.name, file.getvalue())
        except ExtractionError as exc:
            st.error(str(exc))
            continue
        docs.append(doc)
        rows.append({"File": doc.name, "Type": doc.mime_type,
                     "Size": f"{len(doc.data) / 1024:,.0f} KB", "Pages": _page_count(doc)})
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    return docs


def run_generation(settings: SidebarSettings, docs: list[UploadedDoc]) -> None:
    with st.status("Generating statements & charge sheet...", expanded=True) as status:
        try:
            result, model_used = extract_case(
                api_key=settings.api_key,
                model=settings.model,
                docs=docs,
                station=settings.station,
                custom_instructions=settings.custom_instructions,
                case_type_override=settings.case_type_override,
                progress=status.write,
            )
            status.write("Drafting 180(3) BNSS Statements & Final Report...")
            normalized = normalize_extraction(result)
            status.write("Building SakalBharathi Word Document...")
            build_docx(normalized, settings.station)  # validate render early
        except ExtractionError as exc:
            status.update(label="Generation failed", state="error")
            st.error(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - surface anything unexpected
            logger.exception("Unexpected generation failure")
            status.update(label="Generation failed", state="error")
            st.error(f"Unexpected error: {type(exc).__name__}. See server logs for details.")
            return
        status.update(label=f"Done with {model_used}", state="complete", expanded=False)
    st.session_state[STATE_RESULT] = normalized
    st.session_state[STATE_MODEL] = model_used
    st.session_state[STATE_GEN] = st.session_state.get(STATE_GEN, 0) + 1


# --------------------------------------------------------------------- tabs
def render_summary_tab(data: CaseExtraction) -> None:
    meta = data.case_metadata
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Crime No.", f"{meta.crime_no}/{meta.year}")
    c2.metric("Case type", meta.case_type.value.replace("_", " ").title())
    c3.metric("Injury", meta.injury_nature.value)
    c4.metric("Witnesses", len(data.statements))

    st.markdown(f"**Sections:** {effective_sections(meta.fir_sections, meta.altered_sections)}")
    if meta.altered_sections:
        st.info(f"Section alteration: **{meta.fir_sections} → {meta.altered_sections}**")

    st.table(pd.DataFrame({
        "Field": ["Police Station", "District", "Occurrence", "Place", "FIR registered",
                  "Complainant", "Victims", "Mechanical defect (MVI)", "Medical"],
        "Value": [meta.ps_name, meta.district,
                  f"{meta.occurrence_date} {meta.occurrence_time}",
                  meta.place_of_occurrence, meta.fir_date_time, meta.complainant_name,
                  ", ".join(meta.victims), meta.mechanical_defect_status, meta.medical_summary],
    }))
    if meta.accused:
        st.markdown("**Accused**")
        st.dataframe(pd.DataFrame([a.model_dump() for a in meta.accused]),
                     hide_index=True, width="stretch")
    if meta.vehicles:
        st.markdown("**Vehicles**")
        st.dataframe(pd.DataFrame([v.model_dump() for v in meta.vehicles]),
                     hide_index=True, width="stretch")

    warnings = collect_warnings(data)
    st.markdown("### ✅ Verification checklist")
    if warnings:
        for warning in warnings:
            st.warning(warning)
    else:
        st.success("No missing details detected. Still verify every fact against the CD.")


def render_statements_tab(data: CaseExtraction, gen: int) -> None:
    st.caption("Edit any statement below. The copy icon on each grey block copies the "
               "text exactly as shown (SakalBharathi-safe Unicode) for CCTNS.")
    for index, statement in enumerate(data.statements):
        title = f"{statement.witness_no} — {statement.name_age} · {statement.role_title}"
        with st.expander(title, expanded=index == 0):
            st.text_input("Witness heading", statement.name_age, key=f"g{gen}_s{index}_name")
            st.text_input("Role", statement.role_title, key=f"g{gen}_s{index}_role")
            st.text_input("Meta line", statement.meta_line, key=f"g{gen}_s{index}_meta")
            edited = st.text_area(
                "Statement (blank line between paragraphs)",
                statement_text(statement.statement_paragraphs),
                height=320,
                key=f"g{gen}_s{index}_body",
            )
            st.code(edited, language=None, wrap_lines=True)


def render_charge_tab(data: CaseExtraction, gen: int) -> None:
    st.markdown("#### Memo of Evidence")
    st.data_editor(
        pd.DataFrame([m.model_dump() for m in data.memo_of_evidence],
                     columns=["witness_no", "name_and_address", "facts_to_prove"]),
        num_rows="dynamic",
        hide_index=True,
        width="stretch",
        key=f"g{gen}_memo",
    )
    sheet = data.charge_sheet
    st.markdown("#### Charge Sheet (U/s 193 BNSS)")
    st.text_area("அனுப்புநர் (Sender)", sheet.sender, key=f"g{gen}_cs_sender")
    st.text_area("பெறுநர் (Recipient)", sheet.recipient, key=f"g{gen}_cs_recipient")
    st.text_area("பொருள் (Subject)", sheet.subject, key=f"g{gen}_cs_subject")
    st.text_area("குற்றம் சாட்டப்பட்டவர் விபரம் (one item per line)",
                 "\n".join(sheet.accused_particulars), height=150, key=f"g{gen}_cs_accused")
    st.text_area("குற்றச்சாட்டு விபரம் (blank line between paragraphs)",
                 statement_text(sheet.charge_paragraphs), height=360, key=f"g{gen}_cs_charge")
    c1, c2 = st.columns(2)
    c1.text_input("இடம் (Place)", sheet.place, key=f"g{gen}_cs_place")
    c2.text_input("தேதி (Date)", sheet.date_placeholder, key=f"g{gen}_cs_date")


# ---------------------------------------------------------------- edit merge
def _memo_from_editor(original: list[MemoEntry], gen: int) -> list[MemoEntry]:
    """Rebuild memo rows from the data_editor's delta state."""
    delta = st.session_state.get(f"g{gen}_memo")
    if not delta:
        return list(original)
    rows = [m.model_dump() for m in original]
    rows = [
        {**row, **delta.get("edited_rows", {}).get(i, {})} for i, row in enumerate(rows)
    ]
    deleted = set(delta.get("deleted_rows", []))
    rows = [row for i, row in enumerate(rows) if i not in deleted]
    rows += [
        {"witness_no": "", "name_and_address": "", "facts_to_prove": "", **added}
        for added in delta.get("added_rows", [])
    ]
    return [MemoEntry(**{k: str(v or "") for k, v in row.items()}) for row in rows]


def apply_edits(data: CaseExtraction, gen: int) -> CaseExtraction:
    """Return a new CaseExtraction containing the officer's on-screen edits."""
    state = st.session_state

    def get(key: str, fallback: str) -> str:
        return state.get(f"g{gen}_{key}", fallback)

    statements = [
        s.model_copy(update={
            "name_age": get(f"s{i}_name", s.name_age),
            "role_title": get(f"s{i}_role", s.role_title),
            "meta_line": get(f"s{i}_meta", s.meta_line),
            "statement_paragraphs": split_paragraphs(
                get(f"s{i}_body", statement_text(s.statement_paragraphs))
            ),
        })
        for i, s in enumerate(data.statements)
    ]
    sheet = data.charge_sheet
    accused_text = get("cs_accused", "\n".join(sheet.accused_particulars))
    charge = ChargeSheet(
        sender=get("cs_sender", sheet.sender),
        recipient=get("cs_recipient", sheet.recipient),
        subject=get("cs_subject", sheet.subject),
        accused_particulars=[ln.strip() for ln in accused_text.splitlines() if ln.strip()],
        charge_paragraphs=split_paragraphs(
            get("cs_charge", statement_text(sheet.charge_paragraphs))
        ),
        place=get("cs_place", sheet.place),
        date_placeholder=get("cs_date", sheet.date_placeholder),
    )
    return data.model_copy(update={
        "statements": statements,
        "memo_of_evidence": _memo_from_editor(data.memo_of_evidence, gen),
        "charge_sheet": charge,
    })


def render_downloads(data: CaseExtraction, settings: SidebarSettings) -> None:
    filename = docx_filename(data)
    try:
        docx_bytes = build_docx(data, settings.station)
    except Exception as exc:  # noqa: BLE001
        logger.exception("DOCX build failed")
        st.error(f"Could not build Word document: {type(exc).__name__}")
        return
    c1, c2 = st.columns([2, 1])
    c1.download_button(
        f"⬇️ Download {filename}",
        data=docx_bytes,
        file_name=filename,
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        type="primary",
        width="stretch",
    )
    c2.download_button(
        "⬇️ Plain text (.txt)",
        data=build_txt(data).encode("utf-8"),
        file_name=filename.replace(".docx", ".txt"),
        mime="text/plain",
        width="stretch",
    )
    st.caption("Install the SakalBharathi font on the PC that opens the .docx. "
               "Verify every fact against the original CD before filing.")


# --------------------------------------------------------------------- main
def main() -> None:
    settings = render_sidebar()
    st.title("🚔 Case Diary → 180(3) BNSS Statements & Charge Sheet")
    st.caption("தமிழ்நாடு காவல்துறை · போக்குவரத்து புலனாய்வு பிரிவு / சட்டம் ஒழுங்கு · "
               "AI-assisted draft — the Investigating Officer remains responsible for "
               "verifying every statement.")

    docs = render_uploads()
    disabled = not docs or not settings.api_key
    if st.button("⚡ Generate Statements & Charge Sheet", type="primary",
                 disabled=disabled, width="stretch"):
        run_generation(settings, docs)
    if not docs:
        st.info("Upload the Case Diary files to start.")
    elif not settings.api_key:
        st.error("Gemini API key is not configured. Administrator: add GEMINI_API_KEY "
                 "in Streamlit Cloud → App settings → Secrets (or .streamlit/secrets.toml).")

    data: CaseExtraction | None = st.session_state.get(STATE_RESULT)
    if data is None:
        return
    gen = st.session_state.get(STATE_GEN, 0)
    st.divider()
    st.caption(f"Drafted with **{st.session_state.get(STATE_MODEL, '')}**")
    tab1, tab2, tab3 = st.tabs([
        "📋 Case Summary & Checklist",
        "📝 180(3) BNSS Statements",
        "⚖️ Memo of Evidence & Charge Sheet",
    ])
    with tab1:
        render_summary_tab(data)
    with tab2:
        render_statements_tab(data, gen)
    with tab3:
        render_charge_tab(data, gen)

    st.divider()
    render_downloads(apply_edits(data, gen), settings)


main()
