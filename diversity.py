"""Measure world register and similarity between character sheets."""

from __future__ import annotations

import re
from typing import Any

_STOP = set("a an the and or but of in on at to for from with by as is are was were be been it its this that these "
            "those he she they them his her their you your i we our not no".split())


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z']+", text.lower())
    return {w for w in words if w not in _STOP and len(w) > 2}


def register_score(pack: dict[str, Any], text: str) -> float:
    # This is a soft score based on the pack's own voice samples and tone words.
    if not text.strip():
        return 0.0
    target = set()
    for sample in pack.get("voice_samples", []):
        target |= _tokens(sample)
    for tone in pack.get("tone", []):
        target |= _tokens(tone)
    if not target:
        return 0.5

    seen = _tokens(text)
    overlap = len(seen & target) / len(target)

    # Very long or very short drafts receive a small penalty.
    words = len(text.split())
    length_penalty = 0.0
    if words > 160:
        length_penalty = min(0.3, (words - 160) / 400)
    elif words < 25:
        length_penalty = 0.15

    return max(0.0, min(1.0, overlap * 3.2 - length_penalty))


def _shingles(text: str, k: int = 4) -> set[str]:
    clean = re.sub(r"\s+", " ", text.lower())
    return {clean[i:i + k] for i in range(max(0, len(clean) - k + 1))}


def text_similarity(a: str, b: str) -> float:
    # Compare overlapping character chunks without requiring an embedding model.
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def sheet_text(pack: dict[str, Any], sheet: dict[str, Any]) -> str:
    # Exclude fixed world details so similarity reflects only choices that can vary.
    traits = " ".join(sheet.get("traits", []))
    abilities = " ".join(f"{a['id']} {a['cost']}" for a in sheet.get("abilities", []))
    return f"{sheet.get('race')} {sheet.get('class')} {sheet.get('weapon')} {traits} {abilities}"


def most_similar(texts: list[str]) -> tuple[int, int, float]:
    # Return the indexes of the most similar pair and their similarity score.
    best = (-1, -1, 0.0)
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            score = text_similarity(texts[i], texts[j])
            if score > best[2]:
                best = (i, j, score)
    return best
