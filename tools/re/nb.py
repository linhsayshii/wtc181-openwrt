import struct,bisect,sys
from capstone import *
from capstone.mips import *
import os
d=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","mtd_backup","normal_boot.bin"),"rb").read()
img=d[0x5000:]; LB=0xa0800000
def l2o(a):
    o=a-LB; return o if 0<=o<len(img) else None
def w(a):
    o=l2o(a); return struct.unpack_from("<I",img,o)[0] if o is not None and o+4<=len(img) else None
def cstr(a,n=100):
    o=l2o(a)
    if o is None: return None
    e=img.find(b"\0",o); return img[o:min(e,o+n)].decode("latin1")
md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32|CS_MODE_LITTLE_ENDIAN); md.detail=True
I={}
for o in range(0,len(img)&~3,4):
    g=list(md.disasm(img[o:o+4],LB+o,count=1))
    if g: I[LB+o]=g[0]
from collections import Counter
c=Counter()
for a,i in I.items():
    if i.mnemonic=="lui" and i.operands[0].reg==MIPS_REG_GP and a+8 in I and I[a+4].mnemonic=="addiu" and I[a+8].mnemonic=="addu":
        c[(a+(i.operands[1].imm<<16)+I[a+4].operands[2].imm)&0xffffffff]+=1
GP=c.most_common(1)[0][0]
ents=sorted(a for a,i in I.items() if i.mnemonic=="lui" and i.operands[0].reg==MIPS_REG_GP and a+8 in I and I[a+8].mnemonic=="addu")
def fn(x): return ents[bisect.bisect_right(ents,x)-1]
def dis(start,end,brief=False):
    reg={}
    for a in range(start,end,4):
        ins=I.get(a)
        if not ins: continue
        mn=ins.mnemonic; ops=ins.operands; note=""
        if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
            v=w((GP+ops[1].mem.disp)&0xffffffff); reg[ops[0].reg]=v; note="; GOT=0x%08x"%v if v is not None else ""
        elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and reg.get(ops[1].reg):
            v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff; s=cstr(v,70)
            note="; =0x%08x %r"%(v,s) if s is not None else "; =0x%08x"%v
        if brief and not note and not mn.startswith("b") and mn not in("jr","jalr","lui","ori","andi","xori","sltiu","slti"): continue
        print("%08x %-7s %s %s"%(a,mn,ins.op_str,note))
if __name__=="__main__":
    print("gp=0x%08x votes=%d first insn: %s %s"%(GP,c.most_common(1)[0][1],I[LB].mnemonic,I[LB].op_str))
    subs=[b"tpHdr",b"File has bad magic",b"Bad Magic Number",b"Booting image at",b"Booting image_1",b"text base",b"entry point",b"Uncompressing Kernel",b"checksum",b"md5",b"MD5",b"runcmd"]
    T={}
    for s in subs:
        i=img.find(s)
        while i>=0:
            j=img.rfind(b"\0",0,i)+1; T[LB+j]=cstr(LB+j,60); i=img.find(s,i+1)
    for k,v in sorted(T.items()): print("0x%08x %r"%(k,v))
    reg={}
    for x in sorted(I):
        ins=I[x]; mn=ins.mnemonic; ops=ins.operands
        if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
            reg[ops[0].reg]=w((GP+ops[1].mem.disp)&0xffffffff)
        elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and reg.get(ops[1].reg):
            v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff
            if v in T: print("  ref %-40r @0x%08x func 0x%08x"%(T[v][:38],x,fn(x)))
        elif ops and ops[0].type==CS_OP_REG and mn not in("sw","sb","sh","beq","bne","beqz","bnez","b","j","jal","jalr","jr","bgez","blez","bltz","bgtz"):
            reg.pop(ops[0].reg,None)
