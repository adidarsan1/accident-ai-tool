"""Gemini multimodal extraction: uploaded CD files -> CaseExtraction."""

from __future__ import annotations

import io
import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from config import (
    FALLBACK_MODEL,
    INLINE_BYTES_LIMIT,
    MAX_FILE_BYTES,
    SUPPORTED_MIME_TYPES,
    StationConfig,
)
from prompts import SYSTEM_INSTRUCTION, build_user_prompt
from schemas import CaseExtraction

logger = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]

_FILE_POLL_SECONDS = 2
_FILE_POLL_TIMEOUT = 300


class ExtractionError(RuntimeError):
    """User-facing error raised when extraction cannot complete."""


@dataclass(frozen=True)
class UploadedDoc:
    name: str
    data: bytes
    mime_type: str


def mime_type_for(filename: str) -> str:
    """Resolve the MIME type from the extension, or raise ExtractionError."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    mime = SUPPORTED_MIME_TYPES.get(extension)
    if mime is None:
        raise ExtractionError(f"Unsupported file type: {filename}")
    return mime


def make_doc(name: str, data: bytes) -> UploadedDoc:
    """Validate an uploaded file and wrap it."""
    if not data:
        raise ExtractionError(f"File is empty: {name}")
    if len(data) > MAX_FILE_BYTES:
        raise ExtractionError(f"File exceeds 50 MB: {name}")
    return UploadedDoc(name=name, data=data, mime_type=mime_type_for(name))


def _wait_until_active(client: genai.Client, file_obj: types.File) -> types.File:
    deadline = time.monotonic() + _FILE_POLL_TIMEOUT
    current = file_obj
    while current.state and current.state.name == "PROCESSING":
        if time.monotonic() > deadline:
            raise ExtractionError(f"Gemini took too long to process {file_obj.display_name}")
        time.sleep(_FILE_POLL_SECONDS)
        current = client.files.get(name=current.name)
    if current.state and current.state.name == "FAILED":
        raise ExtractionError(f"Gemini could not process {file_obj.display_name}")
    return current


def _build_parts(
    client: genai.Client, docs: Sequence[UploadedDoc], progress: ProgressFn
) -> tuple[list[types.Part], list[types.File]]:
    """Inline small uploads; push large ones through the File API."""
    total = sum(len(doc.data) for doc in docs)
    use_file_api = total > INLINE_BYTES_LIMIT
    parts: list[types.Part] = []
    remote_files: list[types.File] = []
    for doc in docs:
        parts.append(types.Part.from_text(text=f"--- Document: {doc.name} ---"))
        if not use_file_api:
            parts.append(types.Part.from_bytes(data=doc.data, mime_type=doc.mime_type))
            continue
        progress(f"Uploading {doc.name} to Gemini File API...")
        uploaded = client.files.upload(
            file=io.BytesIO(doc.data),
            config=types.UploadFileConfig(mime_type=doc.mime_type, display_name=doc.name),
        )
        active = _wait_until_active(client, uploaded)
        remote_files.append(active)
        parts.append(types.Part.from_uri(file_uri=active.uri, mime_type=doc.mime_type))
    return parts, remote_files


def _cleanup(client: genai.Client, remote_files: Sequence[types.File]) -> None:
    for remote in remote_files:
        try:
            client.files.delete(name=remote.name)
        except genai_errors.APIError as exc:  # best effort; files expire in 48h
            logger.warning("Could not delete Gemini file %s: %s", remote.name, exc)


def _generate(
    client: genai.Client, model: str, parts: list[types.Part], prompt: str
) -> CaseExtraction:
    response = client.models.generate_content(
        model=model,
        contents=[types.Content(role="user", parts=[*parts, types.Part.from_text(text=prompt)])],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_schema=CaseExtraction,
            temperature=0.2,
            max_output_tokens=65536,
        ),
    )
    if isinstance(response.parsed, CaseExtraction):
        return response.parsed
    if response.text:
        return CaseExtraction.model_validate_json(response.text)
    raise ExtractionError("Gemini returned an empty response (possibly blocked or truncated).")


def extract_case(
    api_key: str,
    model: str,
    docs: Sequence[UploadedDoc],
    station: StationConfig,
    custom_instructions: str = "",
    case_type_override: str = "AUTO",
    progress: ProgressFn = lambda _msg: None,
) -> tuple[CaseExtraction, str]:
    """Run extraction; returns (extraction, model_actually_used).

    Falls back to the flash model once if the chosen model errors out.
    """
    if not api_key.strip():
        raise ExtractionError("Gemini API key is missing. Add it in the sidebar or secrets.")
    if not docs:
        raise ExtractionError("Upload at least one Case Diary document.")

    client = genai.Client(api_key=api_key.strip())
    progress("Uploading CD files to Gemini...")
    parts, remote_files = _build_parts(client, docs, progress)
    prompt = build_user_prompt(
        station, custom_instructions, case_type_override, [d.name for d in docs]
    )
    models_to_try = [model] + ([FALLBACK_MODEL] if model != FALLBACK_MODEL else [])
    last_error: Exception | None = None
    try:
        for candidate in models_to_try:
            progress(
                f"Extracting Tamil & English records (FIR, AR, WC/PMR, MVI, Mahazar) "
                f"with {candidate}..."
            )
            try:
                return _generate(client, candidate, parts, prompt), candidate
            # Exception (not just APIError): dropped connections surface as the
            # HTTP library's own errors and must also trigger the fallback.
            except Exception as exc:  # noqa: BLE001
                logger.exception("Extraction failed with %s", candidate)
                last_error = exc
                progress(f"{candidate} failed ({type(exc).__name__}); trying fallback...")
    finally:
        _cleanup(client, remote_files)
    raise ExtractionError(f"Extraction failed on all models: {last_error}")
