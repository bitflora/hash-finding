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

## Extra seeds (F74, 2026-12-08)

`analysis/queue_generated_seeds_20261208.sh`, log `../queue_generated_seeds_2026_12_08.log`.
Seed >= 2 races sit in `races/` as `<arm>_s<seed>_r<k>`; six seeds from the
0.10371 endpoint in `g6/basin_4ccb/`; polish of the best seed winners in
`*/followup_seeds/` (polished free, core not held). New bests:
`[16 103f332d 15 4d164ba7 15]` = 0.10467 (g4) and
`[16 dff43335 15 ad164b97 15]` = 0.10482 (g6); 48 new sub-0.10704 mixers.
