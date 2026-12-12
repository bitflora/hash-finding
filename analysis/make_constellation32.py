"""Build the constant-map data for viz/constellation32.html.

Every exactly scored 2-round 32-bit mixer with shifts [16 m0 15 m1 15] in
results/explored32/ (all bias bands) is grouped by the low 16 bits of its two multipliers
(the "core" pair). The page needs one point per core, with the best and median
exact bias, the number of exact mixers that share the core, and the spec of the
best one. No scoring happens here (CLAUDE.md); this is only a compact view of
scores already in the CSV.

Usage: python analysis/make_constellation32.py
Writes: viz/constellation32.json
"""
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explored32_io  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "viz" / "constellation32.json"
MASK = 0xFFFF


def main():
    groups = {}
    n_rows = 0
    with explored32_io.open_all() as f:
        for row in csv.DictReader(f):
            if (row["s0"], row["s1"], row["s2"]) != ("16", "15", "15"):
                continue
            n_rows += 1
            m0 = int(row["m0"], 16) & MASK
            m1 = int(row["m1"], 16) & MASK
            bias = float(row["bias"])
            g = groups.setdefault((m0, m1), {"biases": [], "best": None})
            g["biases"].append(bias)
            if g["best"] is None or bias < g["best"][0]:
                g["best"] = (bias, row["spec"])

    points = []
    for (m0, m1), g in groups.items():
        best_bias, best_spec = g["best"]
        points.append([
            m0,
            m1,
            best_bias,
            statistics.median(g["biases"]),
            len(g["biases"]),
            best_spec,
        ])
    points.sort(key=lambda p: p[2])

    data = {
        "template": "16/15/15",
        "source": "results/explored32/",
        "rows": n_rows,
        "cores": len(points),
        "best": {"bias": points[0][2], "spec": points[0][5]},
        "points": points,
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, separators=(",", ":")))
    print(f"{n_rows} exact mixers, {len(points)} low-16 cores -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
