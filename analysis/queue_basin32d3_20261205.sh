#!/bin/bash
# 2026-12-05: seed races (1-6, as basin_search.py's free arm: --fix-shifts, 25 iters, patience 6,
# 96 neighbours) from the polished set-d winner [16 d9fd32d3 15 ed164ba7 15] = 0.10471, to see
# whether its 32d3/4ba7 basin goes deeper. Resumable.
cd "$(dirname "$0")/.." || exit 1
M=harness/target/racebin/mixlab.exe D=results/distant_cores_2026_12_04/basin_32d3
S="[16 d9fd32d3 15 ed164ba7 15]"
run() { [ -f $D/s$1.log ] && grep -q '^best ' $D/s$1.log && return
  $M race --bits 32 --start "$S" --iters 25 --patience 6 --neighbors 96 --seed $1 --fix-shifts --out $D/s$1.csv > $D/s$1.log 2>&1; }
for s in 1 2 3; do run $s & done; wait
for s in 4 5 6; do run $s & done; wait
grep -h '^best ' $D/s*.log | sort -k4 -g
