"""Create build-only copies of the two upstream Leopard orchestration scripts."""
import sys
from pathlib import Path
root = Path(sys.argv[1])
targets = " ".join("src/gallium/targets/rdn/RadeonNIGLDriver%s.dylib" % x for x in ("", "1", "2", "3"))
for arch, tail in (("", "ninja -C build-darwin9 "), ("64", 'ninja -j "${RDN_JOBS:-8}" -C build-darwin9-ppc64 ')):
    name = "build-mesa-leopard%s.sh" % arch
    data = (root / "scripts" / name).read_text()
    old = tail + "src/gallium/targets/rdn/RadeonNIGLDriver.dylib"
    if data.count(old) != 1:
        raise SystemExit("Unexpected upstream Ninja invocation in " + name)
    data = data.replace(old, tail + targets)
    if not arch:
        old = '-v "$parent:$parent" -w "$src"'
        if data.count(old) != 1:
            raise SystemExit("Unexpected Docker mount invocation")
        data = data.replace(old, '-u "$(id -u):$(id -g)" -e HOME=/tmp -v "$parent:$parent" -v "$pydeps:$pydeps:ro" -w "$src"')
    (root / "scripts" / ("kit-" + name)).write_text(data)
