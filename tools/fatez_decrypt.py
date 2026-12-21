#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recover plaintext strings from Xiaomi "Fate/Z" Lua containers.

Observed format (MiWiFi R4A, firmware 2.28.38):
  offset 0..7    magic  1b 46 61 74 65 2f 5a 1b  ("\x1bFate/Z\x1b")
  offset 8..15   header 51 00 01 04 04 04 08 04  (same on all 167 files)
  offset 16..    protos / constant areas

String constant layout:
  byte  0x07          constant type (string)
  u32le L             field length, including the trailing NUL
  byte[L]             XOR-encrypted data

  key       = (0x44 + 13 * (L - 1)) & 0xFF
  plain[i]  = cipher[i] ^ key

A full proto-layout parser is intentionally not used: assuming the same
proto layout only parsed 14 of 167 files; scanning constant areas is robust.

Usage:
  python fatez_decrypt.py <lua_root> [-o OUTDIR]
"""
import argparse
import collections
import os
import struct
import sys

MAGIC = bytes.fromhex("1b466174652f5a1b")  # \x1bFate/Z\x1b
PRINTABLE = set(range(0x20, 0x7F)) | {0x09, 0x0A, 0x0D}
VERSION_CONST = 7  # constant type: string


def key_for(length: int) -> int:
    return (0x44 + 13 * (length - 1)) & 0xFF


def scan_file(data: bytes):
    """Yield plaintext strings found in the constant areas of one container."""
    out = []
    for off in range(16, len(data) - 6):
        if data[off] != VERSION_CONST:
            continue
        length = struct.unpack_from("<I", data, off + 1)[0]
        if not (1 <= length <= 4096) or off + 5 + length > len(data):
            continue
        cipher = data[off + 5:off + 5 + length]
        if 0 in cipher:
            continue
        k = key_for(length)
        plain = bytes(b ^ k for b in cipher)
        if plain[-1] != 0:
            continue
        body = plain[:-1]
        if not all(b in PRINTABLE for b in body):
            continue
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            text = body.decode("latin-1")
        out.append(text)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Decrypt strings from Fate/Z Lua containers")
    ap.add_argument("root", help="directory containing .lua files (e.g. rootfs/usr/lib/lua)")
    ap.add_argument("-o", "--outdir", default="fatez_out", help="output directory")
    args = ap.parse_args()

    per_file = collections.OrderedDict()
    total_files = 0
    fatez_files = 0
    total_occurrences = 0
    uniq = set()

    for dirpath, _, files in os.walk(args.root):
        for name in sorted(files):
            if not name.endswith(".lua"):
                continue
            path = os.path.join(dirpath, name)
            data = open(path, "rb").read()
            total_files += 1
            if not data.startswith(MAGIC):
                continue
            fatez_files += 1
            got = scan_file(data)
            if got:
                rel = os.path.relpath(path, args.root)
                per_file[rel] = got
                total_occurrences += len(got)
                uniq.update(got)

    os.makedirs(args.outdir, exist_ok=True)
    with open(os.path.join(args.outdir, "strings.txt"), "w", encoding="utf-8") as f:
        for s in sorted(uniq):
            f.write(s + "\n")
    with open(os.path.join(args.outdir, "strings_by_file.txt"), "w", encoding="utf-8") as f:
        for rel, got in per_file.items():
            f.write("### %s\n" % rel)
            for s in got:
                f.write("    " + s + "\n")

    print("lua_files=%d fatez_header=%d files_with_strings=%d"
          % (total_files, fatez_files, len(per_file)))
    print("string_occurrences=%d unique_strings=%d"
          % (total_occurrences, len(uniq)))
    print("output=%s" % os.path.abspath(args.outdir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
