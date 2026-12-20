"""F92: races, then exact high-half descents, on the clean shift triples next to 16/15/15.

97% of every exact 32-bit score so far is at 16/15/15. F34 compared templates with
6 short races each (2026-11-25, before F80's descent existed). Here each clean
template (F37: no shift-forced exact BIC pair; s2 >= 15) gets about 49 races and its
best race cores get F80's exact descent.

Starts per template (all `--fix-shifts`, seed 1, campaign.py defaults: 25 iterations,
patience 6, 96 neighbours):
  known  the template's best spec in explored32.csv (if any)
  core   the 16 best folded 16/15/15 cores' best specs, shifts swapped in
  gen    16 CoreGen pairs (seed 92) with CoreGen.high_pair high halves (F72/F79 rules)
  rand   16 uniform random odd pairs (seed 92)
Jobs are interleaved round-robin over templates so a paused run stays balanced.

Usage (repository root; there is no --help):
  python analysis/shift_races.py jobs
  CAMPAIGN_DIR=results/shift_races/campaign python analysis/campaign.py run
  python analysis/shift_races.py descend [--per 3]   # top distinct cores per template (resumable)
  python analysis/shift_races.py summary
Scores come from mixlab (races; byte2_search descents); Python only picks starts.
"""
import csv, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402
import byte2_search  # noqa: E402
from core_gen import CoreGen, fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results" / "shift_races"
CAMP = D / "campaign"
TEMPLATES = ["17/15/15", "15/15/15", "17/16/15", "16/14/15", "16/16/15", "15/16/15", "16/16/16"]


def best_specs():
    """Best spec per (template) and per folded 16/15/15 core from explored32."""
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
    g, rng = CoreGen(seed=92), random.Random(92)
    gen = []
    for _ in range(16):
        c0, c1 = g.pair()
        h0, h1 = g.high_pair(c0, c1)
        gen.append((h0 << 16 | c0, h1 << 16 | c1))
    rand = [(rng.getrandbits(32) | 1, rng.getrandbits(32) | 1) for _ in range(16)]
    per = {}
    for t in TEMPLATES:
        st = []
        if t in tbest:
            st.append(("known0", tbest[t][1], tbest[t][2]))
        st += [(f"core{i}", m0, m1) for i, (_, m0, m1) in enumerate(cores[:16])]
        st += [(f"gen{i}", m0, m1) for i, (m0, m1) in enumerate(gen)]
        st += [(f"rand{i}", m0, m1) for i, (m0, m1) in enumerate(rand)]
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


def descend(per):
    """F80's exact descent from each template's `per` best race winners on distinct folded cores."""
    by = {}
    for t, b, m0, m1, jid, _ in sorted(finished(), key=lambda x: x[1]):
        k = (fold(m0 & 0xFFFF), fold(m1 & 0xFFFF))
        lst = by.setdefault(t, [])
        if k not in [x[0] for x in lst] and len(lst) < per:
            lst.append((k, m0, m1, b))
    for t in TEMPLATES:
        byte2_search.SHIFTS = tuple(int(x) for x in t.split("/"))
        byte2_search.R = D / "descents"
        for k, m0, m1, b in by.get(t, []):
            name = f"{t.replace('/', '_')}/{m0 & 0xFFFF:04x}_{m1 & 0xFFFF:04x}"
            if byte2_search.endpoint(name) is None:
                print(f"{t}: descend {byte2_search.spec(m0, m1)} (race {b:.5f})", flush=True)
                byte2_search.descend(name, m0, m1, rounds=8)


def summary():
    import statistics
    fin = finished()
    byte2_search.R = D / "descents"
    lines = ["template,races,race_best,race_median,race_best_spec,descended,descent_best,descent_best_spec"]
    for t in TEMPLATES:
        rs = sorted(x for x in fin if x[0] == t)
        if not rs:
            continue
        byte2_search.SHIFTS = tuple(int(x) for x in t.split("/"))
        ends = []
        for p in sorted((D / "descents" / t.replace("/", "_")).glob("*/steps.csv")):
            e = list(csv.DictReader(open(p, newline="")))[-1]
            ends.append((float(e["bias"]), e["spec"]))
        db = min(ends) if ends else (float("nan"), "")
        lines.append(f"{t},{len(rs)},{rs[0][1]!r},{statistics.median(x[1] for x in rs)!r},"
                     f"{byte2_search.spec(rs[0][2], rs[0][3])},{len(ends)},{db[0]!r},{db[1]}")
    (D / "summary.csv").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "jobs":
        jobs()
    elif cmd == "descend":
        descend(int(sys.argv[sys.argv.index("--per") + 1]) if "--per" in sys.argv else 3)
    elif cmd == "summary":
        summary()
    else:
        sys.exit(f"unknown command {cmd}")
