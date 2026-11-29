//! Exact Bit Independence Criterion (BIC) for single input-bit flips.
//!
//! For input bit i let d(x) = f(x) ^ f(x ^ 2^i). BIC asks whether the flip
//! indicators d_j and d_k of two output bits are correlated. Counting the
//! joint flips of all 496 pairs directly is expensive. Instead, for every
//! offset t in 1..=bits/2, bit j of `d ^ rotr(d, t)` (rotation within the
//! width) is d_j xor d_{(j+t) mod bits}, so the words d (t = 0) and
//! `d ^ rotr(d, t)` can be summed with the same column counters as the
//! avalanche table; bits/2 + 1 words cover every pair. For j != k:
//!
//!   N11[i][j][k] = (N[i][j] + N[i][k] - X[i][j][k]) / 2
//!
//! where N = flips (t = 0) and X = xor counts, all exact integers. The t = 0
//! table is the avalanche count matrix, so one pass gives both the avalanche
//! bias and every pair correlation. A shift-forced pair (F37) is exactly
//! X in {0, n}.
//!
//! Correlations are Pearson's, as in `extra::bic_sampled`:
//!   corr = (p11 - pj pk) / sqrt(pj (1 - pj) pk (1 - pk)).
//! Exact counts visit each unordered input pair (x, x ^ 2^i) once and double,
//! since d(x) = d(x ^ 2^i).

use crate::bias::{Counts, VCounter};
use crate::mixers::mask;
use crate::rng::{stream_seed, Xoshiro256};
use rayon::prelude::*;

/// Raw BIC counts: `x[(i * nt + t) * bits + j]`, with nt = bits/2 + 1, is
/// the number of inputs for which flipping input bit i flips output bit j
/// (t = 0) or flips exactly one of output bits j and (j + t) mod bits
/// (1 <= t <= bits/2).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BicCounts {
    pub bits: u32,
    pub n: u64,
    pub x: Vec<u64>,
}

/// Summary of an exact or sampled BIC table.
#[derive(Clone, Debug)]
pub struct BicSummary {
    /// Avalanche bias from the t = 0 table (identical to `Counts::score`).
    pub bias: f64,
    /// Largest |diff| in the avalanche table (`Counts::max_abs`).
    pub bias_max_abs: f64,
    /// 1000 * sqrt(mean corr^2) over all cells whose marginals both vary.
    pub rms: f64,
    /// Largest |corr|.
    pub max_abs: f64,
    /// (input bit, output bit j, output bit k, corr) at the largest |corr|.
    pub worst: (usize, usize, usize, f64),
    /// Cells with |corr| = 1 exactly (xor count 0 or n, both marginals varying).
    pub exact_pairs: usize,
    /// Cells with a constant marginal, where corr is undefined (skipped).
    pub undefined: usize,
    /// Cells with a defined correlation.
    pub cells: usize,
}

/// CSV columns written by `mixlab exact --bic` (after the spec).
pub const CSV_HEADER: &str = "bias,max_abs,bic_rms,bic_max,bic_in,bic_j,bic_k,bic_corr,bic_exact_pairs";

impl BicSummary {
    /// Values for `CSV_HEADER`; floats in shortest round-trip form.
    pub fn csv(&self) -> String {
        let (i, j, k, c) = self.worst;
        format!(
            "{},{},{},{},{i},{j},{k},{c},{}",
            self.bias, self.bias_max_abs, self.rms, self.max_abs, self.exact_pairs
        )
    }
}

impl BicCounts {
    pub fn new(bits: u32) -> Self {
        BicCounts { bits, n: 0, x: vec![0; table_len(bits)] }
    }

    #[inline]
    fn at(&self, i: usize, t: usize, j: usize) -> u64 {
        let b = self.bits as usize;
        self.x[(i * offsets(self.bits) + t) * b + j]
    }

    /// Inputs where flipping input bit i flips output bit j.
    pub fn flips(&self, i: usize, j: usize) -> u64 {
        self.at(i, 0, j)
    }

    /// Inputs where flipping input bit i flips exactly one of j, k (j != k).
    pub fn xor(&self, i: usize, j: usize, k: usize) -> u64 {
        let b = self.bits as usize;
        let (j, k) = if j < k { (j, k) } else { (k, j) };
        if k - j <= b / 2 {
            self.at(i, k - j, j)
        } else {
            self.at(i, b - (k - j), k)
        }
    }

    /// Inputs where flipping input bit i flips both j and k (j != k).
    pub fn both(&self, i: usize, j: usize, k: usize) -> u64 {
        let s = self.flips(i, j) + self.flips(i, k) - self.xor(i, j, k);
        debug_assert!(s % 2 == 0);
        s / 2
    }

    /// Pearson correlation of the flip indicators of j and k under input bit
    /// i, or None if either indicator is constant.
    pub fn corr(&self, i: usize, j: usize, k: usize) -> Option<f64> {
        let n = self.n as i128;
        let nj = self.flips(i, j) as i128;
        let nk = self.flips(i, k) as i128;
        let vj = nj * (n - nj);
        let vk = nk * (n - nk);
        if vj == 0 || vk == 0 {
            return None;
        }
        let num = n * self.both(i, j, k) as i128 - nj * nk;
        Some(num as f64 / ((vj as f64) * (vk as f64)).sqrt())
    }

    /// The avalanche count matrix (t = 0).
    pub fn avalanche(&self) -> Counts {
        let b = self.bits as usize;
        let mut c = Counts::new(self.bits);
        c.n = self.n;
        for i in 0..b {
            for j in 0..b {
                c.bins[i * b + j] = self.flips(i, j);
            }
        }
        c
    }

    pub fn summary(&self) -> BicSummary {
        let b = self.bits as usize;
        let av = self.avalanche();
        let mut sum2 = 0.0;
        let mut cells = 0usize;
        let mut undefined = 0usize;
        let mut exact_pairs = 0usize;
        let mut max_abs: f64 = 0.0;
        let mut worst = (0, 0, 0, 0.0);
        for i in 0..b {
            for j in 0..b {
                for k in (j + 1)..b {
                    match self.corr(i, j, k) {
                        None => undefined += 1,
                        Some(c) => {
                            cells += 1;
                            sum2 += c * c;
                            let x = self.xor(i, j, k);
                            if x == 0 || x == self.n {
                                exact_pairs += 1;
                            }
                            if c.abs() > max_abs {
                                max_abs = c.abs();
                                worst = (i, j, k, c);
                            }
                        }
                    }
                }
            }
        }
        BicSummary {
            bias: av.score(),
            bias_max_abs: av.max_abs(),
            rms: 1000.0 * (sum2 / cells.max(1) as f64).sqrt(),
            max_abs,
            worst,
            exact_pairs,
            undefined,
            cells,
        }
    }

    pub fn merge(mut self, o: &BicCounts) -> BicCounts {
        assert_eq!(self.bits, o.bits);
        self.n += o.n;
        for (a, b) in self.x.iter_mut().zip(&o.x) {
            *a += b;
        }
        self
    }
}

/// Offsets per input bit: t = 0 ..= bits/2.
pub fn offsets(bits: u32) -> usize {
    bits as usize / 2 + 1
}

/// Length of `BicCounts::x`.
pub fn table_len(bits: u32) -> usize {
    bits as usize * offsets(bits) * bits as usize
}

/// Add d and d ^ rotr(d, t) for t = 1..=bits/2 into the per-offset counters.
#[inline(always)]
fn add_words(ctr: &mut [VCounter<16>], d: u64, bits: u32, msk: u64) {
    ctr[0].add(d);
    for (t, c) in ctr.iter_mut().enumerate().skip(1) {
        let r = ((d >> t) | (d << (bits as usize - t))) & msk;
        c.add(d ^ r);
    }
}

/// Pair indices per work item (at most VCounter<16>::CAPACITY adds).
const EXACT_CHUNK: u64 = 1 << 14;

/// Exact BIC counts over all 2^bits inputs (CPU, multi-threaded).
pub fn exact_bic<F: Fn(u64) -> u64 + Sync>(f: &F, bits: u32) -> BicCounts {
    assert!((2..=32).contains(&bits));
    bic_pair_range(f, bits, 0, 1u64 << (bits - 1))
}

/// BIC counts over pair indices [lo, hi) for every input bit i: pair index p
/// is x with a zero inserted at bit i, and both x and x ^ 2^i are counted
/// (n = 2 * (hi - lo)). [0, 2^(bits-1)) is the exact table.
pub fn bic_pair_range<F: Fn(u64) -> u64 + Sync>(f: &F, bits: u32, lo: u64, hi: u64) -> BicCounts {
    assert!((2..=32).contains(&bits) && lo <= hi && hi <= 1u64 << (bits - 1));
    let b = bits as usize;
    let nt = offsets(bits);
    let msk = mask(bits);
    let nchunks = (hi - lo).div_ceil(EXACT_CHUNK);
    let items: Vec<(usize, u64)> = (0..b).flat_map(|i| (0..nchunks).map(move |c| (i, c))).collect();
    let mut out = BicCounts::new(bits);
    out.n = 2 * (hi - lo);
    let parts: Vec<(usize, Vec<u64>)> = items
        .into_par_iter()
        .fold(Vec::new, |mut acc: Vec<(usize, Vec<u64>)>, (i, c)| {
            let a = lo + c * EXACT_CHUNK;
            let z = hi.min(a + EXACT_CHUNK);
            let low = (1u64 << i) - 1;
            let mut ctr = vec![VCounter::<16>::new(); nt];
            for p in a..z {
                let x = (p & low) | ((p & !low) << 1);
                let d = f(x) ^ f(x | (1u64 << i));
                add_words(&mut ctr, d, bits, msk);
            }
            let mut row = vec![0u64; nt * b];
            for (t, cnt) in ctr.iter_mut().enumerate() {
                cnt.flush(&mut row[t * b..(t + 1) * b], bits);
            }
            match acc.iter_mut().find(|(ii, _)| *ii == i) {
                Some((_, r)) => r.iter_mut().zip(&row).for_each(|(a, v)| *a += v),
                None => acc.push((i, row)),
            }
            acc
        })
        .flatten()
        .collect();
    for (i, row) in parts {
        for (a, v) in out.x[i * nt * b..(i + 1) * nt * b].iter_mut().zip(&row) {
            *a += 2 * v;
        }
    }
    out
}

/// BIC counts on `n` xoshiro inputs (the input stream of `extra::bic_sampled`).
pub fn sampled_bic<F: Fn(u64) -> u64 + Sync>(f: &F, bits: u32, n: u64, seed: u64) -> BicCounts {
    assert!((2..=64).contains(&bits));
    let b = bits as usize;
    let nt = offsets(bits);
    let msk = mask(bits);
    const CHUNK: u64 = 1 << 13;
    let nchunks = n.div_ceil(CHUNK);
    let x = (0..nchunks)
        .into_par_iter()
        .map(|c| {
            let len = CHUNK.min(n - c * CHUNK);
            let mut rng = Xoshiro256::new(stream_seed(seed, c));
            let mut ctr = vec![VCounter::<16>::new(); b * nt];
            for _ in 0..len {
                let x = rng.next_u64() & msk;
                let h0 = f(x);
                for i in 0..b {
                    add_words(&mut ctr[i * nt..(i + 1) * nt], h0 ^ f(x ^ (1u64 << i)), bits, msk);
                }
            }
            let mut acc = vec![0u64; table_len(bits)];
            for (idx, cnt) in ctr.iter_mut().enumerate() {
                cnt.flush(&mut acc[idx * b..(idx + 1) * b], bits);
            }
            acc
        })
        .reduce_with(|mut a, o| {
            a.iter_mut().zip(o).for_each(|(x, y)| *x += y);
            a
        })
        .unwrap_or_else(|| vec![0; table_len(bits)]);
    BicCounts { bits, n, x }
}
