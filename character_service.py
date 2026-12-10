"""Character creation workflows used by the Streamlit interface."""

from __future__ import annotations
import json
from pathlib import Path
from typing import Any
import engine
import character_builder as builder
import character_validation as validation
import diversity
import world_data
from api_client import generate_image
from character_generation import draft_cards, finalize_character, generate_image_prompt

PROJECT_DIR = Path(__file__).parent
CHARACTER_PATH = PROJECT_DIR / "output" / "final_character.json"


def world_names() -> list[str]:
    return world_data.list_packs()


def load_world(name: str) -> dict[str, Any]:
    return world_data.load_pack(name)


def constraint_levels() -> dict[int, dict[str, Any]]:
    return world_data.LEVELS


def default_constraint_level() -> int:
    return world_data.DEFAULT_LEVEL


def race_options(pack: dict[str, Any]) -> dict[str, str]:
    return {race["id"]: race["name"] for race in pack["races"]}


def class_options(pack: dict[str, Any], race_id: str) -> dict[str, str]:
    return {
        character_class["id"]: character_class["name"]
        for character_class in world_data.classes_for_race(pack, race_id)
    }


def blocked_class_notes(pack: dict[str, Any], race_id: str) -> list[str]:
    races = world_data.race_map(pack)
    classes = world_data.class_map(pack)
    blocked = world_data.blocked_pairs(pack)
    return [
        f"{races[race_id]['name']} cannot be a {classes[class_id]['name']}: {reason}"
        for (blocked_race, class_id), reason in blocked.items()
        if blocked_race == race_id
    ]


def class_details(pack: dict[str, Any], class_id: str) -> dict[str, Any]:
    return world_data.class_map(pack)[class_id]


def weapon_options(pack: dict[str, Any], class_id: str) -> dict[str, str]:
    character_class = class_details(pack, class_id)
    return {weapon_id: pack["weapons"][weapon_id] for weapon_id in character_class["weapons"]}


def trait_options(pack: dict[str, Any], class_id: str, level: int) -> list[str]:
    return world_data.options_for_class(pack, class_id, level)["traits"]


def ability_options(pack: dict[str, Any], class_id: str) -> dict[str, dict[str, Any]]:
    abilities = pack["abilities"]
    return {
        ability_id: abilities[ability_id]
        for ability_id in class_details(pack, class_id)["abilities"]
    }


def archetype(pack: dict[str, Any], race_id: str, class_id: str) -> str:
    return world_data.archetype_of(pack, race_id, class_id)


def _empty_sheet(pack: dict[str, Any], race_id: str, class_id: str, weapon: str) -> dict[str, Any]:
    return builder.make_sheet(
        pack, race_id, class_id, weapon=weapon, traits=[], ability_ids=[]
    )


def suggest_traits(
    pack: dict[str, Any], race_id: str, class_id: str, weapon: str, level: int
) -> list[str]:
    sheet = _empty_sheet(pack, race_id, class_id, weapon)
    return builder.fill_sheet(pack, sheet, level=level)["traits"]


def suggest_abilities(
    pack: dict[str, Any], race_id: str, class_id: str, weapon: str, level: int
) -> list[str]:
    sheet = _empty_sheet(pack, race_id, class_id, weapon)
    return [item["id"] for item in builder.fill_sheet(pack, sheet, level=level)["abilities"]]


def build_sheet(
    pack: dict[str, Any], race_id: str, class_id: str, weapon: str,
    traits: list[str], abilities: list[str], name: str, level: int,
) -> tuple[dict[str, Any], list[str]]:
    sheet = builder.make_sheet(
        pack, race_id, class_id, weapon=weapon, traits=traits,
        ability_ids=abilities, name=name or None, level=level, enforce_counts=False,
    )
    return sheet, validation.validate_sheet(pack, sheet, exact_counts=False)


def derive_weakness(pack: dict[str, Any], sheet: dict[str, Any]) -> dict[str, str]:
    return engine.derive_weakness(pack, sheet)


def draft_readings(
    pack: dict[str, Any], sheet: dict[str, Any], weakness: dict[str, str], temperature: float
) -> list[dict[str, str]]:
    return draft_cards(pack, sheet, {"weakness": weakness["line"]}, temperature)


def _save_character(character: dict[str, Any]) -> None:
    CHARACTER_PATH.parent.mkdir(parents=True, exist_ok=True)
    CHARACTER_PATH.write_text(
        json.dumps(character, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def write_character(
    pack: dict[str, Any], sheet: dict[str, Any], reading: dict[str, Any],
    goal: str, extra: str, temperature: float, weakness: dict[str, str] | None,
) -> tuple[dict[str, Any], list[str], float | None]:
    request = {
        "world": {"name": pack["name"], "premise": pack["premise"]},
        "reading": reading,
        "goal": goal.strip(),
        "extra_requirements": extra.strip(),
    }
    character = finalize_character(request, reading, sheet, pack, temperature, weakness=weakness)
    if not character:
        return {}, [], None

    # Keep the sheet fixed and ask for one prose revision if validation finds drift.
    notes = validation.validate_generated_text(pack, sheet, character)
    if notes:
        character = finalize_character(
            request, reading, sheet, pack, temperature,
            feedback=notes, weakness=weakness,
        )
        notes = validation.validate_generated_text(pack, sheet, character) if character else []
    if not character:
        return {}, notes, None

    character["sheet"] = {
        "archetype": sheet["archetype"],
        "race": sheet["race"],
        "class": sheet["class"],
        "weapon": sheet["weapon"],
        "traits": sheet["traits"],
        "abilities": sheet["abilities"],
        "seed": sheet.get("seed"),
    }
    character["reading"] = reading
    character["weakness_source"] = weakness or {}
    register = diversity.register_score(
        pack, " ".join(str(character.get(key, "")) for key in ("appearance", "backstory"))
    )
    _save_character(character)
    return character, notes, register


def character_json(character: dict[str, Any]) -> str:
    return json.dumps(character, ensure_ascii=False, indent=2)


def character_markdown(character: dict[str, Any]) -> str:
    sheet = character.get("sheet", {}) or {}
    lines = [f"# {character.get('name', 'Unnamed')}", ""]
    if sheet.get("archetype"):
        lines += [f"*{sheet['archetype']}*", ""]

    fields = [
        ("Race", sheet.get("race")),
        ("Class", sheet.get("class")),
        ("Role", character.get("role")),
        ("Age", character.get("age")),
        ("Weapon", sheet.get("weapon")),
        ("Traits", ", ".join(sheet.get("traits", []) or [])),
    ]
    lines.extend(f"- **{label}:** {value}" for label, value in fields if value)

    abilities = sheet.get("abilities") or []
    if abilities:
        lines += ["", "## Abilities"]
        lines.extend(f"- **{item.get('id')}** — cost: {item.get('cost')}" for item in abilities)

    arc = character.get("arc") or {}
    for beat in ("before", "turn", "now"):
        if arc.get(beat):
            lines += ["", f"## {beat.capitalize()}", "", arc[beat]]

    for heading, key in (
        ("Appearance", "appearance"), ("Personality", "personality"),
        ("Goal", "goal"), ("Weakness", "weakness"),
    ):
        value = character.get(key)
        if value:
            lines += ["", f"## {heading}", ""]
            if isinstance(value, list):
                lines.extend(f"- {item}" for item in value)
            else:
                lines.append(str(value))
    return "\n".join(lines) + "\n"


def generate_character_image(character: dict[str, Any], temperature: float) -> bytes:
    prompt = generate_image_prompt(character, temperature)
    image_data, _ = generate_image(prompt)
    return image_data
