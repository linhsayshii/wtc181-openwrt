#!/usr/bin/env python3
"""Boot an OpenWrt initramfs uImage on the WTC181 from RAM. Writes nothing to flash.

  ramboot.py RAW_KERNEL [--load ADDR] [--check-image2] [--reboot-via-elink VENV_PYTHON | --reboot-via-ssh | --at-prompt]
  ramboot.py NORMAL_BOOT --normal-boot [--stage-only] [--reboot-via-ssh | --at-prompt]
  ramboot.py --go-only [--watch SECONDS]

RAW_KERNEL is the uncompressed kernel (vmlinux.bin + initramfs + appended DTB), linked
and entered at 0x80001000. With --load ADDR the file is copied to ADDR and entered there
instead. Use --load 0x81000000 for an unpacked `relocate-kernel` image: that is exactly
what normal_boot does with the kernel partition of the image_2 slot. factory_boot's `bootm` cannot be used: it reloads normal_boot
from NAND over the given address and jumps to it. So a small MIPS stub is put in front of
the kernel; `go 0x82000000` runs it. The stub copies the kernel to 0x80001000, reads
16 MB of other memory so every dirty cache line is written back, and jumps to the kernel.

--check-image2 makes factory_boot itself verify the image_2 slot before the RAM boot,
without touching boot_flag: a stub sets factory_boot's three slot variables to the
image_2 offsets and calls its MD5 check (link 0xa0212988). The check must print "ok" for
"uboot" and for "kernel and romfs". The script stops at the prompt if it does not.

--normal-boot runs a normal_boot partition image (0x20000 bytes) the way factory_boot
does: bytes from offset 0x5000 go to 0xa0800000 and are entered there. Use it to try a
patched normal_boot (tools/wtc181_nbpatch.py) before it is written to flash. With
--stage-only the script stops after the upload; `ramboot.py --go-only` then sends
`go 0x82000000` and records the UART for --watch seconds (default 100). --log NAME picks
the log file in logs/.

Steps: (optional) reboot stock Linux through the e-Link RCE, stop factory_boot autoboot
with its stop string "slp", unlock the prompt (go do_httpd -> upload stub -> go stub),
upload stub+kernel through httpd (lands at 0x82000000), then `go 0x82000000`.
Without --reboot-via-elink, power-cycle or reset the router yourself after starting this.
"""
import os
import subprocess
import sys
import time

import serial

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORT, BAUD = "/dev/cu.usbserial-0001", 57600
PROMPT = b"MT7621 #"
LOG = os.path.join(ROOT, "logs", sys.argv[sys.argv.index("--log") + 1] if "--log" in sys.argv else "openwrt_ramboot.log")


class Uart:
    def __init__(self):
        self.s = serial.Serial(PORT, BAUD, timeout=0.05)
        self.log = open(LOG, "wb")
        self.buf = b""

    def pump(self):
        c = self.s.read(4096)
        if c:
            self.buf += c
            self.log.write(c)
            self.log.flush()
        return c

    def expect(self, token, timeout, spam=None):
        """Wait for token in data received from now on. Optionally keep sending `spam`."""
        start = len(self.buf)
        end = time.time() + timeout
        while time.time() < end:
            if spam:
                self.s.write(spam)
            self.pump()
            if token in self.buf[start:]:
                return self.buf[start:].decode("latin1")
        raise SystemExit("[!] timeout waiting for %r\n...%s" % (token, self.buf[-600:].decode("latin1")))

    def cmd(self, line, token=PROMPT, timeout=10):
        self.s.write(line.encode() + b"\r")      # never send a bare CR: it repeats the last command
        return self.expect(token, timeout)


LOAD, ENTRY, STAGE, STUB_LEN = 0x80001000, 0x80001000, 0x82000000, 0x100
CHECK_ENTRY = 0x82180000
T0, T1, T2, T3, T9 = 8, 9, 10, 11, 25


def build_payload(raw, out, LOAD=LOAD, ENTRY=ENTRY):
    lui = lambda rt, v: 0x3C000000 | rt << 16 | (v & 0xFFFF)
    ori = lambda rt, rs, v: 0x34000000 | rs << 21 | rt << 16 | (v & 0xFFFF)
    addiu = lambda rt, rs, v: 0x24000000 | rs << 21 | rt << 16 | (v & 0xFFFF)
    lw = lambda rt, rs: 0x8C000000 | rs << 21 | rt << 16
    sw = lambda rt, rs: 0xAC000000 | rs << 21 | rt << 16
    bne = lambda rs, rt, off: 0x14000000 | rs << 21 | rt << 16 | (off & 0xFFFF)
    n = (len(raw) + 3) & ~3
    src = STAGE + STUB_LEN
    code = [
        lui(T0, src >> 16), ori(T0, T0, src),
        lui(T1, LOAD >> 16), ori(T1, T1, LOAD),
        lui(T2, (src + n) >> 16), ori(T2, T2, src + n),
        lw(T3, T0), addiu(T0, T0, 4), sw(T3, T1), bne(T0, T2, -4), addiu(T1, T1, 4),
        lui(T0, 0x8400), lui(T2, 0x8500),
        lw(T3, T0), addiu(T0, T0, 32), bne(T0, T2, -3), 0,
        lui(T9, ENTRY >> 16), ori(T9, T9, ENTRY),
        0x00002021, 0x00002821, 0x00003021, 0x00003821,     # move a0..a3, zero
        0x03200008, 0,                                      # jr t9 ; nop
    ]
    stub = b"".join(w.to_bytes(4, "little") for w in code).ljust(STUB_LEN, b"\0")
    open(out, "wb").write(stub + raw.ljust(n, b"\0"))
    return out


def build_nb_payload(nb, out):
    """Stub for --normal-boot: copy 0x20000 bytes, starting at offset 0x5000 of the partition
    image, to 0xa0800000 (uncached, like factory_boot's NAND read) and jump there. What
    factory_boot reads past the end of the partition is erased flash, so 0xff here."""
    lui = lambda rt, v: 0x3C000000 | rt << 16 | (v & 0xFFFF)
    ori = lambda rt, rs, v: 0x34000000 | rs << 21 | rt << 16 | (v & 0xFFFF)
    addiu = lambda rt, rs, v: 0x24000000 | rs << 21 | rt << 16 | (v & 0xFFFF)
    lw = lambda rt, rs: 0x8C000000 | rs << 21 | rt << 16
    sw = lambda rt, rs: 0xAC000000 | rs << 21 | rt << 16
    bne = lambda rs, rt, off: 0x14000000 | rs << 21 | rt << 16 | (off & 0xFFFF)
    assert len(nb) == 0x20000 and nb[:4] == b"\x27\x05\x19\x56"
    data = nb[0x5000:] + b"\xff" * 0x5000
    src = STAGE + STUB_LEN
    code = [
        lui(T0, src >> 16), ori(T0, T0, src),
        lui(T1, 0xA080),
        lui(T2, (src + len(data)) >> 16), ori(T2, T2, src + len(data)),
        lw(T3, T0), addiu(T0, T0, 4), sw(T3, T1), bne(T0, T2, -4), addiu(T1, T1, 4),
        lui(T9, 0xA080),
        0x00002021, 0x00002821, 0x00003021, 0x00003821,     # move a0..a3, zero
        0x03200008, 0,                                      # jr t9 ; nop
    ]
    stub = b"".join(w.to_bytes(4, "little") for w in code).ljust(STUB_LEN, b"\0")
    open(out, "wb").write(stub + data)
    return out


def go_and_watch(u, seconds):
    u.s.write(b"go 0x82000000\r")
    end = time.time() + seconds
    while time.time() < end:
        u.pump()
    text = u.buf.decode("latin1")
    i = text.rfind("go 0x82000000")
    print(text[i:i + 6000])
    if len(text) - i > 6000:
        print("\n.....TAIL.....\n" + text[-1500:])


def build_check_stub(out):
    """Stub for --check-image2: slot variables at runtime 0x87fc6d60 (kernel, table,
    normal_boot offsets, link 0xa022ed60..68), then a tail call into the check function at
    runtime 0x87faa988. Repeated to 2 MB like the unlock payload. It must be entered at an
    address that was never executed before (CHECK_ENTRY): 0x82100000 still has the unlock
    stub in the instruction cache, and `go` there silently runs the old code."""
    lui = lambda rt, v: 0x3C000000 | rt << 16 | (v & 0xFFFF)
    ori = lambda rt, rs, v: 0x34000000 | rs << 21 | rt << 16 | (v & 0xFFFF)
    sw = lambda rt, rs, off: 0xAC000000 | rs << 21 | rt << 16 | off
    code = [
        lui(T0, 0x87FC), ori(T0, T0, 0x6D60),
        lui(T1, 0x047C), sw(T1, T0, 0),             # kernel      0x47c0000
        lui(T1, 0x046C), sw(T1, T0, 4),             # table       0x46c0000
        lui(T1, 0x0458), sw(T1, T0, 8),             # normal_boot 0x4580000
        lui(T9, 0x87FA), ori(T9, T9, 0xA988),
        0x03200008, 0,                              # jr t9 ; nop  (returns to do_go)
    ]
    unit = b"".join(w.to_bytes(4, "little") for w in code).ljust(64, b"\0")
    open(out, "wb").write(unit * (0x200000 // len(unit)))
    return out


def wired_interface():
    """Name of the interface that holds 192.168.1.10. Uploads are bound to it: right after
    a reboot the link is down for a moment, and the system would route 192.168.1.1 through
    another network instead."""
    out = subprocess.run(["ifconfig"], capture_output=True, text=True).stdout
    name = None
    for line in out.splitlines():
        if line and not line[0].isspace():
            name = line.split(":")[0]
        elif "inet 192.168.1.10 " in line:
            return name
    raise SystemExit("[!] no interface has 192.168.1.10")


def curl(path, tries=40):
    """Upload a file to factory_boot's web server. True when the whole file went out."""
    size, iface = os.path.getsize(path), wired_interface()
    for n in range(tries):
        r = subprocess.run(["curl", "-sS", "--interface", iface, "--connect-timeout", "3", "--max-time", "180",
                            "-o", "/dev/null", "-w", "%{http_code} %{size_upload}",
                            "-F", "fileName=@" + path, "http://192.168.1.1/"], capture_output=True, text=True)
        sent = r.stdout.split()[-1] if r.stdout.split() else "0"
        if sent.isdigit() and int(sent) >= size:
            print("    curl: %s (try %d, via %s)" % (r.stdout.strip(), n + 1, iface), flush=True)
            return True
        time.sleep(1)
    print("    curl: upload failed: %s %s" % (r.stdout.strip(), r.stderr.strip()), flush=True)
    return False


def stop_and_unlock(u):
    print("[*] sending stop string until the factory_boot prompt shows up...", flush=True)
    u.expect(PROMPT, 900, spam=b"slp")
    time.sleep(0.5)
    u.s.write(b"\x03")                             # drop the leftover 'slp' characters
    u.expect(PROMPT, 5)
    print("[+] at factory_boot prompt", flush=True)

    u.cmd("go 0x87fb1680", b"start infinite loop", 40)
    time.sleep(1)
    sent = curl(os.path.join(HERE, "unlock_payload.bin"))
    time.sleep(2)
    u.s.write(b"\x03")
    u.expect(PROMPT, 15)
    if not sent:                                   # nothing to jump to: `go` would run stale RAM
        raise SystemExit("[!] unlock stub not uploaded; router left at the locked prompt (send `reset`)")
    u.cmd("go 0x82100000", b"Application terminated", 10)
    if "blocked" in u.cmd("version"):
        raise SystemExit("[!] unlock failed")
    print("[+] prompt unlocked", flush=True)


def main():
    watch = int(sys.argv[sys.argv.index("--watch") + 1]) if "--watch" in sys.argv else 100
    if "--go-only" in sys.argv:                # payload already staged by --stage-only
        return go_and_watch(Uart(), watch)
    if "--normal-boot" in sys.argv:
        image = build_nb_payload(open(sys.argv[1], "rb").read(), os.path.join(ROOT, "openwrt", "work", "ramboot-nb-payload.bin"))
        print("[*] payload: normal_boot image, entered at 0xa0800000", flush=True)
        return stage_and_go(image, watch)
    load = int(sys.argv[sys.argv.index("--load") + 1], 16) if "--load" in sys.argv else LOAD
    raw = open(sys.argv[1], "rb").read()
    if not (load + len(raw) <= STAGE or load >= STAGE + STUB_LEN + len(raw)):
        raise SystemExit("[!] load range overlaps the staging buffer at 0x%x" % STAGE)
    image = build_payload(raw, os.path.join(ROOT, "openwrt", "work", "ramboot-payload.bin"), load, load)
    print("[*] payload: %d bytes, copied to 0x%x and entered there" % (len(raw), load), flush=True)
    if "--build-only" in sys.argv:
        return
    stage_and_go(image, watch)


def stage_and_go(image, watch):
    u = Uart()
    at_prompt = "--at-prompt" in sys.argv      # router already sits at the unlocked factory_boot prompt
    if "--reboot-via-elink" in sys.argv:
        vpy = sys.argv[sys.argv.index("--reboot-via-elink") + 1]
        gwlog = os.path.join(ROOT, "logs", "gateway_reboot.log")
        gw = subprocess.Popen([vpy, "-u", os.path.join(ROOT, "exploit", "elink_gateway.py"), "-l", "0.0.0.0",
                               "--url", "http://127.0.0.1/a;reboot;#"], stdout=open(gwlog, "w"), stderr=subprocess.STDOUT)
        print("[*] waiting for the router to dial the fake gateway...", flush=True)
        end = time.time() + 240
        while time.time() < end and "[>] ubus_call" not in open(gwlog).read():
            u.pump()
            time.sleep(0.2)
        time.sleep(1.5)
        gw.terminate()
        if "[>] ubus_call" not in open(gwlog).read():
            raise SystemExit("[!] router did not connect; reboot it by hand and rerun without the flag")
        print("[+] reboot command sent", flush=True)
    if "--reboot-via-ssh" in sys.argv:        # router currently runs OpenWrt (initramfs) at 192.168.1.1
        subprocess.run(["ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes",
                        "-o", "ConnectTimeout=8", "-o", "LogLevel=ERROR", "root@192.168.1.1", "reboot"], timeout=30)
        print("[+] reboot sent over ssh", flush=True)
    if at_prompt:
        if "blocked" in u.cmd("version"):
            raise SystemExit("[!] prompt is not unlocked")
        print("[+] at the unlocked factory_boot prompt", flush=True)
    else:
        stop_and_unlock(u)

    if "--check-image2" in sys.argv:
        stub = build_check_stub(os.path.join(ROOT, "openwrt", "work", "check-image2-stub.bin"))
        u.cmd("httpd", b"start infinite loop", 40)
        time.sleep(1)
        sent = curl(stub)
        time.sleep(2)
        u.s.write(b"\x03")
        u.expect(PROMPT, 15)
        if not sent:
            raise SystemExit("[!] check stub not uploaded; stopped at the prompt")
        mark = len(u.buf)
        u.cmd("go 0x%x" % CHECK_ENTRY, b"Application terminated, rc = ", 180)
        end = time.time() + 1.5
        while time.time() < end:
            u.pump()
        out = u.buf[mark:].decode("latin1")
        print("---- factory_boot check of image_2 ----\n" + out.strip() + "\n----", flush=True)
        if "uboot partition" not in out or out.count("ok") < 2 or "failed" in out or "rc = 0x0" not in out:
            raise SystemExit("[!] factory_boot rejects the image_2 slot; stopped at the prompt")
        print("[+] factory_boot accepts the image_2 slot", flush=True)

    u.cmd("httpd", b"start infinite loop", 40)
    time.sleep(1)
    sent = curl(image)
    time.sleep(6)
    u.s.write(b"\x03")
    u.expect(PROMPT, 20)
    head = u.cmd("md 82000000 4")
    want = open(image, "rb").read(16)
    words = " ".join("%08x" % int.from_bytes(want[i:i + 4], "little") for i in range(0, 16, 4))
    if not sent or words not in head.lower():
        raise SystemExit("[!] image header in RAM does not match the file:\n" + head)
    if "--stage-only" in sys.argv:
        print("[+] image staged at 0x82000000; run `ramboot.py --go-only` to start it", flush=True)
        return
    print("[+] image staged at 0x82000000, booting", flush=True)
    go_and_watch(u, watch)


if __name__ == "__main__":
    main()
