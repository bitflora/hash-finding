#!/bin/bash
# F61 follow-up, part 2: the m1 top-byte sweep moved the climb's end to
# [16 c7032ab3 15 3cb5cb29 15] = 0.09608. Alternate radius-3 climbs and
# top-byte sweeps (m0, m1) until neither improves (at most 4 cycles).
cd "$(dirname "$0")/.." || exit 1
D=results/c703_followup; Q=$D/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
C="[16 c7032ab3 15 3cb5cb29 15]"
for cyc in 1 2 3 4; do
  say "cycle $cyc climb from $C"
  [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6
  C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
  for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
  C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
  say "cycle $cyc: climb end $C2 $(grep '] end ' $D/climb$cyc/climb.log | tail -1 | awk '{print $NF}'), best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
  [ "$C3" = "$C" ] && break
  C=$C3
done
say "follow-up 2 done at $C"
