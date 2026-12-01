import serial, sys, time, re, bisect
port, secs, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
s = serial.Serial(port, 115200, timeout=0.2)
buf = bytearray(); t0 = time.time(); offs = []; times = []
while time.time() - t0 < secs:
    d = s.read(4096)
    if d:
        offs.append(len(buf)); times.append(time.time()-t0); buf += d
open(out, "wb").write(buf)
def tat(o):
    i = bisect.bisect_right(offs, o) - 1
    return times[max(i,0)] if times else 0
# gaps > 2s
gaps = [(round(times[i-1],1), round(times[i],1)) for i in range(1,len(times)) if times[i]-times[i-1] > 2]
print("bytes", len(buf), "gaps(>2s):", gaps)
txt = buf.decode("latin-1")
boots = [m.start() for m in re.finditer(r"stage1 code \w{3} ", txt)]
print("boots", len(boots))
for i, st in enumerate(boots):
    end = boots[i+1] if i+1 < len(boots) else len(txt)
    seg = txt[st:end]
    xt = re.findall(r"XTAL-\d+Mhz", seg); cal = re.findall(r"calibration (passed|failed)", seg)
    print(f"--- boot {i+1} start t={tat(st):.1f}s end t={tat(end-1):.1f}s xtal={xt} cal={cal}")
    j = seg.find("stage1 code done")
    if j >= 0:
        tail = seg[j:]
        print("   after stage1 done:", repr(tail[:600]))
