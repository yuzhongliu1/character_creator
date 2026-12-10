"""Derived weaknesses, the diversity ledger, and batch statistics.

The weakness is not chosen by the model and not sampled from a list. It is read off the
price the character already pays for their ability. This module owns that derivation
and the bookkeeping that keeps a batch from repeating itself.
"""

from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

import character_builder as builder
import character_validation as validation
import diversity
import world_data

LEDGER_PATH = Path(__file__).parent / "output" / "ledger.json"

# The shape of the sentence is fixed; only the wording rotates, so the weakness never
# drifts away from the cost it comes from.
_WEAKNESS_FORMS = (
    "Pays for {ability} with {cost}.",
    "{ability} — and the price is {cost}, which cannot be put down.",
    "The cost of {ability} is {cost}. It is paid every time.",
)


def derive_weakness(pack: dict[str, Any], sheet: dict[str, Any], pick: int = 0) -> dict[str, str]:
    """Turn one ability cost into the character's weakness."""
    if not sheet.get("abilities"):
        raise ValueError("A sheet needs at least one ability to derive a weakness from.")
    chosen = sheet["abilities"][pick % len(sheet["abilities"])]
    entry = pack["abilities"][chosen["id"]]
    rng = random.Random(f"{sheet.get('name', '')}:{chosen['id']}")
    line = rng.choice(_WEAKNESS_FORMS).format(ability=entry["name"], cost=chosen["cost"])
    return {
        "ability": entry["name"],
        "cost": chosen["cost"],
        "line": line,
        "source": chosen["id"],
    }


def weakness_prompt_block(pack: dict[str, Any], weakness: dict[str, str]) -> str:
    return (
        "The weakness is already decided and is not yours to choose:\n"
        f"  {weakness['line']}\n"
        f"  (derived from the ability \"{weakness['ability']}\", cost: {weakness['cost']})\n"
        "Write the backstory so that this reads as a consequence of who they are, not as a\n"
        "trait bolted on at the end. Do not invent a different weakness."
    )


# ───────────────────────────── ledger ─────────────────────────────

def _empty() -> dict[str, Counter]:
    return {"race": Counter(), "class": Counter(), "ability": Counter(), "trait": Counter()}


class Ledger:
    """Counts of what has already been generated, persisted across sessions."""

    def __init__(self, pack_id: str, path: Path | None = None) -> None:
        self.pack_id = pack_id
        self.path = path or LEDGER_PATH
        self.data = _empty()
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        bucket = raw.get(self.pack_id, {})
        for key in self.data:
            self.data[key] = Counter({k: int(v) for k, v in bucket.get(key, {}).items()})

    def save(self) -> None:
        raw: dict[str, Any] = {}
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raw = {}
        raw[self.pack_id] = {key: dict(counter) for key, counter in self.data.items()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def bump(self, sheet: dict[str, Any]) -> None:
        self.data["race"][sheet["race"]] += 1
        self.data["class"][sheet["class"]] += 1
        for ability in sheet["abilities"]:
            self.data["ability"][ability["id"]] += 1
        for trait in sheet["traits"]:
            self.data["trait"][trait] += 1
        self.save()

    def counts(self) -> dict[str, Counter]:
        return self.data

    def total(self) -> int:
        return sum(self.data["class"].values())


# ───────────────────────────── batches ─────────────────────────────

def batch_roll(
    pack: dict[str, Any],
    n: int,
    seed: int | None = None,
    level: int = world_data.DEFAULT_LEVEL,
    use_ledger: bool = False,
    ledger: Ledger | None = None,
    dedupe: float = 0.0,
    retries: int = 8,
) -> list[dict[str, Any]]:
    """Sample a batch, optionally re-drawing any sheet that lands too close to one already in it.

    dedupe is the similarity ceiling: 0 disables it. This is the batch de-duplication
    the proposal promises, done locally with shingle overlap instead of embeddings.
    """
    # Sequential seeds produce correlated first draws; derive independent ones instead.
    base = random.Random(seed)
    live = ledger.counts() if (use_ledger and ledger) else None
    sheets: list[dict[str, Any]] = []
    texts: list[str] = []
    attempts = 0
    budget = max(n * (retries + 1), n)

    while len(sheets) < n and attempts < budget:
        attempts += 1
        candidate = builder.roll(pack, seed=base.randrange(1, 10**9), ledger=live, level=level)
        text = diversity.sheet_text(pack, candidate)
        if dedupe > 0 and texts:
            tries = 0
            while tries < retries and max(diversity.text_similarity(text, t) for t in texts) > dedupe:
                candidate = builder.roll(pack, seed=base.randrange(1, 10**9), ledger=live, level=level)
                text = diversity.sheet_text(pack, candidate)
                tries += 1
        sheets.append(candidate)
        texts.append(text)
        if use_ledger and ledger:
            ledger.bump(candidate)
    return sheets


def signature(sheet: dict[str, Any]) -> tuple:
    return (
        sheet["race"],
        sheet["class"],
        sheet["weapon"],
        tuple(sheet["traits"]),
        tuple(sorted((a["id"], a["cost"]) for a in sheet["abilities"])),
    )


def stats(pack: dict[str, Any], sheets: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything the report needs to say about one batch."""
    total = len(sheets) or 1
    sigs = Counter(signature(s) for s in sheets)
    top_sig, top_n = sigs.most_common(1)[0] if sigs else ("", 0)
    classes = Counter(s["class"] for s in sheets)
    pairs = Counter((s["race"], s["class"]) for s in sheets)
    traits = Counter(t for s in sheets for t in s["traits"])
    abilities = Counter(a["id"] for s in sheets for a in s["abilities"])

    illegal = []
    for s in sheets:
        issues = validation.validate_sheet(pack, s)
        if issues:
            illegal.append({"name": s.get("name"), "issues": issues})

    texts = [diversity.sheet_text(pack, s) for s in sheets]
    pair = diversity.most_similar(texts) if len(texts) > 1 else (-1, -1, 0.0)

    valid_pairs = len({(r["id"], c["id"]) for r in pack["races"] for c in pack["classes"]}) - len(
        world_data.blocked_pairs(pack)
    )
    return {
        "count": len(sheets),
        "unique_signatures": len(sigs),
        "top_signature_share": top_n / total,
        "top_signature_count": top_n,
        "top_class": classes.most_common(1)[0] if classes else ("", 0),
        "top_class_share": (classes.most_common(1)[0][1] / total) if classes else 0.0,
        "class_coverage": len(classes),
        "race_class_coverage": len(pairs),
        "race_class_space": valid_pairs,
        "top_trait": traits.most_common(1)[0] if traits else ("", 0),
        "top_ability": abilities.most_common(1)[0] if abilities else ("", 0),
        "max_pair_similarity": pair[2],
        "legality": 1.0 - len(illegal) / total,
        "illegal": illegal[:5],
    }


def summarise(pack: dict[str, Any], result: dict[str, Any]) -> str:
    rmap = {r["id"]: r["name"] for r in pack["races"]}
    cmap = {c["id"]: c["name"] for c in pack["classes"]}
    top_class = result["top_class"]
    return "\n".join(
        [
            f"  characters            {result['count']}",
            f"  unique signatures     {result['unique_signatures']} / {result['count']}",
            f"  top signature share   {result['top_signature_share']:.1%}",
            f"  top class             {cmap.get(top_class[0], '-')} {top_class[1]} ({result['top_class_share']:.0%})",
            f"  class coverage        {result['class_coverage']} / {len(pack['classes'])}",
            f"  race/class coverage   {result['race_class_coverage']} / {result['race_class_space']}",
            f"  top trait             {result['top_trait'][0] or '-'} {result['top_trait'][1]}",
            f"  top ability           {result['top_ability'][0] or '-'} {result['top_ability'][1]}",
            f"  closest pair          {result['max_pair_similarity']:.2f}",
            f"  legality              {result['legality']:.0%}",
        ]
    )
