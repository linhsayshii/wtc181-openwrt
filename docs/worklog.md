# Work log

What was done, in order, with the mistakes left in. The current state is in the other
documents; this file explains how it got there.

## Root on stock (2026-11-30)

- Hash cracking, bootloader key presses, the signed upgrade path and the plugin API all
  failed.
- `elinkclt` turned out to dial its WAN gateway and accept `ubus_call` for any object;
  `appd` runs a URL through the shell. That gave root. See [stock-root.md](stock-root.md).
- A root password was set in the stock overlay for UART logins.

## The brick (2026-11-30)

- To get a boot delay, one byte of `normal_boot` was patched in flash
  (`bootdelay=0` to `3`).
- `factory_boot` checks the MD5 of `normal_boot`. Both slots held the patched copy, both
  failed, and the router stopped at the locked `MT7621 #` prompt.
- A first recovery guide used `go 0x87FA9A30`. The address was wrong: it assumed the
  image maps from payload offset 0.

## Unbrick (2026-12-01)

- Found the real mapping (payload offset 0x5fc0, link 0xa0200000, relocation to
  0x87f98000) from GOT words and a histogram of `lw`/`addiu` pairs.
- `go 0x87fb1680` starts the recovery web server; a rejected upload stays in RAM; a stub
  sets the unlock flag. See [recovery.md](recovery.md).
- Restored `normal_boot` with `nand write 580000 83000000 20000`. Stock booted again.
- Learned on the way: an empty line repeats the previous command.

## Dump and first RAM boot

- Full dump over the e-Link shell, each file checked against `md5sum` on the router.
- The first OpenWrt device tree assumed contiguous partitions. On the real flash its
  `kernel` would have covered `config` and `normal_boot`, and its `ubi` partition the
  stock firmware and `boot_flag`. It was never booted.
- Rewrote the partitions with the real offsets, all read-only.
- `factory_boot`'s `bootm` is not a uImage booter. RAM boot uses a stub in front of the
  raw kernel and `go 0x82000000`.
- The stop string `slp` works on a warm reboot. Sent at power-on, the router did not
  start. The UART wires failed in one direction several times; a passive capture and the
  router's serial counters found it each time.
- First RAM boot: flash layout correct, MD5 of the stock partitions equal to the dump,
  Ethernet up. Wi-Fi failed (`mt7915_rom_patch.bin` missing) and the serial console was
  dead (the header UART is `ttyS0`, the device tree said `ttyS1` and enabled a second
  UART on conflicting pins).

## build2

- Added `kmod-mt7915-firmware`, console on `ttyS0`.
- The build host's system `lzma` broke the initramfs step until
  `staging_dir/host/bin` came first in `PATH`.
- RAM boot: both Wi-Fi bands, console in both directions.

## Image format (build3)

- Disassembly showed which table fields `factory_boot` compares and which ranges it
  hashes, that it falls back and rewrites `boot_flag`, and how `normal_boot` picks the
  table and unpacks the kernel. See [boot-chain.md](boot-chain.md).
- Kernel recipe with `relocate-kernel`; table text base 0x81000000.
- The squashfs partition must not be called `rootfs`, or the kernel splits a
  `rootfs_data` child into the hashed range.
- `tools/wtc181_image2.py`: generator and a bootloader model written from the
  disassembly. The generator rebuilds both stock tables byte for byte.
- RAM boot of the initramfs through the relocate loader at 0x81000000 worked.

## Board fixes (build4)

The owner noticed five ports on a four-port router, no LED and identical MACs.

- A cable moved through all jacks showed switch ports 3, 2, 1, 0; the fifth port was a
  device tree error.
- GPIO numbers for LED and buttons came from the stock `dms` binary. The reset button
  had been on GPIO 18 by guess; it is GPIO 8.
- LED polarity and colours were found by driving the pins while the owner watched.
- WAN MAC = base + 1 as in stock. The owner chose the leftmost jack as WAN.

## Install (2026-12-01)

- Wrote `normal_boot_bak`, `owrt_kernel`, `owrt_rootfs`, `fw_table_bak` from the RAM
  system; every read-back matched. Created the UBI overlay.
- First attempt to run `factory_boot`'s own check returned 0 and printed nothing: `go`
  to 0x82100000 ran the unlock stub again from the instruction cache. Entered at
  0x82180000, the check printed "ok" for both hashes.
- RAM boot of the real kernel: squashfs root, UBIFS overlay, slot MD5 unchanged.
- Wrote `boot_flag` = 2. Warm boot and cold boot both start OpenWrt from flash.

## sysupgrade (build5)

- Board upgrade script: write kernel and rootfs, hash both partitions from flash, patch
  the MD5 into the table, reset the overlay, restore the configuration.
- Dry checks on the router, then one real run with the configuration kept. The table the
  router wrote is byte-identical to the one the offline tool builds from the same files.
- Both buttons were pressed with logging handlers mounted over `/etc/rc.button`.

## Open

- `sysupgrade` from LuCI and with `-n`.
- Going back to stock by writing `boot_flag` from OpenWrt.
- A recovery path for a silent hang that survives only a power cycle.
- Bad-block behaviour of the bootloaders.
- Wi-Fi throughput and long-run stability.
