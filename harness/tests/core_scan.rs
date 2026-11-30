//! core-scan (corescan.rs): the per-core xor counts of a final-shift cell
//! must equal the exact BIC table's xor counts for any mixer with that core.

use mixlab::bic::exact_bic;
use mixlab::corescan::{scan, PairCell};
use mixlab::mixers::Xmx;
use mixlab::rng::Xoshiro256;
use mixlab::with_mixer;

fn random_odd(rng: &mut Xoshiro256, bits: u32) -> u64 {
    (rng.next_u64() & ((1u64 << bits) - 1)) | 1
}

#[test]
fn xor_counts_match_exact_bic_on_small_widths() {
    let mut rng = Xoshiro256::new(71);
    // (bits, shifts) with at least one final-shift pair, s0 above and below n/2.
    let cases: &[(u32, [u32; 3])] = &[
        (8, [4, 3, 3]),
        (10, [5, 4, 4]),
        (12, [6, 5, 5]),
        (12, [5, 4, 5]),
        (12, [7, 3, 4]),
        (13, [6, 6, 5]),
        (14, [7, 6, 6]),
        (14, [8, 7, 5]),
        (16, [8, 7, 7]),
    ];
    for &(bits, sh) in cases {
        let lo = bits.saturating_sub(2 * sh[2]);
        for j in lo..(bits - sh[2]).min(lo + 3) {
            let cell = PairCell::new(bits, &sh, Some(j)).unwrap();
            for _ in 0..3 {
                let x = Xmx { bits, shifts: sh.to_vec(), mults: vec![random_odd(&mut rng, bits), random_odd(&mut rng, bits)] };
                let bic = with_mixer!(x, f => exact_bic(&f, bits));
                let mj = (1u64 << cell.m1_bits()) - 1;
                let xs = &cell.xor_counts(x.mults[0])[((x.mults[1] & mj) >> 1) as usize];
                for i in 0..bits as usize {
                    assert_eq!(xs[i], bic.xor(i, j as usize, cell.k() as usize), "{x} j={j} input {i}");
                }
            }
        }
    }
}

#[test]
fn high_bits_do_not_matter() {
    // Any mixer agreeing on the cores has the same counts (the scan's premise).
    let cell = PairCell::new(12, &[6, 5, 5], None).unwrap();
    let (ml, mj) = ((1u64 << cell.m0_bits()) - 1, (1u64 << cell.m1_bits()) - 1);
    let mut rng = Xoshiro256::new(72);
    let base = Xmx { bits: 12, shifts: vec![6, 5, 5], mults: vec![0x5a3, 0x9c5] };
    let b0 = with_mixer!(base, f => exact_bic(&f, 12));
    for _ in 0..4 {
        let mut x = base.clone();
        x.mults[0] = (x.mults[0] & ml) | (rng.next_u64() & 0xfff & !ml);
        x.mults[1] = (x.mults[1] & mj) | (rng.next_u64() & 0xfff & !mj);
        let b = with_mixer!(x, f => exact_bic(&f, 12));
        for i in 0..12 {
            assert_eq!(b.xor(i, cell.j as usize, cell.k() as usize), b0.xor(i, cell.j as usize, cell.k() as usize));
        }
    }
}

#[test]
fn scan_covers_every_core_pair_and_finds_forced_pairs() {
    let cell = PairCell::new(12, &[6, 5, 5], None).unwrap();
    let rows = scan(&cell);
    assert_eq!(rows.len(), (1usize << (cell.m0_bits() - 1)) * cell.m1_cores());
    // A core whose worst cell is forced (|corr| = 1) agrees with a full exact table.
    for r in rows.iter().filter(|r| r.worst_corr.abs() == 1.0).take(2) {
        let x = Xmx { bits: 12, shifts: vec![6, 5, 5], mults: vec![r.m0, r.m1] };
        let bic = with_mixer!(x, f => exact_bic(&f, 12));
        let c = bic.xor(r.worst_in, cell.j as usize, cell.k() as usize);
        assert!(c == 0 || c == 1 << 12, "{x}");
    }
}

#[test]
fn rejects_cells_outside_the_final_shift_range() {
    assert!(PairCell::new(32, &[16, 15, 15], Some(1)).is_err());
    assert!(PairCell::new(32, &[16, 15, 15], Some(17)).is_err());
    assert!(PairCell::new(32, &[16, 15], None).is_err());
    let c = PairCell::new(32, &[16, 15, 15], None).unwrap();
    assert_eq!((c.j, c.k(), c.m0_bits(), c.m1_bits()), (2, 17, 18, 3));
}

#[cfg(feature = "gpu")]
#[test]
fn matches_the_exact_32bit_table_of_the_record() {
    // F52: the record's worst cell is input 0 -> outputs (2, 17), corr 0.6029.
    let x = Xmx::parse(32, "[16 4b0332d3 15 549a3597 15]").unwrap();
    let bic = mixlab::gpu::global().expect("GPU unavailable").lock().unwrap().exact_bic(&x).unwrap();
    let cell = PairCell::new(32, &x.shifts, None).unwrap();
    let xs = &cell.xor_counts(x.mults[0])[((x.mults[1] & 7) >> 1) as usize];
    for i in 0..32 {
        assert_eq!(xs[i], bic.xor(i, 2, 17), "input {i}");
    }
    let r = bic.corr(0, 2, 17).unwrap();
    let implied = mixlab::corescan::implied_corr(xs[0], 32);
    assert!((r - implied).abs() < 1e-5, "{r} vs {implied}");
    assert!((r.abs() - 0.6029).abs() < 1e-4, "{r}");
}

#[test]
fn core_constrained_race_only_accepts_feasible_cores() {
    use mixlab::corescan::core_worst;
    use mixlab::racing::{race_search, RaceCfg};
    let start = Xmx::parse(12, "[6 b35 5 e93 5]").unwrap();
    let c = core_worst(&start).unwrap();
    let cfg = RaceCfg {
        bits: 12,
        n0: 1 << 8,
        cap: 1 << 14,
        z: 3.0,
        verify_samples: None,
        seed: 3,
        max_last_shift: None,
        fix_low_bits: None,
        max_bic_corr: None,
        fix_shifts: true,
        clean_shifts: false,
        bic_exact: false,
        max_core_corr: Some(c),
    };
    let mut accepted = Vec::new();
    let mut skipped = 0usize;
    let (best, _) = race_search(&cfg, start.clone(), 8, 24, 4, |line| {
        let f: Vec<&str> = line.split(',').collect();
        if f.get(1) == Some(&"improved") {
            accepted.push(Xmx::parse(12, f[2]).unwrap());
        }
        if let Some(s) = line.split("core_skipped=").nth(1) {
            skipped = skipped.max(s.trim().parse().unwrap());
        }
    });
    assert!(skipped > 0, "the filter never fired");
    for x in &accepted {
        assert!(core_worst(x).unwrap() <= c, "{x} accepted above the core cutoff");
    }
    if let Some(last) = accepted.last() {
        assert_eq!(&best, last);
    }
}
