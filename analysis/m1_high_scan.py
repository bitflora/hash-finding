"""F77: hold m0 and the low 16 bits of m1 fixed, score all 65,536 high halves of m1 exactly.

F76 found that inside F72's core class most of a core's quality comes from the
high half it carries. This maps that dimension completely for a few anchors:
  [16 M0 15 (h << 16 | C1) 15] for h = 0 .. 0xffff.

Scores come from `mixlab exact --list` (CLAUDE.md); Python builds the specs,
runs mixlab chunk by chunk and does statistics.

Usage (repository root):
  python analysis/m1_high_scan.py run NAME M0 C1     # e.g. run rec c7032ab3 34d7 (resumable)
  python analysis/m1_high_scan.py run0 NAME M1 C0    # F78: scan m0's high half, [16 h:C0 15 M1 15]
  python analysis/m1_high_scan.py analyze NAME [NAME ...]
State: results/m1_high_scan/NAME/ (chunks/, scan.csv, good.csv = every spec below 0.115,
analysis.txt).
"""
import csv, math, os, statistics, subprocess, sys, time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import naf16  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EXE = ".exe" if os.name == "nt" else ""
MIXLAB = Path(os.environ.get("MIXLAB", ROOT / "harness" / "target" / "racebin" / f"mixlab{EXE}"))
R = ROOT / "results" / "m1_high_scan"
CHUNK = 4096


def run(name, m0, c1, scan="m1"):
    """scan m1: m0 fixed, m1 = h:c1. scan m0: (m0, c1) are read as (m1, c0), m0 = h:c0."""
    d = R / name
    c = d / "chunks"
    c.mkdir(parents=True, exist_ok=True)
    if scan == "m1":
        (d / "anchor.txt").write_text(f"m0 {m0}\nc1 {c1}\n")
    else:
        (d / "anchor.txt").write_text(f"m1 {m0}\nc0 {c1}\n")
    m0, c1 = int(m0, 16), int(c1, 16)
    spec = ((lambda h: f"[16 {m0:08x} 15 {h << 16 | c1:08x} 15]") if scan == "m1"
            else (lambda h: f"[16 {h << 16 | c1:08x} 15 {m0:08x} 15]"))
    col = 3 if scan == "m1" else 1
    for k in range(65536 // CHUNK):
        out = c / f"c{k:02d}.csv"
        if out.exists():
            continue
        lst = c / f"c{k:02d}.txt"
        lst.write_text("".join(spec(h) + "\n" for h in range(k * CHUNK, (k + 1) * CHUNK)))
        t = time.time()
        subprocess.run([str(MIXLAB), "exact", "--bits", "32", "--list", str(lst), "--out", str(c / "part.tmp")],
                       check=True, stdout=subprocess.DEVNULL)
        (c / "part.tmp").replace(out)
        print(f"{time.strftime('%F %T')} {name} chunk {k} [{time.time() - t:.0f}s]", flush=True)
    rows = []
    for p in sorted(c.glob("c*.csv")):
        for r in csv.DictReader(open(p, newline="")):
            rows.append((int(r["spec"].split()[col], 16) >> 16, float(r["bias"]), r["spec"]))
    rows.sort()
    with open(d / "scan.csv", "w", newline="\n") as f:
        f.write("h,bias\n" + "".join(f"{h:04x},{b!r}\n" for h, b, _ in rows))
    with open(d / "good.csv", "w", newline="\n") as f:  # exact CSV that collect_explored32.py reads
        f.write("spec,bias\n" + "".join(f"{s},{b!r}\n" for _, b, s in sorted(rows, key=lambda x: x[1]) if b < 0.115))
    print(f"{name}: {len(rows)} high halves -> {d / 'scan.csv'}")


def snaf(x16):
    return len(naf16(x16))


def spearman(x, y):
    def rk(v):
        o = sorted(range(len(v)), key=v.__getitem__)
        r = [0] * len(v)
        for i, j in enumerate(o):
            r[j] = i
        return r
    a, b = rk(x), rk(y)
    m = (len(a) - 1) / 2
    return sum((p - m) * (q - m) for p, q in zip(a, b)) / sum((p - m) ** 2 for p in a)


def analyze(name):
    d = R / name
    anc = dict(l.split() for l in (d / "anchor.txt").read_text().splitlines())
    B = {}
    for r in csv.DictReader(open(d / "scan.csv", newline="")):
        B[int(r["h"], 16)] = float(r["bias"])
    L = {h: math.log(b) for h, b in B.items()}
    hs = sorted(B, key=B.get)
    v = sorted(B.values())
    which = "m1" if "c1" in anc else "m0"
    low = anc["c1"] if which == "m1" else anc["c0"]
    out = [f"{name}: " + (f"m0 {anc['m0']}, m1 = h:{low}" if which == "m1" else f"m0 = h:{low}, m1 {anc['m1']}")
           + f", {len(B)} high halves",
           "quantiles min/0.1%/1%/10%/50%/90%: " + " ".join(f"{v[int(q * (len(v) - 1))]:.5f}" for q in (0, .001, .01, .1, .5, .9)),
           f"below 0.10704: {sum(x < 0.10704 for x in v)}, below 0.115: {sum(x < 0.115 for x in v)}",
           "best 15: " + " ".join(f"{h:04x}:{B[h]:.5f}" for h in hs[:15])]
    # which bits of h matter: mean |log change| when that bit flips
    out.append(f"mean |delta log bias| per flipped bit of h (bit 0 = {which} bit 16):")
    out.append("  " + " ".join(f"{i}:{statistics.fmean(abs(L[h] - L[h ^ (1 << i)]) for h in range(0, 65536, 3)):.2f}"
                               for i in range(16)))
    # two-way decomposition: top byte x low byte of h
    g = statistics.fmean(L.values())
    rt, rl = defaultdict(list), defaultdict(list)
    for h, x in L.items():
        rt[h >> 8].append(x); rl[h & 255].append(x)
    tot = sum((x - g) ** 2 for x in L.values())
    st = sum(len(x) * (statistics.fmean(x) - g) ** 2 for x in rt.values())
    sl = sum(len(x) * (statistics.fmean(x) - g) ** 2 for x in rl.values())
    out.append(f"log-bias variance: top byte ({which} bits 24-31) {st / tot:.3f}, byte 2 (bits 16-23) {sl / tot:.3f}, "
               f"interaction {1 - (st + sl) / tot:.3f}")
    # same, finer: each nibble of h as a main effect
    for w, lab in ((4, "nibble"), (2, "2-bit group")):
        parts = []
        for s in range(0, 16, w):
            grp = defaultdict(list)
            for h, x in L.items():
                grp[(h >> s) & ((1 << w) - 1)].append(x)
            parts.append(sum(len(x) * (statistics.fmean(x) - g) ** 2 for x in grp.values()) / tot)
        out.append(f"main effect per {lab} (low to high): " + " ".join(f"{p:.3f}" for p in parts)
                   + f"  sum {sum(parts):.3f}")
    # word-level features of the full m1
    c1 = int(low, 16)
    hl = list(B)
    feats = {
        "popcount(h)": lambda h: bin(h).count("1"),
        "snaf(h)": snaf,
        f"snaf({which} bits 8-23)": lambda h: snaf(((h << 16 | c1) >> 8) & 0xFFFF),
        f"snaf({which} >> 16 incl. carry from low half)": lambda h: len(naf32(h << 16 | c1)) - len(naf16(c1)),
        "longest run in h": lambda h: longest_run16(h),
    }
    for n, f in feats.items():
        out.append(f"Spearman(log bias, {n}): {spearman([f(h) for h in hl], [L[h] for h in hl]):+.3f}")
    txt = "\n".join(out)
    (d / "analysis.txt").write_text(txt + "\n")
    print(txt + "\n")


def naf32(c):
    c &= 0xFFFFFFFF
    o = []
    for i in range(32):
        if c == 0:
            break
        if c & 1:
            z = 2 - (c & 3)
            o.append((i, z))
            c -= z
        c >>= 1
    return o


def longest_run16(x):
    best = cur = 1
    for i in range(1, 16):
        cur = cur + 1 if ((x >> i) & 1) == ((x >> (i - 1)) & 1) else 1
        best = max(best, cur)
    return best


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(*sys.argv[2:5])
    elif sys.argv[1] == "run0":
        run(*sys.argv[2:5], scan="m0")
    else:
        for n in sys.argv[2:]:
            analyze(n)
