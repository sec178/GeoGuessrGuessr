"""
GeoGuessr Guessr — Streamlit app entry point.
"""

import hashlib
import io
import os
import streamlit as st
from streamlit_paste_button import paste_image_button
from guesser import analyze_image, GuessResult


def _get_api_key() -> str | None:
    """Return API key from secrets, env var, or session state (sidebar input)."""
    try:
        return st.secrets["ANTHROPIC_API_KEY"]
    except Exception:
        pass
    return os.environ.get("ANTHROPIC_API_KEY") or st.session_state.get("api_key") or None

st.set_page_config(
    page_title="GeoGuessr Guessr",
    page_icon="🌍",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("🌍 GeoGuessr Guessr")
    st.markdown("AI-powered location analysis for GeoGuessr screenshots.")
    st.divider()

    st.subheader("How it works")
    st.markdown(
        "1. **Upload** a screenshot from GeoGuessr or OpenGuessr\n"
        "2. Claude analyzes geographic clues in the image\n"
        "3. Get a country/region guess with confidence and reasoning"
    )
    st.divider()

    st.subheader("What Claude looks for")
    st.markdown(
        "- Road signs, scripts, and languages\n"
        "- License plates and driving side\n"
        "- Architecture and vegetation\n"
        "- Road markings and infrastructure\n"
        "- Terrain, soil color, and climate"
    )
    st.divider()

    st.subheader("Tips for best results")
    st.markdown(
        "- Use screenshots **without** the score/timer overlay\n"
        "- Multiple landscape clues beat a shot of just sky or ground\n"
        "- High-resolution screenshots improve text detection"
    )
    st.divider()

    st.caption("Model: claude-sonnet-4-6")
    st.divider()

    st.subheader("API Key")
    st.caption(
        "Each user brings their own [Anthropic API key](https://console.anthropic.com). "
        "Your key is never stored — it lives only in this browser session."
    )
    st.text_input(
        "Anthropic API Key",
        type="password",
        placeholder="sk-ant-...",
        key="api_key",
        help="Get your key at console.anthropic.com",
    )

# ---------------------------------------------------------------------------
# Session state init
# ---------------------------------------------------------------------------
if "result" not in st.session_state:
    st.session_state["result"] = None
if "image_id" not in st.session_state:
    st.session_state["image_id"] = None
if "image_bytes" not in st.session_state:
    st.session_state["image_bytes"] = None

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
st.title("🌍 GeoGuessr Guessr")
st.markdown(
    "Upload a **GeoGuessr** or **OpenGuessr** screenshot and Claude will "
    "identify the location from visual clues."
)
st.divider()

tab_upload, tab_paste = st.tabs(["📁 Upload", "📋 Paste from clipboard"])

image_bytes = None
image_id = None

with tab_upload:
    uploaded = st.file_uploader(
        "Upload a screenshot",
        type=["jpg", "jpeg", "png"],
        label_visibility="collapsed",
    )
    if uploaded is not None:
        image_bytes = uploaded.read()
        image_id = uploaded.name

with tab_paste:
    paste_result = paste_image_button("📋 Paste image", key="paste_btn")
    if paste_result.image_data is not None:
        buf = io.BytesIO()
        paste_result.image_data.save(buf, format="PNG")
        image_bytes = buf.getvalue()
        image_id = "pasted_" + hashlib.md5(image_bytes).hexdigest()[:8]

if image_bytes is None:
    st.info("Upload a screenshot or paste one from your clipboard to get started.")
    st.stop()

# Run analysis only when the image changes
if image_id != st.session_state["image_id"]:
    st.session_state["image_id"] = image_id
    st.session_state["image_bytes"] = image_bytes
    st.session_state["result"] = None

    api_key = _get_api_key()
    if not api_key:
        st.warning("👈 Enter your Anthropic API key in the sidebar to analyze images.")
        st.stop()

    with st.spinner("Analyzing image…"):
        try:
            media_type = "image/png" if (image_id or "").startswith("pasted_") or (image_id or "").lower().endswith(".png") else "image/jpeg"
            st.session_state["result"] = analyze_image(image_bytes, media_type, api_key=api_key)
        except Exception as e:
            st.session_state["image_id"] = None  # allow retry on next re-run
            err = str(e)
            if "rate_limit" in err.lower() or "429" in err or "quota" in err.lower():
                st.error("API rate limit reached. Enter a different Anthropic API key in the sidebar to continue.")
            else:
                st.error(f"Analysis failed: {e}")
            st.stop()

result: GuessResult = st.session_state["result"]
display_bytes = st.session_state["image_bytes"]

if result is None:
    st.stop()

# ---------------------------------------------------------------------------
# Results layout
# ---------------------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Screenshot")
    st.image(display_bytes, use_container_width=True)

with right:
    st.subheader("AI Analysis")

    confidence_colors = {"high": "🟢", "medium": "🟡", "low": "🔴"}
    icon = confidence_colors.get(result.confidence, "⚪")

    col1, col2 = st.columns(2)
    col1.metric("Country", result.country)
    col2.metric("Confidence", f"{icon} {result.confidence.upper()}")

    if result.region:
        st.info(f"**Region / City:** {result.region}")

    if result.reasoning:
        st.subheader("Key Clues Identified")
        for clue in result.reasoning:
            st.markdown(f"- {clue}")

    if result.alternative_countries:
        st.caption(f"Other possibilities: {', '.join(result.alternative_countries)}")

# ---------------------------------------------------------------------------
# Comparison section
# ---------------------------------------------------------------------------
st.divider()
st.subheader("How did Claude do?")
actual = st.text_input(
    "Enter the actual location (optional)",
    placeholder="e.g. Japan, Tokyo",
    key="actual_location",
)

if actual.strip():
    c1, c2 = st.columns(2)
    c1.metric("AI Guess", result.country)
    c2.metric("Actual", actual.strip())

    if result.country.lower() in actual.lower() or actual.lower() in result.country.lower():
        st.success("Correct country!")
    else:
        st.warning(f"Claude guessed {result.country} — the actual location was {actual.strip()}.")

# ---------------------------------------------------------------------------
# Debug expander
# ---------------------------------------------------------------------------
st.divider()
with st.expander("Show raw Claude response", expanded=False):
    st.code(result.raw_response, language="json")
