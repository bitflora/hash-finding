#!/usr/bin/env bash
# Round eight: deterministic large neighbourhoods. Every setting of each
# 8-bit window of each multiplier around both leaders, then a full shift
# grid 11..20 with both leaders' multipliers transplanted; the best of each
# are descended.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
SECOND="[18 1daac69b 10 404c9af9 15 f122bb27 15]"
python analysis/triple32_descent.py $OUT/windows8_record windows --width 8 --top 10 --seed 81
python analysis/triple32_descent.py $OUT/windows8_second windows --start "$SECOND" --width 8 --top 10 --seed 82
python analysis/triple32_descent.py $OUT/schedules8_11_20 schedules --range 11..20 \
  --donors "[17 88bb3153 13 238e8679 17 7da6b66b 17]" "$SECOND" --top 30 --seed 83
