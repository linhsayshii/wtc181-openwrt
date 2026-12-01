#!/usr/bin/env python3
"""Read NAND/RAM through the unlocked factory_boot prompt. Read-only helpers."""
import re, sys, time, struct, serial
def run(ser, line, wait=6):
    ser.reset_input_buffer(); ser.write(line.encode()+b"\r")
    buf=b""; end=time.time()+wait
    while time.time()<end:
        c=ser.read(4096)
        if c:
            buf+=c; end=max(end,time.time()+0.4)
            if buf.rstrip().endswith(b"MT7621 #") and len(buf)>len(line)+12: break
    return buf.decode("latin1")
def md(ser, addr, nbytes):
    out=b""; a=addr
    while len(out)<nbytes:
        n=min(0x100,(nbytes-len(out)+3)//4)
        t=run(ser,"md %x %x"%(a,n),8)
        got=0
        for m in re.finditer(r"(?:^|[\r\n])([0-9A-Fa-f]{8}): ((?:[0-9A-Fa-f]{8} ){1,4})",t):
            for wd in m.group(2).split(): out+=struct.pack("<I",int(wd,16)); got+=1
        if not got: raise SystemExit("md parse failed:\n"+t[:400])
        a=addr+len(out)
    return out[:nbytes]
if __name__=="__main__":
    ser=serial.Serial("/dev/cu.usbserial-0001",57600,timeout=0.2)
    off=int(sys.argv[1],16); n=int(sys.argv[2],16); mem=0x83000000
    print(run(ser,"nand read %x %x %x"%(off,mem,(n+0x7ff)&~0x7ff),10))
    d=md(ser,mem,n); open(sys.argv[3],"wb").write(d); print("saved",len(d),"bytes ->",sys.argv[3])
