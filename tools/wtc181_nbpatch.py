#!/usr/bin/env python3
"""Add a reset-button recovery to the WTC181 V2 second bootloader (normal_boot).

  wtc181_nbpatch.py build  STOCK_NORMAL_BOOT OUT          patched normal_boot (0x20000 bytes)
  wtc181_nbpatch.py table  PATCHED_NORMAL_BOOT TABLE OUT  table with the new MD5 at +0x90
  wtc181_nbpatch.py verify PATCHED_NORMAL_BOOT            check a patched file against this tool

What the patched bootloader does: if the reset button is held when normal_boot starts,
it turns the LED red, loads `wtc181-recovery.bin` by TFTP from 192.168.1.10 (its own
address is 192.168.1.1), unpacks it as an LZMA stream to 0x81000000 and jumps there. An
OpenWrt `*-initramfs-kernel.bin` for this board has that format. Without the button the
boot is unchanged. If no image is started, the normal boot follows after 5 s, and the
stop string `slp` typed in that window gives the U-Boot prompt.

factory_boot checks the MD5 of normal_boot against the slot's partition table, so a
patched normal_boot only boots together with a table that carries its MD5 (`table`).
factory_boot itself is not changed and has no button code at all.

The patch is three changes to the file (addresses are link addresses; file offset =
address - 0xa0800000 + 0x5000):

  0xa080d128  bal 0xa080c9e4 -> bal STUB     the main loop's call that picks bootcmd
  0xa0815dbc  the "nand" usage text          replaced by a short text and the stub
  0xa0818800  empty tail of the partition    the cave (TFTP, LZMA, jump), with a word
                                             that makes the sum of its 160 words zero

Sources: tools/nbpatch/stub.S and cave.S. Only the stock build
"U-Boot 1.1.3 (Jun 25 2021 - 12:42:28)" with the MD5 below is accepted.
"""
import hashlib
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
STOCK_MD5 = "921c73efa2ab78e6154b5566b5523cc4"
SIZE = 0x20000
LINK, FILE_OFF = 0xA0800000, 0x5000          # factory_boot loads file[0x5000:] to 0xa0800000
CALL = 0xA080D128                            # bal 0xa080c9e4 in the main loop
ORIG_FN = 0xA080C9E4
USAGE = 0xA0815DBC                           # "nand usage:..." (198 chars + NUL), ends 0xa0815e84
USAGE_END = 0xA0815E84
STUB = 0xA0815DD0
CAVE = 0xA0818800
CAVE_WORDS = 160
SHORT_USAGE = b"nand: see docs\n\0"
T_MD5_NB = 0x90


def off(addr):
    return addr - LINK + FILE_OFF


def bal(frm, to):
    d = (to - (frm + 4)) >> 2
    assert -0x8000 <= d < 0x8000 and (to - frm) % 4 == 0
    return struct.pack("<I", 0x04110000 | (d & 0xFFFF))


def part(name):
    return open(os.path.join(HERE, "nbpatch", name + ".bin"), "rb").read()


def header_crcs(img):
    """uImage header at file offset 0: (header crc, data crc) as they should be."""
    size = struct.unpack_from(">I", img, 12)[0]
    dcrc = zlib.crc32(img[0x40:0x40 + size]) & 0xFFFFFFFF
    hdr = bytearray(img[:0x40])
    hdr[24:28] = struct.pack(">I", dcrc)
    hdr[4:8] = b"\0\0\0\0"
    return zlib.crc32(bytes(hdr)) & 0xFFFFFFFF, dcrc


def patch(stock):
    if len(stock) != SIZE or hashlib.md5(stock).hexdigest() != STOCK_MD5:
        raise SystemExit("[!] not the stock normal_boot this patch was written for (MD5 %s)" % STOCK_MD5)
    img = bytearray(stock)
    stub, cave = part("stub"), part("cave")

    # the three places must hold what the disassembly showed
    assert img[off(CALL):off(CALL) + 4] == bal(CALL, ORIG_FN)
    assert img[off(CALL) - 4:off(CALL)] == struct.pack("<I", 0x8F9902B4)      # lw t9, 0x2b4(gp)
    assert img[off(CALL) + 4:off(CALL) + 8] == b"\0\0\0\0"                    # delay slot
    assert img[off(USAGE):off(USAGE) + 11] == b"nand usage:" and img[off(USAGE_END) - 3:off(USAGE_END)] == b"\n\0\0"
    assert img[off(USAGE_END):off(USAGE_END) + 11] == b"NAND device"
    assert all(b == 0xFF for b in img[off(CAVE) - 0x100:SIZE])
    assert struct.unpack_from(">I", img, 12)[0] + 0x40 <= off(CAVE) - 0x100   # cave is behind the image
    assert STUB >= USAGE + len(SHORT_USAGE) and STUB + len(stub) <= USAGE_END
    assert len(cave) % 4 == 0 and len(cave) <= (CAVE_WORDS - 1) * 4
    # the stub must carry this cave address and size
    assert struct.pack("<I", 0x3C190000 | CAVE >> 16) in stub and struct.pack("<I", 0x37390000 | CAVE & 0xFFFF) in stub
    assert struct.pack("<I", 0x240D0000 | CAVE_WORDS) in stub

    old_h, old_d = struct.unpack_from(">I", img, 4)[0], struct.unpack_from(">I", img, 24)[0]
    fix_header = (old_h, old_d) == header_crcs(img)

    img[off(CALL):off(CALL) + 4] = bal(CALL, STUB)
    area = SHORT_USAGE.ljust(STUB - USAGE, b"\0") + stub
    img[off(USAGE):off(USAGE_END)] = area.ljust(USAGE_END - USAGE, b"\0")
    body = cave.ljust((CAVE_WORDS - 1) * 4, b"\0")
    total = sum(struct.unpack("<%dI" % (CAVE_WORDS - 1), body)) & 0xFFFFFFFF
    body += struct.pack("<I", -total & 0xFFFFFFFF)
    assert sum(struct.unpack("<%dI" % CAVE_WORDS, body)) & 0xFFFFFFFF == 0
    img[off(CAVE):off(CAVE) + len(body)] = body

    if fix_header:                            # keep the uImage header consistent with the data
        hcrc, dcrc = header_crcs(img)
        img[24:28] = struct.pack(">I", dcrc)
        img[4:8] = struct.pack(">I", hcrc)
    assert len(img) == SIZE
    return bytes(img), fix_header


def diff_ranges(a, b):
    out, i = [], 0
    while i < len(a):
        if a[i] != b[i]:
            j = i
            while j < len(a) and (a[j] != b[j] or a[j + 1:j + 16] != b[j + 1:j + 16]):
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "build":
        stock = open(a[1], "rb").read()
        img, fixed = patch(stock)
        open(a[2], "wb").write(img)
        print("[+] %s  MD5 %s" % (a[2], hashlib.md5(img).hexdigest()))
        print("    uImage header CRCs %s" % ("updated" if fixed else "left alone (stock header did not verify)"))
        for s, e in diff_ranges(stock, img):
            print("    changed 0x%05x..0x%05x (%d bytes)" % (s, e, e - s))
    elif len(a) == 4 and a[0] == "table":
        nb, table = open(a[1], "rb").read(), bytearray(open(a[2], "rb").read())
        assert len(nb) == SIZE and len(table) == SIZE and table[4:6] == b"\x55\xaa"
        table[T_MD5_NB:T_MD5_NB + 16] = hashlib.md5(nb).digest()
        open(a[3], "wb").write(table)
        print("[+] %s  MD5 %s  (normal_boot MD5 %s at +0x90)"
              % (a[3], hashlib.md5(table).hexdigest(), hashlib.md5(nb).hexdigest()))
    elif len(a) == 2 and a[0] == "verify":
        ok = open(a[1], "rb").read() == patch(open(os.path.join(os.path.dirname(HERE), "mtd_backup", "full", "normal_boot.bin"), "rb").read())[0]
        print("[%s] %s %s the output of this tool" % ("+" if ok else "!", a[1], "equals" if ok else "differs from"))
        sys.exit(0 if ok else 1)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
