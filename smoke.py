"""End-to-end check that does not need an API key.

    python smoke.py

Verifies everything that can be verified offline: module imports, the YAML pack, all
four constraint levels, sheet construction, single-field reroll isolation (F4), class
respec, mutation, weakness derivation, ledger persistence, the soft register score,
batch similarity, the baseline prompt, and the pair-test card shape. Anything that
would call a model is checked for *shape* only.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import baseline
import engine
import character_builder as builder
import character_editing as editing
import character_validation as validation
import diversity
import world_data
from character_generation import assemble_arc, draft_cards

PACK_PATH = Path(__file__).parent / "data" / "stonebridge.yaml"
checks: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    checks.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  — {detail}" if detail and not ok else ""))


def main() -> int:
    pack = world_data.load_pack(PACK_PATH)
    check("pack loads from YAML", pack["id"] == "stonebridge" and PACK_PATH.suffix == ".yaml")
    check("every class has an archetype name",
          all(c.get("archetype") for c in pack["classes"]))

    # 1 — four levels all produce legal sheets
    for level in (1, 2, 3, 4):
        sheets = [builder.roll(pack, seed=100 + i, level=level) for i in range(30)]
        bad = [s for s in sheets if validation.validate_sheet(pack, s)]
        check(f"L{level}: 30 rolls, all legal", not bad, f"{len(bad)} illegal")

    # 2 — level changes what is reachable
    widths = {}
    for level in (1, 2, 3, 4):
        seen = {(s["race"], s["class"]) for s in (builder.roll(pack, seed=200 + i, level=level) for i in range(60))}
        widths[level] = len(seen)
    check("level narrows the reachable set", widths[1] >= widths[4], str(widths))

    sheet = builder.make_sheet(
        pack, "dwarf", "fighter", weapon="warhammer",
        traits=["proud", "silent", "cold"], ability_ids=["shieldwall"], seed=1, level=3,
    )
    check("make_sheet honours explicit choices",
          sheet["weapon"] == "warhammer"
          and "shieldwall" in [a["id"] for a in sheet["abilities"]]
          and set(sheet["traits"]) <= {"proud", "silent", "cold"})
    check("sheet carries an archetype", sheet["archetype"].startswith("Dwarf "), sheet["archetype"])

    # skeleton leaves temperament to the user; filling keeps what was chosen
    skeleton = builder.roll_skeleton(pack, seed=4)
    check("skeleton leaves traits and abilities empty",
          skeleton["traits"] == [] and skeleton["abilities"] == [])
    check("skeleton still fixes the frame",
          bool(skeleton["race"] and skeleton["class"] and skeleton["weapon"] and skeleton["name"]))

    legal_traits = list(pack["traits_allow"][skeleton["class"]])[:3]
    legal_ability = world_data.class_map(pack)[skeleton["class"]]["abilities"][0]
    user_sheet = builder.make_sheet(
        pack, skeleton["race"], skeleton["class"], weapon=skeleton["weapon"],
        traits=legal_traits, ability_ids=[legal_ability],
        name=skeleton["name"], level=3,
    )
    check("user-chosen traits survive assembly",
          set(legal_traits) <= set(user_sheet["traits"]), str(user_sheet["traits"]))
    check("user-chosen ability survives assembly",
          [a["id"] for a in user_sheet["abilities"]] == [legal_ability])
    check("assembled sheet is legal", not validation.validate_sheet(pack, user_sheet))

    wrong_class_trait = next(t for t in pack["traits"]["pool"] if t not in pack["traits_allow"][skeleton["class"]])
    filtered = builder.make_sheet(
        pack, skeleton["race"], skeleton["class"], weapon=skeleton["weapon"],
        traits=legal_traits[:2] + [wrong_class_trait], level=3,
    )
    check("a trait outside the class is quietly replaced",
          wrong_class_trait not in filtered["traits"] and len(filtered["traits"]) == pack["traits"]["pick"],
          str(filtered["traits"]))

    illegal = validation.validate_sheet(pack, {"race": "dwarf", "class": "ranger", "weapon": "dagger",
                                             "traits": ["proud"], "abilities": []})
    check("forbidden pair rejected", bool(illegal))

    # 3 — F4: a reroll touches its own field and nothing else
    for field in editing.REROLLABLE:
        after = editing.reroll_field(pack, sheet, field, seed=5)
        changed = {k for k in sheet if sheet[k] != after[k]}
        allowed = {field} | ({"archetype"} if field == "race" else set())
        check(f"reroll '{field}' changes only itself", changed <= allowed, str(changed))
        check(f"reroll '{field}' stays legal", not validation.validate_sheet(pack, after))

    try:
        editing.reroll_field(pack, sheet, "class")
        check("class reroll is refused", False, "no exception")
    except ValueError:
        check("class reroll is refused", True)

    respec = editing.respec_class(pack, sheet, seed=13)
    check("respec changes class and stays legal",
          respec["class"] != sheet["class"] and not validation.validate_sheet(pack, respec))

    mutant = editing.mutate(pack, sheet, seed=21)
    check("mutate keeps the class", mutant["class"] == sheet["class"], mutant["class"])
    check("mutate is legal", not validation.validate_sheet(pack, mutant))

    # 3b — the user path allows any number of traits and abilities
    many = builder.make_sheet(
        pack, "dwarf", "fighter", weapon="warhammer",
        traits=list(pack["traits_allow"]["fighter"])[:6],
        ability_ids=list(world_data.class_map(pack)["fighter"]["abilities"]),
        enforce_counts=False, level=3,
    )
    check("user path keeps every chosen trait",
          len(many["traits"]) == 6, str(len(many["traits"])))
    check("user path keeps every chosen ability",
          len(many["abilities"]) == len(world_data.class_map(pack)["fighter"]["abilities"]))
    check("user path is legal with any count",
          not validation.validate_sheet(pack, many, exact_counts=False))
    check("sampling path still demands the exact count",
          bool(validation.validate_sheet(pack, many, exact_counts=True)))

    empty = builder.make_sheet(
        pack, "dwarf", "fighter", weapon="warhammer", traits=[], ability_ids=[],
        enforce_counts=False, level=3,
    )
    check("an empty sheet is rejected on the user path",
          bool(validation.validate_sheet(pack, empty, exact_counts=False)))

    # 4 — names are enumerated, not invented
    names = world_data.name_candidates(pack, 6, seed=3)
    check("six distinct name candidates", len(names) == 6 == len(set(names)))
    surnames = set(pack["phonology"]["surnames"])
    check("candidates use the pack's surnames",
          all(n.split()[-1] in surnames for n in names))

    # 5 — weakness is derived
    weakness = engine.derive_weakness(pack, sheet)
    ability_names = {pack["abilities"][a["id"]]["name"] for a in sheet["abilities"]}
    check("weakness comes from an ability", weakness["ability"] in ability_names)
    check("weakness line is a sentence", len(weakness["line"].split()) > 4, weakness["line"])

    # 6 — soft constraint separates register from drift
    in_world = diversity.register_score(pack, "The sword is rented. The man is not. Nobody signs contracts here.")
    drift = diversity.register_score(
        pack, "By the power of the ancient crystals, the wizard unleashed a mighty and glorious beam "
              "of shimmering light across the wondrous kingdom of the elves.")
    check("register prefers the world's voice", in_world > drift + 0.2, f"{in_world:.2f} vs {drift:.2f}")

    # 7 — batch similarity is a working metric
    same = diversity.text_similarity("Dwarf Fighter with warhammer", "Dwarf Fighter with warhammer")
    diff = diversity.text_similarity("Dwarf Fighter with warhammer", "Elf Wizard with staff")
    check("identical text scores 1.0", abs(same - 1.0) < 1e-6, str(same))
    check("different text scores low", diff < 0.3, str(diff))

    # 8 — ledger round-trips
    tmp = Path(tempfile.gettempdir()) / "cc_ledger_smoke.json"
    if tmp.exists():
        tmp.unlink()
    ledger = engine.Ledger(pack["id"], tmp)
    for i in range(5):
        ledger.bump(builder.roll(pack, seed=300 + i))
    check("ledger persists", engine.Ledger(pack["id"], tmp).total() == 5)

    # 9 — batch statistics
    batch = engine.batch_roll(pack, 100, seed=7, level=3, use_ledger=True, ledger=ledger, dedupe=0.75)
    result = engine.stats(pack, batch)
    check("100-sheet batch is legal", result["legality"] == 1.0)
    check("batch is not repeating", result["top_signature_share"] < 0.15,
          f"{result['top_signature_share']:.1%}")

    texts = [diversity.sheet_text(pack, s) for s in batch]
    i, j, sim = diversity.most_similar(texts)
    check("no near-duplicate pair in the batch", sim < 0.75, f"{sim:.2f} at {i},{j}")
    print()
    print(engine.summarise(pack, result))
    print(f"  closest pair          {sim:.2f}")

    # 9b — the three-beat structure is enforced, not suggested
    full = assemble_arc({"before": "was a smith", "turn": "the forge burned", "now": "keeps the nails"})
    check("a complete arc assembles", full is not None and len(full[0]) == 3)
    check("the backstory is the three beats joined",
          full is not None and full[1] == "was a smith the forge burned keeps the nails")
    for missing in ("before", "turn", "now"):
        partial = {k: "x" for k in ("before", "turn", "now") if k != missing}
        check(f"an arc missing '{missing}' is rejected", assemble_arc(partial) is None)
    check("an arc that is not an object is rejected", assemble_arc("nope") is None)
    probe = draft_cards(pack, sheet)
    check("draft_cards returns a list and never raises",
          isinstance(probe, list), type(probe).__name__)

    # 10 — baseline prompt shape
    system, _ = baseline.build_prompt(pack, {"goal": "a disgraced knight"})
    check("baseline prompt names the world", pack["name"] in system)
    check("baseline prompt omits the forbidden list", "NOT ALLOWED" not in system)
    normalised = baseline.normalise(pack, {
        "name": "Test", "race": "Dwarf", "class": "Ranger", "weapon": "Shortsword",
        "traits": ["proud", "silent", "warsong"], "abilities": [{"name": "Battle Cry", "cost": "x"}],
    })
    check("baseline maps names to ids", normalised["race"] == "dwarf")
    check("baseline sheets are caught by the rules", bool(validation.validate_sheet(pack, normalised)))

    # 11 — pair cards
    cards = [{"text": validation.describe(pack, s)} for s in batch[:8]]
    check("pair cards render", all("Race:" in c["text"] for c in cards))

    failed = [c for c in checks if not c[1]]
    print()
    print(f"{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
