#!/usr/bin/env bash
# Round twelve: ILS with F86's sign kicks (negate m0, m2 or both, plus 0-2 bit
# flips; half of the kicks are F50's 3-6 bit flips) from the record and the
# three basins that F86's sign escapes improved.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
I="--iters 150 --kick signmixed --kick-min 3 --kick-max 6"
python analysis/triple32_descent.py $OUT/ils12_sign_record ils --start "[17 88bb3153 13 238e8679 17 7da6b66b 17]" $I --seed 121
python analysis/triple32_descent.py $OUT/ils12_sign_18_10_15_15 ils --start "[18 1daac69b 10 404c9af9 15 0edd44d9 15]" $I --seed 122
python analysis/triple32_descent.py $OUT/ils12_sign_16_13_17_17 ils --start "[16 914ccd2d 13 23ce8271 17 9e9b4995 17]" $I --seed 123
python analysis/triple32_descent.py $OUT/ils12_sign_17_13_17_17 ils --start "[17 2ad915a3 13 32ef5ecd 17 8588b32d 17]" $I --seed 124
echo "queue done"
