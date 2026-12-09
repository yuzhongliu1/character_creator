"""API configuration and HTTP calls."""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen


DEFAULT_TEXT_MODEL = "deepseek-v4-pro"
DEFAULT_IMAGE_MODEL = "gpt-image-2.6-sunburst"


def text_model() -> str:
    load_api_key()
    return os.getenv("DEEPSEEK_MODEL", DEFAULT_TEXT_MODEL)


def image_model() -> str:
    load_api_key()
    return os.getenv("OPENAI_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)


def load_api_key(name: str = "DEEPSEEK_API_KEY") -> str:
    # Load local settings first; Streamlit Cloud secrets are the hosted fallback.
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator and key.strip() and not key.strip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
    api_key = os.getenv(name, "")
    if api_key:
        return api_key
    streamlit = sys.modules.get("streamlit")
    return str(streamlit.secrets.get(name, "")) if streamlit else ""


def ask_deepseek(system_prompt: str, user_prompt: str, temperature: float = 0.7) -> str:
    api_key = load_api_key("DEEPSEEK_API_KEY")
    if not api_key:
        return ""

    payload = {
        "model": os.getenv("DEEPSEEK_MODEL", DEFAULT_TEXT_MODEL),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "thinking": {"type": "disabled"},
        "temperature": temperature,
        "max_tokens": 20000,
    }
    request = Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result = json.loads(response.read().decode("utf-8"))
    choices = result.get("choices", [])
    if not choices or not isinstance(choices[0], dict):
        return ""
    content = choices[0].get("message", {}).get("content", "")
    if not isinstance(content, str) or not content.strip():
        return ""
    return content.strip()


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
    with urlopen(request, timeout=180) as response:
        result = json.loads(response.read().decode("utf-8"))
    data = result.get("data", [])
    if not data or not isinstance(data[0], dict):
        return b"", "image/png"
    encoded_image = data[0].get("b64_json", "")
    if not encoded_image:
        return b"", "image/png"
    return base64.b64decode(encoded_image), "image/png"
