import sys, time
t0 = time.time(); out = open(sys.argv[1], "w"); n = 0; line = b""
while True:
    b = sys.stdin.buffer.read1(4096)
    if not b: break
    n += len(b)
    for ch in b:
        if ch == 10:
            out.write(f"[{time.time()-t0:6.1f}] {line.decode('utf-8','replace').rstrip()}\n"); out.flush(); line = b""
        else:
            line += bytes([ch])
