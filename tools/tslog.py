import serial, sys, time
port, baud, secs, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
s = serial.Serial(port, baud, timeout=0.2); t0 = time.time(); line = b""
with open(out, "w") as f:
    while time.time() - t0 < secs:
        for ch in s.read(4096):
            if ch == 10:
                f.write(f"[{time.time()-t0:6.1f}] {line.decode('utf-8','replace').rstrip()}\n"); f.flush(); line = b""
            else:
                line += bytes([ch])
print("done")
