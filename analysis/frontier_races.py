"""F93: the low-s2 frontier (16/15/14, 16/15/13, 16/15/12) with today's pipeline.

The README's low-|corr| points at s2 = 12-14 were last moved by F55/F60 (2026-11-30),
before F70's sign escape, F80's exact byte-2 descent and the cores found in F82-F91.
F54/F55/F92 found transplanted 16/15/15 cores race best at other shifts, and F92 found
descents take 0.004-0.011 off templates whose race winners were never polished.

Per template (all `--fix-shifts`, seed 1, campaign.py defaults: 25 iterations,
patience 6, 96 neighbours, unconstrained bias):
  known  the README frontier specs at that s2, plus the template's best bias in explored32
  core   the 32 best folded 16/15/15 cores' best specs, s2 swapped in
  gen    8 CoreGen pairs (seed 93) with CoreGen.high_pair high halves
Then F80's exact descent from: each template's 4 best race winners on distinct folded
cores, and each README frontier spec. Each descent endpoint's sign twins (-m0, -m1)
are descended too (F70/F88: a sign flip is the move races and descents miss).
Finally every race winner, descent endpoint and descent spec below the template's
cut gets exact BIC, and `summary` prints each template's bias/max|corr| Pareto set.

Usage (repository root; there is no --help):
  python analysis/frontier_races.py jobs
  CAMPAIGN_DIR=results/frontier_races/campaign python analysis/campaign.py run
  python analysis/frontier_races.py descend      # resumable
  python analysis/frontier_races.py bic          # exact BIC via mixlab exact --bic (resumable)
  python analysis/frontier_races.py summary
Scores come from mixlab (races, byte2_search descents, exact --bic); Python only picks
starts and computes the Pareto set over mixlab's numbers.
"""
import csv, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402
import byte2_search  # noqa: E402
from core_gen import CoreGen, fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results" / "frontier_races"
CAMP = D / "campaign"
TEMPLATES = ["16/15/14", "16/15/13", "16/15/12"]
FRONTIER = {  # README low-correlation table, 2026-12-20
    "16/15/14": [(0x750732cb, 0x42d72537), (0x760f3553, 0x26521a93)],
    "16/15/13": [(0xefbf2ab3, 0x69b22d37)],
    "16/15/12": [(0x7008cccb, 0xc990b597), (0xf0094ccb, 0x2e90b597),
                 (0x7470aaad, 0x3e521593), (0xf83cd553, 0x9acb1ad9)],
}
CUT = {"16/15/14": 0.135, "16/15/13": 0.140, "16/15/12": 0.160}  # descent specs that get BIC
NCORE, NGEN, PER = 32, 8, 4
BIC_BIN = ROOT / "harness" / "target" / "release" / "mixlab.exe"  # has `exact --bic`


def best_specs():
    tbest, cbest = {}, {}
    for r in csv.DictReader(explored32_io.open_all()):
        t, b = f"{r['s0']}/{r['s1']}/{r['s2']}", float(r["bias"])
        m0, m1 = int(r["m0"], 16), int(r["m1"], 16)
        if t not in tbest or b < tbest[t][0]:
            tbest[t] = (b, m0, m1)
        if t == "16/15/15":
            k = (fold(m0), fold(m1))
            if k not in cbest or b < cbest[k][0]:
                cbest[k] = (b, m0, m1)
    return tbest, sorted(cbest.values())


def jobs():
    tbest, cores = best_specs()
    g = CoreGen(seed=93)
    gen = []
    for _ in range(NGEN):
        c0, c1 = g.pair()
        h0, h1 = g.high_pair(c0, c1)
        gen.append((h0 << 16 | c0, h1 << 16 | c1))
    per = {}
    for t in TEMPLATES:
        st = [(f"front{i}", m0, m1) for i, (m0, m1) in enumerate(FRONTIER[t])]
        if t in tbest and (tbest[t][1], tbest[t][2]) not in FRONTIER[t]:
            st.append(("known0", tbest[t][1], tbest[t][2]))
        st += [(f"core{i}", m0, m1) for i, (_, m0, m1) in enumerate(cores[:NCORE])]
        st += [(f"gen{i}", m0, m1) for i, (m0, m1) in enumerate(gen)]
        per[t] = st
    CAMP.mkdir(parents=True, exist_ok=True)
    rows = []
    for k in range(max(len(v) for v in per.values())):
        for t in TEMPLATES:
            if k < len(per[t]):
                tag, m0, m1 = per[t][k]
                a, b, c = t.split("/")
                rows.append(dict(id=f"T{a}_{b}_{c}_{tag}_s1", campaign=f"T{a}_{b}_{c}", kind="race",
                                 start=f"[{a} {m0:08x} {b} {m1:08x} {c}]", seed=1, args="--fix-shifts"))
    with open(CAMP / "jobs.csv", "w", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"wrote {len(rows)} race jobs for {len(TEMPLATES)} templates")


def finished():
    out = []
    for p in CAMP.glob("*.done.json"):
        r = json.loads(p.read_text())
        s = r["best"].strip("[]").split()
        out.append((r["campaign"][1:].replace("_", "/"), r["bias"], int(s[1], 16), int(s[3], 16), r["id"], r["start_bias"]))
    return out


def _desc(t, tag, m0, m1):
    name = f"{t.replace('/', '_')}/{tag}_{m0 & 0xFFFF:04x}_{m1 & 0xFFFF:04x}"
    e = byte2_search.endpoint(name)
    if e is None:
        print(f"{t} {tag}: descend {byte2_search.spec(m0, m1)}", flush=True)
        n0, n1, _, _ = byte2_search.descend(name, m0, m1, rounds=8)
        return n0, n1
    s = e[1]["spec"].strip("[]").split()
    return int(s[1], 16), int(s[3], 16)


def descend():
    by = {}
    for t, b, m0, m1, jid, _ in sorted(finished(), key=lambda x: x[1]):
        k = (fold(m0 & 0xFFFF), fold(m1 & 0xFFFF))
        lst = by.setdefault(t, [])
        if k not in [x[0] for x in lst] and len(lst) < PER:
            lst.append((k, m0, m1))
    M = 0xFFFFFFFF
    for t in TEMPLATES:
        byte2_search.SHIFTS = tuple(int(x) for x in t.split("/"))
        byte2_search.R = D / "descents"
        starts = [("race", m0, m1) for _, m0, m1 in by.get(t, [])] + [("front", m0, m1) for m0, m1 in FRONTIER[t]]
        for tag, m0, m1 in starts:
            e0, e1 = _desc(t, tag, m0, m1)
            _desc(t, tag + "N0", (-e0) & M, e1)
            _desc(t, tag + "N1", e0, (-e1) & M)


def bic_specs():
    specs = {}
    for t, b, m0, m1, jid, _ in finished():
        byte2_search.SHIFTS = tuple(int(x) for x in t.split("/"))
        specs[byte2_search.spec(m0, m1)] = t
    for t in TEMPLATES:
        for p in (D / "descents" / t.replace("/", "_")).glob("*/scores.csv"):
            for r in csv.DictReader(open(p, newline="")):
                if float(r["bias"]) < CUT[t]:
                    specs[r["spec"]] = t
            st = p.parent / "steps.csv"
            if st.exists():
                for r in csv.DictReader(open(st, newline="")):
                    specs[r["spec"]] = t
    return specs


def bic():
    out = D / "bic.csv"
    done = set()
    if out.exists():
        done = {r["spec"] for r in csv.DictReader(open(out, newline=""))}
    todo = sorted(s for s in bic_specs() if s not in done)
    print(f"{len(todo)} specs need exact BIC ({len(done)} done)", flush=True)
    for i in range(0, len(todo), 200):
        lst, tmp = D / "bic_todo.txt", D / "bic_part.csv"
        lst.write_text("\n".join(todo[i:i + 200]) + "\n")
        subprocess.run([str(BIC_BIN), "exact", "--bits", "32", "--bic", "--list", str(lst), "--out", str(tmp)],
                       check=True, stdout=subprocess.DEVNULL)
        rows = open(tmp, newline="").read().splitlines()
        if out.exists():
            rows = rows[1:]
        with open(out, "a", newline="\n") as f:
            f.write("\n".join(rows) + "\n")
        lst.unlink(); tmp.unlink()
        print(f"  {min(i + 200, len(todo))}/{len(todo)}", flush=True)


def pareto(rows):
    front, best = [], float("inf")
    for b, c, s in sorted(rows, key=lambda x: (x[1], x[0])):
        if b < best:
            front.append((b, c, s)); best = b
    return front


def summary():
    import statistics
    fin = finished()
    rows = list(csv.DictReader(open(D / "bic.csv", newline=""))) if (D / "bic.csv").exists() else []
    tmpl = lambda s: "/".join(s.strip("[]").split()[0::2])
    lines = []
    for t in TEMPLATES:
        rs = sorted(x for x in fin if x[0] == t)
        if rs:
            lines.append(f"== {t}: {len(rs)} races, best {rs[0][1]:.5f}, median {statistics.median(x[1] for x in rs):.5f}")
        pts = [(float(r["bias"]), abs(float(r["bic_corr"])), r["spec"]) for r in rows if tmpl(r["spec"]) == t]
        for b, c, s in pareto(pts):
            lines.append(f"   {s}  bias {b:.5f}  max|corr| {c:.4f}")
    (D / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "jobs":
        jobs()
    elif cmd == "descend":
        descend()
    elif cmd == "bic":
        bic()
    elif cmd == "summary":
        summary()
    else:
        sys.exit(f"unknown command {cmd}")
