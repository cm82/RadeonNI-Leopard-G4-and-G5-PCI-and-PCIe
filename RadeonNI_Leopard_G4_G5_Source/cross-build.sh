#!/bin/bash
# Linux host; all dependencies must be provisioned by the operator.
set -euo pipefail
cd "$(dirname "$0")"
kit="$PWD"
[ "$(uname -s)" = Linux ] || { echo "Run on a Linux cross-build host"; exit 1; }
[ "$(id -u)" != 0 ] || { echo "Run as normal user; Docker access required"; exit 1; }
[ $# = 2 ] || { echo "usage: $0 /path/mesa-26.2.4.tar.xz EXPECTED_SHA256"; exit 1; }
archive=$(realpath "$1")
[ -f "$archive" ] && [[ "$2" =~ ^[0-9a-fA-F]{64}$ ]] || { echo "Missing archive or independently verified SHA256"; exit 1; }
echo "$2  $archive" | sha256sum -c -
for cmd in docker python3 patch rsync ninja tar openssl sha256sum; do command -v "$cmd" >/dev/null || { echo "Missing $cmd"; exit 1; }; done
: "${RDN_PPC64_TOOLCHAIN:?set to PPC64 Darwin 9 toolchain directory}"
: "${RDN_PPC64_SDK:?set to licensed MacOSX10.5.sdk}"
: "${RDN_PYDEPS:?set to absolute Python module directory for both Linux and container}"
export RDN_DARWIN9_IMAGE=${RDN_DARWIN9_IMAGE:-darwin-legacy-cross:local}
case "$RDN_PYDEPS" in /*) ;; *) echo "RDN_PYDEPS must be absolute"; exit 1 ;; esac
export PYTHONPATH="$RDN_PYDEPS"
for cmd in gcc g++ ar strip ranlib; do
  [ -x "$RDN_PPC64_TOOLCHAIN/bin/powerpc64-apple-darwin9-$cmd" ] || { echo "Missing PPC64 $cmd"; exit 1; }
done
[ -f "$RDN_PPC64_SDK/System/Library/Frameworks/OpenGL.framework/Headers/gliDispatch.h" ] || { echo "Missing Leopard GL SDK header"; exit 1; }
python3 -c 'import mesonbuild, mako, yaml, packaging'
docker image inspect "$RDN_DARWIN9_IMAGE" >/dev/null
docker run --rm --network none -v "$RDN_PYDEPS:$RDN_PYDEPS:ro" -e PYTHONPATH="$RDN_PYDEPS" "$RDN_DARWIN9_IMAGE" bash -ec '
  test -f /opt/darwin-legacy-cross/bin/darwin-legacy-cross-env
  test -x /opt/darwin-legacy-cross/ppc-darwin9-gcc14-objc/bin/powerpc-apple-darwin9-gcc
  test -x /opt/darwin-legacy-cross/ppc-darwin9-gcc14-objc/bin/powerpc-apple-darwin9-g++
  test -d /opt/darwin-legacy-cross/deps/libatomic-ppc/lib
  test -f /opt/darwin-legacy-cross/MacOSX-SDKs/SDK/MacOSX10.5.sdk/System/Library/Frameworks/OpenGL.framework/Headers/gliDispatch.h
  python3 -c "import mesonbuild, mako, yaml, packaging"
  for x in ninja bison flex; do command -v "$x"; done
'
"$kit/tools/verify-source.sh"
work=$(mktemp -d "$kit/cross-work.XXXXXX")
echo "Build directory: $work"
cp -a "$kit/source" "$work/src"
export ROOT="$work/src"
mkdir -p "$ROOT/third_party"
tar -xJf "$archive" -C "$ROOT/third_party"
[ -d "$ROOT/third_party/mesa-26.2.4" ] || { echo "wrong Mesa archive layout"; exit 1; }
# Build the newer four-module set; upstream scripts still only request module 0.
# Only copied orchestration scripts are changed, not source or Mesa patches.
python3 "$kit/tools/prepare-cross.py" "$ROOT"
bash "$ROOT/scripts/kit-build-mesa-leopard.sh" 2>&1 | tee "$work/ppc32.log"
export RDN_PPC32_DIR="$ROOT/third_party/mesa-26.2.4/build-darwin9/src/gallium/targets/rdn"
export RDN_UNIVERSAL_OUTPUT="$work/universal/RadeonNIGLDriver"
bash "$ROOT/scripts/kit-build-mesa-leopard64.sh" 2>&1 | tee "$work/ppc64.log"
python3 "$ROOT/scripts/package-leopard-gld.py" "$work/universal"
cp "$kit/SOURCE.sha256" "$work/universal/"
printf '%s\n' "$2" > "$work/universal/mesa-archive.sha256"
mkdir "$work/mesa-licenses"
cp "$ROOT/third_party/mesa-26.2.4/docs/license.rst" "$work/mesa-licenses/"
cp -R "$ROOT/third_party/mesa-26.2.4/licenses" "$work/mesa-licenses/"
echo "GL modules: $work/universal"
echo "Mesa license files: $work/mesa-licenses"
echo "See README for firmware and package assembly."
