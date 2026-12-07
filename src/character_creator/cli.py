"""Command-line interface for the prototype."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

try:
    # Package mode: python -m character_creator ...
    from .validator import validate_character
except ImportError:
    # Direct-file mode: python src/character_creator/cli.py ...
    from validator import validate_character


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return value


def main() -> None:
    parser = argparse.ArgumentParser(description="Check a character against a fictional world's rules.")
    parser.add_argument("--world", type=Path, required=True, help="Path to the world rules JSON file")
    parser.add_argument("--character", type=Path, required=True, help="Path to the character JSON file")
    parser.add_argument("--report", type=Path, help="Optional path to save the JSON validation report")
    args = parser.parse_args()

    report = validate_character(load_json(args.world), load_json(args.character))
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)

    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
