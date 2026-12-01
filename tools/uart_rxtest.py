#!/usr/bin/env python3
"""Check both UART directions against the running stock firmware (root shell via e-Link).

Mac -> router: send bytes, compare the rx counter in /proc/tty/driver/serial.
router -> Mac: echo a marker to /dev/ttyS1 and read it on the adapter.
"""
import os, subprocess, sys, time
import serial
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stock_dump as sd

def main():
    srv = sd.listen(sd.SHELL_PORT)
    gw = subprocess.Popen([sys.executable, "-u", os.path.join(sd.ROOT, "exploit", "elink_gateway.py"),
                           "-l", "0.0.0.0", "--url", sd.PAYLOAD], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    try:
        srv.settimeout(240)
        conn, _ = srv.accept()
        sh = sd.Shell(conn)
        time.sleep(1)
        sh.run("true")
        u = serial.Serial("/dev/cu.usbserial-0001", 57600, timeout=0.5)
        before = sh.run("cat /proc/tty/driver/serial")
        u.reset_input_buffer()
        u.write(b"U" * 200)
        time.sleep(1.5)
        echo = u.read(4096)
        after = sh.run("cat /proc/tty/driver/serial")
        sh.run("echo MARKER_FROM_ROUTER_12345 > /dev/ttyS1")
        time.sleep(1)
        back = u.read(4096)
        print("before:\n" + before.strip()[-300:])
        print("after:\n" + after.strip()[-300:])
        print("bytes seen on Mac while sending:", len(echo), repr(echo[:40]))
        print("router -> Mac marker ok:", b"MARKER_FROM_ROUTER_12345" in back, repr(back[-60:]))
        conn.sendall(b"rm -f /tmp/rs.lock; exit\n")
    finally:
        gw.terminate()

main()
