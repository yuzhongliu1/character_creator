"""Test function only. Test API. """
from __future__ import annotations

import sys
import api_client
import character_generation
import worldpack
import engine

PROBE_SYSTEM = "Reply with the single word OK and nothing else."


def main() -> int:
    key = api_client.load_api_key("DEEPSEEK_API_KEY")
    print("1. key")
    print(f"   DEEPSEEK_API_KEY: {'set (' + str(len(key)) + ' chars)' if key else 'NOT SET'}")

    model = api_client.text_model()
    print(f"   model: {model}")

    print("\n2. request")
    text = api_client.ask_deepseek(PROBE_SYSTEM, "ping", 0.0)
    if text:
        print(f"   ok — the model replied: {text[:80]!r}")
    else:
        print("   no response returned")

    print("\n3. full pipeline, one beat")


    pack = worldpack.load_pack("stonebridge")
    sheet = worldpack.make_sheet(
        pack, "dwarf", "fighter", weapon="warhammer",
        traits=["proud", "silent", "cold"], ability_ids=["shieldwall"], level=3,
    )
    weakness = engine.derive_weakness(pack, sheet)
    cards = character_generation.draft_cards(pack, sheet, {"weakness": weakness["line"]}, 0.7)
    print(f"   draft_cards: {len(cards)} card(s)")

    character = character_generation.finalize_character(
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
        print("   finalize_character returned no character")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
