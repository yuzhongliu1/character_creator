"""Change existing character sheets while keeping them within world rules"""

from __future__ import annotations

import copy
import random
from typing import Any

from character_builder import _weighted_pick
from world_data import (
    DEFAULT_LEVEL,
    LEVELS,
    archetype_of,
    blocked_pairs,
    class_map,
    make_name,
)


REROLLABLE = ("race", "weapon", "traits", "abilities", "name")


def reroll_field(
    pack: dict[str, Any], sheet: dict[str, Any], field: str, seed: int | None = None,
    level: int = DEFAULT_LEVEL,
) -> dict[str, Any]:
    # A class change also affects legal traits and abilities, so use respec_class for it.
    if field not in REROLLABLE:
        raise ValueError(f"Cannot reroll '{field}'. Choose one of {REROLLABLE}.")

    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    rng = random.Random(seed)
    out = copy.deepcopy(sheet)
    blocked = blocked_pairs(pack)

    if field == "race":
        options = [r for r in pack["races"] if (r["id"], out["class"]) not in blocked and r["id"] != out["race"]]
        if not options:
            return out
        out["race"] = rng.choice(options)["id"]
        out["archetype"] = archetype_of(pack, out["race"], out["class"])

    elif field == "weapon":
        cls = class_map(pack)[out["class"]]
        options = [w for w in cls["weapons"] if w != out["weapon"]] or cls["weapons"]
        out["weapon"] = rng.choice(options)

    elif field == "traits":
        allowed = [t for t in pack["traits_allow"][out["class"]][: spec["trait_keep"]]
                   if t not in out["traits"]]
        if len(allowed) < pack["traits"]["pick"]:
            allowed = pack["traits_allow"][out["class"]][: spec["trait_keep"]]
        out["traits"] = sorted(_weighted_pick(rng, allowed, [1.0] * len(allowed), pack["traits"]["pick"]))

    elif field == "abilities":
        cls = class_map(pack)[out["class"]]
        keep = 1 if spec["max_abilities"] == 1 else rng.randint(1, 2)
        out["abilities"] = [
            {"id": a, "cost": rng.choice(pack["abilities"][a]["cost"])}
            for a in sorted(_weighted_pick(rng, cls["abilities"], [1.0] * len(cls["abilities"]), keep))
        ]

    elif field == "name":
        out["name"] = make_name(pack, rng)

    return out


def respec_class(
    pack: dict[str, Any], sheet: dict[str, Any], seed: int | None = None,
    level: int = DEFAULT_LEVEL,
) -> dict[str, Any]:
    # Redraw class-dependent choices so the new sheet still follows the world rules.
    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    rng = random.Random(seed)
    out = copy.deepcopy(sheet)
    blocked = blocked_pairs(pack)

    options = [c for c in pack["classes"] if (out["race"], c["id"]) not in blocked and c["id"] != out["class"]]
    if not options:
        return out
    new_class = rng.choice(options)
    out["class"] = new_class["id"]
    out["archetype"] = archetype_of(pack, out["race"], out["class"])
    out["weapon"] = rng.choice(new_class["weapons"])

    pool = new_class["abilities"]
    keep_ab = 1 if spec["max_abilities"] == 1 else rng.randint(1, 2)
    out["abilities"] = [
        {"id": a, "cost": rng.choice(pack["abilities"][a]["cost"])}
        for a in sorted(_weighted_pick(rng, pool, [1.0] * len(pool), keep_ab))
    ]

    allowed = pack["traits_allow"][new_class["id"]][: spec["trait_keep"]]
    out["traits"] = sorted(_weighted_pick(rng, allowed, [1.0] * len(allowed), pack["traits"]["pick"]))
    return out


def mutate(pack: dict[str, Any], sheet: dict[str, Any], seed: int | None = None) -> dict[str, Any]:
    # Keep the general concept while changing one of its circumstances or abilities.
    rng = random.Random(seed)
    field = rng.choice(["race", "weapon", "abilities"])
    out = reroll_field(pack, sheet, field, seed=rng.randrange(1, 10**9))
    out["name"] = make_name(pack, rng)
    return out
