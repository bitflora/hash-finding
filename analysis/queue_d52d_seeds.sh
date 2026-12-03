#!/bin/bash
# 2026-12-02: more race seeds for the d52d/cb47 family, found overnight by
# polishing F62's far-from-known winner [16 9500d32d 15 b0adcb47 15]
# (0.10970) to [16 1300d52d 15 3cadcb47 15] = 0.10243. Unconstrained races
# (race_list.py, F60 settings) from three family members on distinct low-16
# cores, 8 seeds each (base seed 921), then the F45 polish (climb +
# top-byte sweeps) on the 3 best distinct race ends. Resumable.
cd "$(dirname "$0")/.." || exit 1
R=results/d52d_seeds_2026_12_02; mkdir -p $R
LOG=$R/queue.log
say() { echo "[$(date '+%F %T')] $*" | tee -a $LOG; }
cat > $R/starts.csv <<'EOF'
spec
[16 1300d52d 15 3cadcb47 15]
[16 9500d32d 15 b0adcb47 15]
[16 0f02532d 15 c2b9cb47 15]
EOF
say "races"
RACE=3 SEEDS=8 SEED=921 python analysis/race_list.py $R $R/starts.csv > $R/races.out 2>&1
say "races done"
grep -h '^best \[' $R/*.done | tr -d '\r' | sed 's/^best \(\[[^]]*\]\) *score \([0-9.]*\).*/\2 \1/' | sort -g | sed 's/^[0-9.]* //' > $R/race_ends.txt
# 3 best race ends with distinct low-16 cores
python - $R/race_ends.txt > $R/picks.txt <<'EOF'
import re, sys
seen, out = set(), []
for line in open(sys.argv[1]):
    m = re.match(r"(\[[^]]*\])", line.strip())
    if not m: continue
    p = m.group(1).strip("[]").split(); c = (p[0], p[2], p[4], p[1][4:], p[3][4:])
    if c in seen: continue
    seen.add(c); out.append(m.group(1))
    if len(out) == 3: break
print("\n".join(out))
EOF
tr -d '\r' < $R/picks.txt > $R/picks.tmp && mv $R/picks.tmp $R/picks.txt
while read -r C; do
  [ -n "$C" ] || continue
  tag=$(echo "$C" | awk '{print $2"_"$4}'); D=$R/polish_$tag; mkdir -p $D
  [ -f $D/done.txt ] && continue
  for cyc in 1 2 3 4; do
    [ -f $D/climb$cyc/climb.log ] && grep -q '] end ' $D/climb$cyc/climb.log || bash results/family_followup/climb.sh "$C" $D/climb$cyc 6 > /dev/null
    C2=$(grep '] end ' $D/climb$cyc/climb.log | tail -1 | sed 's/.* end \(\[[^]]*\]\).*/\1/')
    for m in m0 m1; do [ -f $D/tb${cyc}_$m/exact.csv ] || python analysis/topbyte_sweep.py run "$C2" $m $D/tb${cyc}_$m > /dev/null; done
    C3=$(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1)
    say "$tag cycle $cyc: climb end $C2, best top byte $(tail -q -n +2 $D/tb${cyc}_m0/exact.csv $D/tb${cyc}_m1/exact.csv | sort -t, -k2 -g | head -1 | cut -d, -f1,2)"
    [ "$C3" = "$C" ] && break
    C=$C3
  done
  echo "$C" > $D/done.txt; say "$tag done at $C"
done < $R/picks.txt
say "queue done"
