#!/usr/bin/env python3
"""Run commands on the OpenWrt serial console (passwordless root in initramfs)."""
import sys, time, serial
def main(cmds):
    s = serial.Serial("/dev/cu.usbserial-0001", 57600, timeout=0.3)
    s.write(b"\n"); time.sleep(1.5); s.read(65536)
    for i, c in enumerate(cmds):
        mark = "__E%d__" % i
        s.write(("%s; echo %s\n" % (c, mark)).encode())
        buf = b""; end = time.time() + 60
        while time.time() < end and (mark + "\r").encode() not in buf:
            buf += s.read(65536)
        out = buf.decode("latin1").replace("\r", "")
        out = out.split("\n", 1)[1] if "\n" in out else out      # drop the echoed command line
        print("$ %s\n%s" % (c, out.split(mark)[0].rstrip()))
    s.close()
if __name__ == "__main__":
    main(sys.argv[1:])
