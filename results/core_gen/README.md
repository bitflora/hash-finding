# Constructive core generator test (F72, 2026-12-07)

`analysis/core_gen.py` builds low-16-bit cores from their signed-digit (NAF)
form: c0 = sum of +-4^i for i < 8 (shape `even8`), and c1 = 7 signed digits
with gaps of 2 or 3 and the top digit at 2^14 (shape `w7:14`).
`analysis/core_gen_test.py` scores cores of each shape against the 16
high-half pairs used in `../core_quality/replication` (seeds 501/502), with
`mixlab exact --bits 32`.

Files:
- `specs.txt`: the 8,320 specs.
- `exact.csv`: exact bias of every spec.
- `cores.csv`: per core, its group, words, median bias and c0 sign string.
- `summary.txt`: group medians and tests.

Result: generated `even8 x w7:14` pairs have median 0.331. That compares with
0.587 for F71's filter and 2.078 for uniform random cores. c0 is best as
`even8` and c1 as `w7:14`; each beats the other shapes for its own multiplier.

Reproduce with `python analysis/core_gen_test.py`, which takes about 6
minutes. To get new cores, run `python analysis/core_gen.py N SEED`.
