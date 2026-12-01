#!/usr/bin/env python3
"""Build and check the OpenWrt files for the image_2 slot of the TP-Link WTC181 V2.

  wtc181_image2.py selftest
  wtc181_image2.py build KERNEL_LZMA ROOT_SQUASHFS OUT_DIR [--vmlinux F] [--dtb F] [--stock-normal-boot]

Writes nothing to the router. `build` produces one file per flash partition:

  normal_boot_bak.bin   0x4580000  normal_boot with the reset-button recovery (wtc181_nbpatch.py)
  fw_table_bak.bin      0x46c0000  stock image_2 table with new text base, entry and both MD5s
  owrt_kernel.bin       0x47c0000  LZMA kernel, 0xff padded to 4 MB
  owrt_rootfs.bin       0x4fc0000  squashfs, 0xff padded to 6 MB
  boot_flag_2.bin       0x4000000  selects image_2; write it last

normal_boot_bak.bin and the MD5 at table+0x90 always belong together. By default both are
made for the reset-button build of normal_boot, which is what an installed unit has in
flash (docs/reset-button-recovery.md). --stock-normal-boot gives the untouched stock
normal_boot and its MD5 instead. Never write a table next to the other normal_boot:
factory_boot then rejects the slot and boots stock.

Both halves of the tool follow the bootloader disassembly, not each other:

- The generator (make_table) recomputes the two MD5 fields. `selftest` proves it by
  regenerating both stock tables from the stock dumps, byte for byte.
- The verifier (factory_boot_check, normal_boot_load) redoes what the bootloaders do on a
  128 MB NAND image and reads every offset and size from the table, like they do.
  `selftest` runs it on the untouched dumps: image_1 must pass, and image_2 must pass
  exactly when its normal_boot copy equals normal_boot (on the first unit it held a
  patched copy and failed at "uboot").

factory_boot (link addresses): table check 0xa02124f8, MD5 check 0xa0212988, slot choice
0xa0212d58, boot_flag read/write 0xa02125d0 / 0xa02126b0.
normal_boot: boot_flag 0xa080c92c, bootcmd 0xa080c9e4, bootm 0xa080d394.
"""
import hashlib
import lzma
import os
import struct
import sys

import wtc181_nbpatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP = os.path.join(ROOT, "mtd_backup", "full")

NAND_SIZE = 0x8000000
HALF = NAND_SIZE // 2                 # both bootloaders use flash size / 2 as the image_2 base
SLOT = {1: 0, 2: HALF}
OFF_NORMAL_BOOT, OFF_TABLE, OFF_KERNEL, OFF_ROOTFS = 0x580000, 0x6C0000, 0x7C0000, 0xFC0000
BLOCK = 0x20000
KERNEL_PART, ROOTFS_PART = 0x400000, 0x600000

# Table fields, big-endian.
T_TEXT, T_ENTRY = 0x18, 0x1C
T_INFO_OFF, T_INFO_LEN, T_RADIO_OFF, T_RADIO_LEN = 0x30, 0x34, 0x38, 0x3C
T_NB_OFF, T_NB_LEN, T_TABLE_OFF, T_TABLE_LEN = 0x48, 0x4C, 0x50, 0x54
T_KERNEL_OFF, T_KERNEL_LEN, T_ROOTFS_OFF, T_ROOTFS_LEN = 0x58, 0x5C, 0x60, 0x64
T_MD5_INFO, T_MD5_RADIO, T_MD5_NB, T_MD5_FW = 0x70, 0x80, 0x90, 0xA0
TABLE_LEN = 0xD0

# The relocate loader (target/linux/generic/image/relocate) is linked here. normal_boot
# unpacks the kernel partition to the table's text base and jumps to the entry point, so
# both are set to the loader's own address and the loader does not have to move itself.
LOADER_ADDR = 0x81000000
KERNEL_ADDR = 0x80001000
STOCK_LZMA_HEAD = bytes.fromhex("6d00008000")   # lc1 lp2 pb2, 8 MB dictionary


def be32(buf, off):
    return struct.unpack_from(">I", buf, off)[0]


def md5(*parts):
    h = hashlib.md5()
    for p in parts:
        h.update(p)
    return h.digest()


def dump(name):
    return open(os.path.join(DUMP, name), "rb").read()


def pad(data, size, what):
    if len(data) > size:
        raise SystemExit("[!] %s is %d bytes, the partition holds %d" % (what, len(data), size))
    return data + b"\xff" * (size - len(data))


# ---------------------------------------------------------------- generator

def make_table(base, normal_boot, kernel_part, rootfs_part, text, entry):
    """Stock table with new text base, entry point and the two checked MD5 fields.

    Everything else is kept: offsets, sizes, the 16 bytes at +0x06 and at +0xb0 (neither
    bootloader reads them).
    """
    t = bytearray(base)
    assert len(normal_boot) == be32(t, T_NB_LEN)
    assert len(kernel_part) == be32(t, T_KERNEL_LEN) and len(rootfs_part) == be32(t, T_ROOTFS_LEN)
    struct.pack_into(">II", t, T_TEXT, text, entry)
    t[T_MD5_NB:T_MD5_NB + 16] = md5(normal_boot)
    t[T_MD5_FW:T_MD5_FW + 16] = md5(kernel_part, rootfs_part)
    return bytes(t)


def boot_flag(image):
    """What factory_boot 0xa02126b0 writes: magic 55 aa 'B' 'F', then the image number."""
    return pad(b"\x55\xaaBF" + struct.pack(">I", image), BLOCK, "boot_flag")


# ---------------------------------------------------------------- verifier

def stock_nand():
    """128 MB NAND image rebuilt from the dumps. Undumped areas are 0xff."""
    nand = bytearray(b"\xff" * NAND_SIZE)
    for name, off in (("factory_boot", 0x0), ("factory_info", 0x140000), ("art", 0x260000),
                      ("config", 0x380000), ("normal_boot", 0x580000), ("firmware", 0x6C0000),
                      ("boot_flag", 0x4000000), ("normal_boot_bak", 0x4580000),
                      ("firmware_bak", 0x46C0000), ("rootfs_data", 0x6A00000)):
        d = dump(name + ".bin")
        nand[off:off + len(d)] = d
    return nand


def read_boot_flag(nand):
    """Both bootloaders: 8 bytes at flash size / 2. Returns 1, 2 or None (invalid)."""
    f = bytes(nand[HALF:HALF + 8])
    if f[:4] != b"\x55\xaaBF" or f[4:] not in (b"\0\0\0\1", b"\0\0\0\2"):
        return None
    return f[7]


def factory_boot_check(nand, image):
    """factory_boot 0xa0212988 for one slot. Returns (ok, reason)."""
    base = SLOT[image]
    t = bytes(nand[base + OFF_TABLE:base + OFF_TABLE + TABLE_LEN])
    # 0xa02124f8: five fields must equal the slot's fixed values.
    want = ((T_NB_OFF, base + OFF_NORMAL_BOOT), (T_NB_LEN, BLOCK), (T_TABLE_OFF, base + OFF_TABLE),
            (T_TABLE_LEN, BLOCK), (T_KERNEL_OFF, base + OFF_KERNEL))
    for off, val in want:
        if be32(t, off) != val:
            return False, "table field +0x%x is 0x%x, expected 0x%x" % (off, be32(t, off), val)
    # Entries with flag 256 (factory info) and 512 (radio data) are skipped; 1 and 2 are hashed.
    nb = bytes(nand[be32(t, T_NB_OFF):be32(t, T_NB_OFF) + be32(t, T_NB_LEN)])
    if md5(nb) != t[T_MD5_NB:T_MD5_NB + 16]:
        return False, "verifying uboot partition... failed"
    k = bytes(nand[be32(t, T_KERNEL_OFF):be32(t, T_KERNEL_OFF) + be32(t, T_KERNEL_LEN)])
    r = bytes(nand[be32(t, T_ROOTFS_OFF):be32(t, T_ROOTFS_OFF) + be32(t, T_ROOTFS_LEN)])
    if md5(k, r) != t[T_MD5_FW:T_MD5_FW + 16]:
        return False, "verifying kernel and romfs partition... failed"
    return True, "ok"


def factory_boot_choose(nand):
    """factory_boot 0xa0212d58. Returns (image booted or None, boot_flag value written or None)."""
    flag = read_boot_flag(nand)
    written = None
    if flag is None:
        flag = written = 1
    other = 3 - flag
    if factory_boot_check(nand, flag)[0]:
        return flag, written
    if factory_boot_check(nand, other)[0]:
        return other, other                  # falls back and rewrites boot_flag
    return None, written


def normal_boot_load(nand):
    """normal_boot: pick the table from boot_flag, unpack the kernel partition.

    Returns (image, text base, entry, unpacked bytes). No MD5 or magic check happens here.
    """
    image = read_boot_flag(nand) or 1
    table_off = HALF + OFF_TABLE if image == 2 else OFF_TABLE     # "bootm 0x%x"
    t = bytes(nand[table_off:table_off + TABLE_LEN])
    comp = bytes(nand[be32(t, T_KERNEL_OFF):be32(t, T_KERNEL_OFF) + be32(t, T_KERNEL_LEN)])
    d = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
    out = d.decompress(comp)                 # the 0xff padding after the stream stays unused
    if not d.eof:
        raise SystemExit("[!] LZMA stream in the kernel partition is not complete")
    return image, be32(t, T_TEXT), be32(t, T_ENTRY), out


def check_unpacked(blob, text, entry, vmlinux=None, dtb=None):
    """What normal_boot jumps into: 64 KiB of zeros (nops), loader, LE size word, kernel+DTB."""
    le32 = lambda off: struct.unpack_from("<I", blob, off)[0]
    assert text == LOADER_ADDR and entry == LOADER_ADDR, "text base/entry must be the loader address"
    assert blob[:0x10000] == bytes(0x10000), "loader does not start with 64 KiB of zeros"
    cut = [n for n in range(0x10000, 0x10800, 32) if le32(n) == len(blob) - n - 4]
    assert len(cut) == 1, "cannot find the loader's size word"
    loader, kernel = blob[0x10000:cut[0]], blob[cut[0] + 4:]
    words = struct.unpack("<%dI" % (len(loader) // 4), loader)
    # li t2, KERNEL_ADDR  and  li t0, KERNEL_ADDR ; jr t0
    for reg in (10, 8):
        pair = (0x3C000000 | reg << 16 | KERNEL_ADDR >> 16, 0x34000000 | reg << 21 | reg << 16 | KERNEL_ADDR & 0xFFFF)
        assert any(words[i:i + 2] == pair for i in range(len(words) - 1)), "loader does not target 0x%x" % KERNEL_ADDR
    # la t0, __reloc_label: the loader's own link address shows up as lui t0, 0x8101.
    assert (0x3C000000 | 8 << 16 | (LOADER_ADDR + 0x10000) >> 16) in words, "loader is not linked at 0x%x" % LOADER_ADDR
    end = KERNEL_ADDR + len(kernel)
    assert end <= LOADER_ADDR + cut[0], "kernel copy would overwrite the running loader"
    i = kernel.rfind(b"\xd0\x0d\xfe\xed")
    assert i > 0 and i + be32(kernel, i + 4) == len(kernel), "kernel does not end in a DTB"
    if vmlinux is not None:
        assert kernel[:i] == vmlinux, "kernel differs from the build's vmlinux"
    if dtb is not None:
        assert kernel[i:] == dtb, "appended DTB differs from the build's DTB"
    return {"loader_len": len(loader), "kernel_len": len(kernel), "dtb": kernel[i:],
            "kernel_end": end, "checked_vmlinux": vmlinux is not None, "checked_dtb": dtb is not None}


def dtb_summary(dtb):
    """bootargs and partition list from the DTB (needs `pip install fdt`)."""
    import fdt
    tree = fdt.parse_dtb(dtb)
    lines = ["bootargs: " + tree.get_property("bootargs", "/chosen").value]

    def walk(node, path):
        for n in node.nodes:
            p = path + "/" + n.name
            if n.name.startswith("partition@") and n.exist_property("label"):
                off, size = n.get_property("reg").data[:2]
                ro = "ro" if n.exist_property("read-only") else "rw"
                lines.append("  0x%07x 0x%07x %s %s" % (off, size, ro, n.get_property("label").value))
            walk(n, p)
    walk(tree.root, "")
    return lines


# ---------------------------------------------------------------- commands

def selftest():
    nand = stock_nand()
    for image in (1, 2):
        base = SLOT[image]
        table = bytes(nand[base + OFF_TABLE:base + OFF_TABLE + BLOCK])
        again = make_table(table, dump("normal_boot.bin"),
                           bytes(nand[base + OFF_KERNEL:base + OFF_KERNEL + KERNEL_PART]),
                           bytes(nand[base + OFF_ROOTFS:base + OFF_ROOTFS + ROOTFS_PART]),
                           be32(table, T_TEXT), be32(table, T_ENTRY))
        assert again == table, "generator does not reproduce the stock image_%d table" % image
        print("[+] generator reproduces the stock image_%d table byte for byte" % image)
    assert boot_flag(1) == dump("boot_flag.bin"), "boot_flag(1) differs from the dump"
    print("[+] boot_flag(1) equals the dumped boot_flag partition")
    ok1, why1 = factory_boot_check(nand, 1)
    ok2, why2 = factory_boot_check(nand, 2)
    # image_2 control: it must pass exactly when its normal_boot copy is intact. On the
    # unit this was written for, normal_boot_bak held a patched copy and failed at "uboot".
    intact = dump("normal_boot_bak.bin") == dump("normal_boot.bin")
    print("[%s] verifier on the dumps, image_1: %s" % ("+" if ok1 else "!", why1))
    print("[%s] verifier on the dumps, image_2: %s (normal_boot_bak %s)"
          % ("+" if ok2 == intact else "!", why2, "intact" if intact else "differs from normal_boot"))
    assert ok1 and ok2 == intact and (intact or "uboot" in why2), "verifier controls failed"
    assert factory_boot_choose(nand) == (1, None)
    image, text, entry, out = normal_boot_load(nand)
    assert (image, text, entry) == (1, 0x81001000, 0x81001000) and len(out) == 0x9D9900
    print("[+] normal_boot model unpacks the stock kernel: %d bytes to 0x%x" % (len(out), text))
    print("selftest OK")


def build(kernel_path, rootfs_path, out_dir, vmlinux=None, dtb=None, stock_nb=False):
    selftest()
    print()
    stock = dump("normal_boot.bin")
    if stock_nb:
        normal_boot = stock
        print("[*] normal_boot_bak: stock normal_boot (no reset-button recovery)")
    else:
        normal_boot = wtc181_nbpatch.patch(stock)[0]      # refuses any other normal_boot build
        print("[*] normal_boot_bak: reset-button build, MD5 %s" % hashlib.md5(normal_boot).hexdigest())
    kernel = open(kernel_path, "rb").read()
    rootfs = open(rootfs_path, "rb").read()
    assert kernel[:5] == STOCK_LZMA_HEAD, "kernel LZMA header differs from the stock one: " + kernel[:5].hex()
    assert struct.unpack_from("<q", kernel, 5)[0] > 0, "LZMA header has no uncompressed size"
    assert rootfs[:4] == b"hsqs", "rootfs is not a little-endian squashfs"

    nand = stock_nand()
    files = {
        "normal_boot_bak.bin": (HALF + OFF_NORMAL_BOOT, normal_boot),
        "owrt_kernel.bin": (HALF + OFF_KERNEL, pad(kernel, KERNEL_PART, "kernel")),
        "owrt_rootfs.bin": (HALF + OFF_ROOTFS, pad(rootfs, ROOTFS_PART, "rootfs")),
    }
    stock_table = bytes(nand[HALF + OFF_TABLE:HALF + OFF_TABLE + BLOCK])
    table = make_table(stock_table, files["normal_boot_bak.bin"][1], files["owrt_kernel.bin"][1],
                       files["owrt_rootfs.bin"][1], LOADER_ADDR, LOADER_ADDR)
    files["fw_table_bak.bin"] = (HALF + OFF_TABLE, table)
    files["boot_flag_2.bin"] = (HALF, boot_flag(2))

    # Step 1: slot written, boot_flag still 1. Stock must keep booting.
    for name, (off, data) in files.items():
        if name != "boot_flag_2.bin":
            nand[off:off + len(data)] = data
    assert factory_boot_check(nand, 1) == (True, "ok")
    assert factory_boot_choose(nand) == (1, None) and normal_boot_load(nand)[0] == 1
    print("[+] slot written, boot_flag = 1: factory_boot still boots stock image_1")
    # Step 2: boot_flag = 2.
    nand[HALF:HALF + BLOCK] = files["boot_flag_2.bin"][1]
    ok, why = factory_boot_check(nand, 2)
    print("[%s] factory_boot check of the new image_2: %s" % ("+" if ok else "!", why))
    assert ok and factory_boot_choose(nand) == (2, None)
    image, text, entry, out = normal_boot_load(nand)
    assert image == 2
    info = check_unpacked(out, text, entry,
                          open(vmlinux, "rb").read() if vmlinux else None,
                          open(dtb, "rb").read() if dtb else None)
    print("[+] normal_boot model: image_2, unpacks %d bytes to 0x%x, jumps to 0x%x" % (len(out), text, entry))
    print("    loader %d bytes at +0x10000, kernel+DTB %d bytes -> 0x%x..0x%x"
          % (info["loader_len"], info["kernel_len"], KERNEL_ADDR, info["kernel_end"]))
    print("    kernel equals the build's vmlinux: %s; DTB equals the build's DTB: %s"
          % (info["checked_vmlinux"], info["checked_dtb"]))
    # Negative controls: one flipped byte in the kernel or the rootfs must fall back to stock.
    for name in ("owrt_kernel.bin", "owrt_rootfs.bin"):
        off = files[name][0] + 0x1234
        nand[off] ^= 1
        assert factory_boot_choose(nand) == (1, 1), "a corrupted %s was not caught" % name
        nand[off] ^= 1
    print("[+] one flipped byte in kernel or rootfs: factory_boot falls back to image_1 and rewrites boot_flag")
    # Same for the table next to the other normal_boot (stock where patched is expected, or the reverse).
    off, other = files["normal_boot_bak.bin"][0], stock if not stock_nb else wtc181_nbpatch.patch(stock)[0]
    nand[off:off + BLOCK] = other
    assert factory_boot_check(nand, 2) == (False, "verifying uboot partition... failed") and factory_boot_choose(nand) == (1, 1)
    nand[off:off + BLOCK] = normal_boot
    assert factory_boot_choose(nand) == (2, None)
    print("[+] this table with the %s normal_boot instead: rejected at \"uboot\", falls back to image_1"
          % ("stock" if not stock_nb else "reset-button"))
    try:
        print("\n".join(["[+] DTB inside the kernel:"] + ["    " + l for l in dtb_summary(info["dtb"])]))
    except ImportError:
        print("[-] python module fdt not installed, DTB not decoded")

    os.makedirs(out_dir, exist_ok=True)
    diff = [i for i in range(BLOCK) if table[i] != stock_table[i]]
    with open(os.path.join(out_dir, "MANIFEST.txt"), "w") as m:
        m.write("Files for the image_2 slot of the WTC181 V2. Built by tools/wtc181_image2.py.\n")
        m.write("Write order: normal_boot_bak, owrt_kernel, owrt_rootfs, fw_table_bak; boot_flag_2 last.\n")
        m.write("Erase each partition completely first: the MD5 covers the 0xff padding.\n\n")
        m.write("%-22s %-10s %-9s %s\n" % ("file", "flash off", "size", "md5"))
        for name in ("normal_boot_bak.bin", "owrt_kernel.bin", "owrt_rootfs.bin", "fw_table_bak.bin", "boot_flag_2.bin"):
            off, data = files[name]
            open(os.path.join(out_dir, name), "wb").write(data)
            m.write("%-22s 0x%07x  0x%06x  %s\n" % (name, off, len(data), hashlib.md5(data).hexdigest()))
        m.write("\nkernel stream %d bytes (%.1f%% of 4 MB), squashfs %d bytes (%.1f%% of 6 MB)\n"
                % (len(kernel), 100 * len(kernel) / KERNEL_PART, len(rootfs), 100 * len(rootfs) / ROOTFS_PART))
        m.write("table bytes changed against the stock image_2 table: 0x%x..0x%x and 0x%x..0x%x%s\n"
                % (T_TEXT, T_ENTRY + 3, T_MD5_FW, T_MD5_FW + 15,
                   "" if stock_nb else ", plus 0x%x..0x%x" % (T_MD5_NB, T_MD5_NB + 15)))
        m.write("normal_boot_bak is %s; fw_table_bak carries its MD5 at 0x%x. Write the two together.\n"
                % ("the stock normal_boot" if stock_nb else "the reset-button build (tools/wtc181_nbpatch.py)", T_MD5_NB))
    allowed = set(range(T_TEXT, T_ENTRY + 4)) | set(range(T_MD5_FW, T_MD5_FW + 16))
    if not stock_nb:
        allowed |= set(range(T_MD5_NB, T_MD5_NB + 16))
    assert set(diff) <= allowed
    print("[+] table differs from the stock image_2 table only in text base/entry and the MD5 at +0xa0%s"
          % ("" if stock_nb else " and +0x90"))
    print(open(os.path.join(out_dir, "MANIFEST.txt")).read())


def main():
    a = sys.argv[1:]
    if a[:1] == ["selftest"]:
        return selftest()
    if a[:1] == ["build"] and len(a) >= 4:
        stock_nb = "--stock-normal-boot" in a
        a = [x for x in a if x != "--stock-normal-boot"]
        opt = dict(zip(a[4::2], a[5::2]))
        return build(a[1], a[2], a[3], opt.get("--vmlinux"), opt.get("--dtb"), stock_nb)
    raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
