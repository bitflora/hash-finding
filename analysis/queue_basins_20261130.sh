#!/bin/sh
# 2026-11-30 basin search (F61): F43's unseen-core sweep at 16/15/15 with a
# new seed, then a free and a pinned (--fix-low-bits 12) race from each of the
# 300 best exact starts. analysis/basin_search.py has the details. Resumable.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
DIR=basins_2026_11_30; D=results/$DIR; Q=$D/queue.log
mkdir -p $D
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
[ -f $D/known_cores.csv ] || python analysis/basin_search.py novelty-ref
[ -f $D/stage1.csv ] || { say gen; N gen --pairs 100000 --seed 13; }
[ -f $D/screen1.csv ] || { say screen1; N screen1 --log2 22; }
[ -f $D/screen2.csv ] || { say stage2; N stage2 --top 1000 --draws 8 --log2 22; }
[ -f $D/exact.csv ] || { say exact; N exact --top 300; }
say races; python analysis/basin_search.py races --top 305 --workers 3
say summary; python analysis/basin_search.py summary > $D/summary.txt
say "queue done"
