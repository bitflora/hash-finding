#!/bin/bash
# 2026-12-04: core pairs far from every 16/15/15 pair sampled so far (analysis/distant_cores.py:
# Hamming distance 4 from all ~725k screened/exact pairs, mutually 4 apart). Set a: all such
# pairs, farthest from exact-scored first (mostly map edges); set b: both folded cores in
# [0x1000, 0x7000]. Each: 33k pairs, screen1, stage2 top 300 x 8 draws, exact top 100, races
# seed 1 in two arms, free (F43) and pin16 (core held). Set c (analysis/mine_far_screened.py):
# the 3000 best-screening never-exact pairs from all past 16/15/15 campaigns at distance >= 6
# from every known good core; stage1/screen1 reuse the old screens. Set c2: the same with c's
# stage-2 pairs excluded (--exclude); c3: c and c2 excluded; c4: c-c3. Set d (--stage2): the 1000 best
# stage-2 pairs of all campaigns never exactly scored, distance >= 5; d2: the next 1000 (d's
# stage-2 pairs excluded). Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
export SCREEN_GPU=1
LOG=results/queue_distant_2026_12_04.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

campaign() {  # campaign SET
  local DIR=distant_cores_2026_12_04/$1 D=results/distant_cores_2026_12_04/$1
  N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
  S() { c=$1; shift; python analysis/basin_search.py $c --dir $DIR "$@"; }
  [ -f $D/known_cores.csv ] || S novelty-ref
  [ -f $D/screen1.csv ] || { say "$1 screen1"; N screen1 --log2 22; }
  [ -f $D/screen2.csv ] || { say "$1 stage2"; N stage2 --top 300 --draws 8 --log2 22 --seed 2; }
  [ -f $D/exact.csv ] || { say "$1 exact"; N exact --top 100; }
  say "$1 races"; S races --top 105 --workers 4 --arms free,pin16 --seed 1
  S summary > $D/summary.txt
  say "$1 campaign done"
}

say "queue start"
for s in ${@:-b a}; do campaign $s; done
say "queue done"
