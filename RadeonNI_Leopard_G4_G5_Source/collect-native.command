#!/bin/bash
# Run on the G5. Collect a completed build (pristine or narrowly patched).
set -euo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" != 0 ] && [ "$(uname -s)" = Darwin ] && [ "$(uname -p)" = powerpc ] || { echo "Use a normal PowerPC Mac OS X login"; exit 1; }
case "$(sw_vers -productVersion)" in 10.5.*) ;; *) echo "Collection requires Leopard"; exit 1;; esac
[ "$#" = 1 ] || { echo "Usage: bash collect-native.command /path/to/native-work.XXXXXX"; exit 1; }
work=$(cd "$1" && pwd)
src="$work/src"
"$kit/tools/verify-source.sh"
/usr/bin/python "$kit/tools/verify-source.py" "$kit/SOURCE.sha256" "$src" "$kit"
# Keep all earlier outputs untouched; use a fresh directory.
stage=$(mktemp -d "$kit/native-collected.XXXXXX")
out="$stage/native-artifacts"
mkdir "$out"
cp -R "$src/kext/RadeonNI/build-leopard/RadeonNI.kext" "$out/"
cp -R "$src/ga/build/RadeonNIGA.plugin" "$out/"
bin="$out/RadeonNI.kext/Contents/MacOS/RadeonNI"
ga="$out/RadeonNIGA.plugin/Contents/MacOS/RadeonNIGA"
file "$bin" "$ga" | tee "$out/file.txt"
nm -u "$bin" > "$out/undefined.txt"
otool -rv "$bin" > "$out/relocations.txt"
awk -f "$kit/tools/check-relocations.awk" "$out/relocations.txt"
otool -L "$ga" > "$out/ga-dependencies.txt"
if kextlibs -all-symbols "$out/RadeonNI.kext" > "$out/kextlibs.txt" 2>&1; then
    cat "$out/kextlibs.txt"
    echo PASS > "$out/kextlibs-status.txt"
else
    cat "$out/kextlibs.txt"
    echo "Validation failed, no archive created."
    exit 1
fi
cp "$kit/SOURCE.sha256" "$out/"
cp "$src/kext/RadeonNI/leopard.s" "$out/native-leopard.s"
if cmp -s "$out/native-leopard.s" "$kit/source/kext/RadeonNI/leopard.s"; then
    echo pristine > "$out/native-abi-variant.txt"
else
    echo leopard-doUnmap-shim > "$out/native-abi-variant.txt"
    # Require the shim's defined symbol in this actual binary.
    nm "$bin" | grep -E '[[:space:]][Tt][[:space:]]+__ZN25IOGeneralMemoryDescriptor7doUnmapEP8ipc_portjm$' > "$out/native-shim-symbol.txt"
fi
{ sw_vers; uname -a; echo "Collected from: $work"; /usr/bin/gcc-4.0 -v 2>&1; /usr/bin/g++-4.0 -v 2>&1; } > "$out/build-host.txt"
tar -C "$stage" -czf "$stage/native-artifacts.tar.gz" native-artifacts
echo "SUCCESS: $stage/native-artifacts.tar.gz"
