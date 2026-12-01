# Built images

The binaries in this folder are not in the repository. Build them with
[../../docs/building.md](../../docs/building.md).

| Folder | Content |
|---|---|
| `build5/` | Current build and the running firmware: initramfs, kernel, rootfs and `sysupgrade.bin`. Installed with a real `sysupgrade` run on 2026-12-01 |
| `image2/` | Copy of the image_2 slot as it is in flash (build5), one file per partition, with `MANIFEST.txt`. Made by `tools/wtc181_image2.py`; `normal_boot_bak` and `fw_table_bak` were replaced by the reset-button pair from `tools/wtc181_nbpatch.py`. Use it to reinstall from a RAM boot; keep it equal to the flash |
| `build4/` | First build that was flashed. Same device tree as build5, without the upgrade script |
| `build3/` | Wrong port map (a fifth port on an unwired switch port), no LEDs, reset button on the wrong GPIO |
| `build2/` | RAM-test build with every partition read-only |
| top level | First attempts. Wrong partition offsets and a catch-all `ubi` partition over the stock firmware. Never boot or flash these |

The build3 to build5 kernels are LZMA streams of a relocate loader linked at 0x81000000,
not uImages. Unpack one before a RAM boot:

    python3 -c "import lzma,sys; open(sys.argv[2],'wb').write(lzma.decompress(open(sys.argv[1],'rb').read(), format=lzma.FORMAT_ALONE))" IN OUT
    python3 tools/ramboot.py OUT --load 0x81000000 --reboot-via-ssh
