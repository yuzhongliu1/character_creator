from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st

import engine
import worldpack
from associations import (
    draft_cards,
    explain,
    finalize_character,
    generate_image,
    generate_image_prompt,
)

PROJECT_DIR = Path(__file__).parent
CHARACTER_PATH = PROJECT_DIR / "output" / "final_character.json"
TEMP_KEY = "creativity_temperature"


def character_to_markdown(character: dict[str, Any]) -> str:
    sheet = character.get("sheet", {}) or {}
    lines = [f"# {character.get('name', 'Unnamed')}", ""]
    if sheet.get("archetype"):
        lines += [f"*{sheet['archetype']}*", ""]
    table = [
        ("Race", sheet.get("race")),
        ("Class", sheet.get("class")),
        ("Role", character.get("role")),
        ("Age", character.get("age")),
        ("Weapon", sheet.get("weapon")),
        ("Traits", ", ".join(sheet.get("traits", []) or [])),
    ]
    for label, value in table:
        if value:
            lines.append(f"- **{label}:** {value}")
    abilities = sheet.get("abilities") or []
    if abilities:
        lines += ["", "## Abilities"]
        for ability in abilities:
            lines.append(f"- **{ability.get('id')}** — cost: {ability.get('cost')}")
    arc = character.get("arc") or {}
    for beat in ("before", "turn", "now"):
        if arc.get(beat):
            lines += ["", f"## {beat.capitalize()}", "", arc[beat]]
    for heading, key in (("Appearance", "appearance"), ("Personality", "personality"),
                         ("Goal", "goal"), ("Weakness", "weakness")):
        value = character.get(key)
        if not value:
            continue
        lines += ["", f"## {heading}", ""]
        if isinstance(value, list):
            lines += [f"- {item}" for item in value]
        else:
            lines.append(str(value))
    return "\n".join(lines) + "\n"


def save_character(character: dict[str, Any]) -> None:
    CHARACTER_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHARACTER_PATH.write_text(
        json.dumps(character, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def reset_downstream() -> None:
    for key in (
        "cards", "picked_card", "generated_choices", "final_character",
        "character_image", "choice_error", "character_error", "image_error",
        "validation_notes", "register", "sheet", "weakness",
    ):
        st.session_state.pop(key, None)


# ──────────────────────────────────────────────────────────────
st.set_page_config(page_title="Character Creator", page_icon="✨", layout="wide")
st.title("Character Creator")
st.caption("You decide who the character is. The model helps you see them.")

pack_names = worldpack.list_packs()
if not pack_names:
    st.error("No world pack found in data/. Add a .yaml pack and reload.")
    st.stop()

with st.sidebar:
    st.subheader("World")
    pack_id = st.selectbox("World pack", pack_names)
    pack = worldpack.load_pack(pack_id)
    st.caption(pack["premise"])

    level = st.select_slider(
        "Constraint level",
        options=[1, 2, 3, 4],
        value=worldpack.DEFAULT_LEVEL,
        format_func=lambda v: worldpack.LEVELS[v]["label"],
        help="How wide the pool of open traits and abilities is.",
    )
    st.session_state["level"] = level

    temperature = st.slider(
        "Creativity temperature",
        0.0, 2.0, 0.7, 0.1,
        help="How far the model is allowed to reach. Applies to the readings and to the prose.",
    )
    st.session_state[TEMP_KEY] = temperature

    st.divider()
    st.caption(
        "The pack exists to stop two things: combinations that break the fiction, "
        "and a batch of characters that all read the same."
    )

rmap = worldpack.race_map(pack)
cmap = worldpack.class_map(pack)

# ── 1. build the character ──
st.subheader("1 · Build the character")

name = st.text_input(
    "Name", placeholder="Leave empty and the pack's phonology proposes one", key="in_name"
)

left, right = st.columns(2)
race_id = left.selectbox(
    "Race", [r["id"] for r in pack["races"]], format_func=lambda k: rmap[k]["name"], key="in_race"
)
available = worldpack.classes_for_race(pack, race_id)
class_id = right.selectbox(
    "Class", [c["id"] for c in available], format_func=lambda k: cmap[k]["name"], key="in_class"
)

blocked = [
    f"{rmap[race_id]['name']} cannot be a {cmap[c['id']]['name']}: "
    f"{worldpack.blocked_pairs(pack)[(race_id, c['id'])]}"
    for c in pack["classes"]
    if (race_id, c["id"]) in worldpack.blocked_pairs(pack)
]
if blocked:
    with st.expander(f"{len(blocked)} of the twelve classes are closed to {rmap[race_id]['name']}"):
        for line in blocked:
            st.caption(f"· {line}")

cls = cmap[class_id]
opts = worldpack.options_for_class(pack, class_id, level)

left, right = st.columns(2)
weapon = left.selectbox(
    "Weapon", cls["weapons"], format_func=lambda k: pack["weapons"][k], key="in_weapon"
)
right.text_input("Archetype", value=worldpack.archetype_of(pack, race_id, class_id), disabled=True)

trait_col, trait_btn = st.columns([9, 1])
picked_traits = trait_col.multiselect(
    "Traits — as many as you want",
    opts["traits"],
    key="in_traits",
    help="Only the traits this class opens. Nothing else is legal here.",
)
if trait_btn.button("⟳", key="rand_traits", help="Fill the trait slots at random (three is the sampling default)"):
    suggestion = worldpack.fill_sheet(
        pack,
        worldpack.make_sheet(pack, race_id, class_id, weapon=weapon, traits=[], ability_ids=[]),
        level=level,
    )
    st.session_state["in_traits"] = suggestion["traits"]
    st.rerun()

ability_col, ability_btn = st.columns([9, 1])
picked_abilities = ability_col.multiselect(
    "Abilities — as many as you want",
    cls["abilities"],
    format_func=lambda k: pack["abilities"][k]["name"],
    key="in_abilities",
)
if ability_btn.button("⟳", key="rand_abilities", help="Fill the ability slots at random"):
    suggestion = worldpack.fill_sheet(
        pack,
        worldpack.make_sheet(pack, race_id, class_id, weapon=weapon, traits=[], ability_ids=[]),
        level=level,
    )
    st.session_state["in_abilities"] = [a["id"] for a in suggestion["abilities"]]
    st.rerun()

for aid in picked_abilities:
    entry = pack["abilities"][aid]
    st.caption(f"· **{entry['name']}** — the price is {' / '.join(entry['cost'])}")

if st.button("Draft three readings", type="primary"):
    if not picked_traits:
        st.warning("Choose at least one trait.")
    elif not picked_abilities:
        st.warning("Choose at least one ability. The weakness is derived from its cost.")
    else:
        sheet = worldpack.make_sheet(
            pack, race_id, class_id, weapon=weapon,
            traits=picked_traits, ability_ids=picked_abilities,
            name=name.strip() or None, level=level, enforce_counts=False,
        )
        problems = worldpack.validate_sheet(pack, sheet, exact_counts=False)
        if problems:
            st.error("This combination is not legal in this world.")
            for problem in problems:
                st.caption(f"· {problem}")
        else:
            reset_downstream()
            weakness = engine.derive_weakness(pack, sheet)
            st.session_state["sheet"] = sheet
            st.session_state["weakness"] = weakness
            with st.spinner("Reading the sheet three ways..."):
                try:
                    cards = draft_cards(
                        pack, sheet, {"weakness": weakness["line"]},
                        temperature=st.session_state.get(TEMP_KEY, 0.7),
                    )
                    failure = "" if cards else (
                        explain() or "The model replied, but not in a shape that could be read."
                    )
                except Exception as error:  # noqa: BLE001
                    cards = []
                    failure = f"{type(error).__name__}: {error}"
            if cards:
                st.session_state["cards"] = cards
                st.session_state.pop("card_error", None)
            else:
                st.session_state.pop("cards", None)
                st.session_state["card_error"] = failure

sheet = st.session_state.get("sheet")

if sheet:
    st.caption(f"Sheet ready: **{sheet['archetype']}** · {sheet['name']} · legal against the pack.")
    weakness = st.session_state.get("weakness") or {}
    if weakness:
        st.info(f"**Derived weakness** — from *{weakness['ability']}*: {weakness['line']}")

# ── 2. pick a reading ──
cards = st.session_state.get("cards")
if sheet and cards:
    st.subheader("2 · Pick a reading")
    st.caption(
        "The character is settled. These are three ways to tell it — each leans on a different "
        "part of the sheet. Choosing one narrows what the model writes, not who the character is."
    )
    columns = st.columns(len(cards))
    for index, (column, card) in enumerate(zip(columns, cards)):
        with column:
            st.markdown(f"**{card.get('title') or f'Reading {index + 1}'}**")
            if card.get("anchor"):
                st.caption(f"leans on: {card['anchor']}")
            if card.get("hook"):
                st.markdown(f"> {card['hook']}")
            st.divider()
            if st.button("Choose", key=f"pick_{index}"):
                st.session_state["picked_card"] = card
                for key in ("final_character", "validation_notes", "register"):
                    st.session_state.pop(key, None)
                st.rerun()
elif sheet:
    reason = st.session_state.get("card_error")
    if reason:
        st.error(f"No readings came back. {reason}")
        st.caption(
            "Run `python check_model.py` to see whether the key and the model name are right, "
            "or lower the temperature and try again."
        )
    else:
        st.caption("Three readings are one button away.")
    left, right = st.columns(2)
    if left.button("Draft again", type="secondary"):
        st.session_state.pop("card_error", None)
        st.session_state.pop("sheet", None)
        st.rerun()
    if right.button("Continue without a reading"):
        st.session_state["picked_card"] = {"title": "", "anchor": "", "hook": ""}
        st.rerun()

# ── 3. direction and prose ──
picked = st.session_state.get("picked_card")
if sheet and picked is not None:
    with st.form("direction_form"):
        st.subheader("3 · Direction")
        goal = st.text_input("Goal", placeholder="What does this character want?")
        extra = st.text_area("Anything else", placeholder="Optional. Tone, scene, constraints.")
        st.caption(
            f"Temperature {st.session_state.get(TEMP_KEY, 0.7):.1f} · "
            f"{worldpack.LEVELS[level]['label']} — both set in the sidebar."
        )
        submitted = st.form_submit_button("Write the character", type="primary")

    if submitted:
        weakness = st.session_state.get("weakness")
        request = {
            "world": {"name": pack["name"], "premise": pack["premise"]},
            "reading": picked,
            "goal": goal.strip(),
            "extra_requirements": extra.strip(),
        }
        temperature = st.session_state.get(TEMP_KEY, 0.7)
        with st.spinner("Writing the three beats..."):
            try:
                character = finalize_character(request, picked, sheet, pack, temperature, weakness=weakness)
                notes: list[str] = []
                if character:
                    notes = worldpack.validate_generated_text(pack, sheet, character)
                    if notes:
                        character = finalize_character(
                            request, picked, sheet, pack, temperature,
                            feedback=notes, weakness=weakness,
                        )
                        notes = worldpack.validate_generated_text(pack, sheet, character) if character else []
                    st.session_state["validation_notes"] = notes
                    prose = " ".join(str(character.get(k, "")) for k in ("appearance", "backstory"))
                    st.session_state["register"] = worldpack.register_score(pack, prose)

                if not character:
                    reason = explain()
                    st.session_state["character_error"] = (
                        f"No character was returned. {reason}" if reason
                        else "No character was returned. Please try again."
                    )
                else:
                    character["sheet"] = {
                        "archetype": sheet["archetype"],
                        "race": sheet["race"],
                        "class": sheet["class"],
                        "weapon": sheet["weapon"],
                        "traits": sheet["traits"],
                        "abilities": sheet["abilities"],
                        "seed": sheet.get("seed"),
                    }
                    character["reading"] = picked
                    character["weakness_source"] = weakness or {}
                    save_character(character)
                    st.session_state["final_character"] = character
                    st.session_state.pop("character_error", None)
                    st.session_state.pop("character_image", None)
            except Exception as error:  # noqa: BLE001
                st.session_state["character_error"] = str(error)

if "character_error" in st.session_state:
    st.error(st.session_state["character_error"])

# ── 4. result ──
if "final_character" in st.session_state:
    character = st.session_state["final_character"]
    st.subheader("4 · The character")

    notes = st.session_state.get("validation_notes") or []
    register = st.session_state.get("register")
    if notes:
        st.warning("The model drifted from the sheet — these parts are still off:")
        for note in notes:
            st.caption(f"· {note}")
    else:
        st.success("Checked against the pack: no drift, all three beats present.")

    arc = character.get("arc") or {}
    if arc:
        columns = st.columns(3)
        for column, beat in zip(columns, ("before", "turn", "now")):
            with column:
                st.markdown(f"**{beat.capitalize()}**")
                st.write(arc.get(beat, ""))

    if register is not None:
        st.caption(f"Register match (soft constraint, never a veto): {register:.2f}")

    with st.expander("Full record"):
        st.json(character)

    st.download_button(
        "Download character JSON",
        data=json.dumps(character, ensure_ascii=False, indent=2),
        file_name="final_character.json",
        mime="application/json",
    )
    st.download_button(
        "Download character Markdown",
        data=character_to_markdown(character),
        file_name="final_character.md",
        mime="text/markdown",
    )

    if st.button("Generate character image"):
        st.session_state.pop("character_image", None)
        st.session_state.pop("image_error", None)
        with st.spinner("Writing the image prompt and generating the portrait..."):
            try:
                prompt = generate_image_prompt(character, st.session_state.get(TEMP_KEY, 0.7))
                image_data, content_type = generate_image(prompt)
                if image_data:
                    st.session_state["character_image"] = image_data
                    st.session_state["image_type"] = content_type
                else:
                    st.session_state["image_error"] = "No image was returned. Please try again."
            except Exception as error:  # noqa: BLE001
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
