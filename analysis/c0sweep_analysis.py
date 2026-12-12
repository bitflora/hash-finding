"""F83: summarise byte2_search.py c0sweep runs (statistics on mixlab's exact scores only).

For each sweep (results/byte2_search/c0sweep_<m1>/sweep.csv):
  * every descended c0 with its best previously known 16/15/15 spec on the same
    exact (c0, c1) low halves and on the same folded core (from explored32.csv,
    which must be collected BEFORE the sweep's scores are added -- pass the old
    file with --before);
  * Spearman between prepass score and descended score;
  * prepass rank of the c0 words whose folded core is known below 0.100.
Writes results/byte2_search/c0sweep_analysis.txt.

Usage: python analysis/c0sweep_analysis.py --before OLD_EXPLORED32_CSV
"""
import csv, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_gen import fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
R = ROOT / "results" / "byte2_search"


def rank(v):
    o = sorted(range(len(v)), key=v.__getitem__)
    r = [0] * len(v)
    for i, j in enumerate(o):
        r[j] = i
    return r


def spearman(a, b):
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** .5
    vb = sum((y - mb) ** 2 for y in rb) ** .5
    return cov / (va * vb)


def main():
    before = Path(sys.argv[sys.argv.index("--before") + 1])
    exact, folded = {}, {}
    for r in csv.DictReader(open(before, newline="")):
        if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
            continue
        m0, m1, b = int(r["m0"], 16), int(r["m1"], 16), float(r["bias"])
        for d, k in ((exact, (m0 & 0xFFFF, m1 & 0xFFFF)), (folded, (fold(m0), fold(m1)))):
            if k not in d or b < d[k][0]:
                d[k] = (b, f"[16 {m0:08x} 15 {m1:08x} 15]")
    out = []
    for p in sorted(R.glob("c0sweep_*/sweep.csv")):
        rows = list(csv.DictReader(open(p, newline="")))
        m1 = int(p.parent.name.split("_")[1], 16)
        c1 = m1 & 0xFFFF
        out.append(f"== m1 {m1:08x} (c1 {c1:04x}, folded {fold(c1):04x})")
        done = [r for r in rows if r["end_bias"]]
        out.append(f"{'rank':>4} {'c0':>4} {'prepass':>8} {'descent':>8} {'known(exact)':>12} {'known(fold)':>11}  end spec")
        for r in sorted(done, key=lambda r: float(r["end_bias"])):
            c0 = int(r["c0"], 16)
            ke = exact.get((c0, c1), (float("nan"), ""))[0]
            kf = folded.get((fold(c0), fold(c1)), (float("nan"), ""))[0]
            prev = min((x for x in (ke, kf) if x == x), default=float("inf"))  # nan = never seen
            flag = " NEW-BEST-CORE" if float(r["end_bias"]) < prev - 1e-12 else ""
            out.append(f"{r['prepass_rank']:>4} {r['c0']:>4} {float(r['prepass_bias']):8.5f} {float(r['end_bias']):8.5f}"
                       f" {ke:12.5f} {kf:11.5f}  {r['end_spec']}{flag}")
        pb = [float(r["prepass_bias"]) for r in done]
        eb = [float(r["end_bias"]) for r in done]
        out.append(f"Spearman(prepass, descent) over {len(done)}: {spearman(pb, eb):+.2f}")
        good = [(int(r["prepass_rank"]), r["c0"], folded[(fold(int(r['c0'], 16)), fold(c1))][0])
                for r in rows if (fold(int(r["c0"], 16)), fold(c1)) in folded
                and folded[(fold(int(r["c0"], 16)), fold(c1))][0] < 0.100]
        out.append("prepass rank of c0 words whose folded core was known below 0.100: "
                   + ", ".join(f"{c}@{k} ({b:.5f})" for k, c, b in good))
        out.append("")
    txt = "\n".join(out)
    (R / "c0sweep_analysis.txt").write_text(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
