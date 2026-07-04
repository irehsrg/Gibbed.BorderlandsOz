# Part-names mod tooling

Scripts that generate the data embedded in the save editor's part-name
annotations and live weapon stat preview.

- `gen_partinfo.py` — builds `partinfo.json` (dropdown annotations: friendly
  part names, arrow-style effect summaries, name prefixes).
- `gen_weaponstats.py` — builds `weaponstats.json` (structured base stats,
  grade tables, and part bonuses used by the live stat calculator).
- `calibrate.py` — harness that checks the stat math against real in-game
  item cards.
- `data/*.yml` — source data, taken from
  [apple1417's bl2.parts](https://github.com/apple1417/bl2.parts)
  (GPL-3.0), which is dumped from the BL2/TPS game engines. The generators
  filter it for The Pre-Sequel (drop BL2-only Bandit/slag entries, rename
  Ice→Cryo and Old Hyperion→Hyperion) and hand-add the Luneshine
  (moonstone) attachments.

Formulas follow [bl2.parts/calculations](https://bl2.parts/calculations/),
with two constants calibrated against real TPS item cards:
item-card accuracy is `100 − spread × 100/15` (BL2 uses /12), and cards use
the 0.2 status-chance surface constant for every element, including cryo.

To regenerate after editing data: `python gen_partinfo.py` and
`python gen_weaponstats.py`, then rebuild the solution.
