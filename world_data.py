# Load world packs and expose their available options.

from __future__ import annotations

import importlib.util
import json
import random
from pathlib import Path
from typing import Any

# YAML support stays optional so JSON world packs work without extra packages
yaml = None
if importlib.util.find_spec("yaml"):
    import yaml

# keep world-pack files together in the project's data folder
PACK_DIR = Path(__file__).parent / "data"


# file formats that can contain a world pack.
PACK_SUFFIXES = (".yaml", ".yml", ".json")


# Higher levels keep fewer traits and can restrict characters to typical pairings.
LEVELS: dict[int, dict[str, Any]] = {
    1: {"label": "L1 — barely constrained", "trait_keep": 18, "max_abilities": 2, "typical_only": False},
    2: {"label": "L2 — light", "trait_keep": 16, "max_abilities": 2, "typical_only": False},
    3: {"label": "L3 — default", "trait_keep": 12, "max_abilities": 2, "typical_only": False},
    4: {"label": "L4 — tight", "trait_keep": 8, "max_abilities": 1, "typical_only": True},
}


DEFAULT_LEVEL = 3


def level_label(level: int) -> str:
    return LEVELS.get(level, LEVELS[DEFAULT_LEVEL])["label"]


def _read(path: Path) -> Any:
    raw = path.read_text(encoding="utf-8")
    if path.suffix.lower() in (".yaml", ".yml"):
        # If PyYAML is unavailable, an unreadable YAML pack is treated as empty.
        return yaml.safe_load(raw) if yaml else None
    return json.loads(raw)


def list_packs(directory: Path | None = None) -> list[str]:
    # Return only files that contain the required world-pack sections.
    directory = directory or PACK_DIR
    names: list[str] = []
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() not in PACK_SUFFIXES:
            continue
        if is_pack(_read(path)):
            names.append(path.stem)
    return names


def is_pack(data: Any) -> bool:
    # Older rules files may not contain the three required world-pack sections.
    return (
        isinstance(data, dict)
        and isinstance(data.get("races"), list)
        and isinstance(data.get("classes"), list)
        and isinstance(data.get("abilities"), dict)
    )


def load_pack(identifier: str | Path) -> dict[str, Any]:
    # Accept either a full path or a pack name without its file extension.
    path = Path(identifier)
    if not path.exists():
        for suffix in PACK_SUFFIXES:
            candidate = PACK_DIR / f"{identifier}{suffix}"
            if candidate.exists():
                path = candidate
                break
    data = _read(path) if path.exists() else {}
    return data if is_pack(data) else {}


def race_map(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    # ID maps make pack lookups concise in the rule and generation modules.
    return {r["id"]: r for r in pack["races"]}


def class_map(pack: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in pack["classes"]}


def blocked_pairs(pack: dict[str, Any]) -> dict[tuple[str, str], str]:
    # Keep the reason alongside each forbidden race and class combination.
    return {(f["race"], f["class"]): f.get("why", "") for f in pack.get("forbidden", [])}


def races(pack: dict[str, Any]) -> list[dict[str, Any]]:
    return list(pack["races"])


def classes_for_race(pack: dict[str, Any], race_id: str) -> list[dict[str, Any]]:
    blocked = blocked_pairs(pack)
    return [c for c in pack["classes"] if (race_id, c["id"]) not in blocked]


def is_typical(pack: dict[str, Any], race_id: str, class_id: str) -> bool:
    # A race without declared affinities counts as typical for every class.
    favored = set(race_map(pack)[race_id].get("favor", []))
    if not favored:
        return True
    return bool(favored & set(class_map(pack)[class_id]["abilities"]))


def archetype_of(pack: dict[str, Any], race_id: str, class_id: str) -> str:
    # The archetype combines the race name with the class's world-specific title.
    return f"{race_map(pack)[race_id]['name']} {class_map(pack)[class_id].get('archetype', class_map(pack)[class_id]['name'])}"


def options_for_class(pack: dict[str, Any], class_id: str, level: int = DEFAULT_LEVEL) -> dict[str, list[str]]:
    # Apply the selected level's trait limit before showing choices to the user.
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


def _one_name(pack: dict[str, Any], rng: random.Random) -> str:
    # Build a first name from the world's sound patterns and add a listed surname.
    ph = pack["phonology"]
    n = rng.randint(*ph["syllables"])
    parts = []
    for i in range(n):
        parts.append(rng.choice(ph["onsets"]) + rng.choice(ph["vowels"]))
        if i == n - 1:
            parts.append(rng.choice(ph["codas"]))
    first = "".join(parts)
    # Simplify repeated vowels that can look awkward in generated names.
    for a, b in (("aa", "a"), ("ae", "e"), ("ii", "i"), ("uu", "u")):
        first = first.replace(a, b)
    return f"{first.capitalize()} {rng.choice(ph['surnames'])}"


def name_candidates(pack: dict[str, Any], count: int = 6, seed: int | None = None) -> list[str]:
    # Return a finite list so later steps can choose without inventing spellings.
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
    # Reuse the same naming rules when a caller already manages its random seed.
    return _one_name(pack, rng)
