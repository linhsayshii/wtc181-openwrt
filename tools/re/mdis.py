import sys
from lib import *
def dis(start,end):
    reg={}
    for a in range(start,end,4):
        ins=I.get(a)
        if not ins: print("%08x ??"%a); continue
        mn=ins.mnemonic; ops=ins.operands; note=""
        if mn=="lw" and len(ops)==2 and ops[1].type==CS_OP_MEM and ops[1].mem.base==MIPS_REG_GP:
            v=w((GP+ops[1].mem.disp)&0xffffffff); reg[ops[0].reg]=v
            note="; GOT=0x%08x"%v if v is not None else ""
            if v and l2o(v) is not None and ops[0].reg==MIPS_REG_T9: note+=" (fn rt 0x%08x)"%rt(v)
        elif mn=="addiu" and len(ops)==3 and ops[1].type==CS_OP_REG and ops[1].reg in reg and reg[ops[1].reg]:
            v=(reg[ops[1].reg]+ops[2].imm)&0xffffffff
            s=cstr(v,60)
            note="; =0x%08x %r"%(v,s) if s is not None else "; =0x%08x"%v
            if ops[0].reg==MIPS_REG_T9: note+=" (fn rt 0x%08x)"%rt(v)
            reg[ops[0].reg]=v if ops[0].reg==ops[1].reg else reg.get(ops[0].reg)
        print("%08x [rt %08x] %-7s %s %s"%(a,rt(a),mn,ins.op_str,note))
dis(int(sys.argv[1],16),int(sys.argv[2],16))
