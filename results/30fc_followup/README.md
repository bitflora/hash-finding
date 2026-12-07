# F70: negation escape from F61 (2026-12-06)

Started from the reported `[16 30fcd54d 15 d1ca34d7 15]` =
**0.09600395938603984**, the lowest-bias mixer reported so far and the first
sub-0.10704 mixer within 0.0004 of the 16/15/15 correlation floor (max
|corr| 0.3336; F53's floor is 0.33328).

The reported mixer is the double negation of F61's multipliers with bit 27 of
m0 flipped: `30fcd54d = -(cf032ab3)`, `cf032ab3 = c7032ab3 ^ 0x08000000`, and
`d1ca34d7 = -(2e35cb29)`. Its folded low-16 core pair is `2ab3/34d7`, F61's
family.

## Result

Sign-scanning F61's pair (exact over 2^32) found a lower bias:

| Mixer | Exact bias | max \|corr\| | worst cell |
|---|---:|---:|---|
| `[16 c7032ab3 15 d1ca34d7 15]` | **0.09423718413467064** | 0.6664 | 0 -> 2,17 |
| `[16 30fcd54d 15 d1ca34d7 15]` (reported) | 0.09600395938603984 | 0.3336 | 17 -> 2,17 |
| `[16 c7032ab3 15 2e35cb29 15]` (F61) | 0.09601662154314489 | 0.6266 | 13 -> 2,17 |
| `[16 30fcd54d 15 2e35cb29 15]` | 0.10079639616537520 | 0.6664 | |

So the bias record improves by 0.00178, and the reported hash is the best
known low-correlation mixer: the next best with max |corr| < 0.4 is
`[16 00fccd2d 15 9159b597 15]` = 0.09836273029283647 at 0.3971.

Both exhaustive high-16-bit sweeps (one multiplier at a time, all 65,536
values) return the record as the unique minimum.

Crossing the 60 best local m0 values with the 60 best local m1 values
(3,600 exact specs; 9,936 with all sign combinations) also returns the
record as the minimum.

## Files

- `r1_exact.csv`, `nb_r1_exact.csv` — exact bias/BIC of every radius-1
  neighbour (multiplier bits and +/-1 shifts) of the reported hash and the
  record.
- `r2bits_k*_exact.csv`, `r2all_k*_exact.csv`, `nb_r2bits_k*_exact.csv`,
  `nb_r2all_k*_exact.csv` — radius-2 neighbourhoods, with and without shift
  moves.
- `topbyte_m0/`, `topbyte_m1/`, `nb_tb_m0/`, `nb_tb_m1/` — exact top-byte
  sweeps; `*_byte16_*.csv`, `*_hi12_*.csv` — exact byte-16..23 and high-12-bit
  sweeps.
- `hi16_m1/`, `hi16_m0/` — exhaustive exact high-16-bit sweeps (65,536 specs
  each).
- `top50_signs_exact.csv`, `top50_crosssign_exact.csv`,
  `sub107_signs_exact.csv`, `signed_core_bic.json` — sign scans over the known
  good pool and all 3,285 distinct sub-0.10704 mixers.
- `cross_local/` — the 60 best m0 x 60 best m1 cross (3,600 specs) and its
  sign expansion (9,936 specs), with `m0_pool.txt` and `m1_pool.txt`.
- `races/` — race logs and tables (8 seeds from the record, 3 from each
  neighbour/sign variant).

Reproduce with `analysis/queue_30fc_20261206.sh`; scores are all from
`mixlab` (CLAUDE.md).
