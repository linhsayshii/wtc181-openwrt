# Building

OpenWrt 23.05.5 (tag `v23.05.5`), target ramips/mt7621, kernel 5.15.167.

## Sources in this repository

| Path | Goes to |
|---|---|
| `openwrt/dts/mt7621_tplink_wtc181-v2.dts` | `target/linux/ramips/dts/` |
| `openwrt/base-files/lib/upgrade/wtc181.sh` | `target/linux/ramips/mt7621/base-files/lib/upgrade/` |
| `openwrt/patches/openwrt-23.05.5-wtc181-v2.patch` | applied to the tree |
| `openwrt/diffconfig` | `.config` |

The patch changes four upstream files:

- `target/linux/ramips/image/mt7621.mk`: the device recipe;
- `base-files/etc/board.d/02_network`: `lan1 lan2 lan3` + `wan`;
- `base-files/etc/hotplug.d/ieee80211/10_fix_wifi_mac`: 5 GHz MAC = base + 2;
- `base-files/lib/upgrade/platform.sh`: image check and upgrade through `wtc181.sh`.

## Build

    git clone --depth 1 --branch v23.05.5 https://github.com/openwrt/openwrt.git
    cd openwrt && ./scripts/feeds update -a && ./scripts/feeds install -a && cd ..
    openwrt/build.sh /path/to/openwrt

`build.sh` applies the patch, copies the two new files, writes `.config` and runs
`make` with `staging_dir/host/bin` first in `PATH`. Without that the kernel's initramfs
step picks the system `lzma` (from xz) and fails with `lzma: invalid option -- 'p'`.

The images in this project were built on a Debian 12 host in a tree that had been
patched step by step. `build.sh` and `openwrt/Dockerfile` describe the same build but
have not been run from a clean checkout.

## Output

In `bin/targets/ramips/mt7621/`:

| File | Use |
|---|---|
| `*-initramfs-kernel.bin` | RAM boot and installer system |
| `*-squashfs-kernel.bin` | kernel for the slot |
| `*-squashfs-rootfs.bin` | squashfs for the slot |
| `*-squashfs-sysupgrade.bin` | `sysupgrade` on a running OpenWrt of this board |

The kernel files are not uImages. They are LZMA streams of the relocate loader, the
kernel and the DTB; see [boot-chain.md](boot-chain.md). The kernel must stay below
4 MiB and the squashfs below 6 MiB. The current build uses 68% and 65%.

Two more files from the build directory are useful for checking:
`build_dir/target-mipsel_24kc_musl/linux-ramips_mt7621/vmlinux` and
`image-mt7621_tplink_wtc181-v2.dtb`. `tools/wtc181_image2.py build --vmlinux ... --dtb ...`
compares what `normal_boot` would unpack against them.

## Device recipe

    KERNEL := kernel-bin | append-dtb | relocate-kernel 0x80001000 | lzma
    KERNEL_INITRAMFS := kernel-bin | append-dtb | relocate-kernel 0x80001000 | lzma
    IMAGES := kernel.bin rootfs.bin sysupgrade.bin
    IMAGE/sysupgrade.bin := sysupgrade-tar | append-metadata

## Device tree notes

- The squashfs partition is labelled `owrt_rootfs` and the kernel command line carries
  `root=/dev/mtdblock12 rootfstype=squashfs`. The number follows the order of the
  partitions in the device tree, so adding a partition before it needs a new number.
- A partition labelled `rootfs` would be split by the kernel
  (`CONFIG_MTD_SPLIT_SQUASHFS_ROOT`): a `rootfs_data` child appears behind the squashfs,
  OpenWrt formats it, and the write lands inside the MD5-checked 6 MiB.
- The partition labelled `ubi` is attached at boot only when it already starts with a
  UBI header. Booting this device tree on a router without OpenWrt writes nothing.
- Everything that belongs to stock or is shared with it is read-only: both bootloaders
  of image_1, `factory_info`, `art`, `config`, the image_1 table, kernel and rootfs, and
  the stock overlay.
