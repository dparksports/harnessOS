/* harnessOS metal — ELF32/i386, loaded by QEMU direct kernel load
   (multiboot). Entry at 1 MiB; multiboot header first in the file. */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
  . = 1M;
  .text : ALIGN(4K)
  {
    KEEP(*(.multiboot_header))
    *(.text.entry)
    *(.text .text.*)
  }
  .rodata : ALIGN(4K) { *(.rodata .rodata.*) }
  .data   : ALIGN(4K) { *(.data .data.*) *(.data.end_marker) }
  .bss    : ALIGN(4K) { *(.bss .bss.*) *(COMMON) }
  /DISCARD/ : { *(.eh_frame .note .comment) }
}
