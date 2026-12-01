# TP-Link WTC181 config.bin pack/unpack. Format (reverse-engineered from this unit):
# outer: [0:16] md5(KEY + f[0x10:]) | header ... | [0xe0] "SDMP-CONFIG" | [0xf0] u32be payload_len | [0xf4] DES-ECB payload
# header u32be @0x54 = len(file) - 0xe0
# inner (plaintext): [0:16] md5(p[0x54:0x54+dlen]) | [0x10:0x50] product | u16 count @0x50 | u16 dlen @0x52 | sections | zero pad to 8
# section: name[32] | u16be len | json
import hashlib, json, sys
from Crypto.Cipher import DES
DESKEY = bytes.fromhex("478DA50BF9E3D2CF"); MD5KEY = bytes.fromhex("cc9628ee8dfb21bb3def6cb59f774c7c")
def unpack(f):
    n = int.from_bytes(f[0xf0:0xf4], "big")
    p = DES.new(DESKEY, DES.MODE_ECB).decrypt(f[0xf4:0xf4+n])
    dlen = int.from_bytes(p[0x52:0x54], "big"); o = 0x54; secs = []
    assert p[:16] == hashlib.md5(p[0x54:0x54+dlen]).digest(), "inner md5 mismatch"
    while o < 0x54 + dlen:
        nm = p[o:o+32]; L = int.from_bytes(p[o+32:o+34], "big"); secs.append([nm, p[o+34:o+34+L]]); o += 34 + L
    return f[:0xf4], p[0x10:0x50], secs, p[0x54+dlen:]
def pack(hdr, product, secs, origpad=None):
    body = b"".join(nm + len(js).to_bytes(2, "big") + js for nm, js in secs)
    inner = product + len(secs).to_bytes(2, "big") + len(body).to_bytes(2, "big") + body
    p = hashlib.md5(body).digest() + inner
    p += b"\0" * (4 if origpad is None else len(origpad))
    while len(p) % 8: p += b"\0"
    enc = DES.new(DESKEY, DES.MODE_ECB).encrypt(p)
    h = bytearray(hdr); h[0xf0:0xf4] = len(enc).to_bytes(4, "big")
    f = bytearray(bytes(h) + enc); f[0x54:0x58] = (len(f) - 0xe0).to_bytes(4, "big")
    f[0:16] = hashlib.md5(MD5KEY + bytes(f[0x10:])).digest()
    return bytes(f)
def get(secs, name):
    for s in secs:
        if s[0].split(b"\0")[0] == name.encode(): return s
    raise KeyError(name)
if __name__ == "__main__":
    f = open(sys.argv[1], "rb").read(); hdr, prod, secs, pad = unpack(f)
    print("round-trip identical:", pack(hdr, prod, secs, pad) == f)
