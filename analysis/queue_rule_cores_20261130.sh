#!/bin/sh
# 2026-11-30 rule-built cores (F62): analysis/rule_cores.py picks core pairs
# by the features of good random-start race winners (core_atlas.py), at least
# 5 bits from every family below 0.11. Then F61's pipeline unchanged (2^22
# screen, stage 2 top 1,000 x 8 draws, exact top 300, free races with seeds
# 1 and 2), so F61's random pool is the equal-budget control. Resumable.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
DIR=rule_cores_2026_11_30; D=results/$DIR; Q=$D/queue.log
mkdir -p $D
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
N() { c=$1; shift; python analysis/native_cores.py $c --template 16/15/15 --dir $DIR "$@"; }
S() { c=$1; shift; python analysis/basin_search.py $c --dir $DIR "$@"; }
[ -f $D/stage1.csv ] || { say gen; python analysis/rule_cores.py --dir $DIR --pairs 100000 --seed 21 --novel 5; }
[ -f $D/known_cores.csv ] || S novelty-ref
[ -f $D/screen1.csv ] || { say screen1; N screen1 --log2 22; }
[ -f $D/screen2.csv ] || { say stage2; N stage2 --top 1000 --draws 8 --log2 22; }
[ -f $D/exact.csv ] || { say exact; N exact --top 300; }
say races; S races --top 305 --workers 3 --arms free --seed 1; S races --top 305 --workers 3 --arms free --seed 2
say summary; S summary > $D/summary.txt
say "queue done"
