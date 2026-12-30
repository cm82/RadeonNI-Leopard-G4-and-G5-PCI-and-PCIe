"""Read-only Mach-O structural/dependency checks, not runtime ABI certification."""
import struct
from pathlib import Path

def inspect(data, cpu, kinds, name, *, native_apple_ga=False):
    hdr = 28 if cpu == 18 else 32
    magic = 0xfeedface if cpu == 18 else 0xfeedfacf
    if len(data) < hdr:
        raise ValueError(name + ": truncated Mach-O")
    m, c, sub, typ, ncmd, sz, flags = struct.unpack_from(">7I", data)
    if m != magic or c != cpu or typ not in kinds or hdr + sz > len(data):
        raise ValueError(name + ": wrong architecture, type or bounds")
    pos = hdr
    deps = []
    for _ in range(ncmd):
        if pos + 8 > hdr + sz:
            raise ValueError(name + ": truncated command")
        cmd, size = struct.unpack_from(">2I", data, pos)
        if size < 8 or pos + size > hdr + sz:
            raise ValueError(name + ": invalid command size")
        code = cmd & 0x7fffffff
        if code == 0x24:  # LC_VERSION_MIN_MACOSX
            if size < 16 or struct.unpack_from(">I", data, pos+8)[0] > 0x0a0500:
                raise ValueError(name + ": requires newer than 10.5")
        if code == 0x32:  # LC_BUILD_VERSION unavailable to Leopard dyld
            raise ValueError(name + ": modern LC_BUILD_VERSION")
        if code in (0xc, 0x18, 0x1f, 0x20, 0x23):
            if size < 24:
                raise ValueError(name + ": malformed dylib command")
            off = struct.unpack_from(">I", data, pos+8)[0]
            if off < 24 or off >= size:
                raise ValueError(name + ": malformed dylib path")
            raw = data[pos+off:pos+size]
            if b"\0" not in raw:
                raise ValueError(name + ": unterminated dylib path")
            dep = raw.split(b"\0",1)[0].decode("ascii")
            if not dep.startswith(("/usr/lib/", "/System/Library/Frameworks/", "/System/Library/PrivateFrameworks/")):
                raise ValueError(name + ": non-system dependency: " + dep)
            # Apple's native Xcode 3.1.4 GA build uses the system libgcc
            # provided by Leopard. This exception is exact-path and
            # native-GA-only; cross-built Mesa still rejects GCC runtimes.
            apple_libgcc = native_apple_ga and cpu == 18 and typ == 8 and dep == "/usr/lib/libgcc_s.1.dylib"
            if not apple_libgcc and any(x in dep for x in ("libgcc_s", "libatomic", "libstdc++.6")):
                raise ValueError(name + ": unexpected dynamic GCC/C++ runtime: " + dep)
            deps.append(dep)
        pos += size
    if pos != hdr+sz:
        raise ValueError(name + ": command size disagreement")
    return {"cpu":cpu,"subtype":sub,"type":typ,"dependencies":deps}
def thin(path, kinds, *, native_apple_ga=False):
    return inspect(Path(path).read_bytes(),18,kinds,str(path),native_apple_ga=native_apple_ga)
def fat(path):
    data=Path(path).read_bytes()
    if len(data)<48 or data[:8] != struct.pack(">II",0xcafebabe,2):
        raise ValueError(str(path)+": not a PPC32+PPC64 fat binary")
    result=[]
    for i in range(2):
        cpu, sub, off, sz, align=struct.unpack_from(">5I",data,8+20*i)
        if cpu not in (18,0x01000012) or off+sz>len(data) or off<48:
            raise ValueError("bad fat slice")
        result.append(inspect(data[off:off+sz],cpu,(6,8),str(path)))
    if {x["cpu"] for x in result} != {18,0x01000012}:
        raise ValueError("missing architecture")
    return result
