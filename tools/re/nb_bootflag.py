"""Find the normal_boot code that reads boot_flag and picks the table address."""
from nb import *
subs=[b"readBootFlag",b"Booting image_1",b"Booting image_2",b"bootm 0x%x",b"bootcmd\0"]
T={}
for s in subs:
    i=img.find(s)
    while i>=0:
        j=img.rfind(b"\0",0,i)+1; T[LB+j]=cstr(LB+j,60); i=img.find(s,i+1)
funcs=set(); reg={}
for x in sorted(I):
    ins=I[x]; mn=ins.mnemonic; ops=ins.operands
    if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
        reg[ops[0].reg]=w((GP+ops[1].mem.disp)&0xffffffff)
    elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and reg.get(ops[1].reg):
        v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff
        if v in T: print("ref %r @0x%08x func 0x%08x"%(T[v][:40],x,fn(x))); funcs.add(fn(x))
for f in sorted(funcs):
    nxt=ents[bisect.bisect_right(ents,f)]
    print("\n==== func 0x%08x .. 0x%08x"%(f,nxt)); dis(f,min(nxt,f+0x400))
