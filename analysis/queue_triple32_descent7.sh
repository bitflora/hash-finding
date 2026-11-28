#!/usr/bin/env bash
# Round seven: new move types. ILS with mixed kicks (bit flips, m +- 2^k,
# randomised 4-8 bit windows, shift moves of 1-2) and descent that also
# allows m +- 2^k, from both leaders.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
python analysis/triple32_descent.py $OUT/ils_mixed7_record ils --start "[17 88bb3153 13 238e8679 17 7da6b66b 17]" \
  --kick mixed --moves arith --iters 120 --kick-min 2 --kick-max 4 --seed 42
python analysis/triple32_descent.py $OUT/ils_mixed7_second ils --start "[18 1daac69b 10 404c9af9 15 f122bb27 15]" \
  --kick mixed --moves arith --iters 120 --kick-min 2 --kick-max 4 --seed 43
