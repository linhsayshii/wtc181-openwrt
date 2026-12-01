#!/bin/bash
# Dò subnet 192.168.N.0/24 (N = 1..250) bằng cách gán IP alias lần lượt
# lên card mạng rồi ping gateway 192.168.N.1. Ping được thì dừng, giữ IP đó.
#
# Dùng: sudo ./scan_subnet.sh <interface> [start] [end]
#   vd: sudo ./scan_subnet.sh en5
#       sudo ./scan_subnet.sh en5 1 250
# Xem tên interface: networksetup -listallhardwareports

IF="$1"
START="${2:-1}"
END="${3:-250}"
HOST_OCTET=200   # IP của máy mình trong mỗi subnet: 192.168.N.200

if [ -z "$IF" ]; then
  echo "Thiếu interface. Chạy: networksetup -listallhardwareports" >&2
  echo "Dùng: sudo $0 <interface> [start] [end]" >&2
  exit 1
fi
if [ "$(id -u)" -ne 0 ]; then
  echo "Cần sudo." >&2
  exit 1
fi
if ! ifconfig "$IF" >/dev/null 2>&1; then
  echo "Không có interface $IF" >&2
  exit 1
fi

CUR=""
cleanup() { [ -n "$CUR" ] && ifconfig "$IF" -alias "$CUR" 2>/dev/null; }
trap 'cleanup; echo; echo "Dừng."; exit 130' INT TERM

for n in $(seq "$START" "$END"); do
  MYIP="192.168.$n.$HOST_OCTET"
  GW="192.168.$n.1"
  printf "[%3d/%d] %s -> ping %s ... " "$n" "$END" "$MYIP" "$GW"

  ifconfig "$IF" alias "$MYIP" netmask 255.255.255.0 || { echo "lỗi gán IP"; continue; }
  CUR="$MYIP"

  # -S: nguồn từ IP vừa gán, -b: ép qua interface, -c2 -t2: 2 gói, timeout 2s
  if ping -S "$MYIP" -b "$IF" -c 2 -t 2 "$GW" >/dev/null 2>&1; then
    echo "OK"
    echo
    echo "Tìm thấy: subnet 192.168.$n.0/24, gateway $GW"
    echo "Máy mình đang giữ IP $MYIP trên $IF"
    CUR=""   # giữ lại IP, không dọn
    exit 0
  fi

  echo "không"
  cleanup
  CUR=""
done

echo
echo "Không thấy gateway .1 trong 192.168.$START.x - 192.168.$END.x"
exit 1
