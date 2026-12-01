#!/usr/bin/env python3
"""Watch the UART wiring live. The router prints a marker every second (root shell via
e-Link); exit 0 as soon as the Mac reads it cleanly and the router counts bytes sent by
the Mac. Exit 1 after the time limit."""
import os, re, subprocess, sys, time
import serial
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stock_dump as sd

def rx_count(sh):
    m = re.search(r"1: uart.*? rx:(\d+)", sh.run("cat /proc/tty/driver/serial"))
    return int(m.group(1))

srv = sd.listen(sd.SHELL_PORT)
gw = subprocess.Popen([sys.executable, "-u", os.path.join(sd.ROOT, "exploit", "elink_gateway.py"),
                       "-l", "0.0.0.0", "--url", sd.PAYLOAD], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
ok = False
try:
    srv.settimeout(240)
    conn, _ = srv.accept()
    sh = sd.Shell(conn)
    time.sleep(1); sh.run("true")
    u = serial.Serial("/dev/cu.usbserial-0001", 57600, timeout=0.3)
    end = time.time() + 600
    while time.time() < end:
        u.reset_input_buffer()
        sh.run("echo WTCPING_0123456789 > /dev/ttyS1")
        time.sleep(0.7)
        got = u.read(4096)
        if b"WTCPING_0123456789" in got:
            a = rx_count(sh); u.write(b"U" * 50); time.sleep(0.8); b = rx_count(sh)
            print("router->Mac clean; Mac->router counted %d of 50" % (b - a), flush=True)
            if b - a == 50:
                ok = True
                break
        elif got:
            print("garbled: %r" % got[:30], flush=True)
    conn.sendall(b"rm -f /tmp/rs.lock; exit\n")
finally:
    gw.terminate()
print("LINK OK" if ok else "LINK NOT OK")
sys.exit(0 if ok else 1)
