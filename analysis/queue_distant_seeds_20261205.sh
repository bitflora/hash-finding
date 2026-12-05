#!/bin/bash
# 2026-12-05: extra race seeds (2, 3, 4; arms free and pin16) for the set-c starts whose seed-1
# winner was below 0.122 at distance >= 5 from every known good core (start indices
# 8,28,29,55,60,82,92,95 of results/distant_cores_2026_12_04/c/exact.csv). Runs after the c2
# campaign. Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
LOG=results/queue_distant_2026_12_04.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }
until grep -q "c2 campaign done" $LOG; do sleep 30; done
DIR=distant_cores_2026_12_04/c
for s in 2 3 4; do
  say "c seeds: seed $s"
  python analysis/basin_search.py races --dir $DIR --top 105 --workers 4 --arms free,pin16 --seed $s --only 8,28,29,55,60,82,92,95
done
python analysis/basin_search.py summary --dir $DIR > results/$DIR/summary.txt
say "c seeds done"
