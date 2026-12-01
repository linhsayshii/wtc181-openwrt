# wtc181-openwrt

OpenWrt 23.05.5 on the TP-Link WTC181 V2, the China Telecom OEM mesh router (MT7621A,
MT7915 Wi-Fi 6, 128 MB NAND). The stock bootloaders stay in place. OpenWrt is installed
into the second firmware slot ("image_2") and the stock firmware stays in the first slot
as a fallback.

This is work on one unit, the owner's own. Everything below was done and checked on that
unit only. Addresses, offsets and MD5 values belong to its bootloader build
(U-Boot 1.1.3, Jun 25 2021). Check them against your own dump before you write anything.

## Status

| Part | State |
|---|---|
| Boot from flash, warm and cold | works |
| Ethernet, 4 ports (`wan`, `lan1`..`lan3`) | works |
| Wi-Fi 2.4 GHz and 5 GHz (MT7915 DBDC) | works; scans tested, no throughput test |
| Serial console (57600 8N1) | works |
| LED (green/red) and both buttons | work |
| MAC addresses | same scheme as stock |
| `sysupgrade` | works, tested with config kept, also with the reset-button bootloader copy; not tested from LuCI or with `-n` |
| Going back to stock by rewriting `boot_flag` | not tested from OpenWrt |
| Recovery by holding the reset button (patched `normal_boot`) | works, warm and cold; needs a TFTP server at 192.168.1.10 |

## How it boots

The router has two bootloaders. `factory_boot` runs first. It reads `boot_flag`, then
checks two MD5 sums of the chosen slot against that slot's partition table: one over
`normal_boot` (the second bootloader) and one over the kernel and rootfs partitions. If
the check fails and the other slot passes, it boots the other slot and rewrites
`boot_flag`. `normal_boot` then unpacks the kernel partition, a raw LZMA stream, and
jumps to it.

Two consequences shape this port:

- The kernel and rootfs partitions must never change after the MD5 is written. The
  rootfs is a raw read-only squashfs, and the writable overlay is a UBI volume outside
  the hashed range.
- Every kernel or rootfs update needs a new MD5 in the table. `sysupgrade` does that on
  the router; `tools/wtc181_image2.py` does it offline.

Details are in [docs/boot-chain.md](docs/boot-chain.md).

## Repository map

| Path | Content |
|---|---|
| [docs/hardware.md](docs/hardware.md) | Board facts: flash layout, ports, GPIOs, MACs |
| [docs/boot-chain.md](docs/boot-chain.md) | Both bootloaders, the partition table, `boot_flag`, the locked prompt |
| [docs/install.md](docs/install.md) | The full procedure: e-Link shell, dump, RAM boot, writing the slot and the bootloader copy, upgrade, going back |
| [docs/recovery.md](docs/recovery.md) | Unbrick over UART, restore stock boot |
| [docs/reset-button-recovery.md](docs/reset-button-recovery.md) | Patch for `normal_boot`: hold reset, boot a TFTP recovery image |
| [docs/building.md](docs/building.md) | Build the images |
| [docs/stock-root.md](docs/stock-root.md) | Root on the stock firmware through the e-Link client |
| [docs/worklog.md](docs/worklog.md) | What was tried, in order, including the mistakes |
| `openwrt/` | Device tree, board patch for OpenWrt 23.05.5, upgrade script, build script |
| `tools/` | UART, RAM boot, dump and image tools; see [tools/README.md](tools/README.md) |
| `exploit/` | The fake e-Link gateway used for root on stock |
| `webcfg/` | Scripts for the stock config backup format |

Not in the repository, on purpose: flash dumps (`mtd_backup/`), the extracted stock
firmware (`firmware/`), built images, UART logs and the decrypted stock config. They hold
the vendor's code, this unit's calibration data and MAC, and device passwords. The tools
expect your own dumps in `mtd_backup/full/`.

## Short version of the install

1. Get root on the stock firmware and dump every flash partition
   ([docs/stock-root.md](docs/stock-root.md), `tools/stock_dump.py`).
2. Build the images ([docs/building.md](docs/building.md)) and the slot files:
   `tools/wtc181_image2.py build ...`. Its self-test must reproduce your stock partition
   tables byte for byte.
3. Boot the OpenWrt initramfs from RAM through the unlocked `factory_boot` prompt
   (`tools/ramboot.py`). This writes nothing.
4. From that system, write the four slot partitions and create the UBI overlay. One of
   the four is `normal_boot_bak`, image_2's copy of the second bootloader, in a build
   that starts a TFTP recovery image when the reset button is held.
5. Let `factory_boot` check the slot and boot the real kernel from RAM once
   (`tools/ramboot.py --check-image2`), still without changing `boot_flag`.
6. Write `boot_flag` = 2 and reboot.

`factory_boot`, the first bootloader, is never written.

Each step with its checks is in [docs/install.md](docs/install.md).

## Things that will hurt

- Do not connect the UART adapter's TX wire (router RX) at power-on. The router then does
  not start. Plug it in after the boot messages begin, or reboot warm.
- At the `factory_boot` prompt an empty line repeats the previous command. Never send a
  bare Enter after a `nand write`.
- Do not label the squashfs partition `rootfs` in the device tree. The kernel would split
  a `rootfs_data` partition off its tail, OpenWrt would format it, and the MD5 would
  break.
- `normal_boot_bak` and `fw_table_bak` are a pair: the table holds the MD5 of that
  bootloader copy. Write one without the other and the router boots stock.
- Do not run a stock firmware upgrade while OpenWrt is installed. The stock upgrade
  writes the image_2 slot.
- A power cut during `sysupgrade` leaves the slot invalid. The router then boots stock,
  and OpenWrt has to be installed again from a RAM boot.
