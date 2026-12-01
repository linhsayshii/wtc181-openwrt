# Boot chain

Found by disassembling the two bootloaders from the flash dump (`tools/re/`) and
confirmed on the device. All addresses are for this build:

- `factory_boot`: U-Boot 1.1.3 (Jun 25 2021 - 12:22:55)
- `normal_boot`: U-Boot 1.1.3 (Jun 25 2021 - 12:42:28)

## factory_boot

`factory_boot` is the first bootloader, at NAND offset 0. Its U-Boot proper starts at
offset 0x5fc0 of the decompressed payload, is linked at 0xa0200000 and relocates itself
to 0x87f98000. So for any function:

    runtime address = link address - 0xa0200000 + 0x87f98000

| What | Link | Runtime |
|---|---|---|
| `do_httpd` (recovery web server) | 0xa0219680 | 0x87fb1680 |
| `do_go` | 0xa0219140 | 0x87fb1140 |
| main loop (prompt and allowlist) | 0xa0218f30 | 0x87fb0f30 |
| "identity verified" flag, 1 = unlocked | 0xa024c3c0 | 0x87fe43c0 |
| table header check | 0xa02124f8 | 0x87faa4f8 |
| MD5 check of one slot | 0xa0212988 | 0x87faa988 |
| slot choice and fallback | 0xa0212d58 | 0x87faad58 |
| read / write `boot_flag` | 0xa02125d0 / 0xa02126b0 | 0x87faa5d0 / 0x87faa6b0 |
| slot variables: kernel, table, normal_boot offset | 0xa022ed60, +4, +8 | 0x87fc6d60, +4, +8 |

### Slot choice

1. Read `boot_flag`: 8 bytes at flash size / 2 = 0x4000000, `55 aa 42 46 00 00 00 NN`
   with NN = 1 or 2. If it is unreadable, write 1.
2. Check the slot the flag names. If it passes, boot it.
3. If it fails, check the other slot. If that passes, boot it and rewrite `boot_flag`
   with the other slot's number.
4. If both fail, stop at the locked prompt.

A slot with a wrong MD5 therefore falls back by itself. A kernel that passes the MD5 and
then hangs does not.

### What the check covers

The check reads 0xd0 bytes of the slot's partition table and compares five fields with
the slot's fixed values: normal_boot offset, its size 0x20000, table offset, its size
0x20000, kernel offset. Then it hashes:

- "uboot": the normal_boot partition, MD5 at table+0x90;
- "kernel and romfs": the kernel partition followed by the rootfs partition, both in
  full including the padding, MD5 at table+0xa0.

Offsets and lengths for the hash come from the table. The entries "factory info" and
"radio data" exist in the code but are skipped.

### Partition table

One table per slot, at 0x6c0000 and 0x46c0000. All fields are big-endian.

| Offset | Content |
|---|---|
| 0x04 | `55 aa` |
| 0x06 | 16 bytes, closed by `aa 55` at 0x16. Neither bootloader reads them |
| 0x18, 0x1c | kernel text base and entry point (stock: 0x81001000) |
| 0x24 | number of partitions (9) |
| 0x28.. | (offset, size) pairs: factory_boot, factory_info, art, config, normal_boot, table, kernel, rootfs, rootfs_data |
| 0x90 | MD5 of normal_boot |
| 0xa0 | MD5 of kernel partition + rootfs partition |
| 0xb0 | 16 bytes, not read by either bootloader |
| 0xc0 | `WTC181` |

The rest of the block is 0xff. The image_2 table differs from the image_1 table only in
the four slot offsets.

### The prompt

Autoboot stops when the string `slp` arrives on the UART. This works on a warm reboot.
Sending it at power-on kept the router from starting at all; see the UART note in the
README.

The banner line "Press reset button to enter recovery mode" is only text. The autoboot
function (0xa0218390) waits 300 ms for the stop string and nothing else, and no code in
`factory_boot` reads the reset button on GPIO 8. Its recovery web server starts by
itself only when no `bootcmd` is set.

The prompt `MT7621 #` is locked. It accepts `go`, `reset`, `jmpaddr` and `printenv`.
A hidden `goash` command unlocks it but needs a signature. `go` has no restriction, and
that is the way in:

1. `go 0x87fb1680` starts the recovery web server at 192.168.1.1.
2. Upload any file with `curl -F "fileName=@FILE" http://192.168.1.1/`. The server checks
   an RSA signature, rejects the file and writes nothing to flash. The bytes stay in RAM
   at 0x82000000.
3. Ctrl-C leaves the server. `go` into the uploaded code.

`tools/unlock_payload.bin` is 2 MB of one repeated stub that stores 1 in the flag at
0x87fe43c0. After `go 0x82100000` the prompt accepts the full command table: `mdio`,
`nand`, `reset`, `go`, `bootm`, `tftpboot`, `httpd`, `mtest`, `nm`, `mm`, `md`,
`saveenv`, `setenv`, `printenv`, `help`, `version`.

Things to know at this prompt:

- An empty line repeats the previous command.
- `nand read <flash> <mem> <len>`, `nand write <flash> <mem> <len>` (erases first),
  `nand erase <flash> <len>`.
- `bootm` here is not a uImage booter. It loads normal_boot from NAND over the address it
  is given and jumps to it.
- `go` to an address that already ran other code silently runs the old code from the
  instruction cache. `go 0x82100000` after the unlock stub ran there returned 0 without
  doing anything. Enter new code at a fresh address.

## normal_boot

`normal_boot` is a uImage with U-Boot proper at partition offset 0x5000, linked at
0xa0800000. It is not locked.

It reads `boot_flag` itself. For 2 it sets `bootcmd` to `bootm 0x46c0000`, otherwise it
keeps the default `bootm 0x006c0000`. Its `bootm <table>`:

1. reads 0xd0 bytes of the table;
2. reads the kernel partition (offset and size from the table) to 0x80100000;
3. LZMA-decompresses it to the text base from the table;
4. jumps to the entry point from the table.

There is no magic or MD5 check at this stage.

Its commands are `nand`, `bootm`, `tftpboot`, `setenv`, `printenv` and `reset`; there is
no `go`. The stop string is `slp` as well, but the default boot delay is 0 ms. Its delay
loop compares raw 32-bit timer values (440 000 per ms), so a delay that runs past 2^32
never ends.

`factory_boot` does not use the uImage header of the partition beyond the word at +0x34
(0x5000, the offset of U-Boot proper). It reads 0x20000 bytes from partition offset
0x5000 to 0xa0800000 and jumps there. The last 0x2d00 bytes of the partition are empty
and end up in RAM behind the image. [reset-button-recovery.md](reset-button-recovery.md)
uses that space.

## What this means for an OpenWrt kernel

The compressed kernel sits at 0x80100000..0x80500000 while it is unpacked, so a kernel
linked at 0x80001000 cannot be unpacked in place. OpenWrt's `relocate-kernel` solves it:

    KERNEL := kernel-bin | append-dtb | relocate-kernel 0x80001000 | lzma

The result is a raw LZMA stream (same parameters as the stock kernel: lc1 lp2 pb2, 8 MiB
dictionary) of 64 KiB of zeros, a small loader, a size word, then kernel and DTB. The
loader is linked at 0x81000000, copies the kernel to 0x80001000 and jumps there. The
image_2 table therefore uses text base and entry 0x81000000. The stock value 0x81001000
must not be used: the loader would first copy itself 4 KiB down, over the code it is
running.

The OpenWrt table is the stock image_2 table with 24 bytes changed: 0x18..0x1f and the
MD5 at 0xa0.

## NAND details that matter

- The OpenWrt MT7621 NAND driver and the bootloader read each other's pages. This was
  checked both ways: OpenWrt reads the stock partitions with the MD5 values of the stock
  dump, and factory_boot's own check accepts a slot written from OpenWrt.
- The OpenWrt driver does not program pages that are all 0xff, so the padding behind
  kernel and rootfs stays erased. The bootloader reads erased pages as 0xff without an
  error.
- How the bootloader handles bad blocks is not known. The slot on this unit has none.
