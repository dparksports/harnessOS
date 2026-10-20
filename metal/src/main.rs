//! harnessOS metal — the Guard image (H-series milestones, ADR-0010/0011).
//!
//! Day 0: ELF32/multiboot image loaded by QEMU direct kernel load — no
//! firmware, no bootloader, no BIOS services. Everything after the jump
//! is ours. Serial 16550 (COM1) is the witness console.

#![no_std]
#![no_main]

use core::arch::{asm, global_asm};
use core::panic::PanicInfo;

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
// of the image and 4-byte aligned.
#[link_section = ".multiboot_header"]
#[used]
static MULTIBOOT_HEADER: [u32; 3] = [0x1BAD_B002, 0x0, !0x1BAD_B002 + 1];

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

fn print(s: &str) {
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

fn hex32(v: u32) -> [u8; 8] {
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

#[no_mangle]
pub extern "C" fn rust_main() -> ! {
    serial_init();
    println_metal!("harnessOS metal — day 0");
    println_metal!("loaded by QEMU direct kernel load: no firmware, no bootloader");
    let sb = unsafe { core::ptr::addr_of!(stack_bottom) as u32 };
    print("entry reached, serial COM1 live, stack ");
    print_hex("0x", sb);
    println_metal!(" (32 KiB .bss)");
    println_metal!("DAY 0: PASS");
    shutdown_qemu();
    loop {
        unsafe { asm!("hlt") }
    }
}

/// isa-debug-exit: QEMU exits with (code << 1) | 1 — the host treats
/// exit code 3 (our 1) as success. The witness console never has to be
/// killed by hand.
fn shutdown_qemu() {
    unsafe { outb(0x501, 1) };
}

unsafe extern "C" {
    static stack_bottom: u8;
}

#[panic_handler]
fn panic(info: &PanicInfo) -> ! {
    print("PANIC: ");
    print(info.location().map(|l| l.file()).unwrap_or("?"));
    println_metal!(" — halted");
    shutdown_qemu();
    loop {}
}
