#!/usr/bin/python
# Python 2.5 / 2.6 / 2.7 compatible. Read-only integrity and header check.
import hashlib
import os
import struct
import sys

def fail(msg):
    sys.stderr.write("Payload verification failed: " + msg + "\n")
    sys.exit(1)

def digest(path):
    h = hashlib.sha256()
    f = open(path, "rb")
    try:
        while True:
            block = f.read(1024 * 1024)
            if not block:
                break
            h.update(block)
    finally:
        f.close()
    return h.hexdigest()

def check_fat(path, profile):
    f = open(path, "rb")
    try:
        h = f.read(48)
        if len(h) != 48 or struct.unpack(">II", h[:8]) != (0xcafebabe, 2):
            fail("not a two-slice universal renderer: " + path)
        slices = {}
        ranges = []
        total = os.path.getsize(path)
        for i in range(2):
            cpu, sub, off, size, align = struct.unpack(">IIIII", h[8+20*i:28+20*i])
            if cpu in slices or cpu not in (18, 0x01000012) or off < 48 or off+size > total or size < 32 or align > 30 or off % (1 << align):
                fail("invalid fat slice: " + path)
            if any(off < end and off+size > start for start, end in ranges):
                fail("overlapping fat slices: " + path)
            ranges.append((off, off+size))
            f.seek(off)
            magic, inner_cpu, inner_sub, kind = struct.unpack(">IIII", f.read(16))
            if magic != (0xfeedface if cpu == 18 else 0xfeedfacf) or inner_cpu != cpu or inner_sub != sub or kind not in (6,8):
                fail("slice/header mismatch: " + path)
            slices[cpu] = sub & 0x00ffffff
        if slices.get(18) not in ((0, 10, 11) if profile == "G4" else (100,)) or 0x01000012 not in slices:
            fail("wrong CPU profile: " + path)
    finally:
        f.close()

def main():
    if len(sys.argv) != 3 or sys.argv[2] not in ("G4", "G5"):
        fail("expected directory and G4/G5")
    root = os.path.realpath(sys.argv[1])
    profile = sys.argv[2]
    entries = {}
    f = open(os.path.join(root, "SHA256SUMS"), "r")
    try:
        for line in f:
            pair = line.rstrip("\n").split("  ", 1)
            if len(pair) != 2:
                fail("malformed manifest")
            sha, rel = pair
            if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha) or rel in entries or rel.startswith("/") or ".." in rel.split("/") or "\\" in rel:
                fail("unsafe or duplicate manifest entry")
            entries[rel] = sha
    finally:
        f.close()
    required = ["RadeonNI.kext/Contents/MacOS/RadeonNI", "RadeonNI.kext/Contents/Info.plist", "RadeonNIGA.plugin/Contents/MacOS/RadeonNIGA", "RadeonNIGA.plugin/Contents/Info.plist", "TURKS_pfp.bin", "TURKS_me.bin", "TURKS_mc.bin", "LICENSE.radeon", "LEOPARD", "LEOPARD-ACCEL"]
    renderer_paths = []
    for suffix in ("", "1", "2", "3"):
        n = "RadeonNIGLDriver" + suffix
        renderer_paths.append(profile+"/"+n+".bundle/Contents/MacOS/"+n)
        required.extend([renderer_paths[-1], profile+"/"+n+".bundle/Contents/Info.plist"])
    for rel in required:
        if rel not in entries:
            fail("missing manifest entry: " + rel)
    for rel in sorted(entries):
        if rel.startswith(("G4/", "G5/")) and not rel.startswith(profile+"/"):
            continue
        p = os.path.join(root, rel)
        if not os.path.realpath(p).startswith(root+os.sep) or not os.path.isfile(p) or digest(p) != entries[rel]:
            fail("missing, modified, or unsafe file: " + rel)
    for rel in renderer_paths:
        check_fat(os.path.join(root, rel), profile)
    print("Verified shared payload and " + profile + " universal renderer modules.")
if __name__ == "__main__":
    main()
