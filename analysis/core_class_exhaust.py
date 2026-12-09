"""F76: score every core pair of F72's generator class exactly, no sampling.

The class is c0 in `even8` (c0 = sum_{i<8} +-4^i) x c1 in `w7:14` (7 signed
digits, gaps 2-3, top digit at 2^14), up to negation: 128 x 960 = 122,880
folded pairs. Every pair is scored at 16/15/15 with the same H fixed high-half
pairs: the first H of the 16 used by F71's replication and F72's shape test
(seeds 501/502, analysis/core_gen_test.py), so the scores compare with theirs.
Core quality is the median over the H high pairs.

Scores come from `mixlab exact --list` (CLAUDE.md). Python builds the specs,
runs mixlab chunk by chunk and summarises.

Usage (repository root):
  python analysis/core_class_exhaust.py build [--highs 4] [--chunk 4096]
  python analysis/core_class_exhaust.py run          # resumable: skips finished chunks
  python analysis/core_class_exhaust.py collect      # pairs.csv (one row per core pair)
State: results/core_class_exhaust/ (chunks/ hold specs and exact CSVs).
"""
import csv, os, random, statistics, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import fold, shape_words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
D = ROOT / "results" / "core_class_exhaust"
C = D / "chunks"


def opt(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def f72_highs():
    """The 16 high-half pairs of core_gen_test.py / core_quality_replicate.py, in order."""
    out = []
    for seed in (501, 502):
        h = random.Random(seed)
        out += [(h.getrandbits(16), h.getrandbits(16)) for _ in range(8)]
    return out


def classes():
    c0 = sorted({fold(w) for w in shape_words("even8")})
    c1 = sorted({fold(w) for w in shape_words("w7:14")})
    return c0, c1


def build():
    H, chunk = opt("--highs", 4), opt("--chunk", 4096)
    c0, c1 = classes()
    highs = f72_highs()[:H]
    C.mkdir(parents=True, exist_ok=True)
    with open(D / "highs.csv", "w", newline="\n") as f:
        f.write("h,h0,h1\n" + "".join(f"{i},{a:04x},{b:04x}\n" for i, (a, b) in enumerate(highs)))
    # high pair outermost, so every finished chunk set is a complete pass at that high pair
    specs = [f"[16 {h0:04x}{a:04x} 15 {h1:04x}{b:04x} 15]" for h0, h1 in highs for a in c0 for b in c1]
    for i in range(0, len(specs), chunk):
        (C / f"c{i // chunk:04d}.txt").write_text("\n".join(specs[i:i + chunk]) + "\n")
    print(f"{len(c0)} c0 x {len(c1)} c1 x {H} highs = {len(specs)} specs in {-(-len(specs) // chunk)} chunks")


def run():
    todo = [p for p in sorted(C.glob("c*.txt")) if not p.with_suffix(".csv").exists()]
    for k, p in enumerate(todo):
        t = time.time()
        tmp = p.with_suffix(".part")
        subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(p), "--out", str(tmp)],
                       check=True, stdout=subprocess.DEVNULL)
        tmp.replace(p.with_suffix(".csv"))
        print(f"{time.strftime('%F %T')} {p.name} done [{time.time() - t:.0f}s], {len(todo) - k - 1} left", flush=True)


def collect():
    highs = {(int(r["h0"], 16), int(r["h1"], 16)): int(r["h"]) for r in csv.DictReader(open(D / "highs.csv"))}
    H = len(highs)
    sc = {}
    for p in sorted(C.glob("c*.csv")):
        for r in csv.DictReader(open(p, newline="")):
            s = r["spec"].strip("[]").split()
            m0, m1 = int(s[1], 16), int(s[3], 16)
            h = highs[(m0 >> 16, m1 >> 16)]
            sc.setdefault((m0 & 0xFFFF, m1 & 0xFFFF), [None] * H)[h] = float(r["bias"])
    full = {k: v for k, v in sc.items() if None not in v}
    with open(D / "pairs.csv", "w", newline="\n") as f:
        f.write("c0,c1," + ",".join(f"b{i}" for i in range(H)) + ",median\n")
        for (a, b), v in sorted(full.items(), key=lambda kv: statistics.median(kv[1])):
            f.write(f"{a:04x},{b:04x}," + ",".join(f"{x:.6f}" for x in v) + f",{statistics.median(v):.6f}\n")
    print(f"{len(full)} complete pairs of {len(sc)} -> {D / 'pairs.csv'}")


if __name__ == "__main__":
    {"build": build, "run": run, "collect": collect}[sys.argv[1]]()
