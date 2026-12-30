#!/bin/bash
# Run on the Power Mac, not Linux. No installation or hardware probing.
set -euo pipefail
cd "$(dirname "$0")"
root="$PWD"
[ "$(id -u)" != 0 ] || { echo "Run as normal user, not root"; exit 1; }
[ "$(uname -s)" = Darwin ] && [ "$(uname -p)" = powerpc ] || { echo "Requires native PowerPC Mac OS X"; exit 1; }
case "$(sw_vers -productVersion)" in 10.5.*) ;; *) echo "Build host must be Leopard 10.5.x"; exit 1;; esac
for cmd in gcc g++ gcc-4.0 g++-4.0 make nm otool file perl tar awk python kextlibs; do command -v "$cmd" >/dev/null || { echo "Missing $cmd"; exit 1; }; done
[ -d /Developer/SDKs/MacOSX10.4u.sdk ] || { echo "Install Xcode 3.1.4 with 10.4u SDK first"; exit 1; }
# PrivateHeaders is optional as a directory: the compiler needs the actual
# headers, which may be in Headers or PrivateHeaders in a Leopard SDK.
required_headers="
IOKit/IOBufferMemoryDescriptor.h
IOKit/IODMACommand.h
IOKit/IODeviceTreeSupport.h
IOKit/IOFilterInterruptEventSource.h
IOKit/IOLib.h
IOKit/IOLocks.h
IOKit/IOPlatformExpert.h
IOKit/IORegistryEntry.h
IOKit/IOTimerEventSource.h
IOKit/IOUserClient.h
IOKit/IOWorkLoop.h
IOKit/graphics/IOAccelSurfaceConnect.h
IOKit/graphics/IOAccelerator.h
IOKit/graphics/IOFramebuffer.h
IOKit/graphics/IOGraphicsInterfaceTypes.h
IOKit/pci/IOAGPDevice.h
IOKit/pci/IOPCIDevice.h
IOKit/pwr_mgt/IOPM.h
UserNotification/KUNCUserNotifications.h
kern/clock.h
libkern/OSAtomic.h
libkern/OSByteOrder.h
libkern/libkern.h
mach/mach_types.h
pexpert/pexpert.h
sys/errno.h
sys/kauth.h
sys/proc.h
"
check_kroot() {
  local candidate="$1" header missing=0
  [ -d "$candidate/Headers" ] || { echo "No Headers directory: $candidate"; return 1; }
  for header in $required_headers; do
    if [ ! -f "$candidate/PrivateHeaders/$header" ] && [ ! -f "$candidate/Headers/$header" ]; then
      echo "  Missing $header"
      missing=1
    fi
  done
  return "$missing"
}
kroot=""
if [ -n "${RDN_KROOT:-}" ]; then
  echo "Checking custom kernel framework: $RDN_KROOT"
  if check_kroot "$RDN_KROOT"; then kroot="$RDN_KROOT"; fi
else
  for candidate in /System/Library/Frameworks/Kernel.framework     /Developer/SDKs/MacOSX10.5.sdk/System/Library/Frameworks/Kernel.framework; do
    echo "Checking $candidate"
    if check_kroot "$candidate"; then kroot="$candidate"; break; fi
  done
fi
[ -n "$kroot" ] || { echo "No complete Leopard kernel header set found. Send the missing-header list; do not substitute newer kernel headers."; exit 1; }
echo "Using Leopard kernel headers: $kroot"
gcc -v 2>&1 | tee /dev/null
# Keep the archived source read-only; build in a fresh directory.
"$root/tools/verify-source.sh"
work=$(mktemp -d "$root/native-work.XXXXXX")
out="$work/native-artifacts"
mkdir "$work/compiler"
printf '#!/bin/sh\nexec /usr/bin/gcc-4.0 "$@"\n' > "$work/compiler/gcc"
printf '#!/bin/sh\nexec /usr/bin/g++-4.0 "$@"\n' > "$work/compiler/g++"
chmod +x "$work/compiler/gcc" "$work/compiler/g++"
export PATH="$work/compiler:$PATH"
cp -R "$root/source" "$work/src"
(
  cd "$work/src/kext/RadeonNI"
  make LEOPARD=1 KROOT="$kroot"
)
(
  cd "$work/src/ga"
  make
)
# Native dependency check: apply the validated shim only for this exact symbol.
bin="$work/src/kext/RadeonNI/build-leopard/RadeonNI.kext"
log="$work/kextlibs-before-shim.txt"
if ! kextlibs -all-symbols "$bin" > "$log" 2>&1; then
    cat "$log"
    if grep -Fq '1 symbols not found in any library kext:' "$log" &&
       grep -q '^[[:space:]]*__ZN25IOGeneralMemoryDescriptor7doUnmapEP8ipc_portjm[[:space:]]*$' "$log"; then
        cat "$root/compat/leopard-doUnmap.s" >> "$work/src/kext/RadeonNI/leopard.s"
        make -C "$work/src/kext/RadeonNI" LEOPARD=1 KROOT="$kroot"
    else
        echo "Unexpected dependency failure; no archive created."
        exit 1
    fi
fi
bash "$root/collect-native.command" "$work"
