"""Command-line interface for the prototype."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    # Package mode: python -m character_creator ...
from .validator import validate_character, validate_world_rules
except ImportError:
    # Direct-file mode: python src/character_creator/cli.py ...
    from validator import validate_character, validate_world_rules


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a character against a fictional world's rules.")
    parser.add_argument("--world", type=Path, required=True, help="Path to the world rules JSON file")
    parser.add_argument("--character", type=Path, help="Path to the character JSON file")
    parser.add_argument("--report", type=Path, help="Optional path to save the JSON validation report")
    parser.add_argument("--check-world", action="store_true", help="Check the world rules file without a character")
    args = parser.parse_args()

    world = load_json(args.world)
    if args.check_world:
        errors = validate_world_rules(world)
        report = {"world_name": world.get("world_name"), "valid": not errors, "issues": errors}
    elif args.character:
        report = validate_character(world, load_json(args.character))
    else:
        parser.error("Provide --character, or use --check-world to validate rules only.")
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
