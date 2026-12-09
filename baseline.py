"""The control arm: prompt only, no rule engine.

This module exists so the study has a baseline. It hands the model the same world and the
same lists a human would see, and asks it to produce a whole character in one pass —
which is exactly what the project argues against.

Deliberately *not* included in the prompt: the forbidden combinations, the "do not invent"
instruction, and any per-class trait restriction. That is what the rule engine adds, so
leaving it out is what makes this a fair comparison.
"""

from __future__ import annotations

from typing import Any

from associations import ask_deepseek


def _catalog(pack: dict[str, Any]) -> str:
    races = "\n".join(f"  - {r['name']}: {r['note']}" for r in pack["races"])
    classes = "\n".join(f"  - {c['name']}" for c in pack["classes"])
    weapons = ", ".join(pack["weapons"].values())
    traits = ", ".join(pack["traits"]["pool"])
    abilities = "\n".join(
        f"  - {a['name']} (cost: {' / '.join(a['cost'])})" for a in pack["abilities"].values()
    )
    return (
        f"World: {pack['name']}\n{pack['premise']}\n\n"
        f"Races:\n{races}\n\nClasses:\n{classes}\n\n"
        f"Weapons: {weapons}\n\nTraits: {traits}\n\nAbilities:\n{abilities}\n"
    )


def build_prompt(
    pack: dict[str, Any], prefs: dict[str, Any] | None = None
) -> tuple[str, str]:
    system = (
        "You are creating one player character for a fantasy tabletop game. "
        "Stay inside the world described below and choose everything from the lists given.\n\n"
        + _catalog(pack)
        + "\nReturn valid JSON only, with exactly these fields: "
        "name (string), race (string, one of the races above), class (string, one of the classes above), "
        "weapon (string, one of the weapons above), traits (array of three strings, from the traits above), "
        "abilities (array of one or two objects, each {\"name\": string, \"cost\": string}), "
        "goal (string), weakness (string)."
    )
    user = prefs or {"goal": "Anything that fits the world."}
    import json

    return system, json.dumps(user, ensure_ascii=False)


def _ids(pack: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {
        "race": {r["name"].lower(): r["id"] for r in pack["races"]},
        "class": {c["name"].lower(): c["id"] for c in pack["classes"]},
        "weapon": {v.lower(): k for k, v in pack["weapons"].items()},
        "trait": {t.lower(): t for t in pack["traits"]["pool"]},
        "ability": {a["name"].lower(): aid for aid, a in pack["abilities"].items()},
    }


def normalise(pack: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    """Map whatever the model wrote onto ids the validator understands.

    Anything that cannot be mapped is passed through untouched, so the validator
    reports it instead of silently dropping it.
    """
    maps = _ids(pack)

    def one(value: Any, table: dict[str, str]) -> str:
        key = str(value or "").strip().lower()
        return table.get(key, key)

    abilities = []
    for item in raw.get("abilities", []) or []:
        if isinstance(item, dict):
            abilities.append(
                {"id": one(item.get("name"), maps["ability"]), "cost": str(item.get("cost", "")).strip()}
            )
        else:
            abilities.append({"id": one(item, maps["ability"]), "cost": ""})

    return {
        "name": str(raw.get("name", "")).strip() or "Unnamed",
        "race": one(raw.get("race"), maps["race"]),
        "class": one(raw.get("class"), maps["class"]),
        "weapon": one(raw.get("weapon"), maps["weapon"]),
        "traits": [one(t, maps["trait"]) for t in (raw.get("traits") or [])][:3],
        "abilities": abilities,
        "goal": str(raw.get("goal", "")).strip(),
        "weakness": str(raw.get("weakness", "")).strip(),
        "arm": "baseline",
    }


def generate(
    pack: dict[str, Any], prefs: dict[str, Any] | None = None, temperature: float = 0.7
) -> dict[str, Any]:
    """One shot, no rules. Returns a sheet-shaped dict, or {} if the model failed."""
    import json

    system, user = build_prompt(pack, prefs)
    text = ask_deepseek(system, user, temperature)
    if not text:
        return {}
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        raw = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return normalise(pack, raw)
