from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st
from associations import (
    finalize_character,
    generate_image,
    generate_image_prompt,
    generate_supporting_traits,
)


PROJECT_DIR = Path(__file__).parent
RULES_PATH = PROJECT_DIR / "data" / "world_rules.json"
CHARACTER_PATH = PROJECT_DIR / "output" / "final_character.json"


def load_world_rules() -> dict[str, Any]:
    try:
        return json.loads(RULES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def split_items(value: str) -> list[str]:
    return [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()]


def save_character(character: dict[str, Any]) -> None:
    CHARACTER_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHARACTER_PATH.write_text(json.dumps(character, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


st.set_page_config(page_title="Character Creator", page_icon="✨", layout="centered")
st.title("Character Creator")
rules = load_world_rules()

with st.form("character_request_form"):
    st.subheader("World")
    world_name = st.text_input("World name", value=rules.get("world_name", ""))
    world_description = st.text_area("World description", value=rules.get("description", ""), height=100)
    st.subheader("Character idea")
    character_type = st.text_input("Character type", placeholder="For example: a student who loves flying")
    requested_traits = st.text_area("Desired traits", placeholder="Separate items with commas")
    personality = st.text_area("Personality")
    skills = st.text_area("Skills or abilities", placeholder="Separate items with commas")
    goal = st.text_input("Character goal")
    extra_requirements = st.text_area("Additional requirements")
    temperature = st.slider("Creativity temperature (low = stable, high = more surprising)", 0.0, 2.0, 0.7, 0.1)
    submitted = st.form_submit_button("Create choice questions", type="primary")

if submitted:
    if not world_name.strip() or not world_description.strip() or not character_type.strip():
        st.error("Please enter a world name, world description, and character type.")
    else:
        request = {
            "world": {"name": world_name.strip(), "description": world_description.strip()},
            "character_request": {
                "character_type": character_type.strip(),
                "desired_traits": split_items(requested_traits),
                "personality": personality.strip(),
                "skills": split_items(skills),
                "goal": goal.strip(),
                "extra_requirements": extra_requirements.strip(),
            },
        }
        for key in ("generated_choices", "final_character", "character_image", "choice_error", "character_error", "image_error"):
            st.session_state.pop(key, None)
        st.session_state["submitted_character_request"] = request
        st.session_state["temperature"] = temperature
        with st.spinner("Creating your choices..."):
            try:
                choices = generate_supporting_traits(request, temperature)
                if choices:
                    st.session_state["generated_choices"] = choices
                else:
                    st.session_state["choice_error"] = "No choice questions were returned. Please try again."
            except Exception as error:
                st.session_state["choice_error"] = str(error)

if "choice_error" in st.session_state:
    st.error(st.session_state["choice_error"])

if "generated_choices" in st.session_state:
    choices = st.session_state["generated_choices"]
    labels = {
        "style": "Character style",
        "setting": "Scene setting",
        "mood": "Mood",
        "visual_detail": "Visual detail",
    }
    with st.form("character_choices_form"):
        st.subheader("Choose your direction")
        selected = {
            key: st.selectbox(label, choices[key], key=f"choice_{key}")
            for key, label in labels.items()
        }
        finalize = st.form_submit_button("Create character")

    if finalize:
        with st.spinner("Creating the character and backstory..."):
            try:
                character = finalize_character(
                    st.session_state["submitted_character_request"],
                    selected,
                    st.session_state["temperature"],
                )
                if not character:
                    st.session_state["character_error"] = "No character details were returned. Please try again."
                else:
                    save_character(character)
                    st.session_state["final_character"] = character
                    st.session_state.pop("character_error", None)
                    st.session_state.pop("character_image", None)
            except Exception as error:
                st.session_state["character_error"] = str(error)

if "character_error" in st.session_state:
    st.error(st.session_state["character_error"])

if "final_character" in st.session_state:
    character = st.session_state["final_character"]
    st.subheader("Final character")
    st.json(character)
    st.success("Saved to output/final_character.json")
    st.download_button(
        "Download character JSON",
        data=json.dumps(character, ensure_ascii=False, indent=2),
        file_name="final_character.json",
        mime="application/json",
    )

    if st.button("Generate character image"):
        st.session_state.pop("character_image", None)
        st.session_state.pop("image_error", None)
        with st.spinner("Writing the image prompt and generating the portrait..."):
            try:
                prompt = generate_image_prompt(character, st.session_state["temperature"])
                image_data, content_type = generate_image(prompt)
                if image_data:
                    st.session_state["character_image"] = image_data
                    st.session_state["image_type"] = content_type
                else:
                    st.session_state["image_error"] = "No image was returned. Please try again."
            except Exception as error:
                st.session_state["image_error"] = str(error)

if "image_error" in st.session_state:
    st.error(st.session_state["image_error"])

if "character_image" in st.session_state:
    st.image(st.session_state["character_image"], use_container_width=True)
    st.download_button(
        "Download character image",
        data=st.session_state["character_image"],
        file_name="character_portrait.png",
        mime="image/png",
    )
