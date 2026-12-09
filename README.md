# Character Creator

A rule-constrained, LLM-rendered character creation system.
Course project for Generative AI, Semester 1 2026–27.

**Team:** Hongyang Jiang · YuZhong Liu

---

## What this is

A tool for building fantasy characters for tabletop games, where **the world's rules decide
who the character is** and the model only decides how they are described.

The claim is one line: *deciding is not writing.* Choosing a combination of race, class,
weapon, traits and abilities that is legal and interesting is a search problem. Writing it
well is a rhetoric problem. Hand both to the same model in one call and you can check
neither — so this project splits them.

## How to run it

```bash
pip install -r requirements.txt
```

You need an API key for the generation steps. Create a file named `.env` next to
`associations.py`:

```
DEEPSEEK_API_KEY=sk-your-key-here
```

Optional, only if you want the portrait step:

```
OPENAI_API_KEY=sk-your-key-here
```

Then:

```bash
python check_model.py        # 3 seconds: is the key working, is the model reachable
streamlit run app.py         # the tool
```

If `check_model.py` fails, it prints the reason — wrong key, wrong model name, no credit.

## The flow

```
1  Name        you type it (leave empty and the pack proposes one)
2  Race        you pick
3  Class       you pick, filtered by the race
4  Weapon      you pick, filtered by the class
5  Traits      you pick — as many as you want, from what this class opens
6  Abilities   you pick one or more, each with its cost
                 ↓ checked against the world pack before anything else happens
7  Three readings   the model writes three ways to tell this same person
8  Pick one
9  The prose       three beats: before / turn / now
```

Every character carries a **derived weakness**: it is read off the price of one ability,
not chosen by anyone. *Shield Wall* costs "whoever stands behind you has to keep standing";
that is the weakness, and the story has to earn it.

## The world pack

`data/stonebridge.yaml` is the single source of truth. It holds:

- 6 races, 12 classes, 18 weapons, 31 abilities (each with two costs), 40 traits
- 6 hard prohibitions, each with the reason written out
  (a dwarf cannot be a ranger — they find their way in stone and iron, not in woods)
- the phonology names are generated from, and four voice samples for register

It does three jobs: it decides what the interface offers, what the model is told it may not
cross, and what gets checked afterwards. Edit the YAML, not the code.

## Verifying it works without spending anything

```bash
python smoke.py
```

58 checks, no API key needed. It covers all four constraint levels, single-field rerolls,
respec, mutation, the derived weakness, the ledger, the register score, batch similarity,
and the three-beat structure.

```bash
python build_preview.py      # regenerates preview.html from the pack and the results
```

`preview.html` is a static summary — open it in a browser and you can see the whole thing
without running anything.

## Evaluation

```bash
python evaluate.py --world data/stonebridge.yaml --arm rules        --n 100 --level 3
python evaluate.py --world data/stonebridge.yaml --arm rules+ledger --n 100 --level 3
python evaluate.py --world data/stonebridge.yaml --arm baseline     --n 20   # costs money
```

The first two run entirely offline: the claim being tested is about the *decision* layer,
so no model is called. The `baseline` arm is the control — prompt only, no rule engine.

Current numbers (100 characters per arm, de-duplication at 0.75):

| Arm | Unique signatures | Top class share | Race/class coverage | Closest pair | Legality |
|---|---|---|---|---|---|
| rules L1 | 100 / 100 | 15% | 50 / 66 | 0.66 | 100% |
| rules L3 | 100 / 100 | 14% | 51 / 66 | 0.75 | 100% |
| rules L4 | 100 / 100 | 20% | 30 / 66 | 0.73 | 100% |
| rules + ledger L3 | 100 / 100 | 12% | 50 / 66 | 0.66 | 100% |

Three things worth reading off this:

- **The ledger costs nothing and buys 2 points** of spread (14% → 12%).
- **Tightening from L3 to L4 halves the coverage** (51/66 → 30/66) and pushes the top class
  to 20%. Legality stays at 100% throughout — constraints are free, variety is not.
- **L1, L2 and L3 barely differ.** The cost of constraining does not appear gradually; it
  appears in the last step. That non-linearity is the more interesting result.

## The pair test

The human half of the diversity claim.

```bash
python evaluate.py --world data/stonebridge.yaml --arm rules+ledger --n 8 --emit results/pair_C.json
streamlit run app.py     # then open "Pair test" in the sidebar
```

Eight cards, pick the two that read as the same person — or say that none do. Answers are
appended to `results/pair_results.jsonl`.

## Files

| File | What it does |
|---|---|
| `worldpack.py` | loads packs, samples legal sheets, rerolls one field, mutates, builds prompt blocks, scores register, validates |
| `engine.py` | derives the weakness, persists the diversity ledger, batch sampling with de-duplication, statistics |
| `associations.py` | every model call: drafting readings, writing the beats, image prompts |
| `baseline.py` | the control arm — prompt only |
| `evaluate.py` | runs one arm at one constraint level |
| `smoke.py` | 58 offline checks |
| `check_model.py` | is the key working |
| `cli.py` | command-line validation and rolling |
| `validator.py` | the first-version flat-trait checker, still used by the old rules file |
| `app.py`, `pages/` | the Streamlit interface |
| `data/` | the world pack |
| `results/` | evaluation output — the evidence |
| `output/` | runtime products (ledger, final character) — not in version control |

## Repository layout

```
data/       world packs (stonebridge.yaml) and the first-version rules file
pages/      extra Streamlit pages — the pair test
results/    evaluation output, committed: this is what the report cites
output/     runtime products — gitignored
*.py        the library
```

`results/` and `output/` are deliberately separate. Anything in `results/` should be
reproducible with a command in this file; anything in `output/` is a by-product of using
the tool and does not belong in version control.

## Milestones and task allocation

| Week | Milestone | Owner | Commit |
|---|---|---|---|
| 1 | World pack written and validated | | |
| 2 | Rule engine samples legal sheets; CLI roll | | |
| 3 | Options wired into the UI; prompt constraints | | |
| 4 | Single-field reroll, respec, mutation, four levels | | |
| 5 | Offline evaluation across four levels | | |
| 6 | Baseline arm run; results table complete | | |
| 7 | Pair test with human participants | | |
| 8 | Report | | |

Task split: **[Name A]** owns the rule layer (`worldpack.py`, `engine.py`, `evaluate.py`,
`smoke.py`); **[Name B]** owns the generation layer (`associations.py`, `baseline.py`,
`app.py`, `pages/`). Both maintain the world pack and the report.

## Data and attribution

The world pack is original and written for this project. No external dataset is used.
The model is called through its public API; model and temperature are recorded in every
generated character under `generation_settings`.
