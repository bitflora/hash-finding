#!/bin/bash
# F70 exploration around [16 30fcd54d 15 d1ca34d7 15] = 0.09600395938603984
# (the reported new best), 2026-12-06. It is the negation of F61's m1 with a
# negated, bit-flipped m0; the same sign scan found the new record
# [16 c7032ab3 15 d1ca34d7 15] = 0.09423718413467064. Resumable: existing
# output files are reused by mixlab exact only when re-run manually; this
# script skips stages whose output exists.
cd "$(dirname "$0")/.." || exit 1
B=harness/target/release/mixlab.exe
D=results/30fc_followup
U="[16 30fcd54d 15 d1ca34d7 15]"   # reported hash, low-corr record
N="[16 c7032ab3 15 d1ca34d7 15]"   # new bias record
mkdir -p "$D/races"

say() { echo "[$(date '+%F %T')] $*"; }

# 0. exact verification (GPU and CPU must agree)
say "verify"
$B eval --bits 32 --spec "$U" --exact
$B eval --bits 32 --spec "$U" --exact --cpu
$B eval --bits 32 --spec "$N" --exact
$B eval --bits 32 --spec "$N" --exact --cpu
$B bic --bits 32 --spec "$U" --exact
$B bic --bits 32 --spec "$N" --exact

# 1. radius 1 and radius 2, multipliers only and with +-1 shifts
say "neighbourhoods"
python analysis/gen_radius2_cands.py "$U" "$D/r1" 1 1
$B exact --bits 32 --list "$D/r1_k0.csv" --bic --out "$D/r1_exact.csv"
FIX_SHIFTS=1 python analysis/gen_radius2_cands.py "$U" "$D/r2bits" 4 2
FIX_SHIFTS=1 python analysis/gen_radius2_cands.py "$N" "$D/nb_r2bits" 4 2
python analysis/gen_radius2_cands.py "$U" "$D/r2all" 8 2
python analysis/gen_radius2_cands.py "$N" "$D/nb_r2all" 8 2
for k in 0 1 2 3; do $B exact --bits 32 --list "$D/r2bits_k$k.csv" --out "$D/r2bits_k${k}_exact.csv"; done
for k in 0 1 2 3; do $B exact --bits 32 --list "$D/nb_r2bits_k$k.csv" --out "$D/nb_r2bits_k${k}_exact.csv"; done
for k in 0 1 2 3 4 5 6 7; do $B exact --bits 32 --list "$D/r2all_k$k.csv" --out "$D/r2all_k${k}_exact.csv"; done
for k in 0 1 2 3 4 5 6 7; do $B exact --bits 32 --list "$D/nb_r2all_k$k.csv" --out "$D/nb_r2all_k${k}_exact.csv"; done

# 2. exact byte and high-12-bit sweeps of each multiplier
say "byte/hi12 sweeps"
python analysis/topbyte_sweep.py run "$U" m0 "$D/topbyte_m0"
python analysis/topbyte_sweep.py run "$U" m1 "$D/topbyte_m1"
python analysis/topbyte_sweep.py run "$N" m0 "$D/nb_tb_m0"
python analysis/topbyte_sweep.py run "$N" m1 "$D/nb_tb_m1"
python - <<'PY'
for tag, m0, m1 in (("", 0x30fcd54d, 0xd1ca34d7), ("nb_", 0xc7032ab3, 0xd1ca34d7),
                    ("user_", 0x30fcd54d, 0xd1ca34d7)):
    for which in ("m0", "m1"):
        with open(f"results/30fc_followup/{tag}hi12_{which}.txt", "w") as f:
            for b in range(4096):
                a, c = m0, m1
                if which == "m0": a = (m0 & 0xFFFFF) | (b << 20)
                else: c = (m1 & 0xFFFFF) | (b << 20)
                f.write(f"[16 {a:08x} 15 {c:08x} 15]\n")
PY
$B exact --bits 32 --list "$D/hi12_m0.txt" --out "$D/hi12_m0.csv"
$B exact --bits 32 --list "$D/hi12_m1.txt" --out "$D/hi12_m1.csv"
$B exact --bits 32 --list "$D/nb_hi12_m0.txt" --out "$D/nb_hi12_m0.csv"
$B exact --bits 32 --list "$D/nb_hi12_m1.txt" --out "$D/nb_hi12_m1.csv"
$B exact --bits 32 --list "$D/user_hi12_m0.txt" --out "$D/user_hi12_m0.csv"
$B exact --bits 32 --list "$D/user_hi12_m1.txt" --out "$D/user_hi12_m1.csv"

# 3. negation/sign scans over the known good pool, and the sub-0.10704 set
say "sign scans"
python - <<'PY'
import csv
rows = [r for r in csv.DictReader(open("results/explored32.csv"))
        if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15")]
rows.sort(key=lambda r: float(r["bias"]))
top, seen = [], set()
for r in rows:
    if r["spec"] in seen: continue
    seen.add(r["spec"]); top.append(r)
    if len(top) == 50: break
parts = lambda s: (int(s.strip("[]").split()[1], 16), int(s.strip("[]").split()[3], 16))
with open("results/30fc_followup/top50_signs.txt", "w") as f:
    for r in top:
        m0, m1 = parts(r["spec"])
        for a in (1, -1):
            for b in (1, -1):
                f.write(f"[16 {(a*m0)&0xffffffff:08x} 15 {(b*m1)&0xffffffff:08x} 15]\n")
with open("results/30fc_followup/top50_crosssign.txt", "w") as f:
    for r in top:
        m0, m1 = parts(r["spec"])
        for r2 in top:
            n0, n1 = parts(r2["spec"])
            for a in (1, -1):
                for b in (1, -1):
                    f.write(f"[16 {(a*m0)&0xffffffff:08x} 15 {(b*n1)&0xffffffff:08x} 15]\n")
sub = [r for r in rows if float(r["bias"]) < 0.10704]
sub.sort(key=lambda r: float(r["bias"]))
seen, out = set(), []
for r in sub:
    if r["spec"] in seen: continue
    seen.add(r["spec"]); out.append(r)
with open("results/30fc_followup/sub107_signs.txt", "w") as f:
    for r in out:
        m0, m1 = parts(r["spec"])
        for a in (1, -1):
            for b in (1, -1):
                f.write(f"[16 {(a*m0)&0xffffffff:08x} 15 {(b*m1)&0xffffffff:08x} 15]\n")
PY
$B exact --bits 32 --list "$D/top50_signs.txt" --bic --out "$D/top50_signs_exact.csv"
$B exact --bits 32 --list "$D/top50_crosssign.txt" --out "$D/top50_crosssign_exact.csv"
$B exact --bits 32 --list "$D/sub107_signs.txt" --out "$D/sub107_signs_exact.csv"
python analysis/signed_core_bic.py "$D/sub107_signs_exact.csv" "$D/signed_core_bic.json"

# 3b. cross the 60 best local m0 values with the 60 best local m1 values,
# then add all four sign combinations
say "local multiplier cross"
python analysis/cross_local_multipliers.py "$D/cross_local" 60
$B exact --bits 32 --list "$D/cross_local/cross.txt" --out "$D/cross_local/exact.csv"
$B exact --bits 32 --list "$D/cross_local/cross_signs.txt" --out "$D/cross_local/exact_signs.csv"

# 4. races: both records (8 seeds), their near neighbours and sign variants
say "races"
for s in 1 2 3 4 5 6 7 8; do
  [ -f "$D/races/nb_s$s.csv" ] || $B race --bits 32 --start "$N" --iters 25 --patience 6 \
      --neighbors 96 --seed "$s" --fix-shifts --out "$D/races/nb_s$s.csv" > "$D/races/nb_s$s.log" 2>&1
done
i=0
for start in "$U" "[16 c7032ab3 15 2e35cb29 15]" "[16 cf032ab3 15 d1ca34d7 15]" \
             "[16 30fcd54d 15 2e35cb29 15]" "[16 c7032ab3 15 51ca34d7 15]" \
             "[16 47032ab3 15 d1ca34d7 15]"; do
  i=$((i+1))
  for s in 1 2 3; do
    n="alt${i}_s$s"
    [ -f "$D/races/$n.csv" ] || $B race --bits 32 --start "$start" --iters 25 --patience 6 \
        --neighbors 96 --seed "$s" --fix-shifts --out "$D/races/$n.csv" > "$D/races/$n.log" 2>&1
  done
done

# 5. exhaustive high-16-bit sweep of each multiplier (16 x 4096 specs)
say "hi16 sweeps"
python - <<'PY'
import os
for tag, m0, m1 in (("m1", 0xc7032ab3, 0xd1ca34d7), ("m0", 0xc7032ab3, 0xd1ca34d7)):
    d = f"results/30fc_followup/hi16_{tag}"
    os.makedirs(d, exist_ok=True)
    for k in range(8):
        with open(f"{d}/c{k}.txt", "w") as f:
            for b in range(k*8192, (k+1)*8192):
                a, c = m0, m1
                if tag == "m0": a = (m0 & 0xffff) | (b << 16)
                else: c = (m1 & 0xffff) | (b << 16)
                f.write(f"[16 {a:08x} 15 {c:08x} 15]\n")
PY
for tag in m1 m0; do
  for k in 0 1 2 3 4 5 6 7; do
    [ -f "$D/hi16_$tag/c$k.csv" ] || $B exact --bits 32 --list "$D/hi16_$tag/c$k.txt" --out "$D/hi16_$tag/c$k.csv"
  done
done
say "done"
