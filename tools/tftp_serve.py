#!/usr/bin/env python3
"""Tiny read-only TFTP server for the reset-button recovery of the patched normal_boot.

  tftp_serve.py FILE [--name wtc181-recovery.bin] [--bind ADDR] [--server-ip 192.168.1.10] [--broadcast] [--once]

Serves FILE under the given name (default: the name the bootloader asks for) on UDP 69.
The bootloader asks 192.168.1.10 and uses 512-byte blocks. --once exits after the first
complete transfer. It listens on all addresses by default: macOS lets an unprivileged
process bind port 69 only that way. On Linux run it with sudo.

Replies are sent from --server-ip. On macOS they are also tied to the interface that
holds this address. If the system has no route to the router on that interface (seen on
macOS when 192.168.1.10 is only an alias and the router, sitting in its bootloader, runs
no DHCP server), the data blocks go out as broadcasts instead. U-Boot accepts them. A
static 192.168.1.10/24 on the wired interface avoids the case.
"""
import os
import socket
import struct
import sys
import time


def reply_socket(server_ip):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(1.0)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    if sys.platform == "darwin":
        import subprocess
        name = None
        for line in subprocess.run(["ifconfig"], capture_output=True, text=True).stdout.splitlines():
            if line and not line[0].isspace():
                name = line.split(":")[0]
            elif "inet %s " % server_ip in line:
                s.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(name))      # IP_BOUND_IF
                break
    try:
        s.bind((server_ip, 0))
    except OSError:
        pass                                           # address not configured here: let the system pick
    return s


def main():
    a = sys.argv[1:]
    if not a or a[0].startswith("-"):
        raise SystemExit(__doc__)
    opt = lambda k, d: a[a.index(k) + 1] if k in a else d
    data = open(a[0], "rb").read()
    name, bind, server_ip = opt("--name", "wtc181-recovery.bin"), opt("--bind", ""), opt("--server-ip", "192.168.1.10")
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind, 69))
    print("[*] serving %s (%d bytes) as %s on %s:69" % (a[0], len(data), name, bind or "0.0.0.0"), flush=True)
    while True:
        pkt, peer = srv.recvfrom(2048)
        if len(pkt) < 4 or struct.unpack(">H", pkt[:2])[0] != 1:
            continue
        want = pkt[2:].split(b"\0")[0].decode("latin1")
        print("[>] %s asks for %r" % (peer[0], want), flush=True)
        s = reply_socket(server_ip)
        if os.path.basename(want) != name:
            s.sendto(struct.pack(">HH", 5, 1) + b"File not found\0", peer)
            continue
        blocks = len(data) // 512 + 1                  # the last block is shorter than 512, maybe empty
        bcast = ("255.255.255.255", peer[1])
        n, start, ok, dest = 1, time.time(), True, bcast if "--broadcast" in a else peer
        while n <= blocks and ok:
            out = struct.pack(">HH", 3, n & 0xFFFF) + data[(n - 1) * 512:n * 512]
            ok = False
            for attempt in range(40):
                try:
                    s.sendto(out, dest)
                except OSError as e:               # no route yet (link just came up) or no ARP answer
                    if dest == peer:
                        print("    %s; sending the blocks as broadcasts" % e.strerror, flush=True)
                        dest = bcast
                    else:
                        time.sleep(0.5)
                    continue
                end = time.time() + 1.0
                while not ok and time.time() < end:    # wait for this block's ACK, skip stale ones
                    try:
                        ack, frm = s.recvfrom(2048)
                    except socket.timeout:
                        break
                    ok = frm == peer and len(ack) >= 4 and struct.unpack(">HH", ack[:4]) == (4, n & 0xFFFF)
                if ok:
                    break
                if dest == peer and n == 1:        # the first block got no answer: try broadcasts
                    print("    no ACK; sending the blocks as broadcasts", flush=True)
                    dest = bcast
            n += 1
        s.close()
        print("[%s] %s after %.1f s%s" % ("+" if ok else "!", "sent" if ok else "gave up at block %d" % (n - 1),
                                        time.time() - start, " (broadcast)" if dest == bcast else ""), flush=True)
        if ok and "--once" in a:
            return


if __name__ == "__main__":
    main()
