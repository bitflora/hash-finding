# What makes a low-16-bit core good? (F71, 2026-12-07)

`analysis/core_quality.py` fixes the low 16 bits of both multipliers and draws
the high halves at random, so the measured bias isolates the core. 600
uniform random odd core pairs, 200 best explored cores, 300 mid explored
cores, and small targeted sets, each scored against the same 16 random
high-half pairs (two independent sets of 8, seeds 99 and 100) with
`mixlab exact --bits 32`. Quality is the median exact bias over those high
pairs; the two half-sets rank the random cores with Spearman 0.972.

Files:
- `specs.txt` -- the 18,720 unique specs.
- `exact.csv` -- exact bias of every spec.
- `cores.csv` -- one row per (group, core): medians, fractions, and features.
- `features.txt` -- the summary tables and cross-validated model.

Main result: good cores are 2-adically complex. On the 600 random cores,
Spearman with log controlled bias is -0.62 for the first multiplier's signed
NAF weight, +0.57 for its longest run of equal bits, and -0.57 for its bit
transitions (the second multiplier has the same signs, slightly weaker).
Popcount (0.01), the spectral figure (-0.02), the sparsest small multiple
(0.04) and product/xor features (~0) do not predict. A four-feature model
(run and NAF weight of each multiplier) explains 77% of the variance out of
sample (10-fold CV R2 0.769, Spearman 0.856).

The signature is tight: all 200 best explored cores have c0's longest run
<= 3 and snaf(c0) >= 7 (192 of 200 are at the maximum, 8), and c1's run <= 3
(198 of 200 have snaf(c1) = 7, two have 6). Only 17 of 600 random cores satisfy both, and their median
controlled bias is 0.57 against 2.14 for the whole random set; the best
(0x54eb/0x529d, 0.31) is 7 folded bits from the nearest top-200 core.

The F53 near-1/3 correlation-floor cores are not bad for bias: 27 such c0
values paired with c1 = 0x34d7 have median 0.32, against 0.75 for random c0
in the same mod-8 class. That control was not matched on NAF weight or run.
Against matched controls (see replication) the near-1/3 cores are still
better: 0.307 vs 0.422. The correlation floor is set by m0 mod 2^18 and
m1 mod 8, which the low 16 bits leave free; that is how F70's record and
low-correlation record share a folded core.

Reproduce with `python analysis/core_quality.py` (about 15 minutes on the
RTX 5080). No new record: the best of the 18,720 exact specs is 0.13595.

Validation (2026-12-07): `analysis/core_quality_replicate.py` reran the design
with new cores and new high halves (`replication/`, 9,056 specs). F71's
4-feature model, applied without refitting, gives R2 0.770. The raw c0 mod-8
effect (+-3 better than +-1) is mostly NAF weight: after accounting for run
and NAF weight it is -0.006 log10 (p = 0.73). See FINDINGS F71 for details.
