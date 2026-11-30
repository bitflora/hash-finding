//! Exhaustive scan of a final-shift BIC cell over all low-bit cores (F53).
//!
//! For a two-round xmx `[s0 m0 s1 m1 s2]` at width n, let y be the value
//! before the final xorshift. For n - 2*s2 <= j < n - s2, output bit
//! k = j + s2 is y_k alone and output bit j is y_j ^ y_k, so for every input
//! flip Δout_j ^ Δout_k = Δy_j. The cell's xor count X (inputs where exactly
//! one of j, k flips; `BicCounts::xor`) is then the number of inputs with
//! Δy_j = 1, which depends only on
//!
//! - m1 mod 2^(j+1) (y_j needs u mod 2^(j+1), u = z ^ (z >> s1)),
//! - m0 mod 2^L with L = min(n, j + 1 + s1) (u mod 2^(j+1) needs z mod 2^L),
//!
//! and w = v ^ (v >> s0) is a bijection of the input v, so the count runs over
//! w mod 2^L with the input difference Δw = 2^i ^ (2^i >> s0) truncated to L
//! bits. At 32 bits and 16/15/15 (j = 2) that is 2^17 odd m0 cores times 4
//! odd m1 cores, each needing 2^17 pair visits per distinct input mask.
//!
//! The cell's Pearson correlation also depends on the two marginal flip
//! rates, which do depend on the high bits. With both marginals exactly 1/2
//! the correlation is `1 - 2 X / 2^n` (`implied_corr`); with marginals
//! 1/2 + e it is (1/2 - X/2^n - 2e^2) / (1/2 - 2e^2) for equal e. Every mixer
//! of interest has |e| far below 1e-3, so the implied value is its cell
//! correlation to about 1e-6, and the scan's minimum over cores of
//! max_i |implied_corr| bounds max |corr| from below for every mixer on the
//! template (to that accuracy).

use rayon::prelude::*;

/// One final-shift cell (j, j + s2) of a two-round template.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PairCell {
    pub bits: u32,
    pub s0: u32,
    pub s1: u32,
    pub s2: u32,
    pub j: u32,
}

/// Largest supported j: the histogram has 4^(j + 1) bins.
pub const MAX_J: u32 = 7;

impl PairCell {
    /// The cell (j, j + s2); `j` defaults to the lowest final-shift pair,
    /// max(0, bits - 2*s2).
    pub fn new(bits: u32, shifts: &[u32], j: Option<u32>) -> Result<Self, String> {
        if shifts.len() != 3 {
            return Err(format!("need three shifts (two rounds), got {shifts:?}"));
        }
        if !(4..=32).contains(&bits) {
            return Err(format!("bits must be 4..=32, got {bits}"));
        }
        let (s0, s1, s2) = (shifts[0], shifts[1], shifts[2]);
        if [s0, s1, s2].iter().any(|&s| s == 0 || s >= bits) {
            return Err(format!("shifts must be 1..{bits}: {shifts:?}"));
        }
        let lo = bits.saturating_sub(2 * s2);
        let j = j.unwrap_or(lo);
        if j < lo || j + s2 >= bits {
            return Err(format!(
                "j = {j} is not a final-shift pair: need {lo} <= j < {}",
                bits - s2
            ));
        }
        if j > MAX_J {
            return Err(format!("j = {j} > {MAX_J} is not supported"));
        }
        Ok(PairCell { bits, s0, s1, s2, j })
    }

    pub fn k(&self) -> u32 {
        self.j + self.s2
    }

    /// Low bits of m0 the cell depends on (L).
    pub fn m0_bits(&self) -> u32 {
        self.bits.min(self.j + 1 + self.s1)
    }

    /// Low bits of m1 the cell depends on (j + 1).
    pub fn m1_bits(&self) -> u32 {
        self.j + 1
    }

    /// Number of odd m1 cores, 2^j; index b corresponds to m1 core 2b + 1.
    pub fn m1_cores(&self) -> usize {
        1 << self.j
    }

    /// Δw mod 2^L for every input bit i.
    pub fn input_masks(&self) -> Vec<u64> {
        let ml = (1u64 << self.m0_bits()) - 1;
        (0..self.bits)
            .map(|i| {
                let d = 1u64 << i;
                (d ^ (d >> self.s0)) & ml
            })
            .collect()
    }

    /// Exact xor counts X[b][i] of cell (j, k) over all 2^bits inputs, for the
    /// odd m0 core `a` (only its low L bits are used) and every odd m1 core
    /// 2b + 1. Equal to `BicCounts::xor(i, j, k)` of any mixer on the
    /// template with those cores.
    pub fn xor_counts(&self, a: u64) -> Vec<Vec<u64>> {
        let l = self.m0_bits();
        let ml = (1u64 << l) - 1;
        let w1 = self.m1_bits();
        let mj = (1u64 << w1) - 1;
        let a = a & ml;
        let masks = self.input_masks();
        let mut distinct: Vec<u64> = masks.clone();
        distinct.sort_unstable();
        distinct.dedup();
        // tab[b] has bit idx set when bit j of (u*m ^ v*m) is 1, idx = u << w1 | v.
        let bins = 1usize << (2 * w1);
        let tab: Vec<Vec<bool>> = (0..self.m1_cores())
            .map(|b| {
                let m = 2 * b as u64 + 1;
                (0..bins)
                    .map(|idx| {
                        let u = (idx >> w1) as u64;
                        let v = idx as u64 & mj;
                        ((u.wrapping_mul(m) ^ v.wrapping_mul(m)) >> self.j) & 1 == 1
                    })
                    .collect()
            })
            .collect();
        let scale = 1u64 << (self.bits - l);
        let s1 = self.s1;
        let per_mask: Vec<(u64, Vec<u64>)> = distinct
            .iter()
            .map(|&dm| {
                let mut out = vec![0u64; self.m1_cores()];
                if dm == 0 {
                    return (dm, out);
                }
                // Visit each unordered pair {w, w ^ dm} once: w has a zero at
                // dm's lowest set bit. Both members are inputs, so double.
                let lb = dm.trailing_zeros();
                let low = (1u64 << lb) - 1;
                let mut h = vec![0u64; bins];
                for p in 0..(1u64 << (l - 1)) {
                    let w = (p & low) | ((p & !low) << 1);
                    let z1 = w.wrapping_mul(a) & ml;
                    let z2 = (w ^ dm).wrapping_mul(a) & ml;
                    let u1 = (z1 ^ (z1 >> s1)) & mj;
                    let u2 = (z2 ^ (z2 >> s1)) & mj;
                    h[((u1 << w1) | u2) as usize] += 1;
                }
                for (b, o) in out.iter_mut().enumerate() {
                    let c: u64 = h.iter().zip(&tab[b]).filter(|(_, &t)| t).map(|(n, _)| n).sum();
                    *o = 2 * c * scale;
                }
                (dm, out)
            })
            .collect();
        (0..self.m1_cores())
            .map(|b| {
                masks
                    .iter()
                    .map(|dm| per_mask.iter().find(|(d, _)| d == dm).unwrap().1[b])
                    .collect()
            })
            .collect()
    }
}

/// Cell correlation implied by an xor count when both marginals are 1/2.
pub fn implied_corr(x: u64, bits: u32) -> f64 {
    1.0 - 2.0 * x as f64 / (1u64 << bits) as f64
}

/// Worst input bit of one core: (input bit, implied corr) at the largest |corr|.
pub fn worst(xs: &[u64], bits: u32) -> (usize, f64) {
    let mut best = (0usize, 0.0f64);
    for (i, &x) in xs.iter().enumerate() {
        let r = implied_corr(x, bits);
        if r.abs() > best.1.abs() {
            best = (i, r);
        }
    }
    best
}

/// Result for one (m0 core, m1 core).
#[derive(Clone, Copy, Debug)]
pub struct CoreRow {
    pub m0: u64,
    pub m1: u64,
    pub worst_in: usize,
    pub worst_corr: f64,
}

/// Scan every odd m0 core mod 2^L and every odd m1 core mod 2^(j+1).
pub fn scan(cell: &PairCell) -> Vec<CoreRow> {
    let half = 1u64 << (cell.m0_bits() - 1);
    (0..half)
        .into_par_iter()
        .flat_map_iter(|t| {
            let a = 2 * t + 1;
            cell.xor_counts(a)
                .into_iter()
                .enumerate()
                .map(move |(b, xs)| {
                    let (i, r) = worst(&xs, cell.bits);
                    CoreRow { m0: a, m1: 2 * b as u64 + 1, worst_in: i, worst_corr: r }
                })
                .collect::<Vec<_>>()
        })
        .collect()
}

/// Worst implied |corr| over input bits of the lowest final-shift cell of a
/// two-round mixer, from its low-bit cores only. None when the mixer is not
/// two-round or has no supported cell. A lower bound (to ~4e-6, see module
/// docs) on the mixer's exact max |corr|.
pub fn core_worst(x: &crate::mixers::Xmx) -> Option<f64> {
    if x.mults.len() != 2 {
        return None;
    }
    let cell = PairCell::new(x.bits, &x.shifts, None).ok()?;
    let mj = (1u64 << cell.m1_bits()) - 1;
    let xs = &cell.xor_counts(x.mults[0])[((x.mults[1] & mj) >> 1) as usize];
    Some(worst(xs, x.bits).1.abs())
}

/// Cache key for `core_worst`: the shifts and both cores.
pub fn core_key(x: &crate::mixers::Xmx) -> Option<(Vec<u32>, u64, u64)> {
    if x.mults.len() != 2 {
        return None;
    }
    let cell = PairCell::new(x.bits, &x.shifts, None).ok()?;
    Some((x.shifts.clone(), x.mults[0] & ((1u64 << cell.m0_bits()) - 1), x.mults[1] & ((1u64 << cell.m1_bits()) - 1)))
}
