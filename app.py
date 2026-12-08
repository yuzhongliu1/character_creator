from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st


PROJECT_DIR = Path(__file__).parent
RULES_PATH = PROJECT_DIR / "data" / "world_rules.json"


def load_world_rules() -> dict[str, Any]:
    try:
        return json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def split_items(value: str) -> list[str]:
    """Split comma- or line-separated user input into clean items."""
    return [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()]


st.set_page_config(page_title="Character Creator", page_icon="✨", layout="centered")
st.title("Character Creation")
st.write("Tell us what kind of character you want to create. This page collects your requirements and generate a character.")

rules = load_world_rules()

with st.form("character_request"):
    st.subheader("World")
    world_name = st.text_input("World name", value=rules.get("world_name", ""))
    world_description = st.text_area(
        "World description",
        value=rules.get("description", ""),
        height=120,
        help="Briefly describe the setting, environment, society, or most important world rules.",
    )

    st.subheader("Character idea")
    character_type = st.text_input("Character type", placeholder="For example: a wandering lighthouse keeper")
    requested_traits = st.text_area(
        "Desired traits",
        placeholder="Separate items with commas, e.g. cautious, observant, hiding a secret",
    )
    personality = st.text_area(
        "Personality",
        placeholder="For example: warm beneath a reserved exterior; slow to trust strangers",
    )
    skills = st.text_area(
        "Skills or abilities",
        placeholder="Separate items with commas, e.g. sailing, reading lantern signals",
    )
    goal = st.text_input("Character goal (optional)", placeholder="For example: find a missing sister")
    extra_requirements = st.text_area(
        "Additional requirements (optional)",
        placeholder="Add details about appearance, background, tone, or anything to avoid.",
    )
    submitted = st.form_submit_button("Review my request", type="primary")

if submitted:
    if not world_name.strip() or not world_description.strip() or not character_type.strip():
        st.error("Please enter a world name, world description, and character type.")
    else:
        request = {
            "world": {
                "name": world_name.strip(),
                "description": world_description.strip(),
            },
            "character_request": {
                "character_type": character_type.strip(),
                "desired_traits": split_items(requested_traits),
                "personality": personality.strip(),
                "skills": split_items(skills),
                "goal": goal.strip(),
                "extra_requirements": extra_requirements.strip(),
            },
        }
        st.session_state["character_request"] = request

if "character_request" in st.session_state:
    request = st.session_state["character_request"]
    st.subheader("Your character request")
    st.json(request)
    st.download_button(
        "Download request JSON",
        data=json.dumps(request, ensure_ascii=False, indent=2),
        file_name="character_request.json",
        mime="application/json",
    )
