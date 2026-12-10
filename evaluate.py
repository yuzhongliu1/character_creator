"""Batch evaluation for the three arms and the four constraint levels.

    python evaluate.py --world data/stonebridge.yaml --arm rules --n 100
    python evaluate.py --world data/stonebridge.yaml --arm rules+ledger --n 100 --level 3
    python evaluate.py --world data/stonebridge.yaml --arm baseline --n 20 --seed 1

The `rules` and `rules+ledger` arms run entirely offline: no model is called, because
the claim being tested is about the *decision* layer. The `baseline` arm needs
DEEPSEEK_API_KEY and is the only one that costs money.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import engine
import character_validation as validation
import world_data

OUT_DIR = Path(__file__).parent / "results"


def run_rules(pack: dict[str, Any], args: argparse.Namespace) -> list[dict[str, Any]]:
    ledger = None
    if args.arm == "rules+ledger":
        ledger = engine.Ledger(pack["id"], Path(args.ledger_path) if args.ledger_path else None)
        ledger.data = engine._empty()  # each evaluation run starts a clean batch
        if not args.shared_ledger:
            ledger.save()
    return engine.batch_roll(
        pack, args.n, seed=args.seed, level=args.level,
        use_ledger=args.arm == "rules+ledger", ledger=ledger, dedupe=args.dedupe,
    )


def run_baseline(pack: dict[str, Any], args: argparse.Namespace) -> list[dict[str, Any]]:
    import baseline

    prefs = {"goal": args.goal} if args.goal else None
    sheets: list[dict[str, Any]] = []
    for i in range(args.n):
        sheet = baseline.generate(pack, prefs, args.temperature)
        if sheet:
            sheet["seed"] = i
            sheets.append(sheet)
        elif args.verbose:
            print(f"  baseline #{i}: empty response")
    return sheets


def describe_sheets(pack: dict[str, Any], sheets: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Readable cards, for the pair test and for the report's appendix."""
    cards: list[dict[str, str]] = []
    for s in sheets:
        card = {"text": validation.describe(pack, s)}
        if s.get("goal"):
            card["text"] += f"\nGoal: {s['goal']}"
        if s.get("weakness"):
            card["text"] += f"\nWeakness: {s['weakness']}"
        cards.append(card)
    return cards


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate one arm of the study.")
    parser.add_argument("--world", type=Path, required=True)
    parser.add_argument("--arm", choices=["rules", "rules+ledger", "baseline"], default="rules")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--level", type=int, default=world_data.DEFAULT_LEVEL, choices=[1, 2, 3, 4])
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--goal", type=str, default="")
    parser.add_argument("--out", type=Path, help="Where to write the JSON result")
    parser.add_argument("--emit", type=Path, help="Also write the generated cards to this JSON file")
    parser.add_argument("--ledger-path", type=str, default="")
    parser.add_argument("--shared-ledger", action="store_true", help="Keep the on-disk ledger instead of resetting it")
    parser.add_argument("--dedupe", type=float, default=0.75, help="Re-draw sheets above this similarity (0 disables)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    pack = world_data.load_pack(args.world)
    tag = f"{args.arm}_L{args.level}_{args.n}"

    if args.arm == "baseline":
        sheets = run_baseline(pack, args)
    else:
        sheets = run_rules(pack, args)

    result = engine.stats(pack, sheets)
    result.update(
        {
            "arm": args.arm,
            "level": args.level,
            "level_label": world_data.level_label(args.level),
            "seed": args.seed,
            "world": pack["name"],
            "tag": tag,
        }
    )

    print(f"\n=== {tag} ===")
    print(engine.summarise(pack, result))
    if result["illegal"]:
        print(f"  first illegal sheets: {len(result['illegal'])} shown")
        for item in result["illegal"]:
            print(f"    - {item['name']}: {item['issues'][0]}")

    out_path = args.out or OUT_DIR / f"eval_{tag}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\n  wrote {out_path}")

    if args.emit:
        cards = describe_sheets(pack, sheets)
        payload = {"tag": tag, "arm": args.arm, "level": args.level, "cards": cards}
        args.emit.parent.mkdir(parents=True, exist_ok=True)
        args.emit.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  wrote {args.emit}")


if __name__ == "__main__":
    main()


