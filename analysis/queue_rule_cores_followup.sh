#!/bin/bash
# F62 follow-up: the F45 treatment (alternate radius-3 climbs and m0/m1
# top-byte sweeps until neither improves, at most 4 cycles) on the rule-core
# races' best winner, best seed-2 winner and three best novel winners
# (folded core distance >= 5 from every known good core). Resumable.
cd "$(dirname "$0")/.." || exit 1
R=results/rule_cores_2026_11_30/followup; mkdir -p $R; Q=$R/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $Q; }
polish() {
  local C="$1" D=$R/$2
  mkdir -p $D
  for cyc in 1 2 3 4; do
    say "$2 cycle $cyc climb from $C"
    [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6 > /dev/null
    C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
    for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
    C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
    say "$2 cycle $cyc: climb end $C2 $(grep '] end ' $D/climb$cyc/climb.log | tail -1 | awk '{print $NF}'), best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
    [ "$C3" = "$C" ] && break
    C=$C3
  done
  say "$2 done at $C"
}
polish "[16 e1012acb 15 549635a7 15]" e101
polish "[16 550332d3 15 9129cb27 15]" 5503
polish "[16 c7f35553 15 90a735a3 15]" c7f3
polish "[16 e60b32d3 15 cae9cd47 15]" e60b
polish "[16 6940d2b5 15 70adcb47 15]" 6940
say "queue done"
