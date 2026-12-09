from __future__ import annotations

import json
import os
import base64
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import worldpack

DEFAULT_TEXT_MODEL = "deepseek-v4-pro"
DEFAULT_IMAGE_MODEL = "gpt-image-2.6-sunburst"


def text_model() -> str:
    load_api_key()  # make sure .env has been read before we ask
    return os.getenv("DEEPSEEK_MODEL", DEFAULT_TEXT_MODEL)


def image_model() -> str:
    load_api_key()
    return os.getenv("OPENAI_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)


def load_api_key(name: str = "DEEPSEEK_API_KEY") -> str:
    api_key = os.getenv(name)
    if api_key:
        return api_key

    try:
        import streamlit as st

        api_key = st.secrets.get(name, "")
        if api_key:
            return str(api_key)
    except Exception:
        pass

    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    return os.getenv(name, "")


LAST_ERROR = ""


def explain() -> str:
    """Why the last model call produced nothing. Empty when it worked."""
    return LAST_ERROR


def ask_deepseek(system_prompt: str, user_prompt: str, temperature: float = 0.7) -> str:
    global LAST_ERROR
    LAST_ERROR = ""

    api_key = load_api_key("DEEPSEEK_API_KEY")
    if not api_key:
        LAST_ERROR = (
            "DEEPSEEK_API_KEY is empty. Checked, in this order: the environment, "
            "Streamlit secrets, and a .env file next to associations.py."
        )
        return ""

    model = text_model()
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "thinking": {"type": "disabled"},
        "temperature": temperature,
        "max_tokens": 10000,
    }
    request = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as error:
        detail = ""
        try:
            detail = error.read().decode("utf-8", "replace")[:500]
        except Exception:  # noqa: BLE001
            pass
        LAST_ERROR = f"HTTP {error.code} from api.deepseek.com (model='{model}'). {detail}".strip()
        return ""
    except URLError as error:
        LAST_ERROR = f"Could not reach api.deepseek.com: {error.reason}"
        return ""
    except Exception as error:  # noqa: BLE001
        LAST_ERROR = f"Request failed: {type(error).__name__}: {error}"
        return ""

    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        LAST_ERROR = f"Response was not JSON: {raw[:300]}"
        return ""

    if isinstance(result, dict) and result.get("error"):
        LAST_ERROR = f"API error: {json.dumps(result['error'])[:400]}"
        return ""

    try:
        content = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        LAST_ERROR = f"Unexpected response shape: {raw[:300]}"
        return ""
    if not isinstance(content, str) or not content.strip():
        LAST_ERROR = "The model returned an empty message."
        return ""
    return content.strip()


def draft_cards(
    pack: dict[str, Any],
    sheet: dict[str, Any],
    brief: dict[str, Any] | None = None,
    temperature: float = 0.7,
    count: int = 3,
) -> list[dict[str, str]]:
    """Turn one finished sheet into three different readings, so the user has something to choose.

    The character is already settled — the user chose every field. What is still open is
    which part of them the story leans on. Each card picks a different anchor and writes
    a line that promises it.
    """
    payload = {
        "world": {"name": pack["name"], "premise": pack["premise"]},
        "voice_samples": pack.get("voice_samples", []),
        "character_sheet": worldpack.describe(pack, sheet),
        "user_brief": brief or {},
    }
    system_prompt = (
        "A character is already fully decided. Its name, race, class, weapon, traits and "
        "abilities are final — do not change, add or replace any of them.\n\n"
        + worldpack.constraints_text(pack, sheet)
        + "\n\nYour task: give three different *readings* of this same person. Each reading "
        "anchors on a different element of the sheet — for instance one on an ability's cost, "
        "one on a trait that cuts against the class, one on the weapon or the race. Each is a "
        "direction the story could take, not a different character.\n\n"
        "The three must be genuinely different in emphasis. If two of them could be swapped "
        "without changing anything, rewrite one.\n\n"
        "For each, return:\n"
        "  title — three or four words, no name, no colon\n"
        "  anchor — the single sheet element it leans on (quote it)\n"
        "  hook — one sentence in the world's voice, under 20 words, concrete\n\n"
        'Return JSON only: [{"title":"","anchor":"","hook":""}, ... ] with exactly '
        + str(count) + " objects."
    )
    body = json.dumps(payload, ensure_ascii=False)
    # A structured reply occasionally comes back malformed. One retry at a lower
    # temperature is cheaper than making the user press the button again.
    for attempt, temp in enumerate((temperature, max(0.0, temperature - 0.3)), start=1):
        text = ask_deepseek(system_prompt, body, temp)
        if not text:
            continue
        start, end = text.find("["), text.rfind("]")
        if start < 0 or end < start:
            global LAST_ERROR
            LAST_ERROR = f"No JSON array in the reply: {text[:200]}"
            continue
        try:
            raw = json.loads(text[start : end + 1])
        except json.JSONDecodeError as error:
            LAST_ERROR = f"Reply was not valid JSON ({error})."
            continue
        if not isinstance(raw, list):
            continue
        out = []
        for item in raw[:count]:
            if not isinstance(item, dict):
                continue
            out.append({
                "title": str(item.get("title", "")).strip()[:60],
                "anchor": str(item.get("anchor", "")).strip()[:80],
                "hook": str(item.get("hook", "")).strip()[:220],
            })
        if out:
            return out
    return []


def name_and_hook(
    pack: dict[str, Any],
    sheets: list[dict[str, Any]],
    temperature: float = 0.7,
) -> list[dict[str, str]]:
    """Give each dealt card its name and its hook.

    The sheet is already decided by the rule engine. What the model does here is the
    part that is actually a choice of taste: which of the phonologically legal names
    belongs to this character, and the one line that makes a reader pick this card
    rather than the other two.
    """
    if not sheets:
        return []

    candidate_sets = [
        worldpack.name_candidates(pack, 5, seed=(index + 1) * 7919)
        for index in range(len(sheets))
    ]
    payload = {
        "world": {"name": pack["name"], "premise": pack["premise"]},
        "voice_samples": pack.get("voice_samples", []),
        "cards": [
            {
                "index": index + 1,
                "sheet": worldpack.describe(pack, sheet),
                "name_candidates": candidate_sets[index],
            }
            for index, sheet in enumerate(sheets)
        ],
    }
    system_prompt = (
        "Three characters have already been decided by a rule engine. Their race, class, "
        "weapon, traits and abilities are final and must not be changed.\n\n"
        "Your job is two things per card:\n"
        "1. Pick the name that belongs to this character. Choose exactly one from that "
        "card's name_candidates and copy it verbatim. Do not invent a name, do not merge "
        "two candidates, do not add a title.\n"
        "2. Write one hook: a single sentence, in the world's voice, that makes someone "
        "want to pick this card over the other two. Concrete, not a summary. No adjectives "
        "piled up. Under 20 words. It must follow from the sheet — the ability cost, the "
        "traits, the class — not from a generic mood.\n\n"
        "The tone reference lines below show the register; do not copy them.\n"
        + "\n".join(f"  {line}" for line in pack.get("voice_samples", []))
        + "\n\nReturn JSON only, an array of exactly three objects:\n"
        '[{"index": 1, "name": "...", "hook": "..."}, {"index": 2, ...}, {"index": 3, ...}]'
    )
    text = ask_deepseek(system_prompt, json.dumps(payload, ensure_ascii=False), temperature)
    if not text:
        return []

    start, end = text.find("["), text.rfind("]")
    if start < 0 or end < start:
        return []
    try:
        raw = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(raw, list):
        return []

    out: list[dict[str, str]] = []
    for index, item in enumerate(raw[: len(sheets)]):
        if not isinstance(item, dict):
            out.append({})
            continue
        chosen = str(item.get("name", "")).strip()
        if chosen not in candidate_sets[index]:
            chosen = candidate_sets[index][0]
        out.append({
            "name": chosen,
            "hook": str(item.get("hook", "")).strip()[:160],
        })
    while len(out) < len(sheets):
        out.append({})
    return out


def generate_supporting_traits(
    request: dict[str, Any],
    sheet: dict[str, Any],
    pack: dict[str, Any],
    temperature: float,
) -> dict[str, list[str]]:
    """Four direction choices. They shape the writing, never the character's identity.

    Naming happens earlier, when the cards are dealt; this step does not touch it.
    """
    system_prompt = (
        "A rule engine has already decided who this character is. The sheet below is fixed and "
        "cannot be changed, widened, or added to.\n\n"
        + worldpack.constraints_text(pack, sheet)
        + "\n\nYour task is narrower: propose four *direction* choices that will shape how the "
        "character is written, not what the character is. Every option must be compatible with the "
        "sheet above and with the world's tone.\n\n"
        "Return exactly four sections, one option per line, no extra prose:\n"
        "STYLE\\n- option\\n- option\\n- option\\n"
        "SETTING\\n- option\\n- option\\n- option\\n"
        "MOOD\\n- option\\n- option\\n- option\\n"
        "VISUAL DETAIL\\n- option\\n- option\\n- option\\n\n"
        "No pipes, commas or semicolons between options. Concise English. Concrete, and specific "
        "to this character."
    )
    text = ask_deepseek(
        system_prompt,
        json.dumps(
            {"user_brief": request, "character_sheet": worldpack.describe(pack, sheet)},
            ensure_ascii=False,
        ),
        temperature,
    )

    choices: dict[str, list[str]] = {}
    current = None
    expected = {"style", "setting", "mood", "visual_detail"}
    for line in text.splitlines():
        cleaned = line.strip().strip("#*: ")
        key = re.sub(r"\s+", "_", cleaned.lower())
        if key in expected:
            current = key
            choices.setdefault(key, [])
            continue
        if current:
            option = re.sub(r"^\s*(?:\d+[.)]\s*)?[-*•]?\s*", "", line).strip(" -*•.")
            if option:
                choices[current].append(option)

    if set(choices) != expected:
        return {}
    if any(len(options) < 2 for options in choices.values()):
        return {}
    return choices


BEATS = ("before", "turn", "now")


def assemble_arc(arc: Any) -> tuple[dict[str, str], str] | None:
    """Validate the three beats and join them. Returns None if any beat is missing.

    Kept separate from the model call so the structure can be tested without a key.
    """
    if not isinstance(arc, dict):
        return None
    beats: dict[str, str] = {}
    for beat in BEATS:
        value = str(arc.get(beat, "")).strip()
        if value:
            beats[beat] = value
    if len(beats) < len(BEATS):
        return None
    return beats, " ".join(beats[b] for b in BEATS)


def finalize_character(
    request: dict[str, Any],
    choices: dict[str, str],
    sheet: dict[str, Any],
    pack: dict[str, Any],
    temperature: float,
    feedback: list[str] | None = None,
    weakness: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Write the prose around a sheet that is already decided and already legal."""
    system_prompt = (
        "Write a character description as valid JSON only.\n\n"
        + worldpack.constraints_text(pack, sheet)
    )
    if weakness:
        system_prompt += (
            "\n\nThe weakness is already decided and is not yours to choose:\n"
            f"  {weakness['line']}\n"
            f"  (derived from the ability \"{weakness['ability']}\", cost: {weakness['cost']})\n"
            "Write the backstory so that this reads as a consequence of who they are, not as a\n"
            "trait bolted on at the end. Do not invent a different weakness."
        )
    system_prompt += (
        "\n\nEverything in the sheet above is final. Write the name, age, appearance, personality, "
        "goal, weakness and backstory so that they explain and dramatise the sheet — never contradict "
        "or extend it.\n\n"
        "Build the backstory as three beats, in this order:\n"
        "  before — who they were, and the thing they were already carrying\n"
        "  turn   — the event that made the ability and its cost unavoidable\n"
        "  now    — where that leaves them the day the story starts\n"
        "Each beat should be anchored to a different field of the sheet: before to a trait, "
        "turn to the ability and its cost, now to the goal or the archetype. Do not let one beat "
        "repeat another. Between 70 and 140 words per beat.\n\n"
        "Return an object with exactly these fields: name (string), race (string), class (string), "
        "role (string), age (string), appearance (string), personality (array of strings), "
        "traits (array of strings), abilities (array of strings), weapon (string), goal (string), "
        "weakness (string), arc (object with exactly before, turn, now — each a string). "
        "Do not return backstory; it is assembled from the three beats."
    )
    payload: dict[str, Any] = {
        "user_brief": request,
        "user_choices": choices,
        "character_sheet": worldpack.describe(pack, sheet),
    }
    if feedback:
        payload["previous_attempt_rejected_because"] = feedback

    text = ask_deepseek(system_prompt, json.dumps(payload, ensure_ascii=False), temperature)
    if not text:
        return {}
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        global LAST_ERROR
        LAST_ERROR = f"No JSON object in the reply: {text[:300]}"
        return {}
    try:
        character = json.loads(text[start : end + 1])
    except json.JSONDecodeError as error:
        LAST_ERROR = f"Reply was not valid JSON: {error}"
        return {}

    required = (
        "name", "role", "age", "appearance", "personality",
        "traits", "abilities", "goal", "weakness", "arc",
    )
    if not isinstance(character, dict):
        LAST_ERROR = "Reply was valid JSON but not an object."
        return {}
    missing = [f for f in required if f not in character]
    if missing:
        LAST_ERROR = f"Reply is missing fields: {', '.join(missing)}"
        return {}

    # three-beat structure: keep the beats, and assemble the prose from them
    assembled = assemble_arc(character.get("arc"))
    if assembled is None:
        LAST_ERROR = "The reply did not contain a complete arc (before / turn / now)."
        return {}
    character["arc"], character["backstory"] = assembled

    # The sheet wins. Whatever the model wrote for the mechanical fields is replaced,
    # so a drifted answer can never leak an illegal race, class, trait or ability.
    rmap = {r["id"]: r["name"] for r in pack["races"]}
    cmap = {c["id"]: c["name"] for c in pack["classes"]}
    character["race"] = rmap[sheet["race"]]
    character["class"] = cmap[sheet["class"]]
    character["weapon"] = pack["weapons"][sheet["weapon"]]
    character["traits"] = list(sheet["traits"])
    character["abilities"] = [pack["abilities"][a["id"]]["name"] for a in sheet["abilities"]]
    character["ability_costs"] = [a["cost"] for a in sheet["abilities"]]
    character["source_request"] = request
    character["user_choices"] = choices
    character["generation_settings"] = {"model": text_model(), "temperature": temperature}
    return character


def generate_image_prompt(character: dict[str, Any], temperature: float) -> str:
    return ask_deepseek(
        "Write a detailed English text-to-image prompt for a four-panel visual story, not a single character portrait. "
        "The result should be one image arranged as a clear 2-by-2 comic or storyboard page, with four distinct sequential scenes. "
        "Show the story's beginning, a meaningful interaction or event, a moment that reveals the character's motivation or backstory, and a warm or satisfying ending. "
        "For example, a school-uniform character's happy day could move from arriving at school, to enjoying class with friends, to a meaningful small event, to leaving at sunset. Adapt the scenes to this character's actual backstory instead of copying the example. "
        "Keep the same character, face, age, clothing, and visual details consistent in all four panels. "
        "The original user input and their selected options are the highest priority. Preserve them and use the finalized character JSON for additional detail. "
        "Tell the backstory through actions, settings, expressions, and meaningful objects; do not print the story as text, captions, or speech bubbles. "
        "Do not contradict the source request. Keep student characters non-sexualized and age-appropriate. Return only the English prompt.",
        json.dumps(character, ensure_ascii=False),
        temperature,
    )


def generate_image(prompt: str) -> tuple[bytes, str]:
    payload = {
        "model": image_model(),
        "prompt": prompt,
        "size": "1024x1024",
        "quality": "low",
    }
    request = Request(
        "https://api.openai.com/v1/images/generations",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {load_api_key('OPENAI_API_KEY')}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError):
        return b"", "image/png"

    try:
        image_data = base64.b64decode(result["data"][0]["b64_json"])
    except (KeyError, IndexError, TypeError, ValueError):
        return b"", "image/png"
    return image_data, "image/png"
