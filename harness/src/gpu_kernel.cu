// Avalanche counts for xmx mixers of width 8..=32 on an NVIDIA GPU, exact
// (all 2^bits inputs) or sampled (the same xoshiro256** inputs as
// bias::sampled / fast32::sampled_xmx). Compiled at runtime by NVRTC (see
// gpu.rs).
//
// Counting follows fast32.rs: the first xorshift is linear, so y = x ^ (x >> s0)
// is shared by all flips (flipping input bit j xors y with
// e_j = 2^j ^ (2^j >> s0)). Per input bit, 16 inputs are compressed with a
// Harley-Seal carry-save tree and the weight-16 carries ripple into P bit
// planes.
//
// Thread layout: blockIdx.y picks a group of JB input bits; each thread owns
// PER_THREAD = NB * G inputs and, at the end, expands its bit planes into a
// shared per-block 32x32 table, which is then added to the global u64 counts.
// The host splits work into launches short enough for the Windows
// display-driver watchdog.

typedef unsigned int u32;
typedef unsigned long long u64;

#define JB 8   // input bits per thread
#define G 16   // inputs per Harley-Seal block
#define NB 16  // blocks per thread
#define P 5    // planes for weight-16 carries (counts up to NB = 16)
#define PER_THREAD (G * NB)
#define CHUNK 16384  // bias::SAMPLE_CHUNK: inputs per independent RNG stream
#define TPC (CHUNK / PER_THREAD)  // threads per chunk

// ---- RNG, bit-identical to rng.rs -------------------------------------------

__device__ __forceinline__ u64 splitmix64(u64* s) {
    *s += 0x9e3779b97f4a7c15ull;
    u64 z = *s;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ull;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebull;
    return z ^ (z >> 31);
}

__device__ __forceinline__ u64 rotl64(u64 x, int k) { return (x << k) | (x >> (64 - k)); }

struct Xo {
    u64 s0, s1, s2, s3;
};

__device__ __forceinline__ u64 xo_next(Xo& x) {
    u64 r = rotl64(x.s1 * 5, 7) * 9;
    u64 t = x.s1 << 17;
    x.s2 ^= x.s0;
    x.s3 ^= x.s1;
    x.s1 ^= x.s2;
    x.s0 ^= x.s3;
    x.s2 ^= t;
    x.s3 = rotl64(x.s3, 45);
    return r;
}

// ---- mixer and counter --------------------------------------------------------

template <int R, bool FULL>
__device__ __forceinline__ u32 tail(u32 x, u32 mask, const u32* s, const u32* m) {
#pragma unroll
    for (int i = 0; i < R; i++) {
        if (i > 0) x ^= x >> s[i];
        x *= m[i];
        if (!FULL) x &= mask;
    }
    return x ^ (x >> s[R]);
}

#define CSA(h, l, a, b, c)            \
    {                                 \
        u32 u_ = (a) ^ (b);           \
        h = ((a) & (b)) | (u_ & (c)); \
        l = u_ ^ (c);                 \
    }

// Counts PER_THREAD inputs for input bits jg*JB .. jg*JB+JB-1 into acc
// (shared, [JB][32]). Exact: inputs x0, x0+1, ... Sampled: the next
// PER_THREAD outputs of rng, of which only the first `valid` count.
template <int R, bool FULL, bool SAMPLED>
__device__ __forceinline__ void count_thread(u32 bits, u32 mask, const u32* s, const u32* m, u32 jg, u64 x0,
                                             Xo rng, u32 valid, u32* acc) {
    u32 low[JB][4];
    u32 pl[JB][P];
#pragma unroll
    for (int jj = 0; jj < JB; jj++) {
#pragma unroll
        for (int q = 0; q < 4; q++) low[jj][q] = 0;
#pragma unroll
        for (int q = 0; q < P; q++) pl[jj][q] = 0;
    }
    const u32 s0 = s[0];

    for (int b = 0; b < NB; b++) {
        u32 ys[G], h0[G], vm[G];
#pragma unroll
        for (int g = 0; g < G; g++) {
            u32 x;
            if (SAMPLED) {
                x = (u32)xo_next(rng) & mask;
                vm[g] = (u32)(b * G + g) < valid ? ~0u : 0u;
            } else {
                x = (u32)(x0 + b * G + g);
                vm[g] = ~0u;
            }
            u32 y = x ^ (x >> s0);
            ys[g] = y;
            h0[g] = tail<R, FULL>(y, mask, s, m);
        }
#pragma unroll
        for (int jj = 0; jj < JB; jj++) {
            const u32 j = jg * JB + jj;
            if (j < bits) {
                const u32 e = (1u << j) ^ ((1u << j) >> s0);
                u32 d[G];
#pragma unroll
                for (int g = 0; g < G; g++) {
                    d[g] = h0[g] ^ tail<R, FULL>(ys[g] ^ e, mask, s, m);
                    if (SAMPLED) d[g] &= vm[g];
                }
                u32 ones = low[jj][0], twos = low[jj][1], fours = low[jj][2], eights = low[jj][3];
                u32 ta, tb, fa, fb, ea, eb, c;
                CSA(ta, ones, ones, d[0], d[1]);
                CSA(tb, ones, ones, d[2], d[3]);
                CSA(fa, twos, twos, ta, tb);
                CSA(ta, ones, ones, d[4], d[5]);
                CSA(tb, ones, ones, d[6], d[7]);
                CSA(fb, twos, twos, ta, tb);
                CSA(ea, fours, fours, fa, fb);
                CSA(ta, ones, ones, d[8], d[9]);
                CSA(tb, ones, ones, d[10], d[11]);
                CSA(fa, twos, twos, ta, tb);
                CSA(ta, ones, ones, d[12], d[13]);
                CSA(tb, ones, ones, d[14], d[15]);
                CSA(fb, twos, twos, ta, tb);
                CSA(eb, fours, fours, fa, fb);
                CSA(c, eights, eights, ea, eb);
                low[jj][0] = ones;
                low[jj][1] = twos;
                low[jj][2] = fours;
                low[jj][3] = eights;
#pragma unroll
                for (int q = 0; q < P; q++) {
                    u32 tt = pl[jj][q] & c;
                    pl[jj][q] ^= c;
                    c = tt;
                }
            }
        }
    }

#pragma unroll
    for (int jj = 0; jj < JB; jj++) {
        if (jg * JB + jj < bits) {
            for (u32 k = 0; k < bits; k++) {
                u32 n = 0;
#pragma unroll
                for (int q = 0; q < 4; q++) n += ((low[jj][q] >> k) & 1u) << q;
#pragma unroll
                for (int q = 0; q < P; q++) n += ((pl[jj][q] >> k) & 1u) << (q + 4);
                if (n) atomicAdd(&acc[jj * 32 + k], n);
            }
        }
    }
}

__device__ __forceinline__ void acc_clear(u32* acc) {
    for (u32 i = threadIdx.x; i < JB * 32; i += blockDim.x) acc[i] = 0;
    __syncthreads();
}

__device__ __forceinline__ void acc_flush(const u32* acc, u32 bits, u32 jg, u64* out) {
    __syncthreads();
    for (u32 i = threadIdx.x; i < JB * 32; i += blockDim.x) {
        const u32 j = jg * JB + i / 32, k = i % 32;
        if (j < bits && k < bits && acc[i]) atomicAdd(&out[j * bits + k], (u64)acc[i]);
    }
}

// ---- exact ----------------------------------------------------------------------

// Inputs [base, end) per launch (end - base a multiple of PER_THREAD).
template <int R, bool FULL>
__device__ void exact_body(u64 base, u64 end, u32 bits, u32 mask, u32 s0, u32 s1, u32 s2, u32 s3, u32 s4,
                           u32 m0, u32 m1, u32 m2, u32 m3, u64* out) {
    const u32 s[5] = {s0, s1, s2, s3, s4};
    const u32 m[4] = {m0, m1, m2, m3};
    __shared__ u32 acc[JB * 32];
    acc_clear(acc);
    const u64 t = (u64)blockIdx.x * blockDim.x + threadIdx.x;
    const u64 x0 = base + t * PER_THREAD;
    if (x0 < end) count_thread<R, FULL, false>(bits, mask, s, m, blockIdx.y, x0, Xo{0, 0, 0, 0}, 0, acc);
    acc_flush(acc, bits, blockIdx.y, out);
}

#define EXACT(R, FULL, NAME)                                                   \
    extern "C" __global__ void __launch_bounds__(256)                          \
        NAME(u32 bits, u32 mask, u32 s0, u32 s1, u32 s2, u32 s3, u32 s4,      \
             u32 m0, u32 m1, u32 m2, u32 m3, u64* out, u64 base, u64 end) {    \
        exact_body<R, FULL>(base, end, bits, mask, s0, s1, s2, s3, s4, m0, m1, \
                            m2, m3, out);                                      \
    }

EXACT(1, true, exact_r1_full)
EXACT(2, true, exact_r2_full)
EXACT(3, true, exact_r3_full)
EXACT(4, true, exact_r4_full)
EXACT(1, false, exact_r1_mask)
EXACT(2, false, exact_r2_mask)
EXACT(3, false, exact_r3_mask)
EXACT(4, false, exact_r4_mask)

// ---- sampled, batched over candidates ---------------------------------------------
//
// Candidate c draws n inputs: chunk k (CHUNK inputs, the last one shorter) is
// Xoshiro256::new(stream_seed(seeds[c], k)), input value next_u64() & mask.
// A launch covers sample positions [pos0, pos0 + span) of every candidate
// (pos0, span multiples of CHUNK). sample_prep steps each chunk's RNG and
// stores the state at the start of every thread's PER_THREAD inputs;
// sampled_* then counts from those states. States: [cand][span / PER_THREAD][4].

extern "C" __global__ void sample_prep(const u64* seeds, u64 n, u64 pos0, u64 span, u64* states) {
    const u32 cand = blockIdx.y;
    const u64 lc = (u64)blockIdx.x * blockDim.x + threadIdx.x;
    const u64 k = pos0 / CHUNK + lc;
    if (lc * CHUNK >= span || k * CHUNK >= n) return;
    u64 st = seeds[cand] ^ (k * 0xd1342543de82ef95ull);
    u64 q = splitmix64(&st);
    Xo x;
    x.s0 = splitmix64(&q);
    x.s1 = splitmix64(&q);
    x.s2 = splitmix64(&q);
    x.s3 = splitmix64(&q);
    u64* o = states + ((u64)cand * (span / PER_THREAD) + lc * TPC) * 4;
    for (int t = 0; t < TPC; t++) {
        o[t * 4 + 0] = x.s0;
        o[t * 4 + 1] = x.s1;
        o[t * 4 + 2] = x.s2;
        o[t * 4 + 3] = x.s3;
        if (t + 1 < TPC)
            for (int i = 0; i < PER_THREAD; i++) xo_next(x);
    }
}

// params: [cand][10] = mask, s0..s4, m0..m3; out: [cand][bits * bits].
template <int R, bool FULL>
__device__ void sampled_body(u32 bits, u64 n, u64 pos0, u64 span, const u32* params, const u64* states,
                             u64* out) {
    const u32 cand = blockIdx.z;
    const u32* pr = params + cand * 10;
    const u32 mask = pr[0];
    const u32 s[5] = {pr[1], pr[2], pr[3], pr[4], pr[5]};
    const u32 m[4] = {pr[6], pr[7], pr[8], pr[9]};
    __shared__ u32 acc[JB * 32];
    acc_clear(acc);
    const u64 tl = (u64)blockIdx.x * blockDim.x + threadIdx.x;
    const u64 p0 = pos0 + tl * PER_THREAD;
    if (tl * PER_THREAD < span && p0 < n) {
        const u64* st = states + ((u64)cand * (span / PER_THREAD) + tl) * 4;
        Xo x{st[0], st[1], st[2], st[3]};
        const u64 left = n - p0;
        const u32 valid = left < PER_THREAD ? (u32)left : PER_THREAD;
        count_thread<R, FULL, true>(bits, mask, s, m, blockIdx.y, 0, x, valid, acc);
    }
    acc_flush(acc, bits, blockIdx.y, out + (u64)cand * bits * bits);
}

#define SAMPLED(R, FULL, NAME)                                                              \
    extern "C" __global__ void __launch_bounds__(256)                                       \
        NAME(u32 bits, u64 n, u64 pos0, u64 span, const u32* params, const u64* states,    \
             u64* out) {                                                                    \
        sampled_body<R, FULL>(bits, n, pos0, span, params, states, out);                    \
    }

SAMPLED(1, true, sampled_r1_full)
SAMPLED(2, true, sampled_r2_full)
SAMPLED(3, true, sampled_r3_full)
SAMPLED(4, true, sampled_r4_full)
SAMPLED(1, false, sampled_r1_mask)
SAMPLED(2, false, sampled_r2_mask)
SAMPLED(3, false, sampled_r3_mask)
SAMPLED(4, false, sampled_r4_mask)

// ---- exact, pair-symmetric (full 32-bit domain only) --------------------------------
//
// d_j(x) = f(x) ^ f(x ^ 2^j) is the same for x and its partner x ^ 2^j, so
// over the full domain every pair is counted once and the counts doubled at
// the flush. Thread layout: x0 = base + t * PAIR_PER_THREAD with base a
// multiple of 2^17 and launches of whole warps, so
//   x bits 0..3    the G inputs of a Harley-Seal block: the partner's f is
//                  already in registers; the 8 pairs feed an 8-input tree;
//   x bits 4..11   the block loop (PAIR_NB = 256 blocks): skip blocks with
//                  bit j set, uniformly across the warp;
//   x bits 12..16  the lane: the partner's f is one shuffle away; each lane
//                  of a pair takes 8 of the 16 inputs, so 8 pairs per lane;
//   x bits 17..31  uniform per warp: skip when bit j is set.
// Counts equal exact_body's over the full domain bit for bit (tests/gpu.rs).
// blockIdx.y picks a group of PAIR_JB input bits. Tuned on the RTX 5080 with
// examples/gpu_bench.rs (2026-11-27): 128-thread blocks, 2^30-input launches.

#define PAIR_JB 11
#define PAIR_NB 256
#define PAIR_P 9        // planes for weight-16 carries (counts up to PAIR_NB)
#define PAIR_LANE0 12   // 4 + log2(PAIR_NB)
#define PAIR_PER_THREAD (G * PAIR_NB)

template <int R, int JG>
__device__ __forceinline__ void count_pair(const u32* s, const u32* m, u64 x0, u32* acc) {
    // low: weights 1,2,4,8; sx: weight 16; pl: weights 32.. (PAIR_P - 1 planes).
    // Each block's weight-16 carry waits in pend until the next block's
    // arrives; the two are added into sx with one CSA, so the plane ripple runs
    // once per 32 inputs.
    u32 low[PAIR_JB][4], sx[PAIR_JB], pend[PAIR_JB];
    u32 pl[PAIR_JB][PAIR_P - 1];
#pragma unroll
    for (int jj = 0; jj < PAIR_JB; jj++) {
#pragma unroll
        for (int q = 0; q < 4; q++) low[jj][q] = 0;
        sx[jj] = 0;
        pend[jj] = 0;
#pragma unroll
        for (int q = 0; q < PAIR_P - 1; q++) pl[jj][q] = 0;
    }
    const u32 s0 = s[0];
    for (int b = 0; b < PAIR_NB; b++) {
        u32 ys[G], h0[G];
#pragma unroll
        for (int g = 0; g < G; g++) {
            const u32 x = (u32)(x0 + b * G + g);
            const u32 y = x ^ (x >> s0);
            ys[g] = y;
            h0[g] = tail<R, true>(y, ~0u, s, m);
        }
#pragma unroll
        for (int jj = 0; jj < PAIR_JB; jj++) {
            const int j = JG * PAIR_JB + jj;
            if (j >= 32) continue;
            const bool reg = j < 4, lane = j >= PAIR_LANE0 && j < PAIR_LANE0 + 5;
            if (!reg && !lane && j >= PAIR_LANE0 && ((x0 >> j) & 1)) continue;  // warp-uniform skip
            u32 c = 0;
            const bool bskip = !reg && !lane && j < PAIR_LANE0 && ((b >> ((j - 4) & 31)) & 1);
            if (!bskip) {
                u32 ones = low[jj][0], twos = low[jj][1], fours = low[jj][2], eights = low[jj][3];
                u32 ta, tb, fa, fb, ea, eb;
                if (reg || lane) {
                    // 8 differences: each pair once
                    u32 d[8];
                    if (reg) {
                        const int bj = 1 << (j & 3);
#pragma unroll
                        for (int i = 0; i < 8; i++) {
                            const int g = ((i & ~(bj - 1)) << 1) | (i & (bj - 1));  // i-th g with bit j clear
                            d[i] = h0[g] ^ h0[g | bj];
                        }
                    } else {
                        const u32 lm = 1u << ((j - PAIR_LANE0) & 31);
                        const bool hi = (threadIdx.x & lm) != 0;
#pragma unroll
                        for (int i = 0; i < 8; i++) {
                            const u32 mine = hi ? h0[i + 8] : h0[i];
                            const u32 theirs = __shfl_xor_sync(0xffffffffu, hi ? h0[i] : h0[i + 8], lm);
                            d[i] = mine ^ theirs;
                        }
                    }
                    u32 c8;
                    CSA(ta, ones, ones, d[0], d[1]);
                    CSA(tb, ones, ones, d[2], d[3]);
                    CSA(fa, twos, twos, ta, tb);
                    CSA(ta, ones, ones, d[4], d[5]);
                    CSA(tb, ones, ones, d[6], d[7]);
                    CSA(fb, twos, twos, ta, tb);
                    CSA(c8, fours, fours, fa, fb);
                    c = eights & c8;
                    eights ^= c8;
                } else {
                    u32 d[G];
                    const u32 e = (1u << j) ^ ((1u << j) >> s0);
#pragma unroll
                    for (int g = 0; g < G; g++) d[g] = h0[g] ^ tail<R, true>(ys[g] ^ e, ~0u, s, m);
                    CSA(ta, ones, ones, d[0], d[1]);
                    CSA(tb, ones, ones, d[2], d[3]);
                    CSA(fa, twos, twos, ta, tb);
                    CSA(ta, ones, ones, d[4], d[5]);
                    CSA(tb, ones, ones, d[6], d[7]);
                    CSA(fb, twos, twos, ta, tb);
                    CSA(ea, fours, fours, fa, fb);
                    CSA(ta, ones, ones, d[8], d[9]);
                    CSA(tb, ones, ones, d[10], d[11]);
                    CSA(fa, twos, twos, ta, tb);
                    CSA(ta, ones, ones, d[12], d[13]);
                    CSA(tb, ones, ones, d[14], d[15]);
                    CSA(fb, twos, twos, ta, tb);
                    CSA(eb, fours, fours, fa, fb);
                    CSA(c, eights, eights, ea, eb);
                }
                low[jj][0] = ones;
                low[jj][1] = twos;
                low[jj][2] = fours;
                low[jj][3] = eights;
            }
            if ((b & 1) == 0) {
                pend[jj] = c;
            } else {
                u32 c32;
                CSA(c32, sx[jj], sx[jj], pend[jj], c);
#pragma unroll
                for (int q = 0; q < PAIR_P - 1; q++) {
                    u32 tt = pl[jj][q] & c32;
                    pl[jj][q] ^= c32;
                    c32 = tt;
                }
            }
        }
    }
#pragma unroll
    for (int jj = 0; jj < PAIR_JB; jj++) {
        const int j = JG * PAIR_JB + jj;
        if (j >= 32) continue;
        const int dbl = 1;  // every pair counted once
        for (u32 k = 0; k < 32; k++) {
            u32 n = ((sx[jj] >> k) & 1u) << 4;
#pragma unroll
            for (int q = 0; q < 4; q++) n += ((low[jj][q] >> k) & 1u) << q;
#pragma unroll
            for (int q = 0; q < PAIR_P - 1; q++) n += ((pl[jj][q] >> k) & 1u) << (q + 5);
            if (n) atomicAdd(&acc[jj * 32 + k], n << dbl);
        }
    }
}

template <int R>
__device__ void exact_pair_body(u64 base, u64 end, u32 s0, u32 s1, u32 s2, u32 s3, u32 s4, u32 m0, u32 m1,
                                u32 m2, u32 m3, u64* out) {
    const u32 s[5] = {s0, s1, s2, s3, s4};
    const u32 m[4] = {m0, m1, m2, m3};
    __shared__ u32 acc[PAIR_JB * 32];
    for (u32 i = threadIdx.x; i < PAIR_JB * 32; i += blockDim.x) acc[i] = 0;
    __syncthreads();
    const u64 t = (u64)blockIdx.x * blockDim.x + threadIdx.x;
    const u64 x0 = base + t * PAIR_PER_THREAD;
    if (x0 < end) {
        switch (blockIdx.y) {
            case 0: count_pair<R, 0>(s, m, x0, acc); break;
            case 1: count_pair<R, 1>(s, m, x0, acc); break;
            default: count_pair<R, 2>(s, m, x0, acc); break;
        }
    }
    __syncthreads();
    for (u32 i = threadIdx.x; i < PAIR_JB * 32; i += blockDim.x) {
        const u32 j = blockIdx.y * PAIR_JB + i / 32, k = i % 32;
        if (j < 32 && acc[i]) atomicAdd(&out[j * 32 + k], (u64)acc[i]);
    }
}

#define EXACT_PAIR(R, NAME)                                                     \
    extern "C" __global__ void __launch_bounds__(128, 1)                        \
        NAME(u32 s0, u32 s1, u32 s2, u32 s3, u32 s4, u32 m0, u32 m1, u32 m2,   \
             u32 m3, u64* out, u64 base, u64 end) {                             \
        exact_pair_body<R>(base, end, s0, s1, s2, s3, s4, m0, m1, m2, m3, out); \
    }

EXACT_PAIR(1, exact_pair_r1)
EXACT_PAIR(2, exact_pair_r2)
EXACT_PAIR(3, exact_pair_r3)
EXACT_PAIR(4, exact_pair_r4)

// ---- exact BIC (bic.rs) ---------------------------------------------------------
//
// For input bit i = blockIdx.y and pair index p in [base, end), x is p with a
// zero inserted at bit i and d = f(x) ^ f(x ^ 2^i); each unordered pair
// (x, x ^ 2^i) is visited once and the host doubles the counts. For each
// offset t in this block's group (blockIdx.z), the word d (t = 0) or
// d ^ rotr(d, t) (rotation within the width, 1 <= t <= bits/2) is summed per
// bit with the Harley-Seal tree of count_thread.
// out: [i][t][j] for i, j < bits and t <= bits/2.

#define BIC_TB 9          // offsets per block (two groups cover t = 0..16)
#define BIC_NB 64         // Harley-Seal blocks per thread
#define BIC_P 7           // planes for weight-16 carries (counts up to BIC_NB)
#define BIC_PER (G * BIC_NB)

template <int R, bool FULL>
__device__ void bic_body(u64 base, u64 end, u32 bits, u32 mask, const u32* s, const u32* m, u64* out) {
    __shared__ u32 acc[BIC_TB * 32];
    for (u32 q = threadIdx.x; q < BIC_TB * 32; q += blockDim.x) acc[q] = 0;
    __syncthreads();
    const u32 i = blockIdx.y, tg = blockIdx.z;
    const u64 p0 = base + ((u64)blockIdx.x * blockDim.x + threadIdx.x) * BIC_PER;
    if (p0 < end) {
        u32 low[BIC_TB][4];
        u32 pl[BIC_TB][BIC_P];
#pragma unroll
        for (int tt = 0; tt < BIC_TB; tt++) {
#pragma unroll
            for (int q = 0; q < 4; q++) low[tt][q] = 0;
#pragma unroll
            for (int q = 0; q < BIC_P; q++) pl[tt][q] = 0;
        }
        const u32 lowm = (1u << i) - 1u;
        const u32 e = (1u << i) ^ ((1u << i) >> s[0]);
        for (int b = 0; b < BIC_NB; b++) {
            u32 d[G];
#pragma unroll
            for (int g = 0; g < G; g++) {
                const u32 p = (u32)(p0 + b * G + g);
                const u32 x = (p & lowm) | ((p & ~lowm) << 1);
                const u32 y = x ^ (x >> s[0]);
                d[g] = tail<R, FULL>(y, mask, s, m) ^ tail<R, FULL>(y ^ e, mask, s, m);
            }
#pragma unroll
            for (int tt = 0; tt < BIC_TB; tt++) {
                const u32 t = tg * BIC_TB + tt;
                if (t <= bits / 2) {
                    u32 w[G];
#pragma unroll
                    for (int g = 0; g < G; g++)
                        w[g] = t == 0 ? d[g] : d[g] ^ (((d[g] >> t) | (d[g] << (bits - t))) & mask);
                    u32 ones = low[tt][0], twos = low[tt][1], fours = low[tt][2], eights = low[tt][3];
                    u32 ta, tb, fa, fb, ea, eb, c;
                    CSA(ta, ones, ones, w[0], w[1]);
                    CSA(tb, ones, ones, w[2], w[3]);
                    CSA(fa, twos, twos, ta, tb);
                    CSA(ta, ones, ones, w[4], w[5]);
                    CSA(tb, ones, ones, w[6], w[7]);
                    CSA(fb, twos, twos, ta, tb);
                    CSA(ea, fours, fours, fa, fb);
                    CSA(ta, ones, ones, w[8], w[9]);
                    CSA(tb, ones, ones, w[10], w[11]);
                    CSA(fa, twos, twos, ta, tb);
                    CSA(ta, ones, ones, w[12], w[13]);
                    CSA(tb, ones, ones, w[14], w[15]);
                    CSA(fb, twos, twos, ta, tb);
                    CSA(eb, fours, fours, fa, fb);
                    CSA(c, eights, eights, ea, eb);
                    low[tt][0] = ones;
                    low[tt][1] = twos;
                    low[tt][2] = fours;
                    low[tt][3] = eights;
#pragma unroll
                    for (int q = 0; q < BIC_P; q++) {
                        u32 z = pl[tt][q] & c;
                        pl[tt][q] ^= c;
                        c = z;
                    }
                }
            }
        }
#pragma unroll
        for (int tt = 0; tt < BIC_TB; tt++) {
            if (tg * BIC_TB + tt <= bits / 2) {
                for (u32 k = 0; k < bits; k++) {
                    u32 n = 0;
#pragma unroll
                    for (int q = 0; q < 4; q++) n += ((low[tt][q] >> k) & 1u) << q;
#pragma unroll
                    for (int q = 0; q < BIC_P; q++) n += ((pl[tt][q] >> k) & 1u) << (q + 4);
                    if (n) atomicAdd(&acc[tt * 32 + k], n);
                }
            }
        }
    }
    __syncthreads();
    for (u32 q = threadIdx.x; q < BIC_TB * 32; q += blockDim.x) {
        const u32 t = tg * BIC_TB + q / 32, k = q % 32;
        if (t <= bits / 2 && k < bits && acc[q]) atomicAdd(&out[((u64)i * (bits / 2 + 1) + t) * bits + k], (u64)acc[q]);
    }
}

#define BIC(R, FULL, NAME)                                                     \
    extern "C" __global__ void __launch_bounds__(256)                          \
        NAME(u32 bits, u32 mask, u32 s0, u32 s1, u32 s2, u32 s3, u32 s4,      \
             u32 m0, u32 m1, u32 m2, u32 m3, u64* out, u64 base, u64 end) {    \
        const u32 s[5] = {s0, s1, s2, s3, s4};                                 \
        const u32 m[4] = {m0, m1, m2, m3};                                     \
        bic_body<R, FULL>(base, end, bits, mask, s, m, out);                   \
    }

BIC(1, true, bic_r1_full)
BIC(2, true, bic_r2_full)
BIC(3, true, bic_r3_full)
BIC(4, true, bic_r4_full)
BIC(1, false, bic_r1_mask)
BIC(2, false, bic_r2_mask)
BIC(3, false, bic_r3_mask)
BIC(4, false, bic_r4_mask)

// ---- sampled, 64-bit, batched over candidates ----------------------------------------
//
// The same inputs as sampled_* (states from sample_prep; input = next_u64(),
// the full 64-bit word) and the same Harley-Seal counting with u64 lanes.
// blockIdx.y picks JB64 input bits. shifts: [cand][5], mults: [cand][4];
// out: [cand][64 * 64]. Counts equal bias::sampled's bit for bit (tests/gpu.rs).

#define JB64 4

template <int R>
__device__ __forceinline__ u64 tail64(u64 x, const u32* s, const u64* m) {
#pragma unroll
    for (int i = 0; i < R; i++) {
        if (i > 0) x ^= x >> s[i];
        x *= m[i];
    }
    return x ^ (x >> s[R]);
}

#define CSA64(h, l, a, b, c)          \
    {                                 \
        u64 u_ = (a) ^ (b);           \
        h = ((a) & (b)) | (u_ & (c)); \
        l = u_ ^ (c);                 \
    }

template <int R>
__device__ void sampled64_body(u64 n, u64 pos0, u64 span, const u32* shifts, const u64* mults, const u64* states,
                               u64* out) {
    const u32 cand = blockIdx.z;
    const u32 s[5] = {shifts[cand * 5 + 0], shifts[cand * 5 + 1], shifts[cand * 5 + 2], shifts[cand * 5 + 3],
                      shifts[cand * 5 + 4]};
    const u64 m[4] = {mults[cand * 4 + 0], mults[cand * 4 + 1], mults[cand * 4 + 2], mults[cand * 4 + 3]};
    const u32 jg = blockIdx.y;
    __shared__ u32 acc[JB64 * 64];
    for (u32 i = threadIdx.x; i < JB64 * 64; i += blockDim.x) acc[i] = 0;
    __syncthreads();
    const u64 tl = (u64)blockIdx.x * blockDim.x + threadIdx.x;
    const u64 p0 = pos0 + tl * PER_THREAD;
    if (tl * PER_THREAD < span && p0 < n) {
        const u64* st = states + ((u64)cand * (span / PER_THREAD) + tl) * 4;
        Xo rng{st[0], st[1], st[2], st[3]};
        const u64 left = n - p0;
        const u32 valid = left < PER_THREAD ? (u32)left : PER_THREAD;
        u64 low[JB64][4];
        u64 pl[JB64][P];
#pragma unroll
        for (int jj = 0; jj < JB64; jj++) {
#pragma unroll
            for (int q = 0; q < 4; q++) low[jj][q] = 0;
#pragma unroll
            for (int q = 0; q < P; q++) pl[jj][q] = 0;
        }
        const u32 s0 = s[0];
        for (int b = 0; b < NB; b++) {
            u64 ys[G], h0[G], vm[G];
#pragma unroll
            for (int g = 0; g < G; g++) {
                u64 x = xo_next(rng);
                vm[g] = (u32)(b * G + g) < valid ? ~0ull : 0ull;
                u64 y = x ^ (x >> s0);
                ys[g] = y;
                h0[g] = tail64<R>(y, s, m);
            }
#pragma unroll
            for (int jj = 0; jj < JB64; jj++) {
                const u32 j = jg * JB64 + jj;
                const u64 e = (1ull << j) ^ ((1ull << j) >> s0);
                u64 d[G];
#pragma unroll
                for (int g = 0; g < G; g++) d[g] = (h0[g] ^ tail64<R>(ys[g] ^ e, s, m)) & vm[g];
                u64 ones = low[jj][0], twos = low[jj][1], fours = low[jj][2], eights = low[jj][3];
                u64 ta, tb, fa, fb, ea, eb, c;
                CSA64(ta, ones, ones, d[0], d[1]);
                CSA64(tb, ones, ones, d[2], d[3]);
                CSA64(fa, twos, twos, ta, tb);
                CSA64(ta, ones, ones, d[4], d[5]);
                CSA64(tb, ones, ones, d[6], d[7]);
                CSA64(fb, twos, twos, ta, tb);
                CSA64(ea, fours, fours, fa, fb);
                CSA64(ta, ones, ones, d[8], d[9]);
                CSA64(tb, ones, ones, d[10], d[11]);
                CSA64(fa, twos, twos, ta, tb);
                CSA64(ta, ones, ones, d[12], d[13]);
                CSA64(tb, ones, ones, d[14], d[15]);
                CSA64(fb, twos, twos, ta, tb);
                CSA64(eb, fours, fours, fa, fb);
                CSA64(c, eights, eights, ea, eb);
                low[jj][0] = ones;
                low[jj][1] = twos;
                low[jj][2] = fours;
                low[jj][3] = eights;
#pragma unroll
                for (int q = 0; q < P; q++) {
                    u64 tt = pl[jj][q] & c;
                    pl[jj][q] ^= c;
                    c = tt;
                }
            }
        }
#pragma unroll
        for (int jj = 0; jj < JB64; jj++) {
            for (u32 k = 0; k < 64; k++) {
                u32 cnt = 0;
#pragma unroll
                for (int q = 0; q < 4; q++) cnt += (u32)((low[jj][q] >> k) & 1ull) << q;
#pragma unroll
                for (int q = 0; q < P; q++) cnt += (u32)((pl[jj][q] >> k) & 1ull) << (q + 4);
                if (cnt) atomicAdd(&acc[jj * 64 + k], cnt);
            }
        }
    }
    __syncthreads();
    u64* o = out + (u64)cand * 64 * 64;
    for (u32 i = threadIdx.x; i < JB64 * 64; i += blockDim.x) {
        const u32 j = jg * JB64 + i / 64, k = i % 64;
        if (acc[i]) atomicAdd(&o[j * 64 + k], (u64)acc[i]);
    }
}

#define SAMPLED64(R, NAME)                                                                          \
    extern "C" __global__ void __launch_bounds__(256)                                               \
        NAME(u64 n, u64 pos0, u64 span, const u32* shifts, const u64* mults, const u64* states,    \
             u64* out) {                                                                            \
        sampled64_body<R>(n, pos0, span, shifts, mults, states, out);                               \
    }

SAMPLED64(1, sampled64_r1)
SAMPLED64(2, sampled64_r2)
SAMPLED64(3, sampled64_r3)
SAMPLED64(4, sampled64_r4)
