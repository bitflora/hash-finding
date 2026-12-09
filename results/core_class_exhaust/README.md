# Exhaustive exact scoring of F72's core class (F76, 2026-12-08/09)

Every folded pair of c0 in `even8` x c1 in `w7:14` (128 x 960 = 122,880) at
16/15/15, scored with `mixlab exact` under the first 4 of F72's 16 fixed
high-half pairs (`highs.csv`): 491,520 exact specs, about 6 h.

- `analysis/core_class_exhaust.py` builds and runs the chunks and collects them.
- `analysis/core_class_analysis.py` writes `analysis.txt`.
- `pairs.csv.zst`: one row per core pair (`b0..b3` and their median).
  `zstd -d pairs.csv.zst` gives the `pairs.csv` the analysis reads.
- `chunks.tar.zst`: the raw specs and exact CSVs (`zstd -dc chunks.tar.zst | tar -xf -`).
  They are packed so that `collect_explored32.py` does not take in 491k
  mediocre specs. The best single spec is 0.12969, so none is below 0.10704.
