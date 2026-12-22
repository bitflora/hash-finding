"""F94: low-correlation 16/15/15 mixers -- races and pinned descents in the near-floor core classes.

At 16/15/15 the worst output-bit pair is set by the core class (m0 mod 2^18, m1 mod 8)
(F52/F53, corescan::core_key); no class goes below 0.33328. The best mixer near that
floor is F70's `[16 30fcd54d 15 d1ca34d7 15]` = 0.09600 at 0.3336, one point found by a
sign scan. Since then F80-F91 found and polished many cores, but no descent was ever run
inside a near-floor class.

Starts: for each of the NCORE best folded 16/15/15 cores (best bias in explored32), each
of its 4 sign orientations, each near-floor class with the same m0 low 16 bits and m1 low
3 bits (core scan max |corr| <= CAP): the core's best spec, signs applied, m0 bits 16-17
set to the class's. Races: `--fix-shifts --max-core-corr CAP` (campaign.py defaults,
seed 1). Descents: F80's exact byte-2 descent with m0 bits 16-17 pinned (byte2_search.M0_PIN),
so every spec stays in its class, from the PER best race winners on distinct
(m0 mod 2^18, m1 low 16) keys. Then exact BIC of race winners, descent steps and descent
specs below BIC_CUT.

Usage (repository root; there is no --help):
  python analysis/lowcorr_races.py jobs
  CAMPAIGN_DIR=results/lowcorr_races/campaign python analysis/campaign.py run
  python analysis/lowcorr_races.py descend      # resumable
  python analysis/lowcorr_races.py bic          # resumable
  python analysis/lowcorr_races.py summary
Scores come from mixlab (races, descents, exact --bic); Python only picks starts,
pins the searched bits and takes the Pareto set over mixlab's numbers.
"""
import csv, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402
import byte2_search  # noqa: E402
from core_gen import fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "results" / "lowcorr_races"
CAMP = D / "campaign"
SCAN = ROOT / "results" / "core_scan" / "16_15_15_j2_below040.csv"
BIC_BIN = ROOT / "harness" / "target" / "release" / "mixlab.exe"
NCORE, CAP, PER, BIC_CUT, GOOD = 100, 0.3345, 24, 0.0995, 0.10704
M = 0xFFFFFFFF


def spec(m0, m1):
    return f"[16 {m0:08x} 15 {m1:08x} 15]"


def parse(s):
    p = s.strip("[]").split()
    return int(p[1], 16), int(p[3], 16)


def classes():
    by = {}
    for r in csv.DictReader(open(SCAN, newline="")):
        v = float(r["max_abs"])
        if v <= CAP:
            c0 = int(r["m0_core"], 16)
            by.setdefault((c0 & 0xFFFF, int(r["m1_core"], 16)), []).append((v, c0 >> 16))
    return by


def jobs():
    best = {}
    for r in csv.DictReader(explored32_io.open_all()):
        if (r["s0"], r["s1"], r["s2"]) != ("16", "15", "15"):
            continue
        b, m0, m1 = float(r["bias"]), int(r["m0"], 16), int(r["m1"], 16)
        k = (fold(m0), fold(m1))
        if k not in best or b < best[k][0]:
            best[k] = (b, m0, m1)
    cls = classes()
    starts = {}
    for rank, (b, m0, m1) in enumerate(sorted(best.values())[:NCORE]):
        for a0, a1 in [(m0, m1), ((-m0) & M, m1), (m0, (-m1) & M), ((-m0) & M, (-m1) & M)]:
            for v, hb in cls.get((a0 & 0xFFFF, a1 & 7), []):
                s = spec((a0 & ~0x30000) | hb << 16, a1)
                starts.setdefault(s, (rank, v))
    starts.setdefault("[16 30fcd54d 15 d1ca34d7 15]", (0, 0.3336))  # F70's low-corr best
    rows =[dict(id=f"L{i:03d}_r{rank}", campaign="lowcorr", kind="race", start=s, seed=1,
                 args=f"--fix-shifts --max-core-corr {CAP}")
            for i, (s, (rank, v)) in enumerate(sorted(starts.items(), key=lambda kv: kv[1]))]
    CAMP.mkdir(parents=True, exist_ok=True)
    with open(CAMP / "jobs.csv", "w", newline="\n") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"wrote {len(rows)} race jobs from the {NCORE} best cores (class cap {CAP})")


def finished():
    out = []
    for p in CAMP.glob("*.done.json"):
        r = json.loads(p.read_text())
        out.append((r["bias"], *parse(r["best"]), r["id"], r["start_bias"]))
    return sorted(out)


def descend():
    byte2_search.R = D / "descents"
    seen, n = set(), 0
    for b, m0, m1, jid, _ in finished():
        k = (m0 & 0x3FFFF, m1 & 0xFFFF)
        if k in seen:
            continue
        seen.add(k)
        n += 1
        if n > PER:
            break
        name = f"{m0 & 0x3FFFF:05x}_{m1 & 0xFFFF:04x}"
        if byte2_search.endpoint(name) is None:
            byte2_search.M0_PIN = (m0 >> 16) & 3
            print(f"descend {spec(m0, m1)} (race {b:.5f}, {jid})", flush=True)
            byte2_search.descend(name, m0, m1, rounds=8)


def descent_rows():
    for p in sorted((D / "descents").glob("*/scores.csv")):
        yield from csv.DictReader(open(p, newline=""))


def good():
    """Every descent spec below 0.10704, kept findable after scores.csv is compressed."""
    rows = {r["spec"]: r["bias"] for r in descent_rows() if float(r["bias"]) < GOOD}
    (D / "descents" / "good.csv").write_text("spec,bias\n" + "".join(f"{s},{b}\n" for s, b in sorted(rows.items(), key=lambda x: float(x[1]))))
    print(f"{len(rows)} descent specs below {GOOD}")


def bic():
    specs = {spec(m0, m1) for _, m0, m1, _, _ in finished()}
    specs |= {r["spec"] for r in descent_rows() if float(r["bias"]) < BIC_CUT}
    for p in (D / "descents").glob("*/steps.csv"):
        specs |= {r["spec"] for r in csv.DictReader(open(p, newline=""))}
    out = D / "bic.csv"
    done = {r["spec"] for r in csv.DictReader(open(out, newline=""))} if out.exists() else set()
    todo = sorted(specs - done)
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


def summary():
    import statistics
    fin = finished()
    lines = [f"{len(fin)} races: best {fin[0][0]:.5f} {spec(fin[0][1], fin[0][2])}, "
             f"median {statistics.median(x[0] for x in fin):.5f}, "
             f"{sum(x[0] < GOOD for x in fin)} below {GOOD}"]
    lines.append("race top 15 (bias, spec, start bias, job):")
    lines += [f"  {b:.5f} {spec(m0, m1)} {sb:.5f} {jid}" for b, m0, m1, jid, sb in fin[:15]]
    lines.append("descent endpoints:")
    ends = []
    for p in sorted((D / "descents").glob("*/steps.csv")):
        rs = list(csv.DictReader(open(p, newline="")))
        ends.append((float(rs[-1]["bias"]), rs[-1]["spec"], float(rs[0]["bias"])))
    lines += [f"  {b:.5f} {s} (from {b0:.5f})" for b, s, b0 in sorted(ends)]
    if (D / "bic.csv").exists():
        pts = [(abs(float(r["bic_corr"])), float(r["bias"]), r["spec"]) for r in csv.DictReader(open(D / "bic.csv", newline=""))]
        lines.append(f"Pareto (bias vs exact max |corr|) over {len(pts)} BIC-scored specs, |corr| < 0.40:")
        best = 9.0
        for c, b, s in sorted(pts):
            if c < 0.40 and b < best:
                best = b
                lines.append(f"  {s} bias {b!r} max|corr| {c:.5f}")
    (D / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "jobs":
        jobs()
    elif cmd == "descend":
        descend()
    elif cmd == "good":
        good()
    elif cmd == "bic":
        bic()
    elif cmd == "summary":
        summary()
    else:
        sys.exit(f"unknown command {cmd}")
