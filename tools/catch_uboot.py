# Spam break keys until a U-Boot prompt/menu appears, then stop. Never sends digits 1,2,3,9 or Enter.
import os, sys, time, re, select
sys.path.insert(0, os.path.dirname(__file__)); from ser import open_port
out_path, secs = sys.argv[1], float(sys.argv[2])
fd = open_port(); buf = bytearray(); t0 = time.time(); last = 0; hit = None
PROMPT = re.compile(rb"(?:[A-Za-z0-9_]{0,20} ?[#>]|=>)")
while time.time() - t0 < secs:
    r, _, _ = select.select([fd], [], [], 0.02)
    if r:
        try: buf += os.read(fd, 4096)
        except BlockingIOError: pass
    tail = bytes(buf[-400:])
    if b"Booting image" in tail: pass  # missed this boot; keep trying for next power cycle
    if hit is None and time.time() - last > 0.03:
        os.write(fd, b"\x03tpl4"); last = time.time()
    last_line = tail.replace(b"\r", b"").split(b"\n")[-1].strip()
    m = PROMPT.fullmatch(last_line) if (b"Autobooting" in tail and len(last_line) < 30) else None
    if m is None and b"hoose" in tail.split(b"Autobooting")[-1]: m = re.search(rb"hoose", tail)
    if hit is None and m:
        hit = "PROMPT? " + m.group(0).decode("latin-1")
        end = time.time() + 3
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.05)
            if r: buf += os.read(fd, 4096)
        break
open(out_path, "wb").write(buf); os.close(fd)
print("result:", hit, "| bytes:", len(buf), "in", round(time.time()-t0,1), "s")
t = buf.decode("latin-1").replace("\r", "")
i = t.find("U-Boot 1.1.3"); print(t[i:i+2500] if i >= 0 else t[-1500:])
