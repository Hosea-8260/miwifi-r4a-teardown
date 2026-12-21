#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Carve a 16MB MiWiFi R4A full-flash image into its 10 logical partitions.

Partition offsets/sizes follow /proc/mtd on the device and are verified by
signatures: uImage magic 0x27051956 at 0x180000, squashfs "hsqs" at 0x350000.

Usage:
  python carve_mtd.py r4a_mtd0_full_16MB.bin -o parts/
"""
import argparse
import hashlib
import os
import sys

FULL_SIZE = 0x1000000
PARTS = [
    # name, offset, size, note
    ("00_bootloader_uboot.bin", 0x000000, 0x030000, "Bootloader (U-Boot)"),
    ("01_config_nvram.bin",     0x030000, 0x010000, "Config (nvram)"),
    ("02_bdata.bin",            0x040000, 0x010000, "Bdata"),
    ("03_factory.bin",          0x050000, 0x010000, "Factory"),
    ("04_crash.bin",            0x060000, 0x010000, "crash"),
    ("05_cfg_bak.bin",          0x070000, 0x010000, "cfg_bak"),
    ("06_overlay.jffs2",        0x080000, 0x100000, "overlay (jffs2)"),
    ("07_kernel.uimage",        0x180000, 0x1D0000, "kernel (uImage)"),
    ("08_rootfs.sqfs",          0x350000, 0xB30000, "rootfs (squashfs)"),
    ("09_disk.jffs2",           0xE80000, 0x180000, "disk (jffs2)"),
]


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description="Carve full-flash image into partitions")
    ap.add_argument("image", help="16MB full flash dump (e.g. r4a_mtd0_full_16MB.bin)")
    ap.add_argument("-o", "--outdir", default="parts", help="output directory")
    args = ap.parse_args()

    data = open(args.image, "rb").read()
    if len(data) != FULL_SIZE:
        print("warning: size is %d, expected %d" % (len(data), FULL_SIZE))

    os.makedirs(args.outdir, exist_ok=True)
    print("full: size=%d md5=%s" % (len(data), md5(data)))
    print(f"{'file':26} {'offset':>9} {'size':>9}  md5")
    for name, off, size, _note in PARTS:
        chunk = data[off:off + size]
        open(os.path.join(args.outdir, name), "wb").write(chunk)
        print("%-26s 0x%06X 0x%06X  %s" % (name, off, size, md5(chunk)))

    if len(data) >= 0x180004:
        ok = data[0x180000:0x180004] == bytes.fromhex("27051956")
        print("uImage magic @0x180000:", "ok" if ok else "unexpected")
    if len(data) >= 0x350004:
        ok = data[0x350000:0x350004] == b"hsqs"
        print("squashfs magic @0x350000:", "ok" if ok else "unexpected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
