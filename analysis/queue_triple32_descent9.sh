#!/usr/bin/env bash
# Round nine: ILS from the three best round-eight transplant ends. The two
# schedules one shift from the record keep their shifts fixed, so ILS
# cannot walk back into the record's basin.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
python analysis/triple32_descent.py $OUT/ils9_17_13_17_16 ils --start "[17 acbb3153 13 238e8679 17 7d36b66b 16]" \
  --iters 60 --kick-min 3 --kick-max 6 --fix-shifts --seed 91
python analysis/triple32_descent.py $OUT/ils9_16_13_17_17 ils --start "[16 88bb3153 13 238e8679 17 7da6b66b 17]" \
  --iters 60 --kick-min 3 --kick-max 6 --fix-shifts --seed 92
python analysis/triple32_descent.py $OUT/ils9_16_12_16_19 ils --start "[16 9faac69b 12 404c9af9 16 f122bb27 19]" \
  --iters 60 --kick-min 3 --kick-max 6 --seed 93
