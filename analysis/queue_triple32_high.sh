#!/usr/bin/env bash
# Round eleven: F80's byte-2-first high-half search (alternated with bit-flip
# descent) and F70's sign-variant escape, applied to the seven best
# three-round basins; then full 65,536 high-half scans of the record's three
# multipliers (F77/F78 check, and ground truth for the byte-2-first search).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent/high11
D="python analysis/triple32_descent.py $OUT"
$D high --start "[17 88bb3153 13 238e8679 17 7da6b66b 17]"
$D highscan --index 2
$D high --start "[18 1daac69b 10 404c9af9 15 f122bb27 15]"
$D high --start "[17 a1abb16b 13 238e8471 17 ad36a62b 16]"
$D high --start "[16 eeb332d3 13 23ce8271 17 4ae4b66b 17]"
$D high --start "[18 c236395b 10 716b77f9 15 6d94598b 14]"
$D high --start "[17 5526ea5d 13 32ef5ecd 17 7a774cd3 17]"
$D high --start "[16 803ac233 11 ad96a959 15 c96cd969 14]"
$D highscan --index 1
$D highscan --index 0
echo "queue done"
