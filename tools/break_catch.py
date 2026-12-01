# Hold TX in BREAK (low) until router starts printing, then release and spam break keys.
# Never sends digits 1,2,3,9 or Enter. Stops at a U-Boot prompt/menu.
import os, sys, time, re, select, fcntl
sys.path.insert(0, os.path.dirname(__file__)); from ser import open_port
TIOCSBRK, TIOCCBRK = 0x2000747b, 0x2000747a
out_path, secs = sys.argv[1], float(sys.argv[2])
fd = open_port(); buf = bytearray(); t0 = time.time(); hit = None
PROMPT = re.compile(rb"(?:[A-Za-z0-9_]{0,20} ?[#>]|=>)")
events = []
def arm():
    fcntl.ioctl(fd, TIOCSBRK); events.append((round(time.time()-t0,2), "BREAK ON (waiting for power-on)"))
arm(); armed = True; quiet_since = time.time(); last = 0
while time.time() - t0 < secs:
    r, _, _ = select.select([fd], [], [], 0.005)
    if r:
        try: d = os.read(fd, 4096)
        except BlockingIOError: d = b""
        if d:
            buf += d; quiet_since = time.time()
            if armed:
                fcntl.ioctl(fd, TIOCCBRK); armed = False
                events.append((round(time.time()-t0,2), f"first bytes -> BREAK OFF, spamming"))
    if not armed and hit is None and time.time() - last > 0.02:
        os.write(fd, b"\x03tpl4"); last = time.time()
    # re-arm after router silent 4s (e.g. user unplugged power) so next power-on is protected
    if not armed and time.time() - quiet_since > 4 and b"login" not in bytes(buf[-3000:]):
        arm(); armed = True
    tail = bytes(buf[-400:]); last_line = tail.replace(b"\r", b"").split(b"\n")[-1].strip()
    m = PROMPT.fullmatch(last_line) if (b"Autobooting" in tail and len(last_line) < 30) else None
    if m is None and b"hoose" in tail.split(b"Autobooting")[-1]: m = re.search(rb"hoose", tail)
    if hit is None and m:
        hit = "PROMPT? " + m.group(0).decode("latin-1"); events.append((round(time.time()-t0,2), hit))
        end = time.time() + 3
        while time.time() < end:
            r, _, _ = select.select([fd], [], [], 0.05)
            if r: buf += os.read(fd, 4096)
        break
try: fcntl.ioctl(fd, TIOCCBRK)
except Exception: pass
open(out_path, "wb").write(buf); os.close(fd)
print("result:", hit, "| bytes:", len(buf))
for e in events: print("  ", e)
t = buf.decode("latin-1").replace("\r", "")
for k in ["stage1 code Mar","calibration failed","calibration passed","Autobooting in 300","Starting kernel"]: print(k, "=", t.count(k))
if hit:
    i = t.rfind("Autobooting"); print(t[i:i+1500])
