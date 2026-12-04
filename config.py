"""Central constants and station defaults (no secrets here)."""

from __future__ import annotations

from dataclasses import dataclass, replace

# gemini-2.5-pro returns 404 for new API keys (retired by Google, Dec 2026).
# Tried in this order; a busy (503/504) model is retried, then the next is tried.
# gemini-3.6-flash first: in Dec 2026 tests 3.8-flash was repeatedly overloaded/hung.
PRIMARY_MODEL = "gemini-3.6-flash"
FALLBACK_MODELS = ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash")
FALLBACK_MODEL = FALLBACK_MODELS[-1]
AVAILABLE_MODELS = (PRIMARY_MODEL, *FALLBACK_MODELS)

RETRIES_PER_MODEL = 2          # extra attempts when a model answers "busy" (500/502/503)
RETRY_DELAY_SECONDS = 8        # doubled after each attempt
REQUEST_TIMEOUT_SECONDS = 300  # one generation; a hung model is abandoned for the next

TAMIL_FONT = "SakalBharathi"

# Uploads above this combined size go through the Gemini File API instead of
# inline bytes (inline request limit is ~20 MB including the prompt).
INLINE_BYTES_LIMIT = 18 * 1024 * 1024
MAX_FILE_BYTES = 50 * 1024 * 1024

SUPPORTED_MIME_TYPES = {
    "pdf": "application/pdf",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
}

STATEMENT_CLOSING_LINE = (
    "இன்று தாங்கள் என்னை விசாரித்தீர்கள், நடந்த விபரத்தைத் தெரிவித்துக் கொண்டேன்."
)

POLICE_CLOSING_LINE = (
    "தற்போது காவல் உதவி ஆய்வாளர் / காவல் ஆய்வாளர் ஆகிய தாங்கள் என்னை நேரில் "
    "விசாரித்தீர்கள். விபத்து நடந்த விபரத்தைத் தெரிவித்துக் கொண்டேன்."
)

MECHANICAL_DEFECT_LINE = (
    "இந்த விபத்து வாகனங்களின் எந்தவொரு இயந்திரக் கோளாறினாலும் (Mechanical Defect) "
    "ஏற்படவில்லை என சான்றளித்து (Form AIR) தங்களுக்கு அறிக்கை அனுப்பியுள்ளேன்."
)


@dataclass(frozen=True)
class StationConfig:
    district: str = "தஞ்சாவூர் மாவட்டம்"
    district_en: str = "THANJAVUR"
    police_station: str = (
        "தஞ்சாவூர் நகர போக்குவரத்து புலனாய்வு பிரிவு காவல் நிலையம் (TIW - Thanjavur)"
    )
    io_name_rank: str = "V. போதுமணி, காவல் உதவி ஆய்வாளர்"
    magistrate_court: str = (
        "கனம் குற்றவியல் நீதித்துறை நடுவர் எண் - III அவர்கள், தஞ்சாவூர்"
    )

    def with_updates(self, **changes: str) -> "StationConfig":
        """Return a new config; the original is never mutated."""
        return replace(self, **changes)


DEFAULT_STATION = StationConfig()
