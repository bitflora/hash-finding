#!/bin/bash
# 2026-12-05: more races from F68's best lever, never-raced screen leftovers far from the known
# good cores (analysis/mine_far_screened.py). New tiers c5 (stage-1 mining, c-c4 excluded) and d3
# (stage-2 mining, distance >= 5, d and d2 excluded) are mined before this runs; c6 and d4 are
# mined here once c5/d3 have their stage 2. Each set: queue_distant_20261204.sh's campaign (stage 2,
# exact top 100, races seed 1 free + pin16), then queue_distant_polish_20261204.sh's polish
# (6 free winners, >= 4 at distance >= 5; 3 pin16 winners with the core held), the polish of one
# set running alongside the next set's campaign. Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
B=distant_cores_2026_12_04 L=results/queue_distant_2026_12_04.log
say() { echo "[$(date '+%F %T')] $*" | tee -a results/queue_mined_2026_12_05.log; }
camp() { grep -q "$1 campaign done" $L || bash analysis/queue_distant_20261204.sh $1 >> results/queue_distant_2026_12_04.out 2>&1; }
# the polish script waits for "c campaign done", which is long in the log
pol() { bash analysis/queue_distant_polish_20261204.sh $1 >> results/queue_distant_polish_2026_12_04.out 2>&1; }

say "mined queue start"
camp c5
( pol c5 ) &
camp d3
[ -d results/$B/c6 ] || python analysis/mine_far_screened.py --dir $B/c6 --exclude $B/c --exclude $B/c2 --exclude $B/c3 --exclude $B/c4 --exclude $B/c5 | tee -a results/queue_mined_2026_12_05.log
[ -d results/$B/d4 ] || python analysis/mine_far_screened.py --dir $B/d4 --stage2 --top 1000 --far 5 --exclude $B/d --exclude $B/d2 --exclude $B/d3 | tee -a results/queue_mined_2026_12_05.log
wait; ( pol d3 ) &
camp c6
wait; ( pol c6 ) &
camp d4
wait; pol d4
say "mined queue done"
