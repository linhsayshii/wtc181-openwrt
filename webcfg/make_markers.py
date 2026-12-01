import sys, json, urllib.parse
sys.path.insert(0, sys.argv[1]); import tpcfg
f = open(sys.argv[2], "rb").read(); hdr, prod, secs, pad = tpcfg.unpack(f)
def full(n):   # backtick, $(), single-quote breakout; all only echo a marker to the serial console
    return "`echo${IFS}B%d>/dev/console`$(echo${IFS}D%d>/dev/console)';echo${IFS}Q%d>/dev/console;'" % (n, n, n)
def short(n): return "$(echo${IFS}D%d>/dev/console)" % n
enc = lambda s: urllib.parse.quote(s, safe="")
plan = [  # (section, old JSON fragment, new JSON fragment, marker id)
 ("custom_multi_ssid", '"ssid":"ChinaNet%5F9771%5F3"', '"ssid":"%s"' % enc(short(1)), 1),
 ("guest_network", '"ssid":"TPGuest%5F9771"', '"ssid":"%s"' % enc(short(2)), 2),
 ("mapd", '"name":"WTC181_9772"', '"name":"%s"' % full(3).replace('"', '\\"'), 3),
 ("custom_elink", '"elink_sdk_cfg":""', '"elink_sdk_cfg":"%s"' % full(4), 4),
 ("custom_wireless", '"wsc_vendorpin":""', '"wsc_vendorpin":"%s"' % full(5), 5),
 ("ddns", '"username":""', '"username":"%s"' % full(6), 6),
 ("protocol", '"server":"","access":"","username":""', '"server":"%s","access":"","username":"%s"' % (full(7), full(8)), 7),
 ("cloud_config", '"bind_info_sync":{"username":""', '"bind_info_sync":{"username":"%s"' % full(9), 9),
]
for sec, old, new, n in plan:
    s = tpcfg.get(secs, sec); js = s[1].decode()
    assert js.count(old) >= 1, (sec, old); js = js.replace(old, new, 1); json.loads(js); s[1] = js.encode()
    print(f"M{n:<2} {sec:18} -> {new[:90]}")
out = tpcfg.pack(hdr, prod, secs, pad); open(sys.argv[3], "wb").write(out)
h2, p2, s2, _ = tpcfg.unpack(out); print("repacked OK, sections", len(s2), "size", len(out))
