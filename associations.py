from __future__ import annotations

import json
import os
import base64
import re
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODEL = "deepseek-v4-pro"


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


def ask_deepseek(system_prompt: str, user_prompt: str, temperature: float = 0.7) -> str:
    payload = {
        "model": MODEL,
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
        headers={"Authorization": f"Bearer {load_api_key('DEEPSEEK_API_KEY')}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, json.JSONDecodeError):
        return ""

    try:
        choice = result["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if not isinstance(content, str) or not content.strip():
        return ""
    return content.strip()


def generate_supporting_traits(request: dict[str, Any], temperature: float) -> dict[str, list[str]]:
    text = ask_deepseek(
        "Create four short choice questions based on the user's character idea. "
        "Return exactly four sections in this format, with one option on each line and no extra prose:\n"
        "STYLE\n- option\n- option\n- option\nSETTING\n- option\n- option\n- option\nMOOD\n- option\n- option\n- option\nVISUAL DETAIL\n- option\n- option\n- option. "
        "Do not use pipes, commas, or semicolons to separate options. "
        "Use concise English options. Keep the user's requested concept central. If the character may be a school-age student, do not offer sexualized choices; offer options such as cute, confident, elegant, mysterious, or heroic instead.",
        json.dumps(request, ensure_ascii=False),
        temperature,
    )
    choices: dict[str, list[str]] = {}
    current = None
    expected = {"style", "setting", "mood", "visual_detail"}
    for line in text.splitlines():
        cleaned = line.strip().strip("#*: `")
        key = re.sub(r"\s+", "_", cleaned.lower())
        if key in expected:
            current = key
            choices.setdefault(key, [])
            continue
        if current:
            option = re.sub(r"^\s*(?:\d+[.)]\s*)?[-*•]?\s*", "", line).strip(" -*•`.")
            if option:
                choices[current].append(option)

    if set(choices) != expected:
        return {}
    if any(len(options) < 2 for options in choices.values()):
        return {}
    return choices


def finalize_character(request: dict[str, Any], choices: dict[str, str], temperature: float) -> dict[str, Any]:
    prompt = """Create the final character specification as valid JSON only. The user's original form input is primary. Respect the user's selections and use them to complete personality, traits, abilities, skills, goal, weakness, appearance, and a concise but meaningful backstory. The backstory should fit the supplied world and explain the character's motivations. Do not contradict the user's requested character concept. For any school or student character, keep the character non-sexualized and age-appropriate.
Return an object with these fields: name (string), role (string), age (string), appearance (string), personality (array of strings), traits (array of strings), abilities (array of strings), skills (array of strings), goal (string), weakness (string), backstory (string)."""
    text = ask_deepseek(prompt, json.dumps({"user_input": request, "user_choices": choices}, ensure_ascii=False), temperature)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        character = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}

    required = ("name", "role", "age", "appearance", "personality", "traits", "abilities", "skills", "goal", "weakness", "backstory")
    if not isinstance(character, dict) or any(field not in character for field in required):
        return {}
    character["source_request"] = request
    character["user_choices"] = choices
    character["generation_settings"] = {"model": MODEL, "temperature": temperature}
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
        "model": "gpt-image-2.6-sunburst",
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
