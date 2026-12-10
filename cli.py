"""Command-line interface for the prototype.

Two kinds of world file are accepted:

* a **world pack** (data/stonebridge.json) — races, classes, abilities, constraints.
  Supports --roll, and validates sheets and generated characters against the pack.
* the older **world rules** file (data/world_rules.json) — flat trait lists only.
  Kept so the first version still runs.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import character_builder as builder
import character_validation as validation
import world_data
from validator import validate_character, validate_world_rules


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def load_world(path: Path) -> dict[str, Any]:
    """World packs may be YAML; the first-version rules file is JSON."""
    if path.suffix.lower() in (".yaml", ".yml"):
        import yaml

        value = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"Expected a mapping at the top of {path}")
        return value
    return load_json(path)


def report_for_pack(args: argparse.Namespace, pack: dict[str, Any]) -> dict[str, Any]:
    if args.roll:
        ledger = builder.new_ledger() if args.ledger else None
        sheets = [
            builder.roll(pack, seed=None if args.seed is None else args.seed + i, ledger=ledger)
            for i in range(args.n)
        ]
        return {"world": pack["name"], "count": len(sheets), "sheets": sheets}

    if args.character:
        payload = load_json(args.character)
        sheet = payload.get("sheet", payload)
        issues = validation.validate_sheet(pack, sheet)
        if not issues and any(k in payload for k in ("role", "backstory")):
            issues += validation.validate_generated_text(pack, sheet, payload)
        return {
            "world": pack["name"],
            "character": sheet.get("name", "Unnamed"),
            "valid": not issues,
            "issues": issues,
        }

    blocked = world_data.blocked_pairs(pack)
    pairs = [(r["id"], c["id"]) for r in pack["races"] for c in pack["classes"]]
    return {
        "world": pack["name"],
        "races": len(pack["races"]),
        "classes": len(pack["classes"]),
        "abilities": len(pack["abilities"]),
        "valid_race_class_pairs": len(pairs) - len(blocked),
        "blocked_pairs": len(blocked),
        "valid": True,
        "issues": [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a character against a fictional world's rules.")
    parser.add_argument("--world", type=Path, required=True, help="World pack or world rules JSON")
    parser.add_argument("--character", type=Path, help="Character JSON to check")
    parser.add_argument("--report", type=Path, help="Optional path to save the JSON report")
    parser.add_argument("--check-world", action="store_true", help="Report on the world file only")
    parser.add_argument("--roll", action="store_true", help="Sample legal sheets (world packs only)")
    parser.add_argument("--n", type=int, default=5, help="How many sheets to roll")
    parser.add_argument("--seed", type=int, help="Base random seed")
    parser.add_argument("--ledger", action="store_true", help="Enable the diversity ledger while rolling")
    args = parser.parse_args()

    raw = load_world(args.world)
    if world_data.is_pack(raw):
        report = report_for_pack(args, raw)
    else:
        if args.roll:
            parser.error("--roll needs a world pack, not a world rules file.")
        if args.check_world:
            errors = validate_world_rules(raw)
            report = {"world_name": raw.get("world_name"), "valid": not errors, "issues": errors}
        elif args.character:
            report = validate_character(raw, load_json(args.character))
        else:
            parser.error("Provide --character, --check-world, or --roll.")

    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
