import serial, sys, time
port, baud, secs, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
s = serial.Serial(port, baud, timeout=0.2)
buf = bytearray(); t = time.time()
while time.time() - t < secs:
    buf += s.read(4096)
open(out, "wb").write(buf)
print(len(buf), "bytes")
print(buf.decode("utf-8", "replace")[-6000:])
