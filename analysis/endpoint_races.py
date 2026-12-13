"""F84: race from exactly descended endpoints, then descend every new core a race reaches.

F80-F83 polished high halves by exact byte-2 descent, which never moves a core
(the low 16 bits). Races move every bit, so they can find a core move that the
old races missed while their high halves were still unpolished.

  seeds    the best descended endpoints in results/byte2_search (every steps.csv),
           one per exact (c0, c1) pair, below --max (default 0.1000), best first,
           at most --n (default 16)
  races    from each endpoint: seeds 1-6 at --neighbors 96 (F74's settings) and
           seeds 7-9 at --neighbors 256 (wider), all --fix-shifts
  descend  every race winner whose exact low halves (c0, c1) differ from its
           start's and have never been descended, with race score < --desc (0.105):
           F80's descent (byte2_search.descend) into results/byte2_search/race_desc/

Races are mixlab's (`mixlab race`); exact scores come from mixlab (CLAUDE.md).
Resumable: finished races (a 'best' line in their log) and descents are not rerun.
Output: results/endpoint_races_2026_12_12/<c0>_<c1>/s<seed>.{csv,log}, races.csv,
        descents.csv.

Usage: python analysis/endpoint_races.py [--n 16] [--max 0.1000] [--desc 0.105]
"""
import csv, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import byte2_search as b2  # noqa: E402

ROOT = b2.ROOT
OUT = ROOT / "results" / "endpoint_races_2026_12_12"
SEEDS = [(s, 96) for s in range(1, 7)] + [(s, 256) for s in range(7, 10)]


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def words(spec):
    p = spec.strip("[]").split()
    return int(p[1], 16), int(p[3], 16)


def descended():
    """{(c0, c1) exact low halves: (bias, end spec)} over every finished descent."""
    out = {}
    for p in (ROOT / "results" / "byte2_search").rglob("steps.csv"):
        rows = list(csv.DictReader(open(p, newline="")))
        if not rows:
            continue
        s, b = rows[-1]["spec"], float(rows[-1]["bias"])
        m0, m1 = words(s)
        k = (m0 & 0xFFFF, m1 & 0xFFFF)
        if k not in out or b < out[k][0]:
            out[k] = (b, s)
    return out


def race(start, d, seed, k):
    log = d / f"s{seed}.log"
    if not (log.exists() and re.search(r"^best ", log.read_text(), re.M)):
        with open(log, "w") as f:
            subprocess.run([str(b2.MIXLAB), "race", "--bits", "32", "--start", start, "--iters", "25",
                            "--patience", "6", "--neighbors", str(k), "--seed", str(seed), "--fix-shifts",
                            "--out", str(d / f"s{seed}.csv")], stdout=f, stderr=subprocess.STDOUT, check=True)
    m = re.search(r"^best (\[[^\]]*\])\s+score ([0-9.]+)", log.read_text(), re.M)
    return m.group(1), float(m.group(2))


def main():
    n, mx, dmax = arg("--n", 16), arg("--max", 0.1000), arg("--desc", 0.105)
    OUT.mkdir(parents=True, exist_ok=True)
    seen = descended()
    # one endpoint per exact (c0, c1): the sign of a core matters (F70, F83)
    starts = sorted(v for v in seen.values() if v[0] < mx)[:n]
    print(f"{len(starts)} endpoints below {mx}", flush=True)
    rows = []
    for b, s in starts:
        m0, m1 = words(s)
        d = OUT / f"{m0 & 0xFFFF:04x}_{m1 & 0xFFFF:04x}"
        d.mkdir(exist_ok=True)
        with ThreadPoolExecutor(3) as ex:
            res = list(ex.map(lambda sk: race(s, d, *sk), SEEDS))
        for (seed, k), (w, wb) in zip(SEEDS, res):
            rows.append((s, b, seed, k, w, wb))
        print(f"{s} {b:.5f}: " + " ".join(f"{wb:.5f}" + ("*" if w != s else "") for w, wb in res), flush=True)
        with open(OUT / "races.csv", "w", newline="\n") as f:
            f.write("start,start_bias,seed,neighbors,winner,winner_score\n")
            f.writelines(f"{a},{c!r},{e},{g},{h},{i!r}\n" for a, c, e, g, h, i in rows)
    # descend new cores
    todo = {}
    for s, b, seed, k, w, wb in rows:
        (a0, a1), (w0, w1) = words(s), words(w)
        key = (w0 & 0xFFFF, w1 & 0xFFFF)
        if key != (a0 & 0xFFFF, a1 & 0xFFFF) and key not in seen and wb < dmax:
            if key not in todo or wb < todo[key][1]:
                todo[key] = (w, wb, s)
    print(f"{len(todo)} new cores to descend", flush=True)
    drows = []
    for (c0, c1), (w, wb, s) in sorted(todo.items(), key=lambda kv: kv[1][1]):
        name = f"race_desc/{c0:04x}_{c1:04x}"
        e = b2.endpoint(name)
        if e is None:
            m0, m1 = words(w)
            b2.descend(name, m0, m1)
            e = b2.endpoint(name)
        drows.append((s, w, wb, e[1]["spec"], float(e[1]["bias"])))
        with open(OUT / "descents.csv", "w", newline="\n") as f:
            f.write("race_start,race_winner,race_score,end_spec,end_bias\n")
            f.writelines(f"{a},{c},{d!r},{e_},{g!r}\n" for a, c, d, e_, g in drows)


if __name__ == "__main__":
    main()
