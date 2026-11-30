//! `mixlab sample --list` scores each spec from the same sampled counts as
//! `racing::sample_counts_cpu` (seed --seed for every spec), in input order.
use mixlab::mixers::Xmx;
use std::io::Write;
use std::process::{Command, Stdio};

#[test]
fn sample_list_matches_library_counts() {
    let specs = ["[27 3c79ac492ba7b653 33 1c69b3f74ac4ae35 27]", "[33 ff51afd7ed558ccd 33 c4ceb9fe1a85ec53 33]", "[12 9e3779b9 7 85ebca6b 13]"];
    for (bits, sel, cpu) in [(64u32, &specs[..2], true), (64, &specs[..2], false), (32, &specs[2..], true)] {
        let mut args = vec!["sample".to_string(), "--bits".into(), bits.to_string(), "--list".into(), "-".into(), "--samples".into(), "70000".into(), "--seed".into(), "9".into(), "--chunk".into(), "1".into()];
        if cpu {
            args.push("--cpu".into());
        }
        let mut child = Command::new(env!("CARGO_BIN_EXE_mixlab")).args(&args).stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn().unwrap();
        child.stdin.take().unwrap().write_all((sel.join("\n") + "\n").as_bytes()).unwrap();
        let out = child.wait_with_output().unwrap();
        assert!(out.status.success());
        let lines: Vec<String> = String::from_utf8(out.stdout).unwrap().lines().map(String::from).collect();
        assert_eq!(lines[0], "spec,score,ms,sd_ms,log2n");
        assert_eq!(lines.len(), sel.len() + 1);
        for (spec, line) in sel.iter().zip(&lines[1..]) {
            let x = Xmx::parse(bits, spec).unwrap();
            let ms = mixlab::racing::sample_counts_cpu(&x, 70000, 9).ms_debiased();
            let f: Vec<&str> = line.split(',').collect();
            assert_eq!(f[0], x.to_string());
            assert_eq!(f[2].parse::<f64>().unwrap(), ms, "{line}");
            assert_eq!(f[1].parse::<f64>().unwrap(), mixlab::search::ms_to_score(ms));
        }
    }
}
