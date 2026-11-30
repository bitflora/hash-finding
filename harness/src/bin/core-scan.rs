//! Exhaustive scan of a final-shift BIC cell over every low-bit core (F53).
use mixlab::corescan::{implied_corr, scan, worst, PairCell};
use mixlab::mixers::Xmx;
use std::io::{BufWriter, Write};
use std::time::Instant;

const HELP: &str = "core-scan --bits 32 --shifts 16,15,15 [--j J] [--out FILE.csv] [--top 20]
core-scan --spec \"[16 4b0332d3 15 549a3597 15]\" [--j J]

Cell (j, j + s2) of a two-round template, j defaulting to max(0, bits - 2*s2).
Its xor count depends only on m0 mod 2^L (L = min(bits, j + 1 + s1)) and
m1 mod 2^(j+1). The scan counts it exactly for every odd core pair and reports
the implied correlation 1 - 2X/2^bits (exact when both marginals are 1/2).
CSV: m0_core,m1_core,max_abs,worst_in,worst_corr (one row per core pair).
--spec prints the per-input-bit counts for one mixer's cores.";

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut bits = 32u32;
    let mut shifts: Option<Vec<u32>> = None;
    let mut j: Option<u32> = None;
    let mut out: Option<String> = None;
    let mut top = 20usize;
    let mut spec: Option<String> = None;
    let mut it = args.iter();
    while let Some(a) = it.next() {
        let mut val = || it.next().cloned().unwrap_or_else(|| die(&format!("{a} needs a value")));
        match a.as_str() {
            "--bits" => bits = val().parse().unwrap_or_else(|_| die("bad --bits")),
            "--shifts" => {
                shifts = Some(val().split(',').map(|s| s.trim().parse().unwrap_or_else(|_| die("bad --shifts"))).collect())
            }
            "--j" => j = Some(val().parse().unwrap_or_else(|_| die("bad --j"))),
            "--out" => out = Some(val()),
            "--top" => top = val().parse().unwrap_or_else(|_| die("bad --top")),
            "--spec" => spec = Some(val()),
            "-h" | "--help" => {
                println!("{HELP}");
                return;
            }
            _ => die(&format!("unknown argument {a}")),
        }
    }

    if let Some(s) = spec {
        let x = Xmx::parse(bits, &s).unwrap_or_else(|e| die(&e));
        let cell = PairCell::new(bits, &x.shifts, j).unwrap_or_else(|e| die(&e));
        let ml = (1u64 << cell.m0_bits()) - 1;
        let mj = (1u64 << cell.m1_bits()) - 1;
        let xs = &cell.xor_counts(x.mults[0])[((x.mults[1] & mj) >> 1) as usize];
        println!("spec {x} cell ({}, {}) m0 core {:x} ({} bits) m1 core {:x} ({} bits)",
            cell.j, cell.k(), x.mults[0] & ml, cell.m0_bits(), x.mults[1] & mj, cell.m1_bits());
        println!("in,xor_count,implied_corr");
        for (i, &c) in xs.iter().enumerate() {
            println!("{i},{c},{}", implied_corr(c, bits));
        }
        let (i, r) = worst(xs, bits);
        println!("worst in {i} implied_corr {r}");
        return;
    }

    let shifts = shifts.unwrap_or_else(|| die("--shifts or --spec is required"));
    let cell = PairCell::new(bits, &shifts, j).unwrap_or_else(|e| die(&e));
    eprintln!(
        "cell ({}, {}) at {bits} bits, shifts {shifts:?}: m0 mod 2^{}, m1 mod 2^{} ({} core pairs)",
        cell.j,
        cell.k(),
        cell.m0_bits(),
        cell.m1_bits(),
        (1u64 << (cell.m0_bits() - 1)) * cell.m1_cores() as u64
    );
    let t = Instant::now();
    let mut rows = scan(&cell);
    let secs = t.elapsed().as_secs_f64();
    rows.sort_by(|a, b| a.worst_corr.abs().total_cmp(&b.worst_corr.abs()).then(a.m0.cmp(&b.m0)).then(a.m1.cmp(&b.m1)));
    if let Some(path) = &out {
        let f = std::fs::File::create(path).unwrap_or_else(|e| die(&format!("{path}: {e}")));
        let mut w = BufWriter::new(f);
        writeln!(w, "m0_core,m1_core,max_abs,worst_in,worst_corr").unwrap();
        for r in &rows {
            writeln!(w, "{:x},{:x},{},{},{}", r.m0, r.m1, r.worst_corr.abs(), r.worst_in, r.worst_corr).unwrap();
        }
    }
    println!("scanned {} core pairs in {secs:.1} s", rows.len());
    let total = rows.len() as f64;
    for c in [1.0 / 3.0, 0.30, 0.25, 0.20, 0.15, 0.10, 0.05] {
        let n = rows.iter().filter(|r| r.worst_corr.abs() < c).count();
        println!("max_abs < {c:.4}: {n} ({:.4}%)", 100.0 * n as f64 / total);
    }
    let med = rows[rows.len() / 2].worst_corr.abs();
    println!("min max_abs {} median {med} max {}", rows[0].worst_corr.abs(), rows[rows.len() - 1].worst_corr.abs());
    println!("lowest {top}:");
    println!("m0_core,m1_core,max_abs,worst_in,worst_corr");
    for r in rows.iter().take(top) {
        println!("{:x},{:x},{},{},{}", r.m0, r.m1, r.worst_corr.abs(), r.worst_in, r.worst_corr);
    }
}

fn die(msg: &str) -> ! {
    eprintln!("{msg}\n\n{HELP}");
    std::process::exit(2)
}
