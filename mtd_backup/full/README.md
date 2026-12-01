# Full stock dump, 2026-12-01

Taken from the running stock firmware over the e-Link root shell (`tools/stock_dump.py`).
Every file matched `md5sum /dev/mtdN` on the router. See `report.txt` and `SHA256SUMS`.

- `firmware.bin` = NAND 0x6c0000..0x26e0000: table at +0, kernel at +0x100000 (4 MB),
  rootfs at +0x900000 (6 MB). `firmware_bak.bin` is the same for image_2 (0x46c0000).
- `normal_boot_bak.bin` holds the patched (`bootdelay=3`) copy. That is why image_2 also
  failed validation during the brick.
- Not covered (no mtd device in stock Linux): 0x40000-0x140000, 0x160000-0x260000,
  0x280000-0x380000, 0x5a0000-0x6c0000, 0x26e0000-0x4000000, 0x4020000-0x4580000,
  0x45a0000-0x46c0000, 0x66e0000-0x6a00000.

Table facts confirmed from these dumps:

- table+0x18 / +0x1c: kernel text base and entry point (0x81001000 for stock).
- table+0x28..: big-endian (offset, size) pairs.
- table+0x90: MD5 of the normal_boot partition (0x20000 bytes).
- table+0xa0: MD5 of kernel partition (4 MB) followed by rootfs partition (6 MB).
- The kernel partition is a raw LZMA stream, no header. The "tpHdr" is the table itself.
- table+0x06..0x15 (between `55aa` and `aa55`) and table+0xb0..0xbf: 16 bytes each. Neither
  bootloader reads them (see `docs/boot-chain.md`).

These files are the state before the OpenWrt install: `normal_boot_bak`, `firmware_bak`
and `boot_flag` have changed in flash since.
