//! Avalanche counts on an NVIDIA GPU (feature `gpu`): exact over all inputs,
//! or sampled with the same inputs as `bias::sampled`. The kernel
//! (`gpu_kernel.cu`) mirrors fast32's Harley-Seal counter and is compiled at
//! runtime with NVRTC, so the CUDA Toolkit must be installed and its NVRTC
//! DLL on PATH. Counts are exact integers and must equal fast32's bit for
//! bit (see tests/gpu.rs). Callers normally go through `crate::exact`, which
//! picks the backend.

use crate::bias::{Counts, SAMPLE_CHUNK};
use crate::bic::BicCounts;
use crate::mixers::{mask, Xmx};
use cudarc::driver::{CudaContext, CudaFunction, CudaStream, LaunchConfig, PushKernelArg};
use std::sync::{Arc, Mutex, OnceLock};

const SRC: &str = include_str!("gpu_kernel.cu");
/// Inputs per thread (PER_THREAD in the kernel).
const PER_THREAD: u64 = 256;
/// Input bits per thread (JB in the kernel).
const JB: u32 = 8;
const BLOCK: u32 = 256;
/// Inputs (summed over candidates) per launch: an exact 32-bit score takes 64
/// launches, keeping each well under the Windows display-driver watchdog
/// (TDR, ~2 s).
const LAUNCH_INPUTS: u64 = 1 << 26;
/// Pair-symmetric kernels (exact_pair_r*, full 32-bit domain only): inputs
/// per thread, input bits per thread, threads per block (whole warps), and
/// inputs per launch (a multiple of 2^17, as the kernel's lane layout needs;
/// ~13 ms per launch on the RTX 5080, far inside the watchdog).
const PAIR_PER_THREAD: u64 = 4096;
const PAIR_JB: u32 = 11;
const PAIR_BLOCK: u32 = 128;
const PAIR_LAUNCH: u64 = 1 << 30;

pub struct Gpu {
    stream: Arc<CudaStream>,
    /// [rounds-1][full as usize]
    exact: Vec<[CudaFunction; 2]>,
    /// [rounds-1], bits = 32 over all 2^32 inputs
    pair: Vec<CudaFunction>,
    sampled: Vec<[CudaFunction; 2]>,
    /// [rounds-1], sampled at 64 bits
    sampled64: Vec<CudaFunction>,
    /// [rounds-1][full as usize], exact BIC (bic.rs)
    bic: Vec<[CudaFunction; 2]>,
    prep: CudaFunction,
    name: String,
}

fn err<E: std::fmt::Debug>(what: &'static str) -> impl Fn(E) -> String {
    move |e| format!("{what}: {e:?}")
}

fn check(x: &Xmx) -> Result<(), String> {
    if !(8..=32).contains(&x.bits) {
        return Err(format!("gpu path needs 8..=32 bits, got {}", x.bits));
    }
    if !(1..=4).contains(&x.rounds()) {
        return Err(format!("gpu path needs 1..=4 rounds, got {}", x.rounds()));
    }
    Ok(())
}

/// Whether the GPU kernels accept this mixer.
pub fn supports(x: &Xmx) -> bool {
    check(x).is_ok()
}

/// Whether `Gpu::sampled_batch` accepts this mixer: the widths of
/// `supports`, plus 64 bits (1..=4 rounds).
pub fn supports_sampled(x: &Xmx) -> bool {
    supports(x) || (x.bits == 64 && (1..=4).contains(&x.rounds()))
}

/// Sample positions (summed over candidates) per 64-bit sampled launch:
/// each input costs about 16x a 32-bit one, so launches stay short.
const LAUNCH_INPUTS_64: u64 = 1 << 22;
/// Input bits per thread in the 64-bit sampled kernel (JB64).
const JB64: u32 = 4;

/// [mask, s0..s4, m0..m3] as the kernels take them.
fn params(x: &Xmx) -> [u32; 10] {
    let k = x.kernel();
    let mut p = [0u32; 10];
    p[0] = mask(x.bits) as u32;
    p[1..6].copy_from_slice(&k.s);
    for i in 0..4 {
        p[6 + i] = k.m[i] as u32;
    }
    p
}

impl Gpu {
    pub fn new() -> Result<Gpu, String> {
        // cudarc panics when it can't find a CUDA DLL; report that as an error
        // (without the panic message, since the caller may fall back to the CPU).
        let hook = std::panic::take_hook();
        std::panic::set_hook(Box::new(|_| {}));
        let r = std::panic::catch_unwind(Self::init);
        std::panic::set_hook(hook);
        r.unwrap_or_else(|_| {
            Err("CUDA driver or NVRTC not found: needs an NVIDIA driver and the CUDA 13.x Toolkit with its bin\\x64 (or bin) on PATH".into())
        })
    }

    fn init() -> Result<Gpu, String> {
        let ctx = CudaContext::new(0).map_err(err("CUDA init"))?;
        let name = ctx.name().unwrap_or_else(|_| "unknown GPU".into());
        let (maj, min) = ctx.compute_capability().map_err(err("compute capability"))?;
        let arch: &'static str = Box::leak(format!("compute_{maj}{min}").into_boxed_str());
        let opts = cudarc::nvrtc::CompileOptions { arch: Some(arch), options: vec!["-std=c++17".into()], ..Default::default() };
        let ptx = cudarc::nvrtc::compile_ptx_with_opts(SRC, opts).map_err(err("NVRTC"))?;
        let module = ctx.load_module(ptx).map_err(err("load module"))?;
        let f = |name: String| module.load_function(&name).map_err(err("load function"));
        let mut exact = Vec::new();
        let mut sampled = Vec::new();
        let mut sampled64 = Vec::new();
        let mut pair = Vec::new();
        let mut bic = Vec::new();
        for r in 1..=4 {
            bic.push([f(format!("bic_r{r}_mask"))?, f(format!("bic_r{r}_full"))?]);
            exact.push([f(format!("exact_r{r}_mask"))?, f(format!("exact_r{r}_full"))?]);
            pair.push(f(format!("exact_pair_r{r}"))?);
            sampled.push([f(format!("sampled_r{r}_mask"))?, f(format!("sampled_r{r}_full"))?]);
            sampled64.push(f(format!("sampled64_r{r}"))?);
        }
        let prep = f("sample_prep".into())?;
        Ok(Gpu { stream: ctx.default_stream(), exact, pair, sampled, sampled64, bic, prep, name })
    }

    pub fn name(&self) -> &str {
        &self.name
    }

    /// Exact counts over all 2^bits inputs (8 <= bits <= 32, 1..=4 rounds).
    /// At 32 bits this counts each input pair (x, x ^ 2^j) once and doubles
    /// (exact_pair_r*, ~2.4x faster than the plain kernel); the counts are identical.
    pub fn exact_xmx(&self, x: &Xmx) -> Result<Counts, String> {
        if x.bits == 32 {
            return self.exact_pair(x);
        }
        self.counts_range(x, 0, 1u64 << x.bits)
    }

    /// `exact_xmx` without the pair-symmetric kernel (for cross-checks).
    pub fn exact_xmx_unpaired(&self, x: &Xmx) -> Result<Counts, String> {
        self.counts_range(x, 0, 1u64 << x.bits)
    }

    fn exact_pair(&self, x: &Xmx) -> Result<Counts, String> {
        check(x)?;
        let p = params(x);
        let f = &self.pair[x.rounds() - 1];
        let mut out = self.stream.alloc_zeros::<u64>(32 * 32).map_err(err("alloc"))?;
        let hi = 1u64 << 32;
        let mut base = 0u64;
        while base < hi {
            // base stays a multiple of PAIR_LAUNCH and every launch has whole
            // blocks of PAIR_BLOCK threads, as the kernel assumes
            let end = hi.min(base + PAIR_LAUNCH);
            let threads = (end - base) / PAIR_PER_THREAD;
            let cfg = LaunchConfig {
                grid_dim: (threads.div_ceil(PAIR_BLOCK as u64) as u32, 32u32.div_ceil(PAIR_JB), 1),
                block_dim: (PAIR_BLOCK, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = self.stream.launch_builder(f);
            for v in &p[1..] {
                b.arg(v);
            }
            b.arg(&mut out).arg(&base).arg(&end);
            unsafe { b.launch(cfg) }.map_err(err("launch"))?;
            base = end;
        }
        let bins = self.stream.clone_dtoh(&out).map_err(err("copy"))?;
        Ok(Counts { bits: 32, n: hi, bins })
    }

    /// Exact counts over inputs [lo, hi); lo and hi must be multiples of 256.
    pub fn counts_range(&self, x: &Xmx, lo: u64, hi: u64) -> Result<Counts, String> {
        check(x)?;
        let bits = x.bits;
        if lo % PER_THREAD != 0 || hi % PER_THREAD != 0 || lo > hi || hi > 1u64 << bits {
            return Err(format!("bad input range [{lo}, {hi})"));
        }
        let p = params(x);
        let f = &self.exact[x.rounds() - 1][(bits == 32) as usize];
        let mut out = self.stream.alloc_zeros::<u64>((bits * bits) as usize).map_err(err("alloc"))?;
        let mut base = lo;
        while base < hi {
            let end = hi.min(base + LAUNCH_INPUTS);
            let threads = (end - base) / PER_THREAD;
            let block = BLOCK.min(threads as u32);
            let cfg = LaunchConfig {
                grid_dim: (threads.div_ceil(block as u64) as u32, bits.div_ceil(JB), 1),
                block_dim: (block, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = self.stream.launch_builder(f);
            b.arg(&bits);
            for v in &p {
                b.arg(v);
            }
            b.arg(&mut out).arg(&base).arg(&end);
            unsafe { b.launch(cfg) }.map_err(err("launch"))?;
            base = end;
        }
        let bins = self.stream.clone_dtoh(&out).map_err(err("copy"))?;
        Ok(Counts { bits, n: hi - lo, bins })
    }

    /// Sampled counts for several mixers at once: mixer i gets exactly the
    /// counts of `bias::sampled(f_i, bits, n, seeds[i])`. All mixers must share
    /// bits and rounds.
    pub fn sampled_batch(&self, xs: &[Xmx], n: u64, seeds: &[u64]) -> Result<Vec<Counts>, String> {
        assert_eq!(xs.len(), seeds.len());
        let Some(x0) = xs.first() else { return Ok(vec![]) };
        let (bits, rounds) = (x0.bits, x0.rounds());
        if bits == 64 {
            return self.sampled_batch64(xs, n, seeds);
        }
        for x in xs {
            check(x)?;
            if x.bits != bits || x.rounds() != rounds {
                return Err("sampled_batch needs equal bits and rounds".into());
            }
        }
        let nc = xs.len() as u64;
        if n == 0 {
            return Ok(xs.iter().map(|_| Counts::new(bits)).collect());
        }
        let nb = (bits * bits) as usize;
        let ps: Vec<u32> = xs.iter().flat_map(params).collect();
        let s = &self.stream;
        let params_d = s.clone_htod(&ps).map_err(err("copy"))?;
        let seeds_d = s.clone_htod(seeds).map_err(err("copy"))?;
        let mut out = s.alloc_zeros::<u64>(nb * xs.len()).map_err(err("alloc"))?;
        // positions per candidate per launch: a multiple of SAMPLE_CHUNK
        let span_max = ((LAUNCH_INPUTS / nc) / SAMPLE_CHUNK).max(1) * SAMPLE_CHUNK;
        let total = n.div_ceil(SAMPLE_CHUNK) * SAMPLE_CHUNK;
        let span_max = span_max.min(total);
        let mut states = s.alloc_zeros::<u64>((nc * span_max / PER_THREAD * 4) as usize).map_err(err("alloc"))?;
        let f = &self.sampled[rounds - 1][(bits == 32) as usize];
        let mut pos0 = 0u64;
        while pos0 < n {
            let span = span_max.min(total - pos0);
            let chunks = span / SAMPLE_CHUNK;
            let pb = 64u32.min(chunks as u32);
            let cfg = LaunchConfig {
                grid_dim: (chunks.div_ceil(pb as u64) as u32, nc as u32, 1),
                block_dim: (pb, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = s.launch_builder(&self.prep);
            b.arg(&seeds_d).arg(&n).arg(&pos0).arg(&span).arg(&mut states);
            unsafe { b.launch(cfg) }.map_err(err("launch prep"))?;

            let threads = span / PER_THREAD;
            let block = BLOCK.min(threads as u32);
            let cfg = LaunchConfig {
                grid_dim: (threads.div_ceil(block as u64) as u32, bits.div_ceil(JB), nc as u32),
                block_dim: (block, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = s.launch_builder(f);
            b.arg(&bits).arg(&n).arg(&pos0).arg(&span).arg(&params_d).arg(&states).arg(&mut out);
            unsafe { b.launch(cfg) }.map_err(err("launch sampled"))?;
            pos0 += span;
        }
        let bins = s.clone_dtoh(&out).map_err(err("copy"))?;
        Ok(bins.chunks(nb).map(|c| Counts { bits, n, bins: c.to_vec() }).collect())
    }
}

impl Gpu {
    /// `sampled_batch` at 64 bits: mixer i gets exactly the counts of
    /// `bias::sampled(f_i, 64, n, seeds[i])`. All mixers must share rounds.
    fn sampled_batch64(&self, xs: &[Xmx], n: u64, seeds: &[u64]) -> Result<Vec<Counts>, String> {
        let rounds = xs[0].rounds();
        for x in xs {
            if !supports_sampled(x) || x.bits != 64 || x.rounds() != rounds {
                return Err("sampled_batch64 needs 64-bit mixers with equal rounds (1..=4)".into());
            }
        }
        let nc = xs.len() as u64;
        let bits = 64u32;
        if n == 0 {
            return Ok(xs.iter().map(|_| Counts::new(bits)).collect());
        }
        let nb = (bits * bits) as usize;
        let mut sh: Vec<u32> = Vec::with_capacity(xs.len() * 5);
        let mut ml: Vec<u64> = Vec::with_capacity(xs.len() * 4);
        for x in xs {
            let k = x.kernel();
            sh.extend_from_slice(&k.s[..5]);
            ml.extend_from_slice(&k.m[..4]);
        }
        let s = &self.stream;
        let sh_d = s.clone_htod(&sh).map_err(err("copy"))?;
        let ml_d = s.clone_htod(&ml).map_err(err("copy"))?;
        let seeds_d = s.clone_htod(seeds).map_err(err("copy"))?;
        let mut out = s.alloc_zeros::<u64>(nb * xs.len()).map_err(err("alloc"))?;
        let span_max = ((LAUNCH_INPUTS_64 / nc) / SAMPLE_CHUNK).max(1) * SAMPLE_CHUNK;
        let total = n.div_ceil(SAMPLE_CHUNK) * SAMPLE_CHUNK;
        let span_max = span_max.min(total);
        let mut states = s.alloc_zeros::<u64>((nc * span_max / PER_THREAD * 4) as usize).map_err(err("alloc"))?;
        let f = &self.sampled64[rounds - 1];
        let mut pos0 = 0u64;
        while pos0 < n {
            let span = span_max.min(total - pos0);
            let chunks = span / SAMPLE_CHUNK;
            let pb = 64u32.min(chunks as u32);
            let cfg = LaunchConfig {
                grid_dim: (chunks.div_ceil(pb as u64) as u32, nc as u32, 1),
                block_dim: (pb, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = s.launch_builder(&self.prep);
            b.arg(&seeds_d).arg(&n).arg(&pos0).arg(&span).arg(&mut states);
            unsafe { b.launch(cfg) }.map_err(err("launch prep"))?;

            let threads = span / PER_THREAD;
            let block = BLOCK.min(threads as u32);
            let cfg = LaunchConfig {
                grid_dim: (threads.div_ceil(block as u64) as u32, bits / JB64, nc as u32),
                block_dim: (block, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut b = s.launch_builder(f);
            b.arg(&n).arg(&pos0).arg(&span).arg(&sh_d).arg(&ml_d).arg(&states).arg(&mut out);
            unsafe { b.launch(cfg) }.map_err(err("launch sampled64"))?;
            pos0 += span;
        }
        let bins = s.clone_dtoh(&out).map_err(err("copy"))?;
        Ok(bins.chunks(nb).map(|c| Counts { bits, n, bins: c.to_vec() }).collect())
    }
}

/// Pair indices per BIC thread (BIC_PER in the kernel) and offsets per block (BIC_TB).
pub const BIC_PER: u64 = 1024;
const BIC_TB: u32 = 9;
/// Pair indices per BIC launch: a 32-bit score takes 64 launches.
const BIC_LAUNCH: u64 = 1 << 25;

impl Gpu {
    /// Exact BIC counts over all 2^bits inputs (12 <= bits <= 32, 1..=4 rounds).
    pub fn exact_bic(&self, x: &Xmx) -> Result<BicCounts, String> {
        self.bic_pair_range(x, 0, 1u64 << (x.bits - 1))
    }

    /// BIC counts over pair indices [lo, hi) for every input bit, as
    /// `bic::bic_pair_range` (lo, hi multiples of BIC_PER).
    pub fn bic_pair_range(&self, x: &Xmx, lo: u64, hi: u64) -> Result<BicCounts, String> {
        check(x)?;
        let bits = x.bits;
        if bits < 12 {
            return Err(format!("gpu BIC needs 12..=32 bits, got {bits}"));
        }
        if lo % BIC_PER != 0 || hi % BIC_PER != 0 || lo > hi || hi > 1u64 << (bits - 1) {
            return Err(format!("bad pair range [{lo}, {hi})"));
        }
        let p = params(x);
        let f = &self.bic[x.rounds() - 1][(bits == 32) as usize];
        let mut out = self.stream.alloc_zeros::<u64>(crate::bic::table_len(bits)).map_err(err("alloc"))?;
        let mut base = lo;
        while base < hi {
            let end = hi.min(base + BIC_LAUNCH);
            let threads = (end - base) / BIC_PER;
            let block = BLOCK.min(threads as u32);
            let cfg = LaunchConfig {
                grid_dim: (threads.div_ceil(block as u64) as u32, bits, (bits / 2 + 1).div_ceil(BIC_TB)),
                block_dim: (block, 1, 1),
                shared_mem_bytes: 0,
            };
            let mut l = self.stream.launch_builder(f);
            l.arg(&bits);
            for v in &p {
                l.arg(v);
            }
            l.arg(&mut out).arg(&base).arg(&end);
            unsafe { l.launch(cfg) }.map_err(err("launch bic"))?;
            base = end;
        }
        let raw = self.stream.clone_dtoh(&out).map_err(err("copy"))?;
        Ok(BicCounts { bits, n: 2 * (hi - lo), x: raw.into_iter().map(|v| 2 * v).collect() })
    }
}

/// Process-wide GPU handle, created on first use.
pub fn global() -> Result<&'static Mutex<Gpu>, String> {
    static G: OnceLock<Result<Mutex<Gpu>, String>> = OnceLock::new();
    G.get_or_init(|| Gpu::new().map(Mutex::new)).as_ref().map_err(|e| e.clone())
}
