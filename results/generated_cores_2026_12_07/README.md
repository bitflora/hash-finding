# Races from generated cores (F73, 2026-12-07/08)

The start sets come from `analysis/generated_core_set.py`, which uses F72's
generator: c0 = sum of +-4^i, and c1 = 7 signed digits topped at 2^14. The
campaign ran from `analysis/queue_generated_20261207.sh`, and its progress
log is `../queue_generated_2026_12_07.log`.

- `g6/`: 3,000 generated pairs at distance >= 6 from every known good core.
- `g4/`: 3,000 at distance 4-5.

Each set has the usual F68 layout: `stage1.csv`/`screen1.csv`, then
`stage2.csv`/`screen2.csv`, `exact.csv` (the top 100), `races/`,
`winners.csv`, `summary.txt`, and polish under `followup_free/` and
`followup_pin16/`. The climb-step candidate and race files are packed in each
followup dir's `bulk_climb_steps.tar.zst` and gitignored. To unpack, run
`zstd -dc bulk_climb_steps.tar.zst | tar -xf -` inside that directory.

Best result: `[16 7ff4b335 15 cd164b97 15]` = 0.10371 (g6 free, polished),
plus 30 more sub-0.10704 neighbours. No record.
