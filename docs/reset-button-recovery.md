# Reset-button recovery

A patch for `normal_boot`, the second bootloader, that starts a recovery image from a
TFTP server when the reset button is held at boot. Background on both bootloaders is in
[boot-chain.md](boot-chain.md).

Status on 2026-12-01: installed in the image_2 slot of the one unit and tested there
from RAM and from flash, warm and cold. See "What was tested" below.

## Why normal_boot and not factory_boot

`factory_boot` prints "Press reset button to enter recovery mode" but contains no code
that reads the button. Its autoboot function (link address 0xa0218390) only waits for
the stop string `slp` on the UART, and the only GPIO it touches is the LED on GPIO 3.
The line is a leftover.

Adding button code to `factory_boot` means rewriting block 0 of the NAND. That block
holds the DDR setup, nothing checks or replaces it, and a failed write leaves a router
that only a flash programmer can revive.

`normal_boot` is different. `factory_boot` checks its MD5 against the slot's partition
table and falls back to the other slot when the two do not match. Both the copy in the
image_2 slot (`normal_boot_bak`) and that table (`fw_table_bak`) are ours to write. A
patched `normal_boot_bak` with the matching MD5 in the table boots like the stock one,
and a half-written pair makes `factory_boot` boot the stock firmware.

The limit that follows: the button only works while `factory_boot` accepts the image_2
slot. If the slot's kernel or rootfs MD5 is wrong, `factory_boot` boots image_1 with
the unpatched `normal_boot`.

## What the patched bootloader does

1. Hold the reset button and power on (or reboot). Keep holding until the LED turns
   red. That takes a few seconds, because `factory_boot` hashes the slot first.
2. `normal_boot` loads `wtc181-recovery.bin` by TFTP from 192.168.1.10. Its own address
   is 192.168.1.1. This was tested through one of the LAN jacks.
3. It unpacks the file as an LZMA stream to 0x81000000 and jumps there. An OpenWrt
   `*-initramfs-kernel.bin` built for this board has exactly that format.
4. If no image is started (no server, wrong file, Ctrl-C on the UART), it prints a
   message and boots normally after 5 seconds. The stop string `slp` typed in those
   5 seconds gives the unlocked `MT7621 #` prompt of `normal_boot` (`nand`, `tftpboot`,
   `bootm`, `setenv`, `printenv`, `reset`).

One TFTP attempt takes up to about a minute before it gives up: 10 timeouts of 5 s.

Without the button the boot is unchanged, except that the UART3 pin group (GPIO 5 to 8)
is switched to GPIO mode before Linux starts. The OpenWrt device tree does the same.

Release the button when the LED is red. OpenWrt itself treats a long press of the same
button as a factory reset once it runs.

## How the patch is built

    python3 tools/wtc181_nbpatch.py build mtd_backup/full/normal_boot.bin normal_boot_recovery.bin
    python3 tools/wtc181_nbpatch.py table normal_boot_recovery.bin fw_table_bak.bin fw_table_bak_recovery.bin

`build` accepts only the stock `normal_boot` of this bootloader build (U-Boot 1.1.3,
Jun 25 2021 12:42:28, MD5 `921c73efa2ab78e6154b5566b5523cc4`) and checks the bytes at
every place it changes. `table` puts the MD5 of the patched file into a copy of the
slot's table at +0x90. Use the table that is in flash now, so the kernel and rootfs MD5
stay as they are.

The patch has three parts (link addresses; file offset = address - 0xa0800000 + 0x5000):

| Where | What |
|---|---|
| 0xa080d128 | The main loop's call to the function that sets `bootcmd` from `boot_flag` now goes to the stub |
| 0xa0815dbc | The usage text of the `nand` command is cut to "nand: see docs". The stub takes the rest |
| 0xa0818800 | The cave: 640 bytes in the empty tail of the partition, at file offset 0x1d800 |

The stub (39 instructions) runs on every boot. It calls the original function, makes
GPIO 8 an input and reads it 524288 times. One high sample means the button is not held,
and the stub returns. If all samples are low it adds up the 160 words of the cave. The
sum must be zero. Then it calls the cave.

The cave does the work that only happens with the button held: LED, TFTP, LZMA, jump.
It lies behind the U-Boot image, in memory that `factory_boot` loads together with the
image but that U-Boot counts as its BSS. The checksum is there because of that. If
anything had overwritten the cave, the stub would skip it and boot normally.

Sources are `tools/nbpatch/stub.S` and `cave.S`. `tools/nbpatch/build.sh` assembles them
with an OpenWrt MIPS toolchain. The assembled `stub.bin` and `cave.bin` are in the
repository, so the Python tool needs no toolchain. The uImage header CRCs at the start
of the partition are updated too. Nothing was seen reading them.

Two details that cost time:

- The delay loop of this U-Boot compares raw 32-bit CP0 Count values, 440 000 ticks per
  millisecond. A delay that pushes "now + delay" past 2^32 never ends. The first version
  asked for 10 s and hung there with the LED red. The cave now sets Count to zero and
  asks for 5 s.
- `normal_boot` has no `go` command, so "load and start" cannot be done with a `bootcmd`
  string. The cave calls U-Boot's own LZMA routine and cache flush instead.

## What was tested

The first runs used `tools/ramboot.py --normal-boot`: the patched partition image is
uploaded to RAM through the unlocked `factory_boot` prompt, copied to 0xa0800000 and
entered there, which is what `factory_boot` does after its NAND read.

| Case, from RAM | Result |
|---|---|
| Button not held | Normal boot of the image_2 slot into OpenWrt |
| Button held, TFTP server running | LED red, 6 760 232 bytes loaded, unpacked, OpenWrt initramfs came up with its root on tmpfs |
| Button held, no image delivered | After the TFTP timeouts the router booted OpenWrt from flash. The UART was not recorded for this part of the run |
| Button held, 10 s version, `slp` typed | `MT7621 #` prompt of `normal_boot`, `printenv` and `tftpboot` worked there |

The MD5 of `normal_boot_bak`, `fw_table_bak`, `owrt_kernel` and `owrt_rootfs` in flash
was the same before and after.

Then the pair was written to flash (see "Installing it") and started by `factory_boot`:

| Case, from flash | Result |
|---|---|
| Warm reboot, button not held | `factory_boot` printed "ok" for the uboot MD5 and for kernel and romfs, OpenWrt booted, `boot_flag` stayed 2 |
| Power-on with the button held, TFTP server running | Same two "ok" lines, LED red, image loaded and unpacked, OpenWrt initramfs came up |
| Warm reboot out of the initramfs, button not held | Normal boot into OpenWrt with its overlay |
| `sysupgrade` with the configuration kept, twice | Booted again from flash, both MD5 checks "ok". `normal_boot_bak` and the table's MD5 for it were unchanged, the overlay was recreated, the configuration was restored |

Not tested:

- `slp` in the 5 s window of the final version.
- Power-on with the button held and no TFTP server.

## Trying it from RAM

    python3 tools/tftp_serve.py openwrt-ramips-mt7621-tplink_wtc181-v2-initramfs-kernel.bin &
    python3 tools/ramboot.py normal_boot_recovery.bin --normal-boot --stage-only --reboot-via-ssh
    # hold the reset button now
    python3 tools/ramboot.py --go-only --watch 110

Hold the button only while the router sits at the bootloader prompt, and let go when
the LED is red.

## Installing it

The two partitions are `normal_boot_bak` (mtd9) and `fw_table_bak` (mtd10), one erase
block each. From OpenWrt, as it was done on this unit:

    mtd write /tmp/normal_boot_recovery.bin normal_boot_bak
    mtd write /tmp/fw_table_bak_recovery.bin fw_table_bak

Then compare `md5sum /dev/mtd9ro /dev/mtd10ro` with the two files before any reboot. On
this unit they are `c9395bdeeae4a7b28d0ed77fe2262e57` and
`ddfb83e0c795489453d75b3672c1d3db`; the table MD5 differs per unit and per firmware.
Between the two writes the slot is invalid. A reboot in that state makes `factory_boot`
boot stock and set `boot_flag` to 1, and OpenWrt then has to be started from RAM again
to finish the job ([install.md](install.md)).

To go back, write the stock `normal_boot` and the previous table the same way. That was
not tried.

`tools/wtc181_image2.py build` makes this pair by default: its `normal_boot_bak.bin` is
the reset-button build and its `fw_table_bak.bin` carries that MD5. With
`--stock-normal-boot` it makes the stock pair. Never write a table from one pair next
to the `normal_boot_bak` of the other. `sysupgrade` keeps whatever pair is in flash.

## The TFTP server on macOS

`tools/tftp_serve.py` serves one file on UDP 69 without sudo. Two things were needed on
the Mac used here:

- macOS lets an unprivileged process bind port 69 only on all addresses, so that is the
  default.
- 192.168.1.10 was an alias on an interface that otherwise uses DHCP. While the router
  sits in its bootloader there is no DHCP server, macOS drops the route to
  192.168.1.0/24, and replies to 192.168.1.1 either leave through another network or
  fail with "No route to host". The server ties its replies to the interface that holds
  192.168.1.10 and, when the system still refuses, sends the data blocks as broadcasts.
  U-Boot accepts those. The first request after a link change can still fail; U-Boot
  asks again every 5 seconds.

A static 192.168.1.10/24 on the wired interface avoids all of this. `tools/ramboot.py`
binds its uploads to the same interface for the same reason.
