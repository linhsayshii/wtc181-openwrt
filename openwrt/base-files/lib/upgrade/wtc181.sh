# TP-Link WTC181 V2: OpenWrt lives in the image_2 slot of the stock dual-image layout.
#
# factory_boot checks MD5(owrt_kernel partition || owrt_rootfs partition) against the
# slot's partition table (fw_table_bak, 16 bytes at 0xa0) on every boot. When the MD5 is
# wrong it boots the stock image_1 and rewrites boot_flag. So an upgrade writes kernel
# and rootfs, hashes both partitions as they now read from flash, and stores that MD5
# in the table. Between the first erase and the table write the slot is invalid: a
# power cut there makes the next boot fall back to stock.
#
# The sysupgrade image is a plain sysupgrade tar: kernel = LZMA stream of the relocate
# loader + kernel + DTB (linked at 0x81000000), root = squashfs.

WTC181_TABLE_LEN=208
# normal_boot, table, kernel, rootfs: offset and size of the image_2 slot, as in the table
WTC181_SLOT='0458000000020000046c000000020000047c00000040000004fc000000600000'

wtc181_hex() {		# file offset length
	hexdump -v -s "$2" -n "$3" -e '1/1 "%02x"' "$1"
}

wtc181_dev() {		# partition name -> read-only device
	local idx="$(find_mtd_index "$1")"
	[ -n "$idx" ] && echo "/dev/mtd${idx}ro"
}

wtc181_part_size() {
	local idx="$(find_mtd_index "$1")"
	[ -n "$idx" ] && cat "/sys/class/mtd/mtd$idx/size"
}

wtc181_table_ok() {
	local t="$(wtc181_dev fw_table_bak)"
	[ -n "$t" ] && [ "$(wtc181_hex "$t" 4 2)" = "55aa" ] &&
		[ "$(wtc181_hex "$t" 72 32)" = "$WTC181_SLOT" ]
}

# MD5 over both partitions in full, exactly what factory_boot hashes.
wtc181_flash_md5() {
	cat "$(wtc181_dev owrt_kernel)" "$(wtc181_dev owrt_rootfs)" | md5sum | cut -d' ' -f1
}

# Current table with text base/entry 0x81000000 (0x18) and a new MD5 (0xa0).
wtc181_make_table() {	# md5 outfile
	local t="$(wtc181_dev fw_table_bak)"
	{
		dd if="$t" bs=1 count=24 2>/dev/null
		printf '\x81\x00\x00\x00\x81\x00\x00\x00'
		dd if="$t" bs=1 skip=32 count=128 2>/dev/null
		printf "$(echo "$1" | sed 's/../\\x&/g')"
		dd if="$t" bs=1 skip=176 count=32 2>/dev/null
	} > "$2"
	[ "$(wc -c < "$2")" -eq "$WTC181_TABLE_LEN" ] && [ "$(wtc181_hex "$2" 160 16)" = "$1" ]
}

wtc181_check_files() {	# kernel root
	local klen="$(wc -c < "$1")" rlen="$(wc -c < "$2")"
	local kmax="$(wtc181_part_size owrt_kernel)" rmax="$(wtc181_part_size owrt_rootfs)"

	[ -n "$kmax" ] && [ -n "$rmax" ] || {
		echo "owrt_kernel/owrt_rootfs partitions not found"
		return 1
	}
	[ "$klen" -gt 0 ] && [ "$klen" -le "$kmax" ] || {
		echo "kernel is $klen bytes, the partition holds $kmax"
		return 1
	}
	[ "$rlen" -gt 0 ] && [ "$rlen" -le "$rmax" ] || {
		echo "rootfs is $rlen bytes, the partition holds $rmax"
		return 1
	}
	# LZMA lc1 lp2 pb2 with an 8 MiB dictionary, like the stock kernel
	[ "$(wtc181_hex "$1" 0 5)" = "6d00008000" ] || {
		echo "kernel is not the LZMA stream normal_boot expects"
		return 1
	}
	[ "$(wtc181_hex "$2" 0 4)" = "68737173" ] || {
		echo "rootfs is not a squashfs"
		return 1
	}
	wtc181_table_ok || {
		echo "fw_table_bak does not hold an image_2 table"
		return 1
	}
}

wtc181_extract() {	# tar -> sets WTC181_KERNEL and WTC181_ROOT
	local board_dir="$(tar tf "$1" | grep -m 1 '^sysupgrade-.*/$')"
	board_dir="${board_dir%/}"

	[ -n "$board_dir" ] || return 1
	rm -rf /tmp/wtc181-fw
	mkdir -p /tmp/wtc181-fw
	tar xf "$1" -C /tmp/wtc181-fw "$board_dir/kernel" "$board_dir/root" || return 1
	WTC181_KERNEL="/tmp/wtc181-fw/$board_dir/kernel"
	WTC181_ROOT="/tmp/wtc181-fw/$board_dir/root"
}

wtc181_check_image() {
	local ret

	wtc181_extract "$1" || {
		rm -rf /tmp/wtc181-fw
		echo "not a sysupgrade tar with kernel and root"
		return 1
	}
	wtc181_check_files "$WTC181_KERNEL" "$WTC181_ROOT"
	ret=$?
	rm -rf /tmp/wtc181-fw
	return $ret
}

wtc181_write() {	# file partition
	local dev="$(wtc181_dev "$2")" len="$(wc -c < "$1")"

	mtd erase "$2" || return 1
	mtd -n write "$1" "$2" || return 1
	[ "$(dd if="$dev" bs="$len" count=1 2>/dev/null | md5sum | cut -d' ' -f1)" = \
	  "$(md5sum "$1" | cut -d' ' -f1)" ]
}

wtc181_flash() {	# kernel root
	local md5

	wtc181_write "$1" owrt_kernel || { echo "writing owrt_kernel failed"; return 1; }
	wtc181_write "$2" owrt_rootfs || { echo "writing owrt_rootfs failed"; return 1; }
	md5="$(wtc181_flash_md5)"
	wtc181_make_table "$md5" /tmp/wtc181-fw/table || { echo "building the table failed"; return 1; }
	wtc181_write /tmp/wtc181-fw/table fw_table_bak || { echo "writing fw_table_bak failed"; return 1; }
	[ "$(wtc181_hex "$(wtc181_dev fw_table_bak)" 160 16)" = "$(wtc181_flash_md5)" ] || {
		echo "MD5 in fw_table_bak does not match the flash"
		return 1
	}
	echo "image_2 slot written, MD5 $md5"
}

# Empty rootfs_data volume. Creates the UBI device and the volume when they are missing.
wtc181_reset_overlay() {
	local idx="$(find_mtd_index ubi)"
	local ubidev vol

	[ -n "$idx" ] || return 1
	ubidev="$(nand_find_ubi ubi)"
	if [ -z "$ubidev" ]; then
		ubiattach -m "$idx" || {
			ubiformat "/dev/mtd$idx" -y && ubiattach -m "$idx"
		} || return 1
		ubidev="$(nand_find_ubi ubi)"
	fi
	vol="$(nand_find_volume "$ubidev" rootfs_data)"
	if [ -n "$vol" ]; then
		ubiupdatevol "/dev/$vol" -t
	else
		ubimkvol "/dev/$ubidev" -N rootfs_data -m
	fi
}

wtc181_do_upgrade() {
	wtc181_extract "$1" && wtc181_check_files "$WTC181_KERNEL" "$WTC181_ROOT" || {
		echo "image rejected, flash not touched"
		nand_do_upgrade_failed
	}

	wtc181_flash "$WTC181_KERNEL" "$WTC181_ROOT" || {
		echo "retrying"
		wtc181_flash "$WTC181_KERNEL" "$WTC181_ROOT" || {
			echo "image_2 slot is invalid: the next boot falls back to the stock firmware"
			nand_do_upgrade_failed
		}
	}

	CI_UBIPART=ubi
	wtc181_reset_overlay || echo "could not reset the overlay, old settings stay"
	nand_do_upgrade_success
}
