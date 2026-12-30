#!/bin/sh
# Compare the known-working installation with the assembled public payload.
# Read-only; does not print a personal embedded VBIOS or change the system.
set -e
here=$(cd "$(dirname "$0")" && pwd)
case "${1:-}" in
    G4|g4) profile=G4 ;;
    G5|g5) profile=G5 ;;
    *) echo "Usage: sh verify-installed.sh G4|G5"; exit 1 ;;
esac
SLE=/System/Library/Extensions
bad=0
for name in RadeonNI.kext RadeonNIGA.plugin RadeonNIGLDriver.bundle RadeonNIGLDriver1.bundle RadeonNIGLDriver2.bundle RadeonNIGLDriver3.bundle; do
    exe=${name%.*}
    case "$name" in
        RadeonNI.kext|RadeonNIGA.plugin) source="$here/$name" ;;
        *) source="$here/$profile/$name" ;;
    esac
    if cmp -s "$source/Contents/MacOS/$exe" "$SLE/$name/Contents/MacOS/$exe"; then
        echo "MATCH: $name"
    else
        echo "DIFFERS OR MISSING: $name"
        bad=1
    fi
done
plist="$SLE/RadeonNI.kext/Contents/Info.plist"
if [ -r "$plist" ]; then
    for key in Accelerator AccelCaps SurfaceGate Surfaces BackingSurfaces GAPlugin HWCursor; do
        printf '%s: ' "$key"
        /usr/libexec/PlistBuddy -c "Print :IOKitPersonalities:RadeonNI:$key" "$plist" 2>/dev/null || echo "(not set)"
    done
    if /usr/libexec/PlistBuddy -c "Print :IOKitPersonalities:RadeonNI:VBIOS" "$plist" >/dev/null 2>&1; then
        echo "Embedded personal VBIOS: present (not exported)"
    else
        echo "Embedded personal VBIOS: absent"
    fi
fi
echo "Display report:"
system_profiler SPDisplaysDataType
echo "Matches are byte identity, not a test of GPU rendering correctness."
exit "$bad"
