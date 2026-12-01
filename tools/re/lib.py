import struct
from capstone import *
from capstone.mips import *
import os
ELF=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","mtd_backup","factory_boot_reloc.elf")
d=open(ELF,"rb").read()
O0,F0=0x54,0x36518
SH=0x5fc0                      # payload offset of U-Boot proper (link 0xa0200000)
LB=0xa0200000; RB=0x87f98000
img=d[O0+SH:O0+F0]             # U-Boot proper
def l2o(a): 
    o=a-LB; return o if 0<=o<len(img) else None
def o2l(o): return LB+o
def rt(a): return a-LB+RB      # link -> runtime
def s16(x): return x-0x10000 if x>=0x8000 else x
def w(a):
    o=l2o(a); return struct.unpack_from("<I",img,o)[0] if o is not None and o+4<=len(img) else None
def cstr(a,n=120):
    o=l2o(a)
    if o is None: return None
    e=img.find(b"\0",o); return img[o:min(e,o+n)].decode("latin1")
GP=(0x87fcdcf0-0xe7d9dfc0)&0xffffffff
md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32|CS_MODE_LITTLE_ENDIAN); md.detail=True
I={}
for o in range(0,len(img)&~3,4):
    g=list(md.disasm(img[o:o+4],LB+o,count=1))
    if g: I[LB+o]=g[0]
def strstart(sub):
    i=img.find(sub)
    if i<0: return None
    j=img.rfind(b"\0",0,i)+1
    return o2l(j)
