# Tools

Python 3. The UART tools need `pyserial` and use `/dev/cu.usbserial-0001` at 57600 8N1
(`PORT` at the top of each script). The e-Link tools need `pycryptodome`. The
reverse-engineering scripts need `capstone`.

## Install and boot

| Script | What it does |
|---|---|
| `wtc181_image2.py` | Builds the files for the image_2 slot and checks them against a model of both bootloaders. The bootloader copy is the reset-button build unless `--stock-normal-boot` is given. `selftest` runs the model on the stock dumps |
| `ramboot.py` | Stops `factory_boot`, unlocks its prompt and boots an image from RAM. `--check-image2` runs the bootloader's own MD5 check on the slot first. `--normal-boot` runs a `normal_boot` image from RAM instead |
| `wtc181_nbpatch.py` | Adds the reset-button recovery to the stock `normal_boot` and puts the new MD5 into a partition table. Parts and sources are in `nbpatch/` |
| `tftp_serve.py` | Read-only TFTP server for the recovery image, usable without sudo on macOS |
| `stock_dump.py` | Dumps every flash partition from the running stock firmware through the e-Link root shell |
| `wtc181_uart.py` | Single steps at the `factory_boot` prompt: start its web server, unlock, send a command. `payload` writes `unlock_payload.bin` |
| `uart_md.py` | Read RAM and NAND through the unlocked prompt (`md`, `nand read`) |
| `uart_capture.py` | Passive UART log for a number of seconds. Sends nothing |
| `owrt_console.py` | Run commands on the OpenWrt serial console |
| `patch_dtb.py` | Replace the partition table in the DTB of an existing uImage. Used once before the first rebuild; not needed any more |

## UART wiring checks

| Script | What it does |
|---|---|
| `uart_rxtest.py` | Tests both directions against the stock firmware's serial counters |
| `uart_linkwatch.py` | Watches the wiring live while the router prints a marker every second |

## Reverse engineering (`re/`)

| Script | What it does |
|---|---|
| `lib.py`, `mdis.py` | Disassemble `factory_boot` (link base 0xa0200000) with GOT and string notes |
| `nb.py`, `nb_bootflag.py` | Same for `normal_boot`; the second finds its `boot_flag` handling |
| `elfdis.py` | Disassemble functions of a stock userspace binary by symbol name (used on `/bin/dms`) |
| `a2.py`, `a3.py` | One-off searches from the unbrick work |

They read the dumps in `mtd_backup/`, which are not part of the repository.

## Early experiments

`break_catch.py`, `catch_uboot.py`, `multi2.py`, `ser.py`, `sniff.py`, `ts.py`,
`tslog.py`, `cap.sh`: attempts to interrupt the bootloaders by key and to log the UART
at different baud rates. Kept for the record; `ramboot.py` and `uart_capture.py` replace
them.
