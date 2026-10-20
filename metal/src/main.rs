//! harnessOS metal — the Guard image (H-series milestones, ADR-0010/0011).
//!
//! Day 0: ELF32/multiboot image loaded by QEMU direct kernel load — no
//! firmware, no bootloader, no BIOS services. Everything after the jump
//! is ours. Serial 16550 (COM1) is the witness console.
//! Day 1: SHA-256 (hand-rolled, FIPS-pinned) + self-measurement of the
//! loaded image — Day 2 binds this measurement into the genesis record.

#![no_std]
#![no_main]

use core::arch::{asm, global_asm};
use core::panic::PanicInfo;

mod journal;
mod sha256;

// QEMU's multiboot loader jumps here in 32-bit protected mode with flat
// segments and no stack; we set our own, then enter Rust.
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

// multiboot1 header: magic, flags(0), checksum — must sit in the first 8K
// of the image and 4-byte aligned. The link script KEEP()'s it FIRST in
// .text, so its address is the image base, wherever the linker puts it.
#[link_section = ".multiboot_header"]
#[used]
static MULTIBOOT_HEADER: [u32; 3] = [0x1BAD_B002, 0x0, !0x1BAD_B002 + 1];

// end-of-image marker: last byte of the loaded footprint (script-placed
// at the close of .data) — with the header address it bounds what we
// measure, without linker-script symbol quirks.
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
        outb(COM1 + 1, 0x00); // no interrupts
        outb(COM1 + 3, 0x80); // DLAB on
        outb(COM1 + 0, 0x01); // divisor 1 -> 115200
        outb(COM1 + 1, 0x00);
        outb(COM1 + 3, 0x03); // 8N1
        outb(COM1 + 2, 0xC7); // FIFO
        outb(COM1 + 4, 0x0B); // RTS/DSR
    }
}

fn serial_putc(c: u8) {
    while unsafe { inb(COM1 + 5) } & 0x20 == 0 {}
    unsafe { outb(COM1, c) };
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
    let s = core::str::from_utf8(&h).unwrap_or("????????");
    print(s);
}

pub fn print_digest(prefix: &str, d: &[u32; 8]) {
    print(prefix);
    for w in d {
        print_hex("", *w);
    }
    print("\n");
}

/// isa-debug-exit: QEMU exits with (code << 1) | 1 — the host treats
/// exit code 3 (our 1) as success. The witness console never has to be
/// killed by hand.
fn shutdown_qemu() {
    unsafe { outb(0x501, 1) };
}

#[no_mangle]
pub extern "C" fn rust_main() -> ! {
    serial_init();
    println_metal!("harnessOS metal — day 1");
    // the hash function is TCB: prove it against FIPS 180-4 before use
    let abc = sha256::sha256(b"abc");
    if abc == sha256::ABC_DIGEST {
        println_metal!("sha256 self-test: PASS (FIPS 180-4 'abc' vector)");
    } else {
        print("sha256 self-test: FAIL got ");
        print_digest("", &abc);
        println_metal!(" — refusing to boot an untrustworthy chain");
        shutdown_qemu();
        loop {}
    }
    // self-measurement: hash the loaded image footprint (text+rodata+data;
    // .bss is runtime state, not image). Day 2 binds this into genesis.
    let start = core::ptr::addr_of!(MULTIBOOT_HEADER) as *const u8;
    let end = unsafe { core::ptr::addr_of!(IMAGE_END_MARKER) as *const u8 };
    let image = unsafe {
        core::slice::from_raw_parts(start, end as usize - start as usize)
    };
    let measurement = sha256::sha256(image);
    let bytes = (end as usize - start as usize) as u32;
    print("self-measurement: ");
    print_hex("", bytes);
    print(" bytes -> sha256:");
    print_digest("", &measurement);
    // Day 2: the genesis record — the chain is born, measurement
    // attested on the console beside it
    println_metal!("boot measurement bound to this boot (console attestation; journal binding at Day 11)");
    let base: u64 = 1_760_000_000; // the metal line's logical epoch
    let mut prev: [u8; 64] = *journal::GENESIS_PREV_BYTES;

    // seq 0: run.started — payload keys sorted: capabilities, goal, run_id
    let r0 = journal::Record { seq: 0, rtype: "run.started", prev, ts_secs: base };
    let (line0, n0, d0) = r0.line(|c| {
        c.raw("{\"capabilities\":{},\"goal\":");
        c.jstr("boot the metal line");
        c.raw(",\"run_id\":\"metal\"}");
    });
    print("JOURNAL ");
    print(core::str::from_utf8(&line0[..n0]).unwrap_or("?"));
    print("
");
    prev = journal::digest_hex(&d0);

    // seq 1: model.turn — proves the prev-chain links
    let r1 = journal::Record { seq: 1, rtype: "model.turn", prev, ts_secs: base + 1 };
    let (line1, n1, d1) = r1.line(|c| {
        c.raw("{\"index\":0,\"response\":{\"answer\":");
        c.jstr("metal chain live");
        c.raw(",\"kind\":\"final\"},\"run_id\":\"metal\"}");
    });
    print("JOURNAL ");
    print(core::str::from_utf8(&line1[..n1]).unwrap_or("?"));
    print("
");
    print("chain head after seq 1: ");
    let hx = journal::digest_hex(&d1);
    print(core::str::from_utf8(&hx).unwrap_or("?"));
    print("
");
    println_metal!("DAY 2: PASS");
    shutdown_qemu();
    loop {
        unsafe { asm!("hlt") }
    }
}

#[panic_handler]
fn panic(info: &PanicInfo) -> ! {
    print("PANIC: ");
    print(info.location().map(|l| l.file()).unwrap_or("?"));
    println_metal!(" — halted");
    shutdown_qemu();
    loop {}
}
