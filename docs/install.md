# Install, upgrade, go back to stock

This is the procedure that was run on one unit on 2026-12-01. Read
[boot-chain.md](boot-chain.md) first. The addresses used by the tools belong to that
unit's bootloader build; compare the U-Boot banner and your dumps before you rely on
them.

## What you need

- A 3.3 V UART adapter on the board's serial header, 57600 8N1. The tools use
  `/dev/cu.usbserial-0001`; change `PORT` in the scripts for another device name.
- An Ethernet cable from the computer to the router.
- Python 3 with `pyserial`. The e-Link tools also need `pycryptodome`; the image tool
  can decode the DTB when `fdt` is installed.
- Root on the stock firmware, see [stock-root.md](stock-root.md).
- The computer at 192.168.1.10/24 for the bootloader's web server and for OpenWrt.

UART rule: the adapter's TX wire (router RX) must be unplugged at power-on, or the
router does not start. A warm reboot with the wire attached is fine.

## 1. Dump the flash

    python3 tools/stock_dump.py

It gets a root shell through the e-Link client, pulls every mtd partition and compares
each file with `md5sum` on the router. The files land in `mtd_backup/full/`. Keep them:
they are the only copy of this unit's calibration data and stock firmware.

## 2. Build the slot files

Build OpenWrt ([building.md](building.md)), then:

    python3 tools/wtc181_image2.py build KERNEL ROOTFS OUT_DIR --vmlinux VMLINUX --dtb DTB

`KERNEL` is `*-squashfs-kernel.bin`, `ROOTFS` is `*-squashfs-rootfs.bin` (or `kernel`
and `root` from the sysupgrade tar). The tool first runs a self-test on your dumps:

- its generator must rebuild both stock partition tables byte for byte;
- its model of `factory_boot` must accept the stock image_1;
- the model must accept the stock image_2 exactly when `normal_boot_bak` equals
  `normal_boot`. On the unit this was developed on it held a patched copy, and the model
  rejects it at "uboot", as the real bootloader did.

Stop if the self-test fails; the table format of your unit then differs. The self-test
also expects the dumped `boot_flag` to select image_1.

Then it writes one file per partition and a `MANIFEST.txt` with offsets and MD5 values:

| File | Partition | Content |
|---|---|---|
| `normal_boot_bak.bin` | `normal_boot_bak` | copy of your stock `normal_boot` |
| `owrt_kernel.bin` | `owrt_kernel` | LZMA kernel, 0xff padded to 4 MiB |
| `owrt_rootfs.bin` | `owrt_rootfs` | squashfs, 0xff padded to 6 MiB |
| `fw_table_bak.bin` | `fw_table_bak` | stock image_2 table with new entry address and MD5 |
| `boot_flag_2.bin` | `boot_flag` | selects image_2 |

## 3. Boot OpenWrt from RAM

Unpack the initramfs image. It is an LZMA stream, not a uImage:

    python3 -c "import lzma,sys; open(sys.argv[2],'wb').write(lzma.decompress(open(sys.argv[1],'rb').read(), format=lzma.FORMAT_ALONE))" \
        openwrt-ramips-mt7621-tplink_wtc181-v2-initramfs-kernel.bin initramfs.unpacked

Then:

    python3 tools/ramboot.py initramfs.unpacked --load 0x81000000 --reboot-via-elink PYTHON_WITH_PYCRYPTODOME

The script reboots the stock system through the e-Link client, stops `factory_boot`
with `slp`, unlocks the prompt, uploads the image through the bootloader's web server
and starts it with `go`. From a running OpenWrt use `--reboot-via-ssh` instead. Nothing
is written to flash. OpenWrt answers at 192.168.1.1 over SSH.

In this system check before writing:

- `/proc/mtd` shows 15 partitions with `owrt_kernel` as mtd11, `owrt_rootfs` as mtd12
  and `ubi` as mtd13;
- `md5sum /dev/mtd13ro` equals the MD5 of 0x1440000 bytes of 0xff
  (`f10535eba3c87d4487daa1af79c2cb48`), so the overlay range is empty;
- `/sys/class/mtd/mtd{9,10,11,12,13}/bad_blocks` are all 0. Stop if a slot partition has
  a bad block: how the bootloader handles one is not known.

## 4. Write the slot

Copy the four files to `/tmp` on the router (`ssh root@192.168.1.1 'cat > /tmp/F' < F`),
compare their MD5 with `MANIFEST.txt`, then on the router:

    mtd write /tmp/normal_boot_bak.bin normal_boot_bak
    mtd write /tmp/owrt_kernel.bin owrt_kernel
    mtd write /tmp/owrt_rootfs.bin owrt_rootfs
    mtd write /tmp/fw_table_bak.bin fw_table_bak

After each write, `md5sum /dev/mtdNro` must equal the value in `MANIFEST.txt`. The files
cover whole partitions, so the padding that the MD5 includes is defined too.

Create the overlay:

    ubiformat /dev/mtd13 -y
    ubiattach -p /dev/mtd13
    ubimkvol /dev/ubi0 -N rootfs_data -m

`boot_flag` is still 1, so a normal boot still runs stock.

## 5. Check the slot before switching

Unpack `*-squashfs-kernel.bin` the same way as the initramfs, then:

    python3 tools/ramboot.py squashfs-kernel.unpacked --load 0x81000000 --check-image2 --reboot-via-ssh

`--check-image2` makes `factory_boot` verify the new slot itself: a stub sets its slot
variables to image_2 and calls its MD5 check. The output must be

    verifying uboot partition...
    ..ok
    verifying kernel and romfs partition...
    ....ok
    ## Application terminated, rc = 0x0

The script then boots the real kernel from RAM. Check on the router that `/rom` is a
squashfs, `/overlay` is a ubifs, and that the MD5 of mtd9..mtd12 still equals
`MANIFEST.txt` after the boot. The last check proves that nothing writes inside the
hashed range.

## 6. Switch

    mtd write /tmp/boot_flag_2.bin boot_flag
    reboot

Watch the UART. The first boot printed:

    Dual image validation, to check image_2 now
    verifying uboot partition...
    ..ok
    verifying kernel and romfs partition...
    ....ok
    Booting image_2(kernel_2)...To boot and runcmd bootm 0x46c0000.
    ---- text base = 81000000
    ---- entry point = 81000000
       Uncompressing Kernel Image ... OK

Set a root password. A fresh OpenWrt has none, and SSH and LuCI are open on the LAN.

## Upgrade

Since the build with the board's upgrade script (`openwrt/base-files/lib/upgrade/wtc181.sh`)
a normal sysupgrade works:

    sysupgrade -v /tmp/openwrt-ramips-mt7621-tplink_wtc181-v2-squashfs-sysupgrade.bin

It checks the image, writes `owrt_kernel` and `owrt_rootfs` and reads each back, hashes
both partitions as they read from flash, stores that MD5 in `fw_table_bak`, empties the
overlay, restores the kept configuration and reboots. `normal_boot_bak` and `boot_flag`
are not touched.

Between the first erase and the table write the slot is invalid. A power cut there makes
`factory_boot` boot stock and set `boot_flag` to 1. OpenWrt then has to be installed
again with steps 3 to 6.

Tested: one upgrade with the configuration kept. Not tested: upgrade from LuCI, `-n`,
and an upgrade after `normal_boot_bak` was replaced by the reset-button build
([reset-button-recovery.md](reset-button-recovery.md)). The script takes the
`normal_boot` MD5 from the table that is in flash, so it should carry over.

## Go back to stock

Stock image_1 is not modified by any step above. To boot it again, put the saved
`boot_flag.bin` (flag 1) back:

    mtd write /tmp/boot_flag.bin boot_flag
    reboot

This has not been tried from OpenWrt. The flag format is the one `factory_boot` writes
itself, and the router booted stock with this exact partition content before the
switch.

If OpenWrt does not come up after step 6:

| Symptom | What happens | What to do |
|---|---|---|
| MD5 mismatch | `factory_boot` boots stock and rewrites `boot_flag` | nothing; find the cause, repeat from step 3 |
| Kernel panic | the kernel reboots after 1 s (`CONFIG_PANIC_TIMEOUT=1`), a warm reboot | stop `factory_boot` with `slp`, unlock, upload `boot_flag.bin` through its web server, `nand write 4000000 82000000 20000` |
| Silent hang | needs a power cycle, and `slp` cannot be sent at power-on | avoided by step 5; if it happens anyway, see [recovery.md](recovery.md) |

Do not run a firmware upgrade from the stock system while OpenWrt is installed. The
stock upgrade writes the image_2 slot, which destroys OpenWrt and its overlay.
