#!/bin/zsh
# usage: cap.sh SECONDS OUTBASE   (raw -> OUTBASE.raw, timestamped lines -> OUTBASE.log)
S="${0:h}"; secs=$1; base=$2
exec 3</dev/cu.usbserial-0001
stty -f /dev/cu.usbserial-0001 57600 cs8 -cstopb -parenb raw clocal -echo
cat <&3 | tee "$base.raw" | python3 -u "$S/ts.py" "$base.log" &
sleep $secs
pkill -f "cat" -P $$ 2>/dev/null; kill %1 2>/dev/null
exec 3<&-
sz=$(wc -c < "$base.raw"); echo "raw bytes: $sz in ${secs}s (max at 57600 ~ $((secs*5760)))"
