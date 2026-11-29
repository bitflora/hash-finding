#!/usr/bin/env bash
# Round ten: continue the two round-nine basins that were still improving,
# now with shift moves allowed.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
python analysis/triple32_descent.py $OUT/ils10_17_13_17_16 ils --start "[17 a1abb16b 13 238e8471 17 ad36a62b 16]" \
  --iters 150 --kick-min 3 --kick-max 6 --seed 101
python analysis/triple32_descent.py $OUT/ils10_16_13_17_17 ils --start "[16 eeb332d3 13 23ce8271 17 4ae4b66b 17]" \
  --iters 150 --kick-min 3 --kick-max 6 --seed 102
