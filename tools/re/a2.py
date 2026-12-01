from lib import *
import bisect
print("link gp=0x%08x runtime gp=0x%08x"%(GP,rt(GP)))
subs=[b"Running command httpd",b"start www server",b"Enter recovery mode.",b"Press reset button",b"Autobooting in",b"Dual image validation",b"is blocked",b"verifying uboot",b"Get bootcmd failed",b"To boot, bootcmd",b"HTTP upload is done",b"uhttpd.json"]
T={}
for sub in subs:
    a=strstart(sub)
    if a: T[a]=sub.decode(); print("0x%08x %r"%(a,cstr(a)))
print("\npointer words to strings (cmd table etc):")
for o in range(0,len(img)&~3,4):
    v=struct.unpack_from("<I",img,o)[0]
    if v in T: print("  0x%08x -> %s ; neighbors %s"%(o2l(o),T[v],[hex(w(o2l(o)+4*k)) for k in range(-4,3)]))
# function entries = cpload lui gp
ents=sorted(a for a,i in I.items() if i.mnemonic=="lui" and i.operands[0].reg==MIPS_REG_GP and (a+4) in I and I[a+4].mnemonic=="addiu" and I[a+4].operands[0].reg==MIPS_REG_GP and (a+8) in I and I[a+8].mnemonic=="addu")
def fn(a):
    i=bisect.bisect_right(ents,a)-1; return ents[i]
print("\ncode refs (lw got + addiu lo):")
reg={}
for a in sorted(I):
    ins=I[a]; mn=ins.mnemonic; ops=ins.operands
    if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
        reg[ops[0].reg]=w((GP+ops[1].mem.disp)&0xffffffff)
    elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and ops[1].reg in reg and reg[ops[1].reg] is not None:
        v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff
        if v in T: print("  %-24s ref@link 0x%08x func link 0x%08x runtime 0x%08x"%(T[v],a,fn(a),rt(fn(a))))
    elif ops and ops[0].type==CS_OP_REG and mn not in("sw","sb","sh","beq","bne","beqz","bnez","b","j","jal","jalr","jr","bgez","blez","bltz","bgtz"):
        reg.pop(ops[0].reg,None)
