#!/usr/bin/env python3
"""Passive UART capture: uart_capture.py SECONDS LOGFILE. Sends nothing."""
import sys, time
import serial

s = serial.Serial("/dev/cu.usbserial-0001", 57600, timeout=0.1)
end = time.time() + float(sys.argv[1])
with open(sys.argv[2], "wb") as f:
    while time.time() < end:
        c = s.read(4096)
        if c:
            f.write(c); f.flush()
