# Hardware

TP-Link WTC181 V2, China Telecom OEM build. Stock firmware: an OpenWrt 12.09 fork with
Linux 3.10.14 (MediaTek SDK), build date 2021-06-25.

| Item | Value |
|---|---|
| SoC | MediaTek MT7621A, MIPS32 little-endian, 2 cores / 4 threads, 880 MHz |
| RAM | 128 MB |
| Flash | 128 MB SLC NAND, Spansion S34ML01G2, 2048-byte pages, 64-byte OOB, 128 KiB blocks |
| Wi-Fi | one MT7915 in DBDC mode: PCI 14c3:7915 on pcie1, its second interface 14c3:7916 on pcie0 |
| Ethernet | 4 gigabit jacks on the MT7530 switch inside the SoC |
| Console | UART at 0x1e000c00, 57600 8N1. `ttyS0` in OpenWrt, `ttyS1` in the stock kernel |

## Ethernet ports

The four jacks are switch ports 3, 2, 1, 0 from left to right, seen from the back. Switch
port 4 and the second GMAC are not wired. This was checked by moving a cable through all
jacks and reading the kernel's link messages.

The jacks carry no labels. The stock firmware finds the WAN port at run time: its
`wan_port_detect_hook.ko` module and the `dms` daemon send DHCP discover, PADI and ARP on
the ports and treat the port that answers as WAN. OpenWrt has no such mechanism. In this
port the leftmost jack (seen from the back) is `wan` and the other three are `lan1`,
`lan2`, `lan3`. Any port can be reassigned in the network configuration.

## LED and buttons

The GPIO numbers come from the stock `/bin/dms` (`gpioRequest` calls in `systemLedMain`,
`meshLedMain`, `easymeshButtonStart`, `sysResetButtonStart`). Polarity and colours were
checked on the device.

| GPIO | Function | Polarity | OpenWrt name |
|---|---|---|---|
| 3 | LED, green (stock: system LED) | active high | `green:status` |
| 4 | LED, red (stock: mesh LED) | active high | `red:status` |
| 6 | Mesh/pair button | active low | `wps` |
| 8 | Reset button | active low | `reset` |

Green and red are the two halves of one two-colour LED; both on gives amber. GPIO 3 and 4
belong to the `i2c` pin group, GPIO 6 and 8 to `uart3`, so the device tree switches both
groups to GPIO.

## MAC addresses

The base MAC is at offset 0x1c of the `factory_info` partition. The Wi-Fi calibration
data (MT7915 EEPROM, 0xe00 bytes) is at offset 0 of `art`.

| Interface | Address | Source |
|---|---|---|
| LAN (`eth0`, `br-lan`, `lan1`..`lan3`) | base | device tree |
| WAN | base + 1 | device tree; stock computes the same in `getFactoryWanMac` |
| 2.4 GHz | base + 1 | device tree, on the Wi-Fi device node |
| 5 GHz | base + 2 | `/etc/hotplug.d/ieee80211/10_fix_wifi_mac` |

The LAN ports share one address with the bridge. That is normal for DSA switch ports.
mt76 in OpenWrt 23.05 reads the MAC from the device node only, which is why the 5 GHz
address is set from a hotplug script.

## NAND layout

Offsets are from the partition table at 0x6c0000 and the stock kernel log. The gaps
between partitions are unused; the chip size the bootloader reports is 0x7f80000.

| Offset | Size | Stock name | OpenWrt label | Notes |
|---|---|---|---|---|
| 0x0000000 | 0x40000 | factory_boot | `factory_boot` | first bootloader, read-only |
| 0x0140000 | 0x20000 | factory_info | `factory_info` | MAC at 0x1c, read-only |
| 0x0260000 | 0x20000 | art | `art` | Wi-Fi calibration, read-only |
| 0x0380000 | 0x200000 | config | `config` | stock UBI, read-only |
| 0x0580000 | 0x20000 | normal_boot | `normal_boot` | second bootloader of image_1, MD5-checked |
| 0x06c0000 | 0x20000 | (table) | `fw_table` | partition table of image_1 |
| 0x07c0000 | 0x400000 | kernel | `stock_kernel` | raw LZMA stream, MD5-checked |
| 0x0fc0000 | 0x600000 | rootfs | `stock_rootfs` | squashfs, MD5-checked with the kernel |
| 0x4000000 | 0x20000 | boot_flag | `boot_flag` | selects the slot |
| 0x4580000 | 0x20000 | normal_boot_bak | `normal_boot_bak` | second bootloader of image_2 |
| 0x46c0000 | 0x20000 | (table) | `fw_table_bak` | partition table of image_2 |
| 0x47c0000 | 0x400000 | kernel_bak | `owrt_kernel` | OpenWrt kernel |
| 0x4fc0000 | 0x600000 | rootfs_bak | `owrt_rootfs` | OpenWrt squashfs |
| 0x55c0000 | 0x1440000 | (inside firmware_bak) | `ubi` | OpenWrt overlay, volume `rootfs_data` |
| 0x6a00000 | 0x1580000 | rootfs_data | `stock_rootfs_data` | stock UBI overlay, read-only |

The stock kernel also exposes `firmware` (0x6c0000, 0x2020000 long) and `firmware_bak`
(0x46c0000) as one partition each, covering table, kernel, rootfs and the erased space
behind them. The OpenWrt overlay sits in that erased space of `firmware_bak`
(0x55c0000..0x66e0000) plus the unused gap up to 0x6a00000. Both ranges read as all 0xff
before the install.
