#!/bin/bash
# 2026-11-30 follow-up of the basin search's new best (F61):
# [16 c7032ab3 15 c2b5cb29 15] = 0.09765711528790133. The F45 treatment:
# an iterated radius-3 climb (family_followup/climb.sh), then exact sweeps of
# each top byte at the climb's end. Meanwhile a second free race (seed 2)
# from each of the 305 basin-search starts, since F43 found race luck
# dominates. Resumable per stage.
cd "$(dirname "$0")/.." || exit 1
D=results/c703_followup; mkdir -p $D; Q=$D/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
python analysis/basin_search.py races --top 305 --workers 2 --arms free --seed 2 > $D/races_s2.out 2>&1 &
say climb
[ -f $D/climb/climb.log ] && grep -q '] end ' $D/climb/climb.log || bash results/family_followup/climb.sh "[16 c7032ab3 15 c2b5cb29 15]" $D/climb 6
C=$(grep '] end ' $D/climb/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
say "top bytes of $C"
for m in m0 m1; do [ -f $D/topbyte_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C" $m $D/topbyte_$m > /dev/null; done
for m in m0 m1; do python analysis/topbyte_sweep.py summary $D/topbyte_$m | head -8; done | tee -a $Q
wait
say "seed-2 races done"
python analysis/basin_search.py summary > results/basins_2026_11_30/summary.txt
say "queue done"
