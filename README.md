# 🚔 TN Police — Case Diary → 180(3) BNSS Statements & Charge Sheet

Streamlit app for Tamil Nadu Police (TIW / Law & Order) that reads scanned Case Diary
documents (FIR, AR, Wound Certificate, PMR, MVI Form AIR, Observation Mahazar, Rough
Sketch; typed or handwritten Tamil/English) with **Gemini** (default `gemini-3.6-flash`) and drafts:

1. **பகுதி I** – Section 180(3) BNSS witness statements (copy-ready for CCTNS)
2. **பகுதி II** – Memo of Evidence (witness table)
3. **பகுதி III** – Final Report / Charge Sheet U/s 193 BNSS

Output is a `.docx` where **every run uses SakalBharathi** (`w:ascii`, `w:hAnsi`, `w:cs`,
`w:eastAsia`), so Tamil vowel signs (ெ ே ி ீ) do not break when pasted into CCTNS. A `.txt`
export is also provided.

> ⚠️ This tool produces **drafts**. The Investigating Officer must verify every fact
> against the original Case Diary before filing. Case documents are sent to Google's
> Gemini API: follow your department's data-handling policy before uploading real cases.

## Features

- Multi-file upload (PDF/JPG/PNG, up to 50 MB each) with page counts
- Small uploads are sent inline; large ones go through the Gemini File API and are deleted afterwards
- Structured JSON output via a Pydantic `response_schema`
- Busy models are retried, then the app falls back through `gemini-3.8-flash`, `gemini-3.5-flash` and `gemini-2.5-flash`
- `gemini-2.5-pro` is no longer offered to new API keys; change models in `config.py`
- Case-type detection: Simple (281, 125(a)) / Grievous (auto-alters to 125(b)) / Fatal (106(1))
- Automatic repair of mixed-script words (Hindi / Malayalam / English letters inside Tamil): a
  second Gemini pass rewrites only those words; a fix is accepted only if every number is
  unchanged and no glitch remains, otherwise the word stays flagged for the officer
- Rule checks: mandatory closing line, missing accused age / arrest date / DL, unaltered sections
- Review tabs: case summary and checklist; editable statements with copy button; editable memo table and charge sheet
- Your edits are included in the downloaded `.docx` and `.txt`

## Project layout

```text
app.py               Streamlit UI: upload, generate, review/edit tabs, downloads
ui_sidebar.py        Sidebar: API key, model, case type, station & IO defaults
gemini_extractor.py  Gemini multimodal call, File API handling, model fallback
prompts.py           TN Police Tamil drafting system instructions
schemas.py           Pydantic models (Gemini response schema + app data model)
case_logic.py        Section alteration, closing-line, missing-field and mixed-script checks
script_repair.py     Second Gemini pass that repairs mixed-script words safely
docx_builder.py      SakalBharathi .docx generator (header, statements, memo table, charge sheet)
text_export.py       Plain-text export
config.py            Models, limits, station defaults
tests/               pytest suite (no network; Gemini is mocked)
```

## Run locally

```bash
git clone https://github.com/<your-user>/tn-police-cd-chargesheet-ai.git
cd tn-police-cd-chargesheet-ai
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Provide the API key (get one at https://aistudio.google.com/apikey) in **one** of these ways:

- `cp .streamlit/secrets.toml.example .streamlit/secrets.toml` and edit it, or
- `export GEMINI_API_KEY=...`, or
- paste it into the sidebar password field at runtime.

```bash
streamlit run app.py
```

**Font:** install SakalBharathi on every PC that opens the generated `.docx`. Without it,
Word substitutes another font, but the text stays valid Unicode Tamil.

## Tests

```bash
pip install -r requirements-dev.txt
pytest --cov=. --cov-report=term-missing
```

## Push to GitHub

```bash
git init && git add . && git commit -m "feat: initial CD to charge sheet generator"
git branch -M main
git remote add origin https://github.com/<your-user>/tn-police-cd-chargesheet-ai.git
git push -u origin main
```

`.gitignore` already excludes `.streamlit/secrets.toml`, `.env`, `.venv/` and generated `.docx` files.

## Deploy on Streamlit Community Cloud

1. Go to https://share.streamlit.io and choose **New app**.
2. Select your repo, branch `main` and main file `app.py`.
3. Under **Advanced settings → Secrets**, add:
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
4. Click **Deploy**. `.streamlit/config.toml` sets the theme and `maxUploadSize = 50`.

> A public Streamlit Cloud app runs on your API key for anyone who has the link.
> Keep the app private (Settings → Sharing) or leave the secret empty so each officer
> pastes their own key.

## Customising

- Station defaults: `config.py` → `StationConfig`
- Drafting rules / witness order: `prompts.py` → `SYSTEM_INSTRUCTION`
- Document styling (colours, spacing, margins): constants at the top of `docx_builder.py`
