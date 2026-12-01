#!/usr/bin/env python3
"""Replace the NAND partition table in the DTB appended to an OpenWrt MIPS kernel.

Step 1 (this script, `unpack`): uImage(lzma) -> raw kernel with the fixed DTB appended.
Step 2: compress the raw file with LZMA SDK `lzma_alone e IN OUT -lc1 -lp2 -pb2`.
Step 3 (`pack`): wrap the .lzma in a uImage header copied from the original.

Layout mirrors openwrt/dts/mt7621_tplink_wtc181-v2.dts. Needs `pip install fdt`.
"""
import lzma, struct, sys, time, zlib
import fdt

PARTS = [  # (offset, size, label)
    (0x0000000, 0x0040000, "factory_boot"),
    (0x0140000, 0x0020000, "factory_info"),
    (0x0260000, 0x0020000, "art"),
    (0x0380000, 0x0200000, "config"),
    (0x0580000, 0x0020000, "normal_boot"),
    (0x06c0000, 0x0020000, "fw_table"),
    (0x07c0000, 0x0400000, "stock_kernel"),
    (0x0fc0000, 0x0600000, "stock_rootfs"),
    (0x4000000, 0x0020000, "boot_flag"),
    (0x4580000, 0x0020000, "normal_boot_bak"),
    (0x46c0000, 0x0020000, "fw_table_bak"),
    (0x47c0000, 0x0400000, "kernel_bak"),
    (0x4fc0000, 0x0600000, "rootfs_bak"),
    (0x6a00000, 0x1580000, "stock_rootfs_data"),
]

def fix_dtb(dtb):
    t = fdt.parse_dtb(dtb)
    parts = t.get_node("/nand@1e003000/partitions")
    keep = {}
    for n in list(parts.nodes):
        label = n.get_property("label").value
        if label in ("factory_info", "art"):
            keep[label] = n            # carry the nvmem-layout subnode and its phandle
        parts.remove_subnode(n.name)
    for off, size, label in PARTS:
        n = keep.get(label) or fdt.Node("x")
        n.set_name("partition@%x" % off)
        for p in ("label", "reg", "read-only"):
            if n.exist_property(p):
                n.remove_property(p)
        n.append(fdt.PropStrings("label", label))
        n.append(fdt.PropWords("reg", off, size))
        n.append(fdt.Property("read-only"))
        parts.append(n)
    return t.to_dtb(version=17)

def unpack(src, out_raw):
    d = open(src, "rb").read()
    size = struct.unpack(">I", d[12:16])[0]
    raw = lzma.decompress(d[64:64 + size], format=lzma.FORMAT_ALONE)
    i = raw.rfind(b"\xd0\x0d\xfe\xed")
    assert i + struct.unpack(">I", raw[i + 4:i + 8])[0] == len(raw), "DTB is not at the end"
    new = raw[:i] + fix_dtb(raw[i:])
    open(out_raw, "wb").write(new)
    print("kernel %#x bytes, dtb %#x -> %#x" % (i, len(raw) - i, len(new) - i))

def pack(src, lz, out):
    hdr = bytearray(open(src, "rb").read()[:64])
    body = open(lz, "rb").read()
    struct.pack_into(">I", hdr, 4, 0)
    struct.pack_into(">I", hdr, 8, int(time.time()))
    struct.pack_into(">I", hdr, 12, len(body))
    struct.pack_into(">I", hdr, 24, zlib.crc32(body))
    struct.pack_into(">I", hdr, 4, zlib.crc32(bytes(hdr)))
    open(out, "wb").write(bytes(hdr) + body)
    print("wrote %s (%d bytes)" % (out, 64 + len(body)))

if __name__ == "__main__":
    {"unpack": unpack, "pack": pack}[sys.argv[1]](*sys.argv[2:])
