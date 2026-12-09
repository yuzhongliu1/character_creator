from __future__ import annotations
import streamlit as st
import character_service as service

TEMP_KEY = "creativity_temperature"


def reset_downstream() -> None:
    # Clear outputs that depend on a character sheet.
    for key in (
        "cards", "picked_card", "final_character", "character_image",
        "validation_notes", "register", "sheet", "weakness",
    ):
        st.session_state.pop(key, None)


# set streamlit page
# page configuration
# come before Streamlit renders any page elements
st.set_page_config(page_title="Character Creator", page_icon="✨", layout="wide")
st.title("Character Creator")
st.caption("You decide who the character is. The model helps you see them.")

pack_names = service.world_names()
if not pack_names:
    st.info("No world pack.")
    st.stop()

# sidebar controls the world rules and creativity level
# widget changes rerun this script; session state keeps values between those reruns
with st.sidebar:
    st.subheader("World")
    pack_id = st.selectbox("World pack", pack_names)
    pack = service.load_world(pack_id)
    st.caption(pack["premise"])

    levels = service.constraint_levels()
    level = st.select_slider(
        "Constraint level",
        options=list(levels),
        value=service.default_constraint_level(),
        format_func=lambda value: levels[value]["label"],
        help="How wide the pool of open traits and abilities is.",
    )
    st.session_state["level"] = level

    temperature = st.slider(
        "Creativity temperature", 0.0, 2.0, 0.7, 0.1,
        help="Applies to story readings and prose generation.",
    )
    st.session_state[TEMP_KEY] = temperature
    st.divider()
    st.caption("The world pack limits invalid combinations and helps reduce repetition.")

# 1. The user and rule engine decide the character sheet.
st.subheader("1 · Build the character")
name = st.text_input(
    "Name", placeholder="Leave empty and the pack's phonology proposes one", key="in_name"
)

races = service.race_options(pack)
# columns place related inputs side by side;
# selectbox keys preserve user selections
left, right = st.columns(2)
race_id = left.selectbox("Race", list(races), format_func=lambda key: races[key], key="in_race")
classes = service.class_options(pack, race_id)
class_id = right.selectbox(
    "Class", list(classes), format_func=lambda key: classes[key], key="in_class"
)

blocked = service.blocked_class_notes(pack, race_id)
if blocked:
    with st.expander(f"{len(blocked)} classes are closed to {races[race_id]}"):
        for note in blocked:
            st.caption(f"· {note}")

weapons = service.weapon_options(pack, class_id)
traits_available = service.trait_options(pack, class_id, level)
abilities_available = service.ability_options(pack, class_id)

left, right = st.columns(2)
weapon = left.selectbox("Weapon", list(weapons), format_func=lambda key: weapons[key], key="in_weapon")
right.text_input(
    "Archetype", value=service.archetype(pack, race_id, class_id), disabled=True
)

trait_col, trait_button = st.columns([9, 1])
picked_traits = trait_col.multiselect(
    "Traits — as many as you want",
    traits_available,
    key="in_traits",
    help="Only traits allowed for this class are listed.",
)
if trait_button.button("⟳", key="rand_traits", help="Suggest traits"):
    # update the widget value before rerunning so the suggestion appears in the multiselect
    st.session_state["in_traits"] = service.suggest_traits(
        pack, race_id, class_id, weapon, level
    )
    st.rerun()

ability_col, ability_button = st.columns([9, 1])
picked_abilities = ability_col.multiselect(
    "Abilities — as many as you want",
    list(abilities_available),
    format_func=lambda key: abilities_available[key]["name"],
    key="in_abilities",
)
if ability_button.button("⟳", key="rand_abilities", help="Suggest abilities"):
    # streamlit reruns the script after the click and redraws the updated selection.
    st.session_state["in_abilities"] = service.suggest_abilities(
        pack, race_id, class_id, weapon, level
    )
    st.rerun()

for ability_id in picked_abilities:
    ability = abilities_available[ability_id]
    cost = " / ".join(ability["cost"])
    st.caption(f"· **{ability['name']}** — the price is {cost}")

# button is true only during the rerun caused by that click
if st.button("Draft three readings", type="primary"):
    if not picked_traits:
        st.warning("Choose at least one trait.")
    elif not picked_abilities:
        st.warning("Choose at least one ability. Its cost determines the weakness.")
    else:
        sheet, problems = service.build_sheet(
            pack, race_id, class_id, weapon, picked_traits, picked_abilities,
            name.strip(), level,
        )
        if problems:
            st.warning("Choose a combination allowed by this world.")
            for problem in problems:
                st.caption(f"· {problem}")
        else:
            reset_downstream()
            weakness = service.derive_weakness(pack, sheet)
            st.session_state["sheet"] = sheet
            st.session_state["weakness"] = weakness
            with st.spinner("Reading the sheet three ways..."):
                cards = service.draft_readings(
                    pack, sheet, weakness, st.session_state.get(TEMP_KEY, 0.7)
                )
            if cards:
                st.session_state["cards"] = cards
            else:
                st.session_state.pop("cards", None)
                st.info("No readings were returned. Adjust the temperature and try again.")

# keep generated data in session state so it remains visible across widget reruns
sheet = st.session_state.get("sheet")
if sheet:
    st.caption(f"Sheet ready: **{sheet['archetype']}** · {sheet['name']} · legal against the pack.")
    weakness = st.session_state.get("weakness") or {}
    if weakness:
        st.info(f"**Derived weakness** — from *{weakness['ability']}*: {weakness['line']}")

# 2. The model offers story angles without changing the character sheet.
cards = st.session_state.get("cards")
if sheet and cards:
    st.subheader("2 · Pick a reading")
    st.caption(
        "The character is settled. Choose which part of the sheet the story should emphasize."
    )
    columns = st.columns(len(cards))
    for index, (column, card) in enumerate(zip(columns, cards)):
        with column:
            st.markdown(f"**{card.get('title') or f'Reading {index + 1}'}**")
            if card.get("anchor"):
                st.caption(f"Leans on: {card['anchor']}")
            if card.get("hook"):
                st.markdown(f"> {card['hook']}")
            st.divider()
            if st.button("Choose", key=f"pick_{index}"):
                st.session_state["picked_card"] = card
                for key in ("final_character", "validation_notes", "register"):
                    st.session_state.pop(key, None)
                st.rerun()
elif sheet:
    st.caption("Three readings are one button away.")
    left, right = st.columns(2)
    if left.button("Draft again", type="secondary"):
        st.session_state.pop("sheet", None)
        st.rerun()
    if right.button("Continue without a reading"):
        st.session_state["picked_card"] = {"title": "", "anchor": "", "hook": ""}
        st.rerun()

# 3. The selected angle guides the prose; the rule engine keeps the facts fixed.
picked = st.session_state.get("picked_card")
if sheet and picked is not None:
    # forms submit their text fields together when the user presses the submit button
    with st.form("direction_form"):
        st.subheader("3 · Direction")
        goal = st.text_input("Goal", placeholder="What does this character want?")
        extra = st.text_area("Anything else", placeholder="Optional tone, scene or constraints.")
        st.caption(
            f"Temperature {st.session_state.get(TEMP_KEY, 0.7):.1f} · "
            f"{service.constraint_levels()[level]['label']} — set in the sidebar."
        )
        submitted = st.form_submit_button("Write the character", type="primary")

    if submitted:
        weakness = st.session_state.get("weakness")
        # Show progress while the service calls the language model
        with st.spinner("Writing the three beats..."):
            character, notes, register = service.write_character(
                pack, sheet, picked, goal, extra,
                st.session_state.get(TEMP_KEY, 0.7), weakness,
            )
        if character:
            st.session_state["validation_notes"] = notes
            st.session_state["register"] = register
            st.session_state["final_character"] = character
            st.session_state.pop("character_image", None)
        else:
            st.info("No character.")

# 4. Show the profile and offer downloads and image generation
# This section appears only after a character has been saved in session state
if "final_character" in st.session_state:
    character = st.session_state["final_character"]
    st.subheader("4 · The character")

    notes = st.session_state.get("validation_notes") or []
    if notes:
        st.warning("The model still differs from the character sheet:")
        for note in notes:
            st.caption(f"· {note}")
    else:
        st.success("Checked against the world pack.")

    arc = character.get("arc") or {}
    if arc:
        columns = st.columns(3)
        for column, beat in zip(columns, ("before", "turn", "now")):
            with column:
                st.markdown(f"**{beat.capitalize()}**")
                st.write(arc.get(beat, ""))

    register = st.session_state.get("register")
    if register is not None:
        st.caption(f"Register match (soft constraint): {register:.2f}")

    with st.expander("Full record"):
        st.json(character)

    # download buttons send the prepared file content directly to the browser
    st.download_button(
        "Download character JSON",
        data=service.character_json(character),
        file_name="final_character.json",
        mime="application/json",
    )
    st.download_button(
        "Download character Markdown",
        data=service.character_markdown(character),
        file_name="final_character.md",
        mime="text/markdown",
    )

    if st.button("Generate character image"):
        st.session_state.pop("character_image", None)
        with st.spinner("Writing the image prompt and generating the portrait..."):
            image_data = service.generate_character_image(
                character, st.session_state.get(TEMP_KEY, 0.7)
            )
        if image_data:
            st.session_state["character_image"] = image_data
        else:
            st.info("No image was returned. Adjust the prompt and try again.")

if "character_image" in st.session_state:
    # session state keeps the image available after Streamlit reruns the page
    st.image(st.session_state["character_image"], use_container_width=True)
    st.download_button(
        "Download character image",
        data=st.session_state["character_image"],
        file_name="character_portrait.png",
        mime="image/png",
    )
