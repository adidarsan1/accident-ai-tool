"""Sidebar: API key, model, station defaults, custom instructions."""

from __future__ import annotations

import os
from dataclasses import dataclass

import streamlit as st

from config import AVAILABLE_MODELS, DEFAULT_STATION, StationConfig

CASE_TYPE_OPTIONS = {
    "AUTO": "Auto-detect from FIR / CD",
    "NON_FATAL_SIMPLE": "Non-Fatal RTA – Simple (281, 125(a) BNS)",
    "NON_FATAL_GRIEVOUS": "Non-Fatal RTA – Grievous (281, 125(b) BNS)",
    "FATAL": "Fatal RTA (281, 106(1) BNS)",
}


@dataclass(frozen=True)
class SidebarSettings:
    api_key: str
    model: str
    station: StationConfig
    custom_instructions: str
    case_type_override: str


def _preset_api_key() -> str:
    try:
        secret = st.secrets.get("GEMINI_API_KEY", "")
    except (FileNotFoundError, KeyError, st.errors.StreamlitAPIException):
        secret = ""
    except Exception:  # noqa: BLE001 - missing secrets.toml raises varied errors
        secret = ""
    return str(secret or os.getenv("GEMINI_API_KEY", ""))


def render_sidebar() -> SidebarSettings:
    with st.sidebar:
        st.header("⚙️ அமைப்புகள் / Settings")
        preset = _preset_api_key()
        typed = st.text_input(
            "Gemini API Key",
            type="password",
            placeholder="Loaded from secrets" if preset else "Paste your key",
            help="Read from st.secrets / GEMINI_API_KEY env var when available. "
                 "Never stored on disk by this app.",
        )
        api_key = typed.strip() or preset
        st.caption("🔑 Key loaded" if api_key else "⚠️ No API key yet")

        model = st.selectbox(
            "Model",
            AVAILABLE_MODELS,
            format_func=lambda m: f"{m} (Recommended)"
            if m == AVAILABLE_MODELS[0] else f"{m} (fallback)",
        )
        case_type = st.selectbox(
            "Case type",
            list(CASE_TYPE_OPTIONS),
            format_func=CASE_TYPE_OPTIONS.__getitem__,
        )

        st.subheader("🏛️ Station & IO")
        d = DEFAULT_STATION
        station = StationConfig(
            district=st.text_input("District (Tamil)", d.district),
            district_en=st.text_input("District (English)", d.district_en),
            police_station=st.text_area("Police Station", d.police_station, height=80),
            io_name_rank=st.text_input("IO Name & Rank", d.io_name_rank),
            magistrate_court=st.text_area("Magistrate Court", d.magistrate_court, height=80),
        )

        custom = st.text_area(
            "Custom instructions (optional)",
            placeholder="e.g. Add Alteration Report from 125(a) to 125(b) BNS\n"
                        "Accused arrested and released on station bail on 12.03.2026",
            height=120,
        )
    return SidebarSettings(api_key, model, station, custom, case_type)
