#!/bin/bash
# 2026-12-04: F45 polish of the distant-core race winners (results/distant_cores_2026_12_04/{c,b,a}),
# after queue_distant_20261204.sh (sets c, then b, a). Per set: free arm, 6 winners of which >= 4 far from known
# cores (dist >= 5); pin16 arm, the 3 best, polished with the core held (FIX_SHIFTS=1 FIX_LOW=16).
# Resumable: rerun to continue.
cd "$(dirname "$0")/.." || exit 1
export MIXLAB="$PWD/harness/target/racebin/mixlab.exe"
LOG=results/queue_distant_polish_2026_12_04.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }

until grep -q "c campaign done" results/queue_distant_2026_12_04.log; do sleep 30; done

polish() {  # polish SPEC OUTDIR (as queue_gap_polish_20261203.sh)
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

followup() {  # followup SET ARM N FAR
  local G=results/distant_cores_2026_12_04/$1 R=results/distant_cores_2026_12_04/$1/followup_$2
  mkdir -p $R
  [ -f $R/winners_$2.csv ] || awk -F, -v a="$2" 'NR==1 || $1==a' $G/winners.csv > $R/winners_$2.csv
  [ -f $R/picks.tsv ] || python analysis/pick_followup.py $R/winners_$2.csv $3 --far $4 | tr -d '\r' > $R/picks.tsv
  while IFS=$'\t' read -r spec tag; do polish "$spec" $R/$tag; done < $R/picks.tsv
}

say "distant polish start"
for s in ${@:-c}; do  # b and a were polished by an earlier start of this queue
  followup $s free 6 4
  ( export FIX_SHIFTS=1 FIX_LOW=16; followup $s pin16 3 0 )
done
say "distant polish done"
