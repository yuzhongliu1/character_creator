"""Pair test: are two generated characters the same person?

The point of the diversity ledger is that a reader should not be able to name two
characters from the same batch as "basically the same person". This page asks exactly
that, and records the answer.

    streamlit run app.py      → the pair test appears in the sidebar

Cards come from any file written by:
    python evaluate.py --world data/stonebridge.json --arm rules+ledger --n 8 --emit results/pair_C.json
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

PROJECT_DIR = Path(__file__).parent.parent
OUT_DIR = PROJECT_DIR / "results"
RESULTS = OUT_DIR / "pair_results.jsonl"


def card_files() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(OUT_DIR.glob("pair_*.json"))


st.set_page_config(page_title="Pair test", page_icon="🔍", layout="wide")
st.title("Pair test")
st.caption(
    "Eight characters from one batch. Look at all eight, then pick the two that read as "
    "the same person. If none do, say so — that is a valid and useful answer."
)

files = card_files()
if not files:
    st.warning(
        "No card sets found. Generate one first:\n\n"
        "`python evaluate.py --world data/stonebridge.json --arm rules+ledger --n 8 --emit results/pair_C.json`"
    )
    st.stop()

choice = st.selectbox("Card set", files, format_func=lambda p: p.stem)
payload = json.loads(choice.read_text(encoding="utf-8"))
cards = payload.get("cards", [])

st.caption(f"{len(cards)} cards · arm `{payload.get('arm')}` · level L{payload.get('level')}")

columns = st.columns(2)
for index, card in enumerate(cards, start=1):
    target = columns[(index - 1) % 2]
    with target:
        st.markdown(f"**{index}.**")
        st.code(card["text"], language="text")

st.divider()

with st.form("pair_form"):
    left, right = st.columns(2)
    options = list(range(1, len(cards) + 1))
    a = left.selectbox("First of the pair", options)
    b = right.selectbox("Second of the pair", options + [0], format_func=lambda v: "none — all eight are distinct" if v == 0 else str(v))
    same = st.radio("How close are they?", ["same person, different name", "close but distinguishable", "clearly different"], horizontal=True)
    note = st.text_input("Why (optional)")
    submitted = st.form_submit_button("Record this answer", type="primary")

if submitted:
    if b != 0 and a == b:
        st.error("Pick two different cards, or choose 'none'.")
    else:
        record = {
            "set": choice.stem,
            "arm": payload.get("arm"),
            "level": payload.get("level"),
            "a": a,
            "b": b if b != 0 else None,
            "closeness": same,
            "note": note.strip(),
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        with RESULTS.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        st.success(f"Recorded. {RESULTS.name} now has "
                   f"{sum(1 for _ in RESULTS.open(encoding='utf-8'))} answers.")

if RESULTS.exists():
    rows = [json.loads(line) for line in RESULTS.read_text(encoding="utf-8").splitlines() if line.strip()]
    if rows:
        st.subheader("Answers so far")
        judged = [r for r in rows if r["closeness"] == "same person, different name"]
        st.metric("said 'same person'", f"{len(judged)} / {len(rows)}")
        st.dataframe(rows, use_container_width=True, hide_index=True)

