#!/usr/bin/env bash
# Round six: new basins. Random-restart descents on six strong shift
# schedules, then ILS from the two best restart ends on different schedules.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=results/triple32_memetic/descent
seed=20
for sch in 17/13/17/17 18/10/15/15 17/10/15/15 15/13/17/17 16/11/15/14 16/13/17/16; do
  python analysis/triple32_descent.py $OUT/restarts6_${sch//\//_} restarts --schedule $sch --count 20 --pool 64 --seed $seed
  seed=$((seed + 1))
done
starts=$(python - <<'PY'
import csv, glob
rows = [r for p in glob.glob("results/triple32_memetic/descent/restarts6_*/descents.csv") for r in csv.DictReader(open(p))]
rows.sort(key=lambda r: float(r["end_bias"]))
picked, seen = [], set()
for r in rows:
    sch = tuple(r["end"].strip("[]").split()[0::2])
    if sch not in seen:
        picked.append(r["end"]); seen.add(sch)
    if len(picked) == 2:
        break
print("\n".join(picked))
PY
)
starts=$(printf "%s" "$starts" | tr -d "\r")  # Windows python prints CRLF
echo "ILS starts:"; echo "$starts"
i=0
while IFS= read -r s; do
  python analysis/triple32_descent.py $OUT/ils_basin6_$i ils --start "$s" --iters 100 --kick-min 3 --kick-max 6 --seed $((30 + i))
  i=$((i + 1))
done <<< "$starts"
