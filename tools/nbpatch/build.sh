#!/bin/sh
# Assemble stub.S and cave.S with a MIPS little-endian toolchain and print the
# words for tools/wtc181_nbpatch.py. CROSS is the tool prefix, for example
# .../staging_dir/toolchain-mipsel_24kc_gcc-12.3.0_musl/bin/mipsel-openwrt-linux-musl-
set -e
: "${CROSS:?set CROSS to the toolchain prefix}"
cd "$(dirname "$0")"
for part in stub:0xa0815dd0 cave:0xa0818800; do
    name=${part%%:*} addr=${part##*:}
    "${CROSS}gcc" -c -mno-abicalls -fno-pic -mips32r2 -EL -o "$name.o" "$name.S"
    "${CROSS}ld" -EL -Ttext "$addr" -e _start -o "$name.elf" "$name.o"
    "${CROSS}objcopy" -O binary -j .text "$name.elf" "$name.bin"
    echo "$name: $(wc -c < "$name.bin") bytes"
    rm -f "$name.o" "$name.elf"
done
