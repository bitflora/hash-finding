# PractRand comparison of 64-bit mixers (FINDINGS F63)

PractRand 0.96, `stdin64`, standard core battery and foldings, run
2026-12-01 from 1 MiB to 4 GiB. The stream is `mixlab feed --bits 64`
(the mixer in the harness; `tests/feed.rs` checks it against `Xmx::apply`,
and at 32 bits it is byte-identical to `analysis/practrand_feed.c`). Five
input streams from zero: counter, counter rotated left by 32, bit-reversed
counter, complemented counter, Weyl `i * 0x9e3779b97f4a7c15`.
[Candidates](candidates.csv), [scores and logs](4g/).

Cells: first-FAIL length (log2 bytes) / FAIL rows in the 4 GiB report.

| Mixer | Bias (2^40) | BIC worst | Counter | Rotated | Reversed | Complement | Weyl |
|---|---:|---:|---|---|---|---|---|
| ed28 `[32 ed28512f362b0ab5 28 7a62d6b836947145 28]` | 0.00065 | 0.116 | - | - | 2^20 / 19 | - | - |
| 23bc `[32 23bc9bca8db54b53 28 fe375f5ae4b95717 27]` | 0.00070 | 0.030 | 2^25 / 1 | 2^25 / 1 | 2^20 / 26 | 2^25 / 1 | - |
| c94e `[32 c94eec5ca1662659 27 6fb88d3dc4d5c9db 27]` | 0.00082 | 0.023 | - | - | 2^20 / 20 | - | - |
| fmix64's m at 32/28/27 | 0.00117 | 0.016 | 2^21 / 1 | 2^21 / 1 | 2^20 / 30 | 2^21 / 1 | - |
| Kagstrom's m at 32/30/30 | 0.00092 | 0.49 | - | - | 2^21 / 1 | - | - |
| SplitMix64 | 0.00158 | 1.0 | 2^26 / 1 | 2^26 / 1 | 2^20 / 16 | 2^26 / 1 | - |
| moremur | 0.0130 | 0.036 | - | 2^30 / 2 | 2^20 / 32 | - | - |
| fmix64 | 0.0190 | 0.96 | 2^25 / 3 | 2^31 / 2 | 2^21 / 3 | 2^25 / 3 | - |

Every mixer fails `BRank(12)` (binary matrix rank) on the reversed counter
from 1-2 MiB. Except Kagstrom's m at 32/30/30, all of them also fail
low-bit-folded tests there (`[Low1/64]` and `[Low4/64]` FPF, Gap-16, DC6,
BCFN). The counter, rotated and complemented failures of 23bc, fmix64's m
at 32/28/27 and SplitMix64 are `BRank` only. fmix64 and moremur fail
full-width `Gap-16`. FAIL rows are correlated across tests and foldings, so
counts are only a rough order.

Reproduce (RNG_test built as in `results/practrand32/README.md`):

```
python analysis/run_practrand.py harness/target/release/mixlab.exe target/practrand/PractRand/VisualC_net/x64/Release/RNG_test.exe results/practrand64/candidates.csv results/practrand64/4g --bits 64 --minimum 20 --cap 32 --jobs 6
```
