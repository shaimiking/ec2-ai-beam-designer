import json
import math
import os
import sys
from pathlib import Path
import streamlit as st

# Ensure the repository root is on sys.path when deployed on Streamlit Cloud
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.codes.ec2_beam import BeamInput, design_simply_supported_beam_ec2

st.set_page_config(page_title="EC2 AI Beam Designer", page_icon="🏗️", layout="wide")


def suggest_rebar_arrangement(as_req_mm2: float, width_mm: float, cover_mm: float, link_dia_mm: float) -> str:
    """Pick a practical single-layer bottom rebar arrangement with >= 25mm clear spacing."""
    bar_sizes = [12, 16, 20, 25, 32]
    for dia in bar_sizes:
        area_one = math.pi * (dia ** 2) / 4.0
        n_bars = max(2, math.ceil(as_req_mm2 / area_one))
        # Check horizontal fit inside links
        avail_width = width_mm - 2 * cover_mm - 2 * link_dia_mm - n_bars * dia
        clear_spacing = avail_width / (n_bars - 1) if n_bars > 1 else avail_width
        min_spacing = max(25.0, float(dia))
        if clear_spacing >= min_spacing and n_bars <= 6:
            as_prov = n_bars * area_one
            return f"{n_bars}H{dia} ({as_prov:.0f} mm² provided, clear spacing {clear_spacing:.0f} mm)"
    return "Multi-layer or larger section required (exceeds single-layer spacing limit)"


def run_ai_beam_assistant(prompt: str, current_params: dict, api_key: str) -> tuple[str, dict | None]:
    """
    Uses OpenAI-compatible tool calling (works with OpenAI or Gemini OpenAI-compatible endpoint)
    to extract beam inputs and call the deterministic Eurocode 2 solver.
    """
    try:
        from openai import OpenAI
    except ImportError:
        return "Install `openai` in requirements.txt to enable live AI chat.", None

    # Auto-detect Gemini key (starts with AIza) vs OpenAI key
    if api_key.startswith("AIza"):
        client = OpenAI(
            api_key=api_key,
            base_url="https://googleapis.com",
        )
        model_name = "gemini-2.5-flash"
    else:
        client = OpenAI(api_key=api_key)
        model_name = "gpt-4o-mini"

    tools = [
        {
            "type": "function",
            "function": {
                "name": "design_simply_supported_beam_ec2",
                "description": "Calculate Eurocode 2 ULS bending moment, shear, and required tension rebar for a rectangular RC beam.",
                "parameters": BeamInput.model_json_schema(),
            },
        }
    ]

    system_msg = (
        "You are an expert structural engineer specializing in Eurocode 2 (EN 1992-1-1). "
        "Always call `design_simply_supported_beam_ec2` to compute forces and rebar—never calculate manually. "
        f"Use these current sidebar values as defaults unless the user overrides them: {json.dumps(current_params)}."
    )

    messages = [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": prompt},
    ]

    response = client.chat.completions.create(
        model=model_name,
        messages=messages,
        tools=tools,
        tool_choice="auto",
    )

    msg = response.choices[0].message
    updated_inputs = None

    if msg.tool_calls:
        messages.append(msg)
        for tool_call in msg.tool_calls:
            args = json.loads(tool_call.function.arguments)
            beam_in = BeamInput(**args)
            updated_inputs = beam_in.model_dump()
            result = design_simply_supported_beam_ec2(beam_in)
            rebar_note = suggest_rebar_arrangement(
                result.as_design_mm2, beam_in.width_mm, beam_in.cover_mm, beam_in.link_dia_mm
            )
            payload = result.model_dump()
            payload["suggested_bars"] = rebar_note

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(payload),
                }
            )

        final_resp = client.chat.completions.create(model=model_name, messages=messages)
        return final_resp.choices[0].message.content or "Design updated.", updated_inputs

    return msg.content or "Please specify beam span, dimensions, or loads.", None


# --- Initialize Session State ---
defaults = {
    "span_m": 6.0,
    "width_mm": 300,
    "depth_mm": 550,
    "cover_mm": 30,
    "gk_kn_m": 20.0,
    "qk_kn_m": 12.0,
    "fck_mpa": 30,
    "fyk_mpa": 500,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Adjust the beam sliders on the left, or ask me something like: *'Design a 7.5m beam with 25 kN/m dead load and 15 kN/m live load.'*",
        }
    ]

# --- Sidebar Sliders ---
st.sidebar.header("📐 Beam Geometry & Loads")
st.session_state.span_m = st.sidebar.slider("Span L (m)", 2.0, 15.0, float(st.session_state.span_m), 0.5)
st.session_state.width_mm = st.sidebar.slider("Width b (mm)", 150, 800, int(st.session_state.width_mm), 25)
st.session_state.depth_mm = st.sidebar.slider("Overall Depth h (mm)", 250, 1200, int(st.session_state.depth_mm), 25)
st.session_state.cover_mm = st.sidebar.slider("Nominal Cover (mm)", 20, 60, int(st.session_state.cover_mm), 5)

st.sidebar.header("⚖️ Characteristic Actions")
st.session_state.gk_kn_m = st.sidebar.slider("Dead Load Gk (kN/m)", 0.0, 100.0, float(st.session_state.gk_kn_m), 1.0)
st.session_state.qk_kn_m = st.sidebar.slider("Live Load Qk (kN/m)", 0.0, 100.0, float(st.session_state.qk_kn_m), 1.0)

st.sidebar.header("🧱 Materials (EC2)")
st.session_state.fck_mpa = st.sidebar.selectbox("Concrete fck (MPa)", [25, 30, 35, 40, 45, 50], index=1)
st.session_state.fyk_mpa = st.sidebar.selectbox("Steel fyk (MPa)", [500], index=0)

st.sidebar.divider()
api_key = st.sidebar.text_input(
    "API Key (OpenAI or Gemini)",
    type="password",
    value=os.getenv("OPENAI_API_KEY", "") or os.getenv("GEMINI_API_KEY", ""),
    help="Paste an OpenAI (sk-...) or Gemini (AIza...) API key to enable the AI design assistant.",
)

# --- Main Layout ---
st.title("🏗️ Eurocode 2 AI Reinforced Concrete Beam Designer")

col_calc, col_chat = st.columns([1.1, 1.0], gap="large")

with col_calc:
    st.subheader("Live Deterministic EC2 Calculation")
    current_input = BeamInput(
        span_m=st.session_state.span_m,
        width_mm=st.session_state.width_mm,
        depth_mm=st.session_state.depth_mm,
        cover_mm=st.session_state.cover_mm,
        gk_kn_m=st.session_state.gk_kn_m,
        qk_kn_m=st.session_state.qk_kn_m,
        fck_mpa=float(st.session_state.fck_mpa),
        fyk_mpa=float(st.session_state.fyk_mpa),
    )

    try:
        res = design_simply_supported_beam_ec2(current_input)
        rebar_pick = suggest_rebar_arrangement(
            res.as_design_mm2, current_input.width_mm, current_input.cover_mm, current_input.link_dia_mm
        )

        if "PASS" in res.status:
            st.success(res.status)
        else:
            st.error(res.status)

        m1, m2, m3 = st.columns(3)
        m1.metric("Design Moment M_Ed", f"{res.m_ed_knm} kNm")
        m2.metric("Design Shear V_Ed", f"{res.v_ed_kn} kN")
        m3.metric("Effective Depth d", f"{res.d_mm} mm")

        m4, m5, m6 = st.columns(3)
        m4.metric("Required As,req", f"{res.as_req_mm2} mm²")
        m5.metric("Minimum As,min", f"{res.as_min_mm2} mm²")
        m6.metric("K / K' Ratio", f"{res.k} / {res.k_bal}")

        st.info(f"**Recommended Bottom Rebar:** {rebar_pick}")

        with st.expander("View Full Calculation Breakdown"):
            st.json(res.model_dump())

    except ValueError as err:
        st.error(str(err))

with col_chat:
    st.subheader("💬 AI Structural Assistant")

    chat_container = st.container(height=420)
    for msg in st.session_state.messages:
        with chat_container.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if user_prompt := st.chat_input("Ask AI to size or optimize a beam..."):
        st.session_state.messages.append({"role": "user", "content": user_prompt})
        with chat_container.chat_message("user"):
            st.markdown(user_prompt)

        if not api_key:
            reply = "⚠️ Add an **OpenAI** or **Gemini** API key in the left sidebar to run the AI assistant."
        else:
            with st.spinner("Running Eurocode 2 tool check..."):
                reply, new_params = run_ai_beam_assistant(
                    user_prompt, current_input.model_dump(), api_key
                )
                if new_params:
                    for key in defaults:
                        if key in new_params:
                            st.session_state[key] = new_params[key]
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                    st.rerun()

        st.session_state.messages.append({"role": "assistant", "content": reply})
        with chat_container.chat_message("assistant"):
            st.markdown(reply)

