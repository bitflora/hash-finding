#!/bin/bash
# 2026-12-03: F45 polish (radius-3 climbs + m0/m1 top-byte sweeps, <= 4 cycles)
# of the gap-box race winners (results/region_cores_2026_12_03/gap), after the
# beam campaigns finish. Two groups:
#   free   the 6 best free-race winners (cores left the box), standard polish
#   pin16  the 4 best pin16 winners, polished with FIX_SHIFTS=1 FIX_LOW=16 so the
#          low-16 core (inside the box) never changes; top-byte sweeps keep it too.
# Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
G=results/region_cores_2026_12_03/gap
LOG=results/queue_gap_polish_2026_12_03.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

until grep -q "hbeam campaign done" results/queue_regions_2026_12_03.log; do sleep 30; done

polish() {  # polish SPEC OUTDIR (as queue_20261203.sh)
  local C="$1" D="$2"
  mkdir -p $D
  [ -f $D/done.txt ] && return
  for cyc in 1 2 3 4; do
    say "$D cycle $cyc climb from $C"
    [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6 > /dev/null
    C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
    for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
    C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
    [ -z "$C2" ] || [ -z "$C3" ] && { say "$D cycle $cyc: no climb or sweep result, pick left unfinished"; return 1; }
    say "$D cycle $cyc: climb end $C2 $(grep '] end ' $D/climb$cyc/climb.log | tail -1 | awk '{print $NF}'), best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
    [ "$C3" = "$C" ] && break
    C=$C3
  done
  echo "$C" > $D/done.txt
  say "$D done at $C"
}

followup() {  # followup ARM N
  local R=$G/followup_$1
  mkdir -p $R
  [ -f $R/winners_$1.csv ] || awk -F, -v a="$1" 'NR==1 || $1==a' $G/winners.csv > $R/winners_$1.csv
  [ -f $R/picks.tsv ] || python analysis/pick_followup.py $R/winners_$1.csv $2 --far 0 | tr -d '\r' > $R/picks.tsv
  while IFS=$'\t' read -r spec tag; do polish "$spec" $R/$tag; done < $R/picks.tsv
}

say "gap polish start"
followup free 6
( export FIX_SHIFTS=1 FIX_LOW=16; followup pin16 4 )
say "gap polish done"
