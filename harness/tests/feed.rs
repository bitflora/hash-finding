//! `mixlab feed` streams mix(input(i)) little-endian for PractRand; the
//! inputs are the RRC-style transforms of analysis/practrand_feed.c.
use mixlab::mixers::Xmx;
use std::process::Command;

fn feed(bits: u32, spec: &str, extra: &[&str], n: usize) -> Vec<u64> {
    let mut args = vec!["feed".to_string(), "--bits".into(), bits.to_string(), "--spec".into(), spec.into(), "--count".into(), n.to_string()];
    args.extend(extra.iter().map(|s| s.to_string()));
    let out = Command::new(env!("CARGO_BIN_EXE_mixlab")).args(&args).output().unwrap();
    assert!(out.status.success());
    let wb = (bits / 8) as usize;
    assert_eq!(out.stdout.len(), n * wb);
    out.stdout.chunks(wb).map(|c| c.iter().rev().fold(0u64, |a, &b| (a << 8) | b as u64)).collect()
}

#[test]
fn feed_matches_apply_for_every_mode() {
    let n = 40_000; // crosses the 2^14-word buffer
    for (bits, spec) in [(64u32, "[32 ed28512f362b0ab5 28 7a62d6b836947145 28]"), (32, "[16 4b0332d3 15 549a3597 15]")] {
        let x = Xmx::parse(bits, spec).unwrap();
        let m = if bits == 64 { u64::MAX } else { 0xffff_ffff };
        let cases: Vec<(Vec<&str>, Box<dyn Fn(u64) -> u64>)> = vec![
            (vec![], Box::new(|i| i)),
            (vec!["--mode", "rotate", "--rot", "16"], Box::new(move |i| ((i << 16) | (i >> (bits - 16))) & m)),
            (vec!["--mode", "reverse"], Box::new(move |i| i.reverse_bits() >> (64 - bits))),
            (vec!["--mode", "complement"], Box::new(move |i| !i & m)),
            (vec!["--mode", "weyl"], Box::new(move |i| if bits == 64 { i.wrapping_mul(0x9e3779b97f4a7c15) } else { i.wrapping_mul(0x9e3779b9) & m })),
        ];
        for (args, input) in cases {
            let got = feed(bits, spec, &args, n);
            for (i, &y) in got.iter().enumerate() {
                assert_eq!(y, x.apply(input(i as u64)), "{spec} {args:?} i={i}");
            }
        }
    }
}
