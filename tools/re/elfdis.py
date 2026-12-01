#!/usr/bin/env python3
"""Disassemble functions of a MIPS32 LE PIC ELF (stock userspace binaries) by symbol name.

  elfdis.py ELF SYMBOL [SYMBOL...]     (or  elfdis.py ELF --syms REGEX)

Resolves `lw reg, off(gp)` through the GOT to symbol names and shows strings for
GOT-relative addiu. Needs capstone.
"""
import re, struct, sys
from capstone import *
from capstone.mips import *

d = open(sys.argv[1], "rb").read()
phoff, = struct.unpack_from("<I", d, 0x1C)
phentsize, phnum = struct.unpack_from("<HH", d, 0x2A)
segs = [struct.unpack_from("<8I", d, phoff + i * phentsize) for i in range(phnum)]   # type off vaddr paddr filesz memsz flags align

def v2o(a):
    for t, off, va, pa, fsz, msz, fl, al in segs:
        if t == 1 and va <= a < va + fsz:
            return a - va + off

def cstr(a, n=80):
    o = v2o(a)
    if o is None: return None
    e = d.find(b"\0", o)
    t = d[o:min(e, o + n)]
    return t.decode("latin1") if len(t) > 1 and all(32 <= c < 127 or c in (9, 10) for c in t) else None

# Section headers may be stripped: take everything from PT_DYNAMIC.
tags = {}
t, off, va, pa, fsz, msz, fl, al = [x for x in segs if x[0] == 2][0]
for i in range(fsz // 8):
    k, v = struct.unpack_from("<II", d, off + i * 8)
    tags.setdefault(k, v)
SYMTAB, STRTAB, PLTGOT = tags[6], tags[5], tags[3]
NSYM, LOCAL_GOTNO, GOTSYM = tags[0x70000011], tags[0x7000000A], tags[0x70000013]
GP = PLTGOT + 0x7FF0
dyn = []
for i in range(NSYM):
    nm, val, size, info, other, shndx = struct.unpack_from("<IIIBBH", d, v2o(SYMTAB) + i * 16)
    o = v2o(STRTAB) + nm
    dyn.append((d[o:d.index(b"\0", o)].decode("latin1"), val, size, info, shndx))
syms = {n: (v, sz) for n, v, sz, info, shndx in dyn if v and shndx}
byaddr = {v: n for n, (v, sz) in syms.items()}

def got(off):
    a = (GP + off) & 0xFFFFFFFF
    idx = (a - PLTGOT) // 4
    o = v2o(a)
    val = struct.unpack_from("<I", d, o)[0] if o is not None else None
    if idx >= LOCAL_GOTNO and GOTSYM + idx - LOCAL_GOTNO < len(dyn):
        return dyn[GOTSYM + idx - LOCAL_GOTNO][0], val
    return None, val

md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN); md.detail = True

def dis(name):
    addr, size = syms[name]
    print("\n==== %s @0x%x size 0x%x" % (name, addr, size))
    o = v2o(addr); reg = {}
    for ins in md.disasm(d[o:o + (size or 0x200)], addr):
        mn, ops, note = ins.mnemonic, ins.operands, ""
        if mn == "lw" and len(ops) == 2 and ops[1].type == CS_OP_MEM and ops[1].mem.base == MIPS_REG_GP:
            n, val = got(ops[1].mem.disp)
            reg[ops[0].reg] = val
            note = "; " + (n if n else "GOT=0x%x" % (val or 0))
        elif mn == "lui":
            reg[ops[0].reg] = (ops[1].imm << 16) & 0xFFFFFFFF
        elif mn in ("addiu", "ori") and len(ops) == 3 and ops[1].type == CS_OP_REG and reg.get(ops[1].reg) and ops[1].reg != MIPS_REG_SP:
            v = (reg[ops[1].reg] + ops[2].imm) & 0xFFFFFFFF
            st = cstr(v)
            note = "; =0x%x %s" % (v, repr(st) if st else byaddr.get(v, ""))
            reg[ops[0].reg] = v
        elif mn in ("jal", "j") and ops and ops[0].type == CS_OP_IMM:
            note = "; " + byaddr.get(ops[0].imm, "")
        elif mn in ("lw", "lbu", "lhu", "sw", "sb", "sh") and len(ops) == 2 and ops[1].type == CS_OP_MEM and reg.get(ops[1].mem.base) and ops[1].mem.base != MIPS_REG_SP:
            v = (reg[ops[1].mem.base] + ops[1].mem.disp) & 0xFFFFFFFF
            note = "; [0x%x] %s" % (v, byaddr.get(v, ""))
        print("%08x %-7s %-28s %s" % (ins.address, mn, ins.op_str, note))

if sys.argv[2] == "--syms":
    for n in sorted(syms):
        if re.search(sys.argv[3], n, re.I): print("0x%08x %6d %s" % (syms[n][0], syms[n][1], n))
else:
    for n in sys.argv[2:]: dis(n)
