from lib import *
import bisect
print("allowlist:",[cstr(w(0xa022fd18+4*i)) for i in range(4)])
print("cmd table:")
a=0xa0230450
def ok(a):
    n=w(a); m=w(a+4); c=w(a+12)
    return n and l2o(n) is not None and m is not None and 0<m<64 and c and l2o(c) is not None
while ok(a-24): a-=24
while ok(a):
    print("  %-10r max=%-2d cmd rt 0x%08x  %r"%(cstr(w(a)),w(a+4),rt(w(a+12)),(cstr(w(a+16),50) or ''))); a+=24
ents=sorted(x for x,i in I.items() if i.mnemonic=="lui" and i.operands[0].reg==MIPS_REG_GP and (x+8) in I and I[x+8].mnemonic=="addu")
def fn(x): return ents[bisect.bisect_right(ents,x)-1]
subs=[b"Upload file size",b"request for upload",b"check firmware failed",b"firmware check finished",b"Web failsafe mode aborted",b"HTTP server is ready",b"checkFirmwareRSA error",b"checkFirmwarePartition error",b"firmware not support my HwID",b"verifying uboot partition",b"Image_1 check failed",b"NetBootFileXferSize",b"HTTP ugrade failed"]
T={}
for s in subs:
    x=strstart(s)
    if x: T[x]=s.decode()
reg={}
for x in sorted(I):
    ins=I[x]; mn=ins.mnemonic; ops=ins.operands
    if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
        reg[ops[0].reg]=w((GP+ops[1].mem.disp)&0xffffffff)
    elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and reg.get(ops[1].reg):
        v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff
        if v in T: print("  %-30s ref 0x%08x func 0x%08x"%(T[v],x,fn(x)))
    elif ops and ops[0].type==CS_OP_REG and mn not in("sw","sb","sh","beq","bne","beqz","bnez","b","j","jal","jalr","jr","bgez","blez","bltz","bgtz"):
        reg.pop(ops[0].reg,None)
