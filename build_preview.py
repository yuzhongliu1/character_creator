# -*- coding: utf-8 -*-
"""Render a static preview of the finished system from results/ and data/.

No model calls, no Streamlit. Opens as a single HTML file.
"""
import json
from pathlib import Path

ROOT = Path(__file__).parent
PACK = json.loads((ROOT / "data" / "stonebridge.json").read_text(encoding="utf-8"))
RESULTS = ROOT / "results"


def load(name):
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


evals = {}
for arm, level in [("rules", 1), ("rules", 2), ("rules", 3), ("rules", 4), ("rules+ledger", 3)]:
    key = "rules+ledger_L3_100" if arm != "rules" else f"rules_L{level}_100"
    data = load(f"eval_{key}.json")
    if data:
        evals[(arm, level)] = data

pairs = load("pair_C.json") or {"cards": []}
cards = pairs.get("cards", [])

rmap = {r["id"]: r["name"] for r in PACK["races"]}
cmap = {c["id"]: c["name"] for c in PACK["classes"]}
amap = PACK["abilities"]

rows = []
for (arm, level), d in evals.items():
    label = f"{arm} L{level}" if arm == "rules" else "rules + ledger L3"
    rows.append(
        f"<tr><td>{label}</td><td>{d['unique_signatures']}/{d['count']}</td>"
        f"<td>{d['top_class_share']:.0%}</td>"
        f"<td>{d['race_class_coverage']}/{d['race_class_space']}</td>"
        f"<td>{d['legality']:.0%}</td></tr>"
    )

card_html = []
for i, card in enumerate(cards[:8], 1):
    text = card["text"].replace("&", "&amp;").replace("<", "&lt;")
    body = text.split("\n", 1)[-1] if text.startswith("World:") else text
    card_html.append(
        f'<div class="card"><div class="no">{i:02d}</div><pre>{body}</pre></div>'
    )

blocks = [
    f'<div class="card"><div class="no">{i:02d}</div><pre>{c["text"].split(chr(10),1)[-1]}</pre></div>'
    if c["text"].startswith("World:") else f'<div class="card"><div class="no">{i:02d}</div><pre>{c["text"]}</pre></div>'
    for i, c in enumerate(cards[:8], 1)
]

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Character Creator — preview</title>
<style>
  :root{{--ink:#1a1a18;--muted:#6e6c63;--faint:#9c9a91;--green:#1f3a32;--line:#e2dfd4;--sand:#f7f6f1;--bg:#fbfaf6;--gold:#a97448}}
  *{{box-sizing:border-box}}
  body{{margin:0;padding:52px 40px 90px;background:var(--bg);color:var(--ink);
    font:15px/1.6 "Segoe UI","Microsoft YaHei",system-ui,sans-serif;max-width:1120px;margin:0 auto}}
  .rule{{width:72px;height:4px;background:var(--gold);margin-bottom:20px}}
  .eyebrow{{font-size:11px;letter-spacing:.22em;text-transform:uppercase;color:var(--muted);margin-bottom:10px}}
  h1{{font-size:38px;line-height:1.1;margin:0 0 8px;color:var(--green)}}
  .sub{{color:var(--muted);margin:0 0 28px}}
  h2{{font-size:12px;letter-spacing:.15em;text-transform:uppercase;color:var(--green);
     margin:44px 0 14px;padding-bottom:8px;border-bottom:1px solid var(--line)}}
  h2 span{{color:var(--faint);font-weight:400;letter-spacing:.02em;text-transform:none;font-size:12px;margin-left:10px}}
  .stats{{display:flex;gap:14px;flex-wrap:wrap}}
  .stat{{flex:1;min-width:150px;background:var(--green);color:#fff;padding:16px 18px;border-radius:4px}}
  .stat b{{display:block;font-size:26px;line-height:1.1}}
  .stat span{{font-size:11px;letter-spacing:.1em;text-transform:uppercase;opacity:.72}}
  table{{width:100%;border-collapse:collapse;font-size:13.5px}}
  th{{text-align:left;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:#fff;
     background:var(--green);padding:8px 10px}}
  td{{padding:9px 10px;border-bottom:1px solid var(--line)}}
  tr:nth-child(even) td{{background:#f4f3ee}}
  .grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
  .card{{background:#fff;border:1px solid var(--line);border-radius:4px;padding:14px 16px;position:relative}}
  .no{{font:11px/1 Consolas,monospace;color:var(--gold);letter-spacing:.1em;margin-bottom:8px}}
  pre{{margin:0;font:12.5px/1.55 Consolas,"Microsoft YaHei",monospace;white-space:pre-wrap;color:#33322d}}
  .note{{color:var(--muted);font-size:13px;margin-top:10px}}
  .flow{{display:flex;gap:8px;flex-wrap:wrap;align-items:center;font:12px/1 Consolas,monospace;color:var(--muted)}}
  .flow b{{background:var(--sand);border:1px solid var(--line);padding:8px 12px;border-radius:3px;color:var(--ink);font-weight:600}}
  .flow .hit{{background:var(--green);border-color:var(--green);color:#fff}}
  .foot{{margin-top:50px;padding-top:16px;border-top:1px solid var(--line);font-size:13px;color:var(--muted)}}
</style></head><body>

<div class="rule"></div>
<div class="eyebrow">Generative AI · course project · preview</div>
<h1>Character Creator</h1>
<p class="sub">Rules decide who the character is. The model decides how they are described.</p>

<div class="stats">
  <div class="stat"><b>{len(PACK['races'])}</b><span>races</span></div>
  <div class="stat"><b>{len(PACK['classes'])}</b><span>classes</span></div>
  <div class="stat"><b>{len(PACK['abilities'])}</b><span>abilities</span></div>
  <div class="stat"><b>{len(PACK['traits']['pool'])}</b><span>traits</span></div>
  <div class="stat"><b>6.2M</b><span>combinations</span></div>
</div>

<h2>The pipeline <span>four layers, the model only writes</span></h2>
<div class="flow">
  <b>World pack</b> → <b>Rule engine</b> → <b class="hit">Character sheet</b> → <b>Model</b> → prose
</div>
<p class="note">The sheet is JSON, and it is the only thing the two of us had to agree on.
Everything mechanical — race, class, weapon, traits, abilities — is final before the model is called.</p>

<h2>What the rule engine produces <span>eight from one batch, with the ledger on</span></h2>
<div class="grid">
{''.join(blocks)}
</div>

<h2>Measured <span>100 characters per arm, seeds fixed</span></h2>
<table>
<tr><th>Arm</th><th>Unique signatures</th><th>Top class share</th><th>Race/class coverage</th><th>Legality</th></tr>
{''.join(rows)}
</table>
<p class="note">Legality is free; variety is not. Tightening from L3 to L4 pushes the top class
from 14% to 20% and halves coverage. The ledger pulls it back to 12%.</p>

<h2>What the model never sees <span>the boundary is written into the prompt</span></h2>
<pre style="background:#fff;border:1px solid var(--line);border-radius:4px;padding:16px">FIXED — do not change, add or replace any of these:
  race: Half-orc
  class: Cleric
  weapon: Staff
  traits: devout, proud, slow to speak
  ability: Oracle — must carry the cost: you forget the question afterwards

NOT ALLOWED:
  - any race or class other than the two above
  - any ability, spell or power that is not listed above
  - changing the cost of an ability, or removing it</pre>
<p class="note">If the model drifts anyway, the mechanical fields are overwritten with the sheet
before anything is saved, and the prose is checked for another class or race name appearing.</p>

<div class="foot">
  Generated from <code>data/stonebridge.json</code> and <code>results/</code>.
  Run <code>streamlit run app.py</code> for the interactive version,
  <code>python smoke.py</code> for the offline checks.
</div>

</body></html>
"""

out = ROOT / "preview.html"
out.write_text(html, encoding="utf-8")
print(f"wrote {out}")
