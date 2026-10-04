#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause
# Copyright (c) 2026 Mohamed Amine Hamidi Touati
# Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
"""
Adds an SPDX license header to the project's own source files (idempotent).

  python3 tools/add_license_headers.py          # show what would change
  python3 tools/add_license_headers.py --apply  # write the headers

Third-party code (third_party/, android_app/.../cpp/third_party/) is never touched.
Files under firmware/ and tools/fx2_i2c_test_fw/ get GPL-3.0-or-later (derived from
max2771_fx2lp by J.-M. Friedt, GPL-3.0, and fx2lib, LGPL-2.1); the rest gets BSD-2-Clause.
"""
import argparse
import os
import subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AUTHOR = "Mohamed Amine Hamidi Touati"
YEAR = "2026"
REPO = "https://github.com/amineHamidi27/gnss_receiver_max2771_2ch"

GPL_DIRS = ("firmware/", "tools/fx2_i2c_test_fw/")
SKIP = ("third_party/", "android_app/pocketsdr-android/app/src/main/cpp/third_party/")

BSD = [f"SPDX-License-Identifier: BSD-2-Clause",
       f"Copyright (c) {YEAR} {AUTHOR}",
       f"Part of gnss_receiver_max2771 - {REPO}"]
GPL = [f"SPDX-License-Identifier: GPL-3.0-or-later",
       f"Copyright (c) {YEAR} {AUTHOR}",
       f"Part of gnss_receiver_max2771 - {REPO}",
       "Based on max2771_fx2lp by Jean-Michel Friedt (GPL-3.0), https://github.com/jmfriedt/max2771_fx2lp,",
       "the Pocket SDR front-end protocol by Tomoji Takasu, https://github.com/tomojitakasu/PocketSDR,",
       "and fx2lib (LGPL-2.1), https://github.com/djmuhlestein/fx2lib"]
APP = BSD + ["Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR"]


def style(path):
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1]
    if ext in (".c", ".h"):
        return "block"
    if ext in (".kt", ".kts", ".v"):
        return "//"
    if ext == ".a51":
        return ";"
    if ext == ".m":
        return "%"
    if ext in (".py", ".sh") or name in ("Makefile", "CMakeLists.txt"):
        return "#"
    return None


def header_lines(path):
    rel = os.path.relpath(path, ROOT)
    if rel.startswith(GPL_DIRS):
        return GPL
    if rel.startswith("android_app/"):
        return APP
    return BSD


def render(lines, st):
    if st == "block":
        return "/*\n" + "".join(f" * {l}\n" for l in lines) + " */\n"
    return "".join(f"{st} {l}\n" for l in lines)


def candidates():
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    for rel in out:
        if not rel or rel.startswith(SKIP) or "/build/" in rel:
            continue
        p = os.path.join(ROOT, rel)
        if os.path.isfile(p) and style(p):
            yield p


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    n = 0
    for p in candidates():
        text = open(p, encoding="utf-8", errors="surrogateescape").read()
        if "SPDX-License-Identifier" in text[:2000]:
            continue
        st = style(p)
        hdr = render(header_lines(p), st)
        lines = text.split("\n")
        keep = 0                                # shebang / encoding line must stay first
        while keep < len(lines) and keep < 2 and (lines[keep].startswith("#!") or "coding" in lines[keep][:30]
                                                  and lines[keep].startswith("#")):
            keep += 1
        head = "\n".join(lines[:keep]) + ("\n" if keep else "")
        new = head + hdr + ("\n" if st == "block" or st == "//" else "") + "\n".join(lines[keep:])
        rel = os.path.relpath(p, ROOT)
        lic = header_lines(p)[0].split(": ")[1]
        print(f"{'ajouté ' if a.apply else 'à faire'}  {lic:18s} {rel}")
        if a.apply:
            open(p, "w", encoding="utf-8", errors="surrogateescape").write(new)
        n += 1
    print(f"\n{n} fichiers {'modifiés' if a.apply else 'à modifier'}")


if __name__ == "__main__":
    main()
