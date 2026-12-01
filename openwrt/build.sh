#!/bin/sh
# Build OpenWrt 23.05.5 for the TP-Link WTC181 V2.
#
#   build.sh OPENWRT_TREE
#
# OPENWRT_TREE is a checkout of tag v23.05.5 with the feeds installed
# (./scripts/feeds update -a && ./scripts/feeds install -a). The script applies the
# board patch, copies the two new files, writes .config from diffconfig and runs make.
# Images land in OPENWRT_TREE/bin/targets/ramips/mt7621/.
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
TREE=${1:?usage: build.sh OPENWRT_TREE}
PATCH="$HERE/patches/openwrt-23.05.5-wtc181-v2.patch"

cd "$TREE"
if git apply --check -R "$PATCH" 2>/dev/null; then
	echo "board patch already applied"
else
	git apply "$PATCH"
fi
cp "$HERE/dts/mt7621_tplink_wtc181-v2.dts" target/linux/ramips/dts/
cp "$HERE/base-files/lib/upgrade/wtc181.sh" target/linux/ramips/mt7621/base-files/lib/upgrade/

cp "$HERE/diffconfig" .config
make defconfig

# staging_dir/host/bin must come first: with the system lzma (xz) in front, the kernel's
# initramfs step fails with "lzma: invalid option -- 'p'".
PATH="$TREE/staging_dir/host/bin:$PATH" make -j"$(nproc)"
ls -la bin/targets/ramips/mt7621/
