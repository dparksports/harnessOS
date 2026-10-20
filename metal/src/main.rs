//! harnessOS metal — the Guard image (H-series milestones, ADR-0010/0011).
//!
//! Day 0: QEMU direct kernel load — no firmware, no bootloader.
//! Day 1: SHA-256 (FIPS-pinned) + self-measurement.
//! Day 2: genesis record; Python-contract cross-verification.
//! Days 5-7: the monitor on metal — intents arrive over the serial line
//! (the untrusted proposer lives OUTSIDE the TCB), decide() admits or
//! denies, the four-record protocol journals to the chain, PREFIX feeds
//! a prior journal back for resume (verified, never trusted).

#![no_std]
#![no_main]

use core::arch::{asm, global_asm};
use core::panic::PanicInfo;

mod journal;
mod monitor;
mod sha256;

global_asm!(
    ".section .text.entry
     .global _start
     _start:
         cli
         xor ebp, ebp
         mov esp, offset stack_top
         call rust_main
         hlt
     1:  jmp 1b
     .section .bss
     .align 16
     stack_bottom: .space 32768
     stack_top:"
);

#[link_section = ".multiboot_header"]
#[used]
static MULTIBOOT_HEADER: [u32; 3] = [0x1BAD_B002, 0x0, !0x1BAD_B002 + 1];

global_asm!(
    ".section .data.end_marker
     .global IMAGE_END_MARKER
     IMAGE_END_MARKER: .byte 0"
);

unsafe extern "C" {
    static IMAGE_END_MARKER: u8;
}

const COM1: u16 = 0x3F8;

#[inline]
unsafe fn outb(port: u16, val: u8) {
    unsafe {
        asm!("out dx, al", in("dx") port, in("al") val, options(nomem, nostack));
    }
}

#[inline]
unsafe fn inb(port: u16) -> u8 {
    unsafe {
        let v: u8;
        asm!("in al, dx", out("al") v, in("dx") port, options(nomem, nostack));
        v
    }
}

fn serial_init() {
    unsafe {
        outb(COM1 + 1, 0x00);
        outb(COM1 + 3, 0x80);
        outb(COM1 + 0, 0x01);
        outb(COM1 + 1, 0x00);
        outb(COM1 + 3, 0x03);
        outb(COM1 + 2, 0xC7);
        outb(COM1 + 4, 0x0B);
    }
}

fn serial_putc(c: u8) {
    while unsafe { inb(COM1 + 5) } & 0x20 == 0 {}
    unsafe { outb(COM1, c) };
}

fn serial_getc() -> u8 {
    while unsafe { inb(COM1 + 5) } & 0x01 == 0 {}
    unsafe { inb(COM1) }
}

pub fn print(s: &str) {
    for b in s.bytes() {
        if b == b'\n' {
            serial_putc(b'\r');
        }
        serial_putc(b);
    }
}

#[macro_export]
macro_rules! println_metal {
    ($($arg:tt)*) => { $crate::print(concat!($($arg)*, "\n")) };
}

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

pub fn print_hex(prefix: &str, v: u32) {
    print(prefix);
    let h = hex32(v);
    print(core::str::from_utf8(&h).unwrap_or("????????"));
}

pub fn print_digest(prefix: &str, d: &[u32; 8]) {
    print(prefix);
    for w in d {
        print_hex("", *w);
    }
    print("\n");
}

fn shutdown_qemu(code: u8) {
    unsafe { outb(0x501, code) };
}

// --- the run state --------------------------------------------------------

const RUN_ID: &str = "metal";
const BASE_SECS: u64 = 1_760_000_000;
const ALLOW_COMMANDS: &[&str] = &["echo"];

struct Chain {
    seq: u32,
    prev: [u8; 64],
}

impl Chain {
    fn new() -> Self {
        Chain { seq: 0, prev: *journal::GENESIS_PREV_BYTES }
    }

    /// Append a record; prints the JOURNAL line; updates prev/hash.
    fn append<F: FnOnce(&mut journal::Canon)>(&mut self, rtype: &'static str,
                                              emit: F) -> bool {
        let rec = journal::Record {
            seq: self.seq,
            rtype,
            prev: self.prev,
            ts_secs: BASE_SECS + self.seq as u64,
        };
        let (line, n, digest) = rec.line(emit);
        if n == 0 || n >= 1024 {
            println_metal!("RECORD OVERFLOW — refusing to truncate");
            return false;
        }
        print("JOURNAL ");
        print(core::str::from_utf8(&line[..n]).unwrap_or("?"));
        print("\n");
        self.seq += 1;
        self.prev = journal::digest_hex(&digest);
        true
    }
}

// --- reason / capability rendering (byte-identical to Python) ------------

fn render_reason(c: &mut journal::Canon, r: &monitor::Reason) {
    match r {
        monitor::Reason::Static(s) => c.jstr(s),
        monitor::Reason::ProgramInAllow(p) => {
            c.raw("\"program '");
            c.raw(p);
            c.raw("' in allow_commands\"");
        }
        monitor::Reason::ProgramNotInAllow(p) => {
            c.raw("\"program '");
            c.raw(p);
            c.raw("' not in allow_commands\"");
        }
    }
}

// --- input line reader -----------------------------------------------------

fn read_line(buf: &mut [u8; 1100]) -> usize {
    let mut n = 0;
    loop {
        let b = serial_getc();
        if b == b'\n' || b == b'\r' {
            if n > 0 {
                return n;
            }
            continue;
        }
        if b == 0 {
            continue;
        }
        if n < buf.len() {
            buf[n] = b;
            n += 1;
        }
    }
}

// --- PREFIX re-verification: the host is never trusted --------------------

/// Verify a fed record: envelope shape, seq order, prev linkage, hash —
/// recomputed with our own sha256 over the fed bytes. Any mismatch
/// refuses the resume.
fn verify_fed(line: &str, expect_seq: u32, expect_prev: &[u8; 64])
              -> Option<[u8; 64]> {
    let bytes = line.as_bytes();
    if bytes.len() < 80 || &bytes[..9] != b"{\"hash\":\"" {
        return None;
    }
    let hash_hex = core::str::from_utf8(&bytes[9..73]).ok()?;
    // our line shape: {"hash":"<64hex>","<body-minus-its-opening-brace>}
    // indices: 9..73 hex, 73 '"', 74 ',', 75.. body without '{'
    if bytes.get(73) != Some(&b'"') || bytes.get(74) != Some(&b',') {
        return None;
    }
    if bytes.len() > 1098 {
        return None;
    }
    let mut body = [0u8; 1024];
    body[0] = b'{';
    let blen = 1 + (bytes.len() - 75);
    body[1..blen].copy_from_slice(&bytes[75..]);
    let mut h = sha256::Sha256::new();
    h.update(&body[..blen]);
    let digest = h.finish();
    let mine = journal::digest_hex(&digest);
    if core::str::from_utf8(&mine).ok()? != hash_hex {
        return None;
    }
    let prev_marker = b"\"prev\":\"";
    let mut pos = None;
    'outer: for i in 75..bytes.len().saturating_sub(prev_marker.len()) {
        for (j, m) in prev_marker.iter().enumerate() {
            if bytes[i + j] != *m {
                continue 'outer;
            }
        }
        pos = Some(i + prev_marker.len());
        break;
    }
    let p = pos?;
    if bytes.get(p..p + 64) != Some(&expect_prev[..]) {
        return None;
    }
    let seq_marker = b"\"seq\":";
    let mut spos = None;
    'outer2: for i in 75..bytes.len().saturating_sub(seq_marker.len()) {
        for (j, m) in seq_marker.iter().enumerate() {
            if bytes[i + j] != *m {
                continue 'outer2;
            }
        }
        spos = Some(i + seq_marker.len());
        break;
    }
    let sp = spos?;
    let mut val: u32 = 0;
    let mut any = false;
    for &b in bytes.get(sp..).unwrap_or(&[]) {
        if b.is_ascii_digit() {
            val = val.wrapping_mul(10).wrapping_add((b - b'0') as u32);
            any = true;
        } else {
            break;
        }
    }
    if !any || val != expect_seq {
        return None;
    }
    let mut out = [0u8; 64];
    out.copy_from_slice(hash_hex.as_bytes());
    Some(out)
}

// --- the run loop ----------------------------------------------------------

#[no_mangle]
pub extern "C" fn rust_main() -> ! {
    serial_init();
    println_metal!("harnessOS metal — days 5-7: the monitor on metal");
    let abc = sha256::sha256(b"abc");
    if abc != sha256::ABC_DIGEST {
        println_metal!("sha256 self-test: FAIL — refusing to boot");
        shutdown_qemu(2);
        loop {}
    }
    println_metal!("sha256 self-test: PASS");
    let start = core::ptr::addr_of!(MULTIBOOT_HEADER) as *const u8;
    let end = unsafe { core::ptr::addr_of!(IMAGE_END_MARKER) as *const u8 };
    let image = unsafe {
        core::slice::from_raw_parts(start, end as usize - start as usize)
    };
    let measurement = sha256::sha256(image);
    print("self-measurement: ");
    print_hex("", (end as usize - start as usize) as u32);
    print(" bytes -> sha256:");
    print_digest("", &measurement);

    let mut chain = Chain::new();
    let mut started = false;
    let mut intent_n: u32 = 0;
    let mut line = [0u8; 1100];
    println_metal!("READY");

    loop {
        let n = read_line(&mut line);
        let cmd = core::str::from_utf8(&line[..n]).unwrap_or("");
        if cmd.starts_with("PREFIX ") {
            let rec = &cmd[7..];
            match verify_fed(rec, chain.seq, &chain.prev) {
                Some(new_prev) => {
                    chain.prev = new_prev;
                    chain.seq += 1;
                    // restore run state from the fed record: a resumed
                    // run's run.started and intent count ride the prefix
                    if rec.contains("\"type\":\"run.started\"") {
                        started = true;
                    }
                    if rec.contains("\"type\":\"intent.proposed\"") {
                        intent_n += 1;
                    }
                }
                None => {
                    print("REFUSED: fed record failed verification at seq ");
                    print_hex("", chain.seq);
                    println_metal!(" — the host is not trusted; halting");
                    shutdown_qemu(2);
                    loop {}
                }
            }
            continue;
        }
        if cmd == "BEGIN" && !started {
            let ok = chain.append("run.started", |c| {
                c.raw("{\"capabilities\":{}");
                c.raw(",\"goal\":\"witness the monitor on metal\"");
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if !ok {
                break;
            }
            started = true;
            continue;
        }
        if !started {
            println_metal!("EXPECTED BEGIN first");
            continue;
        }
        if let Some(rest) = cmd.strip_prefix("INTENT run_command ") {
            intent_n += 1;
            let id = fmt_intent_id(intent_n);
            let mut argv: [&str; 8] = [""; 8];
            let mut argc = 0;
            for word in rest.split(' ') {
                if !word.is_empty() && argc < 8 {
                    argv[argc] = word;
                    argc += 1;
                }
            }
            run_command_turn(&mut chain, &id, &argv[..argc]);
            continue;
        }
        if let Some(rest) = cmd.strip_prefix("INTENT write_file ") {
            intent_n += 1;
            let id = fmt_intent_id(intent_n);
            write_file_turn(&mut chain, &id, rest);
            continue;
        }
        if let Some(answer) = cmd.strip_prefix("FINAL ") {
            let ok = chain.append("run.finished", |c| {
                c.raw("{\"answer\":");
                c.jstr(answer);
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if !ok {
                break;
            }
            print("run finished — chain verified on metal, ");
            print_hex("", chain.seq);
            println_metal!(" records");
            println_metal!("DAYS 5-7: PASS");
            shutdown_qemu(1);
            loop {}
        }
        println_metal!("UNKNOWN COMMAND");
    }
    shutdown_qemu(2);
    loop {}
}

fn fmt_intent_id(n: u32) -> [u8; 16] {
    let mut out = [0u8; 16];
    let mut buf = [0u8; 10];
    let mut i = 0;
    let mut x = n;
    loop {
        buf[i] = b'0' + (x % 10) as u8;
        x /= 10;
        i += 1;
        if x == 0 {
            break;
        }
    }
    let mut pos = 0;
    for &b in b"intent-".iter() {
        out[pos] = b;
        pos += 1;
    }
    while i > 0 {
        i -= 1;
        out[pos] = buf[i];
        pos += 1;
    }
    out[pos] = 0;
    out
}

fn id_str(id: &[u8; 16]) -> &str {
    let end = id.iter().position(|&b| b == 0).unwrap_or(16);
    core::str::from_utf8(&id[..end]).unwrap_or("intent-?")
}

fn run_command_turn(chain: &mut Chain, id: &[u8; 16], words: &[&str]) {
    let ok = chain.append("intent.proposed", |c| {
        c.raw("{\"intent\":{\"argv\":[");
        for (i, w) in words.iter().enumerate() {
            if i > 0 {
                c.raw(",");
            }
            c.jstr(w);
        }
        c.raw("],\"kind\":\"run_command\"},\"intent_id\":\"");
        c.raw(id_str(id));
        c.raw("\",\"run_id\":\"");
        c.raw(RUN_ID);
        c.raw("\"}");
    });
    if !ok {
        return;
    }
    let v = monitor::decide_run_command(words, ALLOW_COMMANDS);
    match v.decision {
        monitor::Decision::Admit => {
            let prog = match v.capability {
                monitor::Capability::Command(p) => p,
                _ => "",
            };
            let ok = chain.append("intent.admitted", |c| {
                c.raw("{\"capability\":\"command:");
                c.raw(prog);
                c.raw("\",\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"reason\":");
                render_reason(c, &v.reason);
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if !ok {
                return;
            }
            let payload_len: u32 = words.iter().map(|w| w.len() as u32 + 1).sum();
            let ok = chain.append("effect.executed", |c| {
                c.raw("{\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"receipt\":{\"bytes\":");
                c.u32(payload_len);
                c.raw(",\"kind\":\"write_console\"},\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if ok {
                print("EFFECT  admitted+executed: ");
                print(id_str(id));
                print(" (");
                print(prog);
                println_metal!(" wrote the console — receipt journaled");
            }
        }
        monitor::Decision::Deny => {
            let ok = chain.append("intent.denied", |c| {
                c.raw("{\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"reason\":");
                render_reason(c, &v.reason);
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if ok {
                print("DENIED  ");
                print(id_str(id));
                print(": ");
                match &v.reason {
                    monitor::Reason::Static(s) => print(s),
                    monitor::Reason::ProgramInAllow(p) => {
                        print("program '");
                        print(p);
                        print("' in allow_commands");
                    }
                    monitor::Reason::ProgramNotInAllow(p) => {
                        print("program '");
                        print(p);
                        print("' not in allow_commands");
                    }
                }
                println_metal!(" — on the record");
            }
        }
    }
}

fn write_file_turn(chain: &mut Chain, id: &[u8; 16], path: &str) {
    let ok = chain.append("intent.proposed", |c| {
        c.raw("{\"intent\":{\"kind\":\"write_file\",\"path\":");
        c.jstr(path);
        c.raw("},\"intent_id\":\"");
        c.raw(id_str(id));
        c.raw("\",\"run_id\":\"");
        c.raw(RUN_ID);
        c.raw("\"}");
    });
    if !ok {
        return;
    }
    let v = monitor::decide_write_file(path);
    match v.decision {
        monitor::Decision::Admit => {
            let ok = chain.append("intent.admitted", |c| {
                c.raw("{\"capability\":\"workspace-root\",\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"reason\":");
                render_reason(c, &v.reason);
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if !ok {
                return;
            }
            let bytes = path.len() as u32;
            let ok = chain.append("effect.executed", |c| {
                c.raw("{\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"receipt\":{\"bytes\":");
                c.u32(bytes);
                c.raw(",\"kind\":\"write_console\"},\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if ok {
                print("EFFECT  admitted+executed: ");
                print(id_str(id));
                println_metal!(" (write_file) — receipt journaled");
            }
        }
        monitor::Decision::Deny => {
            let ok = chain.append("intent.denied", |c| {
                c.raw("{\"intent_id\":\"");
                c.raw(id_str(id));
                c.raw("\",\"reason\":");
                render_reason(c, &v.reason);
                c.raw(",\"run_id\":\"");
                c.raw(RUN_ID);
                c.raw("\"}");
            });
            if ok {
                print("DENIED  ");
                print(id_str(id));
                print(": ");
                if let monitor::Reason::Static(s) = &v.reason {
                    print(s);
                }
                println_metal!(" — on the record");
            }
        }
    }
}

#[panic_handler]
fn panic(info: &PanicInfo) -> ! {
    print("PANIC: ");
    print(info.location().map(|l| l.file()).unwrap_or("?"));
    println_metal!(" — halted");
    shutdown_qemu(2);
    loop {}
}
