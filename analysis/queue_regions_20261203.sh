#!/bin/bash
# 2026-12-03: sample the empty parts of the 16/15/15 constant map (viz/constellation32.html):
# the central box where both folded cores lie in [0x36b0, 0x4650] and the two beams
# where one does. One campaign per region (analysis/region_cores.py): 33k unseen core
# pairs, screen1, stage2 top 300 x 8 draws, exact top 100, then races seed 1 in two arms:
# free (F43) and pin16 (--fix-low-bits 16: the core never leaves its region).
# Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
export SCREEN_GPU=1  # screens via mixlab sample (GPU): same sampled ms as screen_list, CPU is busy
LOG=results/queue_regions_2026_12_03.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

campaign() {  # campaign REGION
  local DIR=region_cores_2026_12_03/$1 D=results/region_cores_2026_12_03/$1
  N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
  S() { c=$1; shift; python analysis/basin_search.py $c --dir $DIR "$@"; }
  [ -f $D/stage1.csv ] || { say "$1 gen"; python analysis/region_cores.py --dir $DIR --region $1 --pairs 33000 --seed 31; }
  [ -f $D/known_cores.csv ] || S novelty-ref
  [ -f $D/screen1.csv ] || { say "$1 screen1"; N screen1 --log2 22; }
  [ -f $D/screen2.csv ] || { say "$1 stage2"; N stage2 --top 300 --draws 8 --log2 22 --seed 2; }
  [ -f $D/exact.csv ] || { say "$1 exact"; N exact --top 100; }
  say "$1 races"; S races --top 105 --workers 4 --arms free,pin16 --seed 1
  S summary > $D/summary.txt
  say "$1 campaign done"
}

say "queue start"
for r in ${@:-gap vbeam hbeam}; do campaign $r; done
say "queue done"
