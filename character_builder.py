"""Create character sheets from world-pack rules"""

from __future__ import annotations

import copy
import random
from collections import Counter
from typing import Any

from world_data import (
    DEFAULT_LEVEL,
    LEVELS,
    archetype_of,
    blocked_pairs,
    class_map,
    classes_for_race,
    is_typical,
    make_name,
    options_for_class,
    race_map,
)
def new_ledger() -> dict[str, Counter]:
    return {"race": Counter(), "class": Counter(), "ability": Counter(), "trait": Counter()}


def _weighted_pick(rng: random.Random, items: list[str], weights: list[float], k: int) -> list[str]:
    picked, pool, pw = [], list(items), list(weights)
    for _ in range(min(k, len(pool))):
        chosen = rng.choices(pool, weights=pw, k=1)[0]
        i = pool.index(chosen)
        pool.pop(i)
        pw.pop(i)
        picked.append(chosen)
    return picked


def _assemble(pack: dict[str, Any], race_id: str, class_id: str, weapon: str,
              traits: list[str], abilities: list[dict[str, str]], name: str,
              seed: int | None) -> dict[str, Any]:
    return {
        "archetype": archetype_of(pack, race_id, class_id),
        "name": name,
        "race": race_id,
        "class": class_id,
        "weapon": weapon,
        "traits": sorted(traits),
        "abilities": abilities,
        "seed": seed,
    }


def roll(
    pack: dict[str, Any],
    race_id: str | None = None,
    class_id: str | None = None,
    seed: int | None = None,
    ledger: dict[str, Counter] | None = None,
    strength: float = 1.0,
    level: int = DEFAULT_LEVEL,
) -> dict[str, Any]:
    # The level controls constraints; the ledger lowers the odds of repeated choices.
    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    rng = random.Random(seed)
    blocked = blocked_pairs(pack)

    if race_id and class_id:
        pairs = [(race_id, class_id)]
    elif race_id:
        pairs = [(race_id, c["id"]) for c in classes_for_race(pack, race_id)]
    else:
        pairs = [(r["id"], c["id"]) for r in pack["races"] for c in pack["classes"]
                 if (r["id"], c["id"]) not in blocked]

    if spec["typical_only"]:
        typical = [p for p in pairs if is_typical(pack, *p)]
        pairs = typical or pairs

    rmap, cmap = race_map(pack), class_map(pack)
    weights = []
    for rid, cid in pairs:
        w = rmap[rid]["weight"] * cmap[cid]["weight"]
        if ledger:
            w /= 1.0 + 3.0 * ledger["race"][rid] * strength
            w /= 1.0 + 3.5 * ledger["class"][cid] * strength
        weights.append(w)
    # Choose one legal race/class pair using world weights and prior-use counts.
    rid, cid = rng.choices(pairs, weights=weights, k=1)[0]

    cls = cmap[cid]
    favored = set(rmap[rid].get("favor", []))
    aw = []
    for a in cls["abilities"]:
        w = 1.6 if a in favored else 1.0
        if ledger:
            w /= 1.0 + 2.5 * ledger["ability"][a] * strength
        aw.append(w)
    n_ab = 1 if spec["max_abilities"] == 1 else (1 if rng.random() < 0.5 else 2)
    picked_ab = _weighted_pick(rng, cls["abilities"], aw, n_ab)

    allowed_traits = pack["traits_allow"][cid][: spec["trait_keep"]]
    tw = []
    for t in allowed_traits:
        w = 1.0
        if ledger:
            w /= 1.0 + 2.5 * ledger["trait"][t] * strength
        tw.append(w)
    picked_traits = _weighted_pick(rng, allowed_traits, tw, pack["traits"]["pick"])

    sheet = _assemble(
        pack, rid, cid,
        weapon=rng.choice(cls["weapons"]),
        traits=picked_traits,
        abilities=[{"id": a, "cost": rng.choice(pack["abilities"][a]["cost"])}
                   for a in sorted(picked_ab)],
        name=make_name(pack, rng),
        seed=seed,
    )

    # Record choices only after the sheet is complete, for the next roll.
    if ledger is not None:
        ledger["race"][rid] += 1
        ledger["class"][cid] += 1
        for a in picked_ab:
            ledger["ability"][a] += 1
        for t in picked_traits:
            ledger["trait"][t] += 1
    return sheet


def roll_skeleton(
    pack: dict[str, Any],
    race_id: str | None = None,
    class_id: str | None = None,
    seed: int | None = None,
    ledger: dict[str, Counter] | None = None,
    level: int = DEFAULT_LEVEL,
) -> dict[str, Any]:
    # Fix the structurally linked choices while leaving traits and abilities for the user.
    sheet = roll(pack, race_id, class_id, seed=seed, ledger=ledger, level=level)
    sheet["traits"] = []
    sheet["abilities"] = []
    return sheet


def fill_sheet(
    pack: dict[str, Any],
    sheet: dict[str, Any],
    level: int = DEFAULT_LEVEL,
    seed: int | None = None,
    only_missing: bool = True,
) -> dict[str, Any]:
    # Fill missing fields while preserving choices already on the sheet.
    rng = random.Random(seed)
    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    out = copy.deepcopy(sheet)
    cls = class_map(pack)[out["class"]]
    opts = options_for_class(pack, out["class"], level)

    traits = list(out.get("traits") or [])
    if not only_missing or not traits:
        traits = []
    while len(traits) < pack["traits"]["pick"]:
        spare = [t for t in opts["traits"] if t not in traits]
        if not spare:
            break
        traits.append(rng.choice(spare))
    out["traits"] = sorted(traits[: pack["traits"]["pick"]])

    abilities = list(out.get("abilities") or [])
    if not only_missing or not abilities:
        abilities = []
    while len(abilities) < 1:
        if not only_missing:
            break
        a = rng.choice(cls["abilities"])
        if a not in [x["id"] for x in abilities]:
            abilities.append({"id": a, "cost": rng.choice(pack["abilities"][a]["cost"])})
        else:
            break
    out["abilities"] = abilities[: spec["max_abilities"]]
    return out


def make_sheet(
    pack: dict[str, Any],
    race_id: str,
    class_id: str,
    weapon: str | None = None,
    traits: list[str] | None = None,
    ability_ids: list[str] | None = None,
    name: str | None = None,
    seed: int | None = None,
    level: int = DEFAULT_LEVEL,
    enforce_counts: bool = True,
) -> dict[str, Any]:
    # Fill omitted choices from legal options; optionally preserve the user's exact counts.
    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    rng = random.Random(seed)
    cls = class_map(pack)[class_id]
    opts = options_for_class(pack, class_id, level)

    weapon = weapon if weapon in cls["weapons"] else rng.choice(cls["weapons"])

    if traits:
        limit = pack["traits"]["pick"] if enforce_counts else len(traits)
        picked_traits = [t for t in traits if t in opts["traits"]][:limit]
        if enforce_counts:
            while len(picked_traits) < pack["traits"]["pick"]:
                spare = [t for t in opts["traits"] if t not in picked_traits]
                picked_traits.append(rng.choice(spare))
    elif enforce_counts:
        picked_traits = _weighted_pick(rng, opts["traits"], [1.0] * len(opts["traits"]), pack["traits"]["pick"])
    else:
        picked_traits = []

    if ability_ids:
        limit_ab = spec["max_abilities"] if enforce_counts else len(ability_ids)
        picked_abilities = [a for a in ability_ids if a in cls["abilities"]][:limit_ab]
        picked_abilities = picked_abilities or [rng.choice(cls["abilities"])]
    elif enforce_counts:
        n_ab = 1 if spec["max_abilities"] == 1 else (1 if rng.random() < 0.5 else 2)
        picked_abilities = _weighted_pick(rng, cls["abilities"], [1.0] * len(cls["abilities"]), n_ab)
    else:
        picked_abilities = []

    return _assemble(
        pack, race_id, class_id,
        weapon=weapon,
        traits=picked_traits,
        abilities=[{"id": a, "cost": rng.choice(pack["abilities"][a]["cost"])}
                   for a in sorted(picked_abilities)],
        name=name or make_name(pack, rng),
        seed=seed,
    )
