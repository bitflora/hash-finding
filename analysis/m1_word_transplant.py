"""F75: does the m1 word ?d164b97 / ?d164ba7 carry to other good m0 multipliers?

F74 saw the m1 words cd164b97, ad164b97, 4d164ba7 and ed164ba7 give sub-0.105
16/15/15 mixers under four different m0 cores. This crosses the best m0 words
with that m1 family and with control m1 words, and scores every pair exactly.

  m0 set   the best m0 word of each of the N best folded m0 cores among 16/15/15
           mixers in explored32.csv, plus the record's c7032ab3 and 30fcd54d.
  test m1  X d164 b97 and X d164 ba7 for every top nibble X (32 words).
  control  the best m1 word of each of the K best folded m1 cores whose low 16
           bits are not 4b97 / 4ba7 (fold equal), e.g. the record's d1ca34d7.

Scores come from `mixlab exact --list` (CLAUDE.md: Python only builds specs and
reads scores).

Usage (repository root):
  python analysis/m1_word_transplant.py run      [--n 40] [--k 8]
  python analysis/m1_word_transplant.py summary
Output: results/m1_word_transplant/ (specs.txt, exact.csv, sets.csv, summary.txt).
"""
import csv, os, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
OUT = ROOT / "results" / "m1_word_transplant"
M16 = 0xFFFF
FAMILY_LOW = (0x4b97, 0x4ba7)
EXTRA_M0 = (0xc7032ab3, 0x30fcd54d)


def opt(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def fold(c):
    return min(c & M16, (-c) & M16)


def known():
    """(m0, m1) -> bias for every 16/15/15 spec in explored32.csv."""
    d = {}
    with explored32_io.open_all() as f:
        for r in csv.DictReader(f):
            if (r["s0"], r["s1"], r["s2"]) == ("16", "15", "15"):
                d[(int(r["m0"], 16), int(r["m1"], 16))] = float(r["bias"])
    return d


def best_by(d, idx, key):
    """For each key(word) keep the word with the lowest bias: {key: (bias, word)}."""
    best = {}
    for pair, b in d.items():
        w = pair[idx]
        k = key(w)
        if k not in best or b < best[k][0]:
            best[k] = (b, w)
    return best


def is_family(w):
    return (w & 0x0FFFFFFF) in {0x0d160000 | lo for lo in FAMILY_LOW}


def run():
    n, k = int(opt("--n", 40)), int(opt("--k", 8))
    OUT.mkdir(parents=True, exist_ok=True)
    d = known()
    own0 = best_by(d, 0, lambda w: w)              # word -> best bias with any m1
    cores0 = sorted(best_by(d, 0, fold).values())[:n]
    m0s = [w for _, w in cores0] + [w for w in EXTRA_M0 if w not in {x for _, x in cores0}]
    test = [(x << 28) | 0x0d160000 | lo for lo in FAMILY_LOW for x in range(16)]
    fam_folds = {fold(lo) for lo in FAMILY_LOW}
    cores1 = sorted(v for c, v in best_by(d, 1, fold).items() if c not in fam_folds)[:k]
    ctl = [w for _, w in cores1]
    with open(OUT / "sets.csv", "w", newline="\n") as f:
        f.write("role,word,fold,own_best\n")
        for w in m0s:
            f.write(f"m0,{w:08x},{fold(w):04x},{own0[w][0] if w in own0 else ''}\n")
        for w in test:
            f.write(f"test,{w:08x},{fold(w):04x},\n")
        for b, w in cores1:
            f.write(f"control,{w:08x},{fold(w):04x},{b}\n")
    specs = [f"[16 {a:08x} 15 {b:08x} 15]" for a in m0s for b in test + ctl]
    (OUT / "specs.txt").write_text("\n".join(specs) + "\n")
    print(f"{len(m0s)} m0 x ({len(test)} test + {len(ctl)} control) = {len(specs)} specs")
    subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(OUT / "specs.txt"),
                    "--out", str(OUT / "exact.csv")], check=True)
    summary()


def summary():
    sets = list(csv.DictReader(open(OUT / "sets.csv", newline="")))
    ctl = {int(r["word"], 16) for r in sets if r["role"] == "control"}
    own = {int(r["word"], 16): float(r["own_best"]) for r in sets if r["role"] == "m0" and r["own_best"]}
    sc = {}
    for r in csv.DictReader(open(OUT / "exact.csv", newline="")):
        p = r["spec"].strip("[]").split()
        sc[(int(p[1], 16), int(p[3], 16))] = float(r["bias"])
    m0s = [int(r["word"], 16) for r in sets if r["role"] == "m0"]
    lines = ["m0 (fold)  own_best  best_family (m1)  best_control (m1)  family_median  control_median"]
    fam_win = beat_own = 0
    rows = []
    for a in m0s:
        fam = sorted((b, m1) for (x, m1), b in sc.items() if x == a and is_family(m1))
        cc = sorted((b, m1) for (x, m1), b in sc.items() if x == a and m1 in ctl)
        med = lambda v: v[len(v) // 2][0]
        fam_win += fam[0][0] < cc[0][0]
        beat_own += a in own and fam[0][0] < own[a]
        rows.append((fam[0][0], a, fam, cc))
        lines.append(f"{a:08x} ({fold(a):04x})  {own.get(a, float('nan')):.5f}  {fam[0][0]:.5f} ({fam[0][1]:08x})"
                     f"  {cc[0][0]:.5f} ({cc[0][1]:08x})  {med(fam):.4f}  {med(cc):.4f}")
    lines.append(f"\nfamily best < control best for {fam_win} of {len(m0s)} m0 words; "
                 f"family best < the m0's own best known for {beat_own}")
    allb = sorted((b, f"[16 {a:08x} 15 {m1:08x} 15]") for (a, m1), b in sc.items())
    lines.append(f"below 0.10704: {sum(b < 0.10704 for b, _ in allb)} "
                 f"(family {sum(b < 0.10704 and is_family(int(s.split()[3], 16)) for b, s in allb)})")
    lines += [f"  {b:.8f} {s}" for b, s in allb[:15]]
    txt = "\n".join(lines)
    (OUT / "summary.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]]()
