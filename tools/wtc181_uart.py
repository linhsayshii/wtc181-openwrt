#!/usr/bin/env python3
"""WTC181 V2 factory_boot recovery over UART (57600 8N1).

Addresses come from reverse engineering factory_boot (U-Boot 1.1.3, Jun 25 2021 12:22:55),
link base 0xa0200000, relocated to 0x87f98000 (runtime = link - 0xa0200000 + 0x87f98000).

  httpd   : `go 0x87fb1680` = do_httpd entry. Starts the recovery web server at
            192.168.1.1 without passing the locked-prompt allowlist.
  unlock  : Ctrl-C out of httpd, then `go 0x82100000` runs the uploaded stub, which
            sets the "identity verified" flag (0x87fe43c0 = 1). The prompt then
            accepts every command (nand, tftpboot, md, mm, setenv, ...).
  payload : writes unlock_payload.bin (2 MB of repeated 32-byte stubs).
  cmd ... : send one command line and print the reply.

Order: payload -> httpd -> upload with curl -> unlock.
Upload:  curl -F "fileName=@unlock_payload.bin" http://192.168.1.1/
The RSA firmware check rejects the file; the bytes stay in RAM at 0x82000000.
"""
import struct
import sys
import time

PORT = "/dev/cu.usbserial-0001"
BAUD = 57600
PROMPT = b"MT7621 #"
DO_HTTPD = 0x87FB1680
STUB_GO = 0x82100000
FLAG_ADDR = 0x87FE43C0

STUB = struct.pack(
    "<8I",
    0x3C080000 | (FLAG_ADDR >> 16),      # lui  t0, hi(FLAG)
    0x35080000 | (FLAG_ADDR & 0xFFFF),   # ori  t0, t0, lo(FLAG)
    0x24090001,                          # li   t1, 1
    0xAD090000,                          # sw   t1, 0(t0)
    0x00001021,                          # move v0, zero
    0x03E00008,                          # jr   ra
    0x00000000,                          # nop (delay slot)
    0x00000000,                          # nop
)


def open_port():
    import serial
    return serial.Serial(PORT, BAUD, timeout=0.2)


def read_for(ser, seconds, stop=None):
    end = time.time() + seconds
    buf = b""
    while time.time() < end:
        chunk = ser.read(4096)
        if chunk:
            buf += chunk
            sys.stdout.write(chunk.decode("latin1"))
            sys.stdout.flush()
            if stop and stop in buf:
                break
    return buf


def at_prompt(ser):
    # Never send a bare CR: this U-Boot repeats the previous command on an empty line.
    ser.reset_input_buffer()
    ser.write(b"version\r")
    return PROMPT in read_for(ser, 2.5, PROMPT)


def send(ser, line, seconds, stop=None):
    ser.write(line.encode() + b"\r")
    return read_for(ser, seconds, stop)


def cmd_httpd():
    ser = open_port()
    if not at_prompt(ser):
        sys.exit("\n[!] No 'MT7621 #' prompt. Power the router, wait for the prompt, retry.")
    out = send(ser, "go 0x%08x" % DO_HTTPD, 25, b"HTTP server is ready")
    ser.close()
    if b"HTTP server is" in out:
        print("\n[+] httpd is running. Upload now with curl.")
    else:
        print("\n[!] httpd banner not seen. Do not send more commands; check the log above.")


def cmd_unlock():
    ser = open_port()
    ser.write(b"\x03")
    out = read_for(ser, 4, PROMPT)
    if PROMPT not in out and not at_prompt(ser):
        sys.exit("\n[!] Did not get back to the prompt after Ctrl-C.")
    out = send(ser, "go 0x%08x" % STUB_GO, 5, b"Application terminated")
    if b"Application terminated" not in out:
        sys.exit("\n[!] Stub did not return. Power cycle and start over.")
    out = send(ser, "version", 3, PROMPT)
    ser.close()
    print("\n[+] Unlocked." if b"is blocked" not in out else "\n[!] Still locked.")


def cmd_payload():
    data = STUB * (2 * 1024 * 1024 // len(STUB))
    with open("unlock_payload.bin", "wb") as f:
        f.write(data)
    print("wrote unlock_payload.bin (%d bytes)" % len(data))


def cmd_cmd(args):
    ser = open_port()
    send(ser, " ".join(args), 5, PROMPT)
    ser.close()


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    {"httpd": cmd_httpd, "unlock": cmd_unlock, "payload": cmd_payload}.get(
        a[0], lambda: cmd_cmd(a[1:] if a[0] == "cmd" else a)
    )()
