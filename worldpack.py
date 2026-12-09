"""World packs: what the UI offers, what the model may not cross, what gets checked.

A world pack is the single source of truth for one fictional setting. It drives three
things in this project:

1. **Options** — the races, classes, weapons, traits and abilities shown in the UI.
   The user picks from the pack; they do not type free text.
2. **Constraints** — the text handed to the language model, so it cannot invent a
   combination the setting does not allow.
3. **Validation** — the check run on whatever the model returns.

Only PyYAML is needed beyond the standard library, so this module also runs without
Streamlit.
"""

from __future__ import annotations

import copy
import json
import random
import re
from collections import Counter
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover - only matters for JSON-only installs
    yaml = None

PACK_DIR = Path(__file__).parent / "data"
PACK_SUFFIXES = (".yaml", ".yml", ".json")

# ── constraint levels ────────────────────────────────────────────────
# The independent variable for RQ2. Each level narrows what the engine is allowed
# to consider; everything else (world, model, seeds) stays fixed.
LEVELS: dict[int, dict[str, Any]] = {
    1: {"label": "L1 — barely constrained", "trait_keep": 18, "max_abilities": 2, "typical_only": False},
    2: {"label": "L2 — light", "trait_keep": 16, "max_abilities": 2, "typical_only": False},
    3: {"label": "L3 — default", "trait_keep": 12, "max_abilities": 2, "typical_only": False},
    4: {"label": "L4 — tight", "trait_keep": 8, "max_abilities": 1, "typical_only": True},
}
DEFAULT_LEVEL = 3


def level_label(level: int) -> str:
    return LEVELS.get(level, LEVELS[DEFAULT_LEVEL])["label"]


# ───────────────────────────── loading ─────────────────────────────

def _read(path: Path) -> Any:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        if yaml is None:
            raise RuntimeError(f"{path.name} is YAML but PyYAML is not installed.")
        return yaml.safe_load(raw)
    return json.loads(raw)


def list_packs(directory: Path | None = None) -> list[str]:
    directory = directory or PACK_DIR
    names: list[str] = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in PACK_SUFFIXES:
            continue
        try:
            data = _read(path)
        except Exception:
            continue
        if is_pack(data):
            names.append(path.stem)
    return names


def is_pack(data: Any) -> bool:
    """A world pack has races + classes + abilities; the old rules file does not."""
    return (
        isinstance(data, dict)
        and isinstance(data.get("races"), list)
        and isinstance(data.get("classes"), list)
        and isinstance(data.get("abilities"), dict)
    )


def load_pack(identifier: str | Path) -> dict[str, Any]:
    path = Path(identifier)
    if not path.exists():
        for suffix in PACK_SUFFIXES:
            candidate = PACK_DIR / f"{identifier}{suffix}"
            if candidate.exists():
                path = candidate
                break
    data = _read(path)
    if not is_pack(data):
        raise ValueError(f"{path} is not a world pack (needs races, classes, abilities).")
    return data


# ───────────────────────────── options ─────────────────────────────

def race_map(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in pack["races"]}


def class_map(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in pack["classes"]}


def blocked_pairs(pack: dict[str, Any]) -> dict[tuple[str, str], str]:
    return {(f["race"], f["class"]): f.get("why", "") for f in pack.get("forbidden", [])}


def races(pack: dict[str, Any]) -> list[dict[str, Any]]:
    return list(pack["races"])


def classes_for_race(pack: dict[str, Any], race_id: str) -> list[dict[str, Any]]:
    blocked = blocked_pairs(pack)
    return [c for c in pack["classes"] if (race_id, c["id"]) not in blocked]


def is_typical(pack: dict[str, Any], race_id: str, class_id: str) -> bool:
    """A race with no declared affinities (humans) counts as typical everywhere."""
    favored = set(race_map(pack)[race_id].get("favor", []))
    if not favored:
        return True
    return bool(favored & set(class_map(pack)[class_id]["abilities"]))


def archetype_of(pack: dict[str, Any], race_id: str, class_id: str) -> str:
    """The character's place in the world: race + the class's standing name."""
    return f"{race_map(pack)[race_id]['name']} {class_map(pack)[class_id].get('archetype', class_map(pack)[class_id]['name'])}"


def options_for_class(pack: dict[str, Any], class_id: str, level: int = DEFAULT_LEVEL) -> dict[str, list[str]]:
    spec = LEVELS.get(level, LEVELS[DEFAULT_LEVEL])
    cls = class_map(pack)[class_id]
    traits = list(pack["traits_allow"][class_id])[: spec["trait_keep"]]
    abilities = list(cls["abilities"])
    return {
        "weapons": [pack["weapons"][w] for w in cls["weapons"]],
        "weapon_ids": list(cls["weapons"]),
        "traits": traits,
        "abilities": [pack["abilities"][a]["name"] for a in abilities],
        "ability_ids": abilities,
        "level": level,
        "level_label": spec["label"],
    }


# ───────────────────────────── names ─────────────────────────────

def _one_name(pack: dict[str, Any], rng: random.Random) -> str:
    ph = pack["phonology"]
    n = rng.randint(*ph["syllables"])
    parts = []
    for i in range(n):
        parts.append(rng.choice(ph["onsets"]) + rng.choice(ph["vowels"]))
        if i == n - 1:
            parts.append(rng.choice(ph["codas"]))
    first = "".join(parts)
    for a, b in (("aa", "a"), ("ae", "e"), ("ii", "i"), ("uu", "u")):
        first = first.replace(a, b)
    return f"{first.capitalize()} {rng.choice(ph['surnames'])}"


def name_candidates(pack: dict[str, Any], count: int = 6, seed: int | None = None) -> list[str]:
    """The program enumerates; the model picks. Nobody invents a spelling at random."""
    rng = random.Random(seed)
    seen: list[str] = []
    guard = 0
    while len(seen) < count and guard < count * 40:
        guard += 1
        candidate = _one_name(pack, rng)
        if candidate not in seen:
            seen.append(candidate)
    return seen


def make_name(pack: dict[str, Any], rng: random.Random) -> str:
    return _one_name(pack, rng)


# ───────────────────────────── rolling ─────────────────────────────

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
    """Sample one legal sheet. `level` is the independent variable; `ledger` breaks ties."""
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
    """Deal a card with the frame decided and the inside left empty.

    Race, class and weapon are structural: if the user picks them freely, the
    compatibility rules stop meaning anything. Traits and abilities are the character's
    temperament and tools, and those are the user's to choose. The skeleton therefore
    returns them empty.
    """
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
    """Complete a partly-filled sheet. Existing choices are kept."""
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
    """Build a sheet from explicit choices. Anything left out is filled legally.

    `enforce_counts=False` keeps the user's list exactly as given, even if it is longer
    or shorter than the sampling defaults.
    """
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


# ───────────────────── reroll and mutation ─────────────────────

REROLLABLE = ("race", "weapon", "traits", "abilities", "name")


def reroll_field(
    pack: dict[str, Any], sheet: dict[str, Any], field: str, seed: int | None = None,
    level: int = DEFAULT_LEVEL,
) -> dict[str, Any]:
    """Change exactly one field, leave every other byte alone.

    `class` is not rerollable: the class decides which traits and abilities are even
    legal, so changing it changes everything below it. Use `respec_class` for that,
    which says so out loud.
    """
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
    """Take the same person in a different profession.

    Everything the old class dictated — weapon, abilities, and any trait it does not
    share — has to be redrawn, because otherwise the sheet would be illegal. This is
    deliberately *not* the single-field reroll.
    """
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
    """'More like this': keep the class and the temperament, change the circumstances."""
    rng = random.Random(seed)
    field = rng.choice(["race", "weapon", "abilities"])
    out = reroll_field(pack, sheet, field, seed=rng.randrange(1, 10**9))
    out["name"] = make_name(pack, rng)
    return out


# ─────────────────────── soft constraint ───────────────────────

_STOP = set("""a an the and or but of in on at to for from with by as is are was were be been
it its this that these those he she they them his her their you your i we our not no""".split())


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z']+", text.lower())
    return {w for w in words if w not in _STOP and len(w) > 2}


def register_score(pack: dict[str, Any], text: str) -> float:
    """Soft constraint: does this read like the world?

    Not a veto. A low score lowers confidence; it never blocks a sheet. Built from the
    pack's own voice samples and tone words, so it is testable without a model.
    """
    if not text.strip():
        return 0.0
    target = set()
    for sample in pack.get("voice_samples", []):
        target |= _tokens(sample)
    for tone in pack.get("tone", []):
        target |= _tokens(tone)
    if not target:
        return 0.5

    seen = _tokens(text)
    overlap = len(seen & target) / len(target)

    # long, adjective-heavy prose drifts away from the register
    words = len(text.split())
    length_penalty = 0.0
    if words > 160:
        length_penalty = min(0.3, (words - 160) / 400)
    elif words < 25:
        length_penalty = 0.15

    return max(0.0, min(1.0, overlap * 3.2 - length_penalty))


# ─────────────────────── batch similarity ───────────────────────

def _shingles(text: str, k: int = 4) -> set[str]:
    clean = re.sub(r"\s+", " ", text.lower())
    return {clean[i:i + k] for i in range(max(0, len(clean) - k + 1))}


def text_similarity(a: str, b: str) -> float:
    """Jaccard over character shingles. A local stand-in for embedding distance."""
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def sheet_text(pack: dict[str, Any], sheet: dict[str, Any]) -> str:
    """The part of a sheet that actually varies, flattened to one string.

    The world name and the premise are constant across a batch, so including them
    would inflate every similarity score. This keeps only what can differ.
    """
    traits = " ".join(sheet.get("traits", []))
    abilities = " ".join(f"{a['id']} {a['cost']}" for a in sheet.get("abilities", []))
    return f"{sheet.get('race')} {sheet.get('class')} {sheet.get('weapon')} {traits} {abilities}"


def most_similar(texts: list[str]) -> tuple[int, int, float]:
    """The closest pair in a batch, as (i, j, similarity)."""
    best = (-1, -1, 0.0)
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            score = text_similarity(texts[i], texts[j])
            if score > best[2]:
                best = (i, j, score)
    return best


# ─────────────────────────── prompt blocks ───────────────────────────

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


# ─────────────────────────── validation ───────────────────────────

def validate_sheet(
    pack: dict[str, Any], sheet: dict[str, Any], exact_counts: bool = True
) -> list[str]:
    """Check a sheet against the pack.

    `exact_counts=True` is the sampling path: exactly `traits.pick` traits, one or two
    abilities, because the study needs comparable sheets. `exact_counts=False` is the
    user path: any number of traits and abilities is allowed, as long as every one of
    them is open to the class and there is at least one of each.
    """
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

