"""Format character details and check them against the world pack."""

from __future__ import annotations

from typing import Any

from world_data import archetype_of, blocked_pairs, class_map, race_map


def describe(pack: dict[str, Any], sheet: dict[str, Any]) -> str:
    rmap, cmap = race_map(pack), class_map(pack)
    lines = [
        f"World: {pack['name']} — {pack['premise']}",
        f"Archetype: {sheet.get('archetype', archetype_of(pack, sheet['race'], sheet['class']))}",
        f"Name: {sheet['name']}",
        f"Race: {rmap[sheet['race']]['name']} ({rmap[sheet['race']]['note']})",
        f"Class: {cmap[sheet['class']]['name']}",
        f"Weapon: {pack['weapons'][sheet['weapon']]}",
        f"Traits: {', '.join(sheet['traits'])}",
        "Abilities:",
    ]
    for ab in sheet["abilities"]:
        entry = pack["abilities"][ab["id"]]
        lines.append(f"  - {entry['name']} — cost: {ab['cost']}")
    return "\n".join(lines)


def constraints_text(pack: dict[str, Any], sheet: dict[str, Any]) -> str:
    rmap, cmap = race_map(pack), class_map(pack)
    lines = [
        f"You are writing a character for the world \"{pack['name']}\".",
        "",
        "FIXED — do not change, add or replace any of these:",
        f"  archetype: {sheet.get('archetype', archetype_of(pack, sheet['race'], sheet['class']))}",
        f"  name: {sheet['name']}",
        f"  race: {rmap[sheet['race']]['name']}",
        f"  class: {cmap[sheet['class']]['name']}",
        f"  weapon: {pack['weapons'][sheet['weapon']]}",
        f"  traits: {', '.join(sheet['traits'])}",
    ]
    for ab in sheet["abilities"]:
        entry = pack["abilities"][ab["id"]]
        lines.append(f"  ability: {entry['name']} — must carry the cost: {ab['cost']}")
    lines += [
        "",
        "NOT ALLOWED:",
        "  - any race or class other than the two above",
        "  - any ability, spell or power that is not listed above",
        "  - any trait not listed above",
        "  - changing the cost of an ability, or removing it",
        "",
        "Tone reference (keep the register, do not copy the lines):",
    ]
    for line in pack.get("voice_samples", []):
        lines.append(f"  {line}")
    return "\n".join(lines)


def validate_sheet(
    pack: dict[str, Any], sheet: dict[str, Any], exact_counts: bool = True
) -> list[str]:
    # Exact counts support comparable generated samples; flexible counts support user edits.
    issues: list[str] = []
    rmap, cmap = race_map(pack), class_map(pack)

    if sheet.get("race") not in rmap:
        issues.append(f"Unknown race: {sheet.get('race')}")
    if sheet.get("class") not in cmap:
        issues.append(f"Unknown class: {sheet.get('class')}")
    if issues:
        return issues

    why = blocked_pairs(pack).get((sheet["race"], sheet["class"]))
    if why:
        issues.append(f"{rmap[sheet['race']]['name']} cannot be a {cmap[sheet['class']]['name']}: {why}")

    expected = archetype_of(pack, sheet["race"], sheet["class"])
    if sheet.get("archetype") and sheet["archetype"] != expected:
        issues.append(f"Archetype '{sheet['archetype']}' does not match {expected}")

    if sheet.get("weapon") not in cmap[sheet["class"]]["weapons"]:
        issues.append(f"{cmap[sheet['class']]['name']} cannot carry {sheet.get('weapon')}")

    allowed = set(pack["traits_allow"][sheet["class"]])
    for t in sheet.get("traits", []):
        if t not in allowed:
            issues.append(f"Trait '{t}' is not open to {cmap[sheet['class']]['name']}")
    if exact_counts:
        if len(set(sheet.get("traits", []))) != pack["traits"]["pick"]:
            issues.append(f"Exactly {pack['traits']['pick']} distinct traits are required")
    elif not sheet.get("traits"):
        issues.append("At least one trait is required")

    pool = set(cmap[sheet["class"]]["abilities"])
    for ab in sheet.get("abilities", []):
        aid = ab.get("id") if isinstance(ab, dict) else ab
        if aid not in pool:
            issues.append(f"Ability '{aid}' is not open to {cmap[sheet['class']]['name']}")
    if exact_counts:
        if not 1 <= len(sheet.get("abilities", [])) <= 2:
            issues.append("One or two abilities are required")
    elif not sheet.get("abilities"):
        issues.append("At least one ability is required")
    return issues


def validate_generated_text(
    pack: dict[str, Any], sheet: dict[str, Any], character: dict[str, Any]
) -> list[str]:
    issues: list[str] = []
    cmap, rmap = class_map(pack), race_map(pack)
    text_fields = " ".join(str(character.get(f, "")) for f in ("role", "appearance")).lower()

    here = cmap[sheet["class"]]["name"].lower()
    for c in pack["classes"]:
        name = c["name"].lower()
        if name != here and name in text_fields:
            issues.append(f"The text mentions '{c['name']}' but the character is a {cmap[sheet['class']]['name']}")

    here_race = rmap[sheet["race"]]["name"].lower()
    for r in pack["races"]:
        name = r["name"].lower()
        if name != here_race and name in text_fields:
            issues.append(f"The text mentions '{r['name']}' but the character is a {rmap[sheet['race']]['name']}")

    sheet_abilities = {pack["abilities"][a["id"]]["name"].lower() for a in sheet["abilities"]}
    for ability in character.get("abilities", []) or []:
        name = str(ability).lower()
        if not any(name in s or s in name for s in sheet_abilities):
            issues.append(f"Invented ability: '{ability}'")

    kept = {t.lower() for t in sheet["traits"]}
    for trait in character.get("traits", []) or []:
        if str(trait).lower() not in kept:
            issues.append(f"Trait outside the sheet: '{trait}'")

    return issues
