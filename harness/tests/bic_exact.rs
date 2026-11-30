//! Exact BIC (bic.rs): the xor-offset counting trick must reproduce direct
//! joint-flip counts, agree with the avalanche counts and the GPU, and match
//! the exhaustive values recorded in FINDINGS (F11, F51).

use mixlab::bic::{bic_pair_range, exact_bic, sampled_bic};
use mixlab::mixers::Xmx;
use mixlab::rng::Xoshiro256;
use mixlab::search::random_config;
use mixlab::with_mixer;

/// Direct count of flips and joint flips over all inputs.
fn brute(x: &Xmx) -> (u64, Vec<u64>, Vec<u64>) {
    let b = x.bits as usize;
    let n = 1u64 << x.bits;
    let mut one = vec![0u64; b * b];
    let mut two = vec![0u64; b * b * b];
    with_mixer!(x, f => {
        for v in 0..n {
            for i in 0..b {
                let d = f(v) ^ f(v ^ (1 << i));
                for j in 0..b {
                    if (d >> j) & 1 == 1 {
                        one[i * b + j] += 1;
                        for k in (j + 1)..b {
                            if (d >> k) & 1 == 1 {
                                two[(i * b + j) * b + k] += 1;
                            }
                        }
                    }
                }
            }
        }
    });
    (n, one, two)
}

#[test]
fn exact_bic_matches_direct_counts() {
    let mut rng = Xoshiro256::new(52);
    for bits in [6u32, 8, 10, 12] {
        for rounds in 1..=3 {
            let x = random_config(bits, rounds, &mut rng);
            let c = with_mixer!(x, f => exact_bic(&f, bits));
            let (n, one, two) = brute(&x);
            let b = bits as usize;
            assert_eq!(c.n, n);
            for i in 0..b {
                for j in 0..b {
                    assert_eq!(c.flips(i, j), one[i * b + j], "{x} flips {i} {j}");
                    for k in (j + 1)..b {
                        assert_eq!(c.both(i, j, k), two[(i * b + j) * b + k], "{x} both {i} {j} {k}");
                    }
                }
            }
        }
    }
}

#[test]
fn bic_avalanche_table_is_the_exact_bias() {
    let mut rng = Xoshiro256::new(53);
    for bits in [9u32, 13, 16] {
        let x = random_config(bits, 2, &mut rng);
        let c = with_mixer!(x, f => exact_bic(&f, bits));
        let a = mixlab::fast32::exact_xmx(&x, true);
        assert_eq!(c.avalanche().bins, a.bins, "{x}");
        assert_eq!(c.summary().bias, a.score());
    }
}

#[test]
fn sampled_bic_is_close_to_exact() {
    let x = Xmx::parse(14, "[7 2b5d 7 1a93 7]").unwrap();
    let e = with_mixer!(x, f => exact_bic(&f, 14));
    let n = 1u64 << 20;
    let s = with_mixer!(x, f => sampled_bic(&f, 14, n, 7));
    let sd = 1.0 / (n as f64).sqrt();
    let mut worst: f64 = 0.0;
    for i in 0..14 {
        for j in 0..14 {
            for k in (j + 1)..14 {
                if let (Some(a), Some(b)) = (e.corr(i, j, k), s.corr(i, j, k)) {
                    worst = worst.max((a - b).abs() / sd);
                }
            }
        }
    }
    assert!(worst < 5.5, "worst deviation {worst} sd");
    // The sampled inputs equal extra::bic_sampled's: same worst cell.
    let old = with_mixer!(x, f => mixlab::extra::bic_sampled(&f, 14, n, 7));
    let new = s.summary();
    assert_eq!((old.worst.0, old.worst.1, old.worst.2), (new.worst.0, new.worst.1, new.worst.2));
    assert!((old.worst.3 - new.worst.3).abs() < 1e-12);
}

#[test]
fn lowbias32_style_forced_pair_is_exact_at_small_width() {
    // F37 at 12 bits: s2 = n/2 = 6 forces the pair (0, 6) under input s1 (or s0 + s1).
    let x = Xmx::parse(12, "[6 0b35 5 0e93 6]").unwrap();
    let pairs = mixlab::forced::forced_pairs_rounds(12, &x.shifts);
    assert!(!pairs.is_empty());
    let c = with_mixer!(x, f => exact_bic(&f, 12));
    for p in &pairs {
        let (i, j, k) = (p.input as usize, p.out_lo as usize, p.out_hi as usize);
        let want = if p.sign > 0 { 0 } else { c.n };
        assert_eq!(c.xor(i, j, k), want, "{x} pair {p:?}");
        assert_eq!(c.corr(i, j, k), Some(p.sign as f64), "{x} pair {p:?}");
    }
    assert!(c.summary().exact_pairs >= pairs.len());
}

#[cfg(feature = "gpu")]
mod gpu {
    use super::*;
    use mixlab::bic::BicCounts;

    fn g() -> std::sync::MutexGuard<'static, mixlab::gpu::Gpu> {
        mixlab::gpu::global().expect("GPU unavailable").lock().unwrap()
    }

    #[test]
    fn gpu_bic_matches_cpu_on_small_widths() {
        let mut rng = Xoshiro256::new(54);
        for bits in [12u32, 13, 16, 20] {
            for rounds in 1..=4 {
                let x = random_config(bits, rounds, &mut rng);
                let a = with_mixer!(x, f => exact_bic(&f, bits));
                let b: BicCounts = g().exact_bic(&x).unwrap();
                assert_eq!(a, b, "{x}");
            }
        }
    }

    #[test]
    fn gpu_bic_matches_cpu_on_32bit_windows() {
        let mut rng = Xoshiro256::new(55);
        for rounds in 1..=4 {
            let x = random_config(32, rounds, &mut rng);
            for (lo, hi) in [(0u64, 1 << 20), ((1 << 31) - (1 << 18), 1 << 31), (5 << 26, (5 << 26) + (3 << 20))] {
                let a = with_mixer!(x, f => bic_pair_range(&f, 32, lo, hi));
                let b = g().bic_pair_range(&x, lo, hi).unwrap();
                assert_eq!(a, b, "{x} on [{lo}, {hi})");
            }
        }
    }

    #[test]
    fn f51_exact_correlation_and_counts() {
        // FINDINGS F51: exhaustive joint counts over the 2^31 unordered pairs for
        // input bit 17, outputs 3 and 18: (00, 01, 10, 11).
        let x = Xmx::parse(32, "[18 111a45bb 10 e04c12d1 16 a2869b67 15]").unwrap();
        let c = g().exact_bic(&x).unwrap();
        let (i, j, k) = (17, 3, 18);
        let n11 = c.both(i, j, k) / 2;
        let n10 = (c.flips(i, j) - c.both(i, j, k)) / 2;
        let n01 = (c.flips(i, k) - c.both(i, j, k)) / 2;
        let n00 = (1u64 << 31) - n11 - n10 - n01;
        assert_eq!((n00, n01, n10, n11), (543566018, 530180108, 530204444, 543533078));
        let r = c.corr(i, j, k).unwrap();
        assert!((r - 0.01243992885).abs() < 5e-12, "{r}");
        // The same pass gives the exact bias.
        assert_eq!(c.summary().bias, 0.01993962725769077);
    }

    #[test]
    fn pair_2_17_is_set_by_the_low_bits_at_16_15_15() {
        // out_17 = y_17 and out_2 = y_2 ^ y_17, so Δout_2 ^ Δout_17 = Δy_2, which
        // depends only on z mod 8 (z = w ^ (w >> 15), w = m0 * v): on m0 mod 2^18
        // and m1 mod 2^3. The xor counts of every (i, 2, 17) cell must not move
        // when the higher bits change.
        let base = Xmx::parse(32, "[16 4b0332d3 15 549a3597 15]").unwrap();
        let a = g().exact_bic(&base).unwrap();
        let mut rng = Xoshiro256::new(56);
        for _ in 0..2 {
            let mut x = base.clone();
            x.mults[0] = (x.mults[0] & 0x3ffff) | (rng.next_u64() & 0xfffc_0000);
            x.mults[1] = (x.mults[1] & 0x7) | (rng.next_u64() & 0xffff_fff8);
            let b = g().exact_bic(&x).unwrap();
            for i in 0..32 {
                assert_eq!(a.xor(i, 2, 17), b.xor(i, 2, 17), "{x} input {i}");
            }
        }
    }

    #[test]
    fn lowbias32_has_an_exact_pair_and_f30_none() {
        let lb = Xmx::parse(32, "[16 7feb352d 15 846ca68b 16]").unwrap();
        let s = g().exact_bic(&lb).unwrap().summary();
        assert!(s.exact_pairs > 0 && s.max_abs == 1.0, "{s:?}");
        let f30 = Xmx::parse(32, "[16 4b0332d3 15 549a3597 15]").unwrap();
        let s = g().exact_bic(&f30).unwrap().summary();
        assert_eq!(s.exact_pairs, 0, "{s:?}");
        assert_eq!(s.bias, 0.09873011186879989);
    }
}

#[test]
fn bic_exact_race_only_accepts_feasible_winners() {
    use mixlab::racing::{bic_exact_worst, race_search, RaceCfg};
    let c = 0.40;
    let cfg = RaceCfg {
        bits: 12,
        n0: 1 << 8,
        cap: 1 << 14,
        z: 3.0,
        verify_samples: None,
        seed: 3,
        max_last_shift: None,
        fix_low_bits: None,
        max_bic_corr: Some(c),
        fix_shifts: false,
        clean_shifts: true,
        bic_exact: true,
        max_core_corr: None,
    };
    let start = Xmx::parse(12, "[6 b35 5 e93 5]").unwrap();
    let mut accepted = Vec::new();
    let mut checked = 0;
    let (best, _) = race_search(&cfg, start.clone(), 8, 24, 4, |line| {
        let f: Vec<&str> = line.split(',').collect();
        match f.get(1) {
            Some(&"improved") => accepted.push(Xmx::parse(12, f[2]).unwrap()),
            Some(&"bic_exact_ok") | Some(&"bic_exact_reject") => checked += 1,
            _ => {}
        }
    });
    assert!(!accepted.is_empty() && checked >= accepted.len(), "no accepted moves");
    for x in &accepted {
        assert!(bic_exact_worst(x) <= c, "{x} accepted above the cutoff");
    }
    assert_eq!(&best, accepted.last().unwrap());
}
