# -*- coding: utf-8 -*-
"""一次最小请求，把失败原因原样打出来。

    python check_model.py

不走 UI，不碰 Streamlit。只回答一个问题：现在到底能不能调到模型，调不到是为什么。
"""
from __future__ import annotations

import json
import sys

import associations

PROBE_SYSTEM = "Reply with the single word OK and nothing else."
PROBE_USER = "ping"


def main() -> int:
    key = associations.load_api_key("DEEPSEEK_API_KEY")
    print("1. key")
    print(f"   DEEPSEEK_API_KEY: {'set (' + str(len(key)) + ' chars)' if key else 'NOT SET'}")
    if not key:
        print()
        print("   Put it in .env next to associations.py:")
        print("   DEEPSEEK_API_KEY=sk-...")
        return 1

    model = associations.text_model()
    print(f"   model: {model}")

    print("\n2. request")
    text = associations.ask_deepseek(PROBE_SYSTEM, PROBE_USER, 0.0)
    if text:
        print(f"   ok — the model replied: {text[:80]!r}")
    else:
        print(f"   FAILED — {associations.explain()}")
        print()
        print("   Common causes:")
        print("   · wrong model name  → set DEEPSEEK_MODEL=deepseek-chat in .env")
        print("   · key for another provider, or a proxy URL that is not api.deepseek.com")
        print("   · no credit on the account (HTTP 402)")
        return 1

    print("\n3. full pipeline, one beat")
    import worldpack

    pack = worldpack.load_pack("stonebridge")
    sheet = worldpack.make_sheet(
        pack, "dwarf", "fighter", weapon="warhammer",
        traits=["proud", "silent", "cold"], ability_ids=["shieldwall"], level=3,
    )
    import engine

    weakness = engine.derive_weakness(pack, sheet)
    cards = associations.draft_cards(pack, sheet, {"weakness": weakness["line"]}, 0.7)
    print(f"   draft_cards: {len(cards)} card(s)")
    if not cards:
        print(f"   reason: {associations.explain()}")

    character = associations.finalize_character(
        request={"world": {"name": pack["name"]}, "reading": {}, "goal": "survive the winter"},
        choices=cards[0] if cards else {},
        sheet=sheet,
        pack=pack,
        temperature=0.7,
        weakness=weakness,
    )
    if character:
        print(f"   finalize_character: ok — {character.get('name')}")
        arc = character.get("arc", {})
        print(f"   beats: {', '.join(arc.keys())}")
    else:
        print(f"   finalize_character FAILED — {associations.explain()}")
        return 1

    print("\nall good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
