"""F79: held-out test of the split high-half rule (core_gen.HIGH_RULES).

The rule was read off the five exhaustive high-half scans of F77/F78. This
tests it on cores those scans never saw. For each test core, K high-half pairs
come from each arm:
  random  h0, h1 uniform 16-bit
  split   h0 from the m0 rule set, h1 from the m1 rule set (the F79 rule)
  same    both from the m1 rule (dense NAF, short runs: F71's core rule applied
          to both words, as an undirected generator would)
Test cores: the best word pair of the N best folded 16/15/15 cores in
explored32.csv, skipping the scanned anchors' cores, plus N pairs from F72's
generated class (CoreGen seed 79).

Scores come from `mixlab exact --list` (CLAUDE.md); Python builds specs and
does statistics.

Usage (repository root):
  python analysis/high_rule_test.py run [--n 16] [--k 64]
  python analysis/high_rule_test.py summary
Output: results/high_rule_test/ (specs.csv = core,arm,spec; exact.csv; summary.txt).
"""
import csv, math, os, random, statistics, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import CoreGen, fold, high_words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
OUT = ROOT / "results" / "high_rule_test"
SCANNED = {(fold(0x2ab3), fold(0x34d7)), (fold(0xb335), fold(0x4b97)), (fold(0x2ab3), fold(0x49a5))}
ARMS = ("random", "split", "same")


def opt(name, default):
    return int(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def known_cores(n):
    best = {}
    for r in csv.DictReader(explored32_io.open_all()):
        if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
            continue
        m0, m1, b = int(r["m0"], 16), int(r["m1"], 16), float(r["bias"])
        k = (fold(m0), fold(m1))
        if k not in SCANNED and (k not in best or b < best[k][0]):
            best[k] = (b, m0 & 0xFFFF, m1 & 0xFFFF)
    return [(a, c) for _, a, c in sorted(best.values())[:n]]


def run():
    n, k = opt("--n", 16), opt("--k", 64)
    OUT.mkdir(parents=True, exist_ok=True)
    cores = [("known", a, b) for a, b in known_cores(n)]
    cores += [("class", a, b) for a, b in CoreGen(seed=79).pairs(n) if (fold(a), fold(b)) not in SCANNED]
    rng = random.Random(7901)
    rows = []
    for src, a, b in cores:
        p0, p1, q0 = high_words("m0", a), high_words("m1", b), high_words("m1", a)
        draw = {"random": lambda: (rng.getrandbits(16), rng.getrandbits(16)),
                "split": lambda: (rng.choice(p0), rng.choice(p1)),
                "same": lambda: (rng.choice(q0), rng.choice(p1))}
        for arm in ARMS:
            seen = set()
            while len(seen) < k:
                seen.add(draw[arm]())
            for h0, h1 in sorted(seen):
                rows.append((f"{src}:{a:04x}/{b:04x}", arm, f"[16 {h0 << 16 | a:08x} 15 {h1 << 16 | b:08x} 15]"))
    with open(OUT / "specs.csv", "w", newline="\n") as f:
        f.write("core,arm,spec\n" + "".join(f"{c},{a},{s}\n" for c, a, s in rows))
    specs = sorted({s for _, _, s in rows})
    (OUT / "specs.txt").write_text("\n".join(specs) + "\n")
    print(f"{len(cores)} cores x {len(ARMS)} arms x {k} = {len(rows)} rows, {len(specs)} distinct specs")
    subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(OUT / "specs.txt"),
                    "--out", str(OUT / "exact.csv")], check=True, stdout=subprocess.DEVNULL)
    (OUT / "specs.txt").unlink()
    summary()


def summary():
    sc = {r["spec"]: float(r["bias"]) for r in csv.DictReader(open(OUT / "exact.csv", newline=""))}
    by = {}
    for r in csv.DictReader(open(OUT / "specs.csv", newline="")):
        by.setdefault(r["core"], {}).setdefault(r["arm"], []).append(sc[r["spec"]])
    L = ["core  " + "  ".join(f"{a:>6s} med / best" for a in ARMS)]
    for c, d in by.items():
        L.append(f"{c:18s} " + "  ".join(f"{statistics.median(d[a]):.4f} / {min(d[a]):.4f}" for a in ARMS))
    for grp in ("known", "class", ""):
        cs = [c for c in by if c.startswith(grp)]
        L.append(f"\n{grp or 'all'} ({len(cs)} cores), against random:")
        for a in ARMS[1:]:
            dm = [math.log(statistics.median(by[c][a]) / statistics.median(by[c]["random"])) for c in cs]
            db = [math.log(min(by[c][a]) / min(by[c]["random"])) for c in cs]
            q = [sum(x <= sorted(by[c]["random"])[len(by[c]["random"]) // 10] for x in by[c][a]) / len(by[c][a]) for c in cs]
            L.append(f"  {a:6s} median lower for {sum(x < 0 for x in dm)}/{len(cs)} (mean log ratio {statistics.fmean(dm):+.3f}); "
                     f"best lower for {sum(x < 0 for x in db)}/{len(cs)} (mean {statistics.fmean(db):+.3f}); "
                     f"share below random's 10% quantile {statistics.fmean(q):.3f}")
        d2 = [math.log(min(by[c]["split"]) / min(by[c]["same"])) for c in cs]
        dm2 = [math.log(statistics.median(by[c]["split"]) / statistics.median(by[c]["same"])) for c in cs]
        L.append(f"  split vs same: median lower for {sum(x < 0 for x in dm2)}/{len(cs)} ({statistics.fmean(dm2):+.3f}), "
                 f"best lower for {sum(x < 0 for x in d2)}/{len(cs)} ({statistics.fmean(d2):+.3f})")
    allb = sorted(sc.items(), key=lambda kv: kv[1])
    L.append(f"\nbelow 0.10704: {sum(b < 0.10704 for _, b in allb)}; best: " + ", ".join(f"{s} {b:.5f}" for s, b in allb[:5]))
    txt = "\n".join(L)
    (OUT / "summary.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    {"run": run, "summary": summary}[sys.argv[1]]()
