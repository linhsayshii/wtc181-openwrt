# Recovery over UART

How the unit was unbricked on 2026-12-01, and how to get control of `factory_boot` in
general. Background is in [boot-chain.md](boot-chain.md).

## What went wrong

One byte of `normal_boot` was patched in flash (`bootdelay=0` changed to `3`, offset
0x1c2f7) to get a boot delay. `factory_boot` checks the MD5 of `normal_boot` against the
partition table on every boot, so image_1 failed. image_2 failed too, because
`normal_boot_bak` held the same patched copy. With both slots rejected the router stopped
at the locked `MT7621 #` prompt.

The rule that follows: never change `normal_boot`, the kernel partition or the rootfs
partition without updating the MD5 in the slot's table.

## Getting an unlocked prompt

Computer at 192.168.1.10/24, cable in any jack, UART at 57600 8N1.

    python3 tools/wtc181_uart.py payload      # writes unlock_payload.bin
    python3 tools/wtc181_uart.py httpd        # go 0x87fb1680: recovery web server
    curl -F "fileName=@unlock_payload.bin" http://192.168.1.1/
    python3 tools/wtc181_uart.py unlock       # Ctrl-C, go 0x82100000, version

The web server rejects the upload (RSA check) and writes nothing to flash, but the bytes
stay at 0x82000000. The stub sets the "identity verified" flag, and the prompt then
accepts `nand`, `md`, `mm`, `tftpboot` and the rest.

If the router still autoboots, it has to be stopped first: send the string `slp` during
a warm reboot. `tools/ramboot.py` does this, the unlock and a RAM boot in one run.

Rules at this prompt:

- Never send an empty line. It repeats the previous command, and the previous command
  may be a `nand write`.
- Read before you write: `nand read <flash> <mem> <len>`, then `md <mem>`.
  `tools/uart_md.py` has helpers for that.
- `nand write <flash> <mem> <len>` erases the range first.

## Restoring normal_boot

The intact `normal_boot` (MD5 in the table at +0x90) was staged in RAM and written back:

    nand write 580000 83000000 20000

The read-back MD5 matched and the stock firmware booted again. `normal_boot_bak` kept the
patched copy until the OpenWrt install replaced it.

Any file can be put into RAM through the web server: it lands at 0x82000000. Compare the
first words with `md 82000000` before using it.

## Changing boot_flag from the prompt

To make the router boot stock again when image_2 is installed but does not start:
upload the saved `boot_flag.bin` (8 bytes `55 aa 42 46 00 00 00 01`, then 0xff) through
the web server and write it:

    nand write 4000000 82000000 20000

This was not needed so far and has not been run.

## The cold-boot problem

The stop string `slp` only worked on a warm reboot. With the adapter's TX wire attached
at power-on the router did not start, and the reason is not known. So a router that
hangs silently in image_2 and can only be power-cycled has no tested way back. The
install procedure avoids the case by booting the real kernel from RAM before `boot_flag`
is changed. An untested idea for the worst case: power on with the wire unplugged, attach
it once the first messages appear, and send `slp` while `factory_boot` is still printing
its "verifying" dots.

A patched `normal_boot` that starts a TFTP recovery image when the reset button is held
covers a slot whose MD5 is fine but whose system does not start. It is installed on this
unit since 2026-12-01: [reset-button-recovery.md](reset-button-recovery.md).

## UART wiring

The jumper wires on this setup were unreliable in one direction more than once. Before
blaming the router, test both directions: `tools/uart_rxtest.py` (needs a root shell on
stock) or a passive capture with `tools/uart_capture.py`.
