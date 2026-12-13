//! The kernel's pure contract, built for the HOST.
//!
//! `tools/oracle.py` proves the metal image against Python byte for byte,
//! but it needs the dev rig (nightly Rust with build-std, QEMU). This
//! binary needs neither: stable cargo compiles the kernel's OWN
//! journal.rs, monitor.rs and sha256.rs — by path, verbatim — and answers
//! a line protocol that `tools/host_contract.py` checks against
//! src/protocol.py, src/ledger.py and src/monitor.py.
//!
//! What is mirrored here rather than included: main.rs's `hex32` and its
//! FINAL record emitter (main.rs is the serial boot path and cannot be
//! built for a hosted target). Both are marked MIRROR below; the QEMU
//! oracle remains the check that covers main.rs itself.
//!
//! Run from the repository root (metal/.cargo/config.toml names the
//! bare-metal target and is discovered from the working directory):
//!
//!     python tools/host_contract.py
//!
//! Protocol, one request per line, fields separated by TAB:
//!     J <seq> <prev 64 hex chars> <answer as hex>   -> J <n> <line as hex>
//!     P <path as hex>                               -> P <reason as hex | ->
//! n is 0 when the kernel refuses the record (it does not fit).

#[path = "../../src/journal.rs"]
mod journal;
#[path = "../../src/monitor.rs"]
mod monitor;
#[path = "../../src/sha256.rs"]
mod sha256;

/// MIRROR of main.rs `hex32`.
pub fn hex32(v: u32) -> [u8; 8] {
    let mut out = [b'0'; 8];
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut i = 8;
    let mut x = v;
    while i > 0 {
        i -= 1;
        out[i] = HEX[(x & 0xF) as usize];
        x >>= 4;
    }
    out
}

/// MIRROR of main.rs `BASE_SECS` / `RUN_ID`.
const BASE_SECS: u64 = 1_760_000_000;
const RUN_ID: &str = "metal";

fn unhex(text: &str) -> Vec<u8> {
    let value = |c: u8| match c {
        b'0'..=b'9' => c - b'0',
        b'a'..=b'f' => c - b'a' + 10,
        _ => panic!("not a hex digit in {text:?}"),
    };
    assert!(text.len() % 2 == 0, "odd hex length in {text:?}");
    text.as_bytes()
        .chunks(2)
        .map(|pair| value(pair[0]) * 16 + value(pair[1]))
        .collect()
}

fn hex(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0xF) as usize] as char);
    }
    out
}

fn text(bytes: Vec<u8>, what: &str) -> String {
    String::from_utf8(bytes).unwrap_or_else(|e| panic!("{what} is not UTF-8: {e}"))
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() != 3 {
        panic!("usage: host-check <requests file> <answers file>");
    }
    let requests = std::fs::read_to_string(&args[1]).expect("cannot read requests");
    let mut answers = String::new();
    for line in requests.lines() {
        let mut fields = line.split('\t');
        match fields.next() {
            Some("J") => {
                let seq: u32 = fields.next().expect("seq").parse().expect("seq");
                let prev_text = fields.next().expect("prev");
                let mut prev = [0u8; 64];
                assert_eq!(prev_text.len(), 64, "prev must be 64 hex chars");
                prev.copy_from_slice(prev_text.as_bytes());
                let answer = text(unhex(fields.next().expect("answer")), "answer");
                let rec = journal::Record {
                    seq,
                    rtype: "run.finished",
                    prev,
                    ts_secs: BASE_SECS + seq as u64,
                };
                let (line, n, _digest) = rec.line(|c| {
                    // MIRROR of main.rs's FINAL emitter
                    c.raw("{\"answer\":");
                    c.jstr(&answer);
                    c.raw(",\"run_id\":\"");
                    c.raw(RUN_ID);
                    c.raw("\"}");
                });
                answers.push_str(&format!("J\t{}\t{}\n", n, hex(&line[..n])));
            }
            Some("P") => {
                let path = text(unhex(fields.next().expect("path")), "path");
                let reason = monitor::path_error(&path).unwrap_or("-");
                answers.push_str(&format!("P\t{}\n", hex(reason.as_bytes())));
            }
            other => panic!("unknown request {other:?}"),
        }
    }
    std::fs::write(&args[2], answers).expect("cannot write answers");
}
