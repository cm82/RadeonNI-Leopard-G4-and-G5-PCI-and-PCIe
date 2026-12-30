#!/bin/sh
# RadeonNI G4/G5 release installer, based on the MIT-licensed upstream installer.
# Default command-line mode: framebuffer; --accel enables experimental rendering.
# CPU selection is automatic unless --cpu=auto|g4|g5 (or --cpu g4|g5).
# 10.6-10.8.5 PowerPC: explicit --experimental-newer-os, dependency check still required.
# --no-backing-surfaces restores the upstream conservative surface policy.
# Copyright (c) 2026 kouta-kun and Claude
# SPDX-License-Identifier: MIT

set -e

PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH
SLE=/System/Library/Extensions
KEXT=RadeonNI.kext
USERLAND="RadeonNIGLDriver.bundle RadeonNIGLDriver1.bundle RadeonNIGLDriver2.bundle RadeonNIGLDriver3.bundle RadeonNIGA.plugin"
here=$(cd "$(dirname "$0")" && pwd)

fail() { echo "install.sh: $*" >&2; exit 1; }
. "$here/backup-functions.sh"
usage() {
    echo "sudo sh install.sh [--check | --try] [--accel] [--cpu=auto|g4|g5] [--no-backing-surfaces] [--experimental-newer-os] [vbios.rom]"
}
bundle_src() {
    case "$1" in
      RadeonNIGA.plugin) printf '%s\n' "$here/$1" ;;
      *) printf '%s\n' "$here/$profile/$1" ;;
    esac
}

accel=0
hwcursor=0
mode=install
experimental_newer=0
cpu_choice=auto
backing=1
vbios=
[ ! -f "$here/vbios.rom" ] || vbios=$here/vbios.rom
while [ "$#" -gt 0 ]; do
    arg=$1; shift
    case "$arg" in
    --help|-h) usage; exit 0 ;;
    --accel) accel=1 ;;
    --no-backing-surfaces) backing=0 ;;
    --cpu=*) cpu_choice=${arg#--cpu=} ;;
    --cpu) [ "$#" -gt 0 ] || fail "--cpu requires auto, g4 or g5"; cpu_choice=$1; shift ;;
    --g4) cpu_choice=g4 ;;
    --g5) cpu_choice=g5 ;;
    --hwcursor) hwcursor=1 ;;
    --experimental-newer-os) experimental_newer=1 ;;
    --check) [ "$mode" = install ] || fail "choose only one of --check and --try"; mode=check ;;
    --try) [ "$mode" = install ] || fail "choose only one of --check and --try"; mode=try ;;
    -*) fail "unknown option $arg" ;;
    *) vbios=$arg
       [ -f "$vbios" ] || fail "VBIOS image not found: $vbios" ;;
    esac
done
[ "$hwcursor" = 0 ] || [ "$accel" = 1 ] || fail "--hwcursor needs --accel"

[ "$(id -u)" = 0 ] || fail "run as root: sudo ./install.sh [vbios.rom]"
[ -d "$here/$KEXT" ] || fail "$KEXT not found next to this script"

case "$(uname -p)" in powerpc|ppc) ;; *) fail "this kext is PowerPC only";; esac
version=$(sw_vers -productVersion)
[ -f "$here/LEOPARD" ] && [ -f "$here/LEOPARD-ACCEL" ] || fail "incomplete Leopard release"
if perl -e 'exit(($ARGV[0] =~ /^10\.5(?:\.\d+)?$/) ? 0 : 1)' "$version"; then
    newer=0
elif perl -e 'exit(($ARGV[0] =~ /^10\.(6|7|8)(?:\.(\d+))?$/ && ($1 < 8 || !defined($2) || $2 <= 5)) ? 0 : 1)' "$version"; then
    newer=1
    [ "$experimental_newer" = 1 ] || fail "10.6–10.8.5 PowerPC requires --experimental-newer-os"
    echo "Experimental OS $version: Leopard ABI compatibility is NOT established."
else
    fail "unsupported OS: $version (PowerPC 10.5 through 10.8.5 only)"
fi
subtype=$(sysctl -n hw.cpusubtype 2>/dev/null || true)
detected=unknown
case "$subtype" in
    10|11) detected=g4 ;;
    100) detected=g5 ;;
esac
if [ "$detected" = unknown ]; then
    bits=$(sysctl -n hw.optional.64bitops 2>/dev/null || true)
    [ "$bits" != 1 ] || detected=g5
fi
case "$cpu_choice" in
    auto) [ "$detected" != unknown ] || fail "CPU not recognized; use --cpu=g4 or --cpu=g5"; chosen=$detected ;;
    g4|G4) chosen=g4 ;;
    g5|G5) chosen=g5 ;;
    *) fail "--cpu requires auto, g4, or g5" ;;
esac
case "$chosen" in g4) profile=G4;; g5) profile=G5;; esac
echo "Detected CPU: $detected (subtype ${subtype:-unavailable}); selected renderer: $profile"
[ "$chosen" = "$detected" ] || echo "Explicit CPU selection; use only a profile your processor can execute."
# Override autodetection, not a proven instruction-set incompatibility.
if [ "$accel" = 1 ] && [ "$detected" = g4 ] && [ "$chosen" = g5 ]; then
    fail "G5-only PPC32 slice cannot execute on a detected G4; select --cpu=g4"
fi
[ -x /usr/bin/python ] || fail "system Python is required for package-integrity validation"
/usr/bin/python "$here/verify-payload.py" "$here" "$profile" || fail "payload validation failed"
if [ "$accel" = 1 ]; then
    hwcursor=1
    echo "Experimental acceleration: use a bootable recovery volume and adequate independent GPU power."
    [ "$backing" = 1 ] && echo "BackingSurfaces enabled (MDD configuration); use --no-backing-surfaces for conservative mode."
else
    echo "Framebuffer-only installation."
fi

# A PCI option ROM starts with 55 AA and states its length in 512-byte units.
if [ -n "$vbios" ]; then
    sig=$(od -A n -t x1 -N 3 "$vbios" | tr -d ' \n')
    case "$sig" in
    55aa*) ;;
    *) fail "$vbios does not start with the option ROM signature 55 AA" ;;
    esac
    blocks=$(printf '%d' "0x$(echo "$sig" | cut -c5-6)")
    size=$(wc -c < "$vbios" | tr -d ' ')
    [ "$size" -ge $((blocks * 512)) ] || fail "$vbios is truncated: $size bytes, header says $((blocks * 512))"
    strings "$vbios" | grep -q ATOMBIOS || fail "$vbios has no ATOMBIOS marker"
fi

if [ "$accel" = 1 ]; then
    for f in TURKS_pfp.bin TURKS_me.bin; do
        [ -s "$here/$f" ] || fail "--accel needs the microcode file $f next to this script"
    done
    for b in $USERLAND; do
        [ -d "$(bundle_src "$b")" ] ||
            fail "--accel needs $b, which is not in this package"
    done
fi

# The card in the device tree. Its node may be named after the subsystem
# ID, so it is found by its "compatible" list. Open Firmware lists the
# addresses it assigned, five words for each; the low byte of the first
# word is the register, and 0x30 is the ROM's.
card=$(ioreg -p IODeviceTree -l -w0 2>/dev/null | perl -ne '
    if (/\+-o /) { $compat = $assigned = ""; }
    $compat = $1 if /"compatible" = <(.*)>/;
    $assigned = $1 if /"assigned-addresses" = <([0-9a-f]*)>/;
    if (/^[\s|]*\}/ && $compat =~ /"pci1002,(675d|6758|6759|675b|675f)"/) {
        $found = 1;
        for ($i = 0; $i + 40 <= length($assigned); $i += 40) {
            $rom = 1 if hex(substr($assigned, $i + 6, 2)) == 0x30;
        }
        $compat = "";
    }
    END { print $found ? ($rom ? "rom" : "norom") : "absent"; }
')
case "$card" in
rom)
    echo "Found a Turks card (1002:675d, 6758, 6759, 675b or 675f); its ROM has an address." ;;
norom)
    echo "Found a Turks card (1002:675d, 6758, 6759, 675b or 675f); Open Firmware gave its ROM no address."
    [ -n "$vbios" ] || fail "the driver cannot read the card's ROM on this Mac: give a VBIOS image of the card (sudo ./install.sh /path/to/vbios.rom)" ;;
*)
    echo "Note: no Turks device (1002:675d, 6758, 6759, 675b or 675f) in the device tree right now."
    echo "      The kext will be installed but will only load when that card is present."
    [ -n "$vbios" ] || echo "      Without a VBIOS image it will only start if it can read the card's ROM." ;;
esac
if [ -n "$vbios" ]; then
    echo "VBIOS image $vbios: kept in the kext for when the ROM cannot be read."
else
    echo "No VBIOS image: the driver reads the card's ROM."
fi

umask 022
tmp=$(mktemp -d /tmp/RadeonNI-install.XXXXXX) || fail "cannot create private staging directory"
stage=
backup=
committed=0
cleanup() {
    status=$?
    trap - 0
    if [ "$status" != 0 ] && [ -n "$backup" ] && [ "$committed" = 0 ]; then
        echo "Installation interrupted; restoring preserved RadeonNI files." >&2
        if ! restore_backup "$backup" /; then
            echo "Automatic restore failed. Retain the backup and stage: $backup $stage" >&2
            exit 1
        fi
    fi
    [ -z "$tmp" ] || rm -rf "$tmp"
    [ -z "$stage" ] || rm -rf "$stage"
    exit "$status"
}
trap cleanup 0
trap 'exit 1' HUP INT TERM
cp -R "$here/$KEXT" "$tmp/"

# Put the image, if there is one, into the driver's personality as a base64
# <data> property, and the options with it.
perl -MMIME::Base64 -e '
    my ($plist, $rom, $accel, $hwcursor, $dir, $backing) = @ARGV;
    local $/;
    open(my $p, "<", $plist) or die "$plist: $!";
    my $text = <$p>;
    close($p);
    $text =~ s{\s*<key>VBIOS</key>\s*<data>.*?</data>}{}s;
    my $extra = "";
    if ($rom ne "") {
        open(my $r, "<", $rom) or die "$rom: $!";
        binmode($r);
        my $data = encode_base64(<$r>, "");
        close($r);
        $extra = "\t\t\t<key>VBIOS</key>\n\t\t\t<data>$data</data>\n";
    }
    if ($accel) {
        # The keys scripts/kext.sh adds for Quartz Extreme under QEMU.
        $extra .= "\t\t\t<key>Accelerator</key>\n\t\t\t<true/>\n";
        for my $fw (["FW_PFP", "TURKS_pfp.bin"], ["FW_ME", "TURKS_me.bin"]) {
            open(my $f, "<", "$dir/$fw->[1]") or die "$fw->[1]: $!";
            binmode($f);
            my $blob = encode_base64(<$f>, "");
            close($f);
            $extra .= "\t\t\t<key>$fw->[0]</key>\n\t\t\t<data>$blob</data>\n";
        }
        # Microcode of the memory controller, if the package has it.
        if (open(my $f, "<", "$dir/TURKS_mc.bin")) {
            binmode($f);
            my $blob = encode_base64(<$f>, "");
            close($f);
            $extra .= "\t\t\t<key>FW_MC</key>\n\t\t\t<data>$blob</data>\n";
        }
        $extra .= "\t\t\t<key>AccelCaps</key>\n\t\t\t<integer>3</integer>\n";
        $extra .= "\t\t\t<key>AGPShim</key>\n\t\t\t<integer>3</integer>\n"
            unless -f "$dir/LEOPARD";
        # Gate unregistered surfaces on Leopard.
        my $gate = -f "$dir/LEOPARD" ? "true" : "false";
        $extra .= "\t\t\t<key>Surfaces</key>\n\t\t\t<true/>\n";
        $extra .= "\t\t\t<key>SurfaceGate</key>\n\t\t\t<$gate/>\n";
        $extra .= "\t\t\t<key>GAPlugin</key>\n\t\t\t<true/>\n";
        $extra .= "\t\t\t<key>BackingSurfaces</key>\n\t\t\t<true/>\n" if $backing;
        $extra .= "\t\t\t<key>HWCursor</key>\n\t\t\t<true/>\n" if $hwcursor;
    }
    $text =~ s{(\t*<key>IOProviderClass</key>)}{$extra$1}
        or die "IOProviderClass not found in $plist\n";
    open($p, ">", $plist) or die "$plist: $!";
    print $p $text;
    close($p);
' "$tmp/$KEXT/Contents/Info.plist" "$vbios" "$accel" "$hwcursor" "$here" "$backing"

chown -R root:wheel "$tmp/$KEXT"
chmod -R go-w "$tmp/$KEXT"

# No load and no persistent system changes in --check mode.
plutil -lint "$tmp/$KEXT/Contents/Info.plist" || fail "invalid configured plist"
if [ "$newer" = 0 ]; then
    kextload -t -n "$tmp/$KEXT" || fail "system rejects kext; no installation"
else
    # Snow Leopard moved developer validation out of kextload. A custom PPC
    # port may retain the older tool; use it only when kextutil is unavailable.
    if command -v kextutil >/dev/null 2>&1; then
        kextutil -n -t "$tmp/$KEXT" || fail "system rejects kext; no installation"
    else
        kextload -t -n "$tmp/$KEXT" || fail "system rejects kext; no installation"
    fi
fi
if [ "$mode" = check ]; then
    echo "Payload and dependency validation passed. No driver was loaded or installed."
    exit 0
fi
if [ "$mode" = try ]; then
    # Upstream trial mode loads only the temporary kext, not the GL renderer.
    testpath=$tmp
    tmp=
    kextload -v "$testpath/$KEXT" || fail "trial kext could not load; staged copy at $testpath"
    echo "Kext loaded from $testpath; reboot ends the trial. No GL bundles installed."
    exit 0
fi

# Prepare every new bundle on the boot volume BEFORE moving an old bundle.
stage=$(mktemp -d /System/Library/.RadeonNI-stage.XXXXXX) || fail "cannot stage on target"
mkdir "$stage/new" "$stage/old"
/usr/bin/ditto "$tmp/$KEXT" "$stage/new/$KEXT"
if [ "$accel" = 1 ]; then
    for b in $USERLAND; do
        /usr/bin/ditto "$(bundle_src "$b")" "$stage/new/$b"
    done
fi
chown -R root:wheel "$stage/new"
chmod -R go-w "$stage/new"
backup=$(make_backup /) || fail "complete backup could not be made; nothing replaced"
echo "Previous RadeonNI files saved in: $backup"
replace_bundle() {
    name=$1
    if exists "$SLE/$name"; then mv "$SLE/$name" "$stage/old/$name"; fi
    mv "$stage/new/$name" "$SLE/$name"
}
replace_bundle "$KEXT"
if [ "$accel" = 1 ]; then
    for b in $USERLAND; do replace_bundle "$b"; done
    support="/Library/Application Support/RadeonNI"
    mkdir -p "$support"
    # Preserve upstream's default: no activation helper or forced Core Image.
    touch "$support/nocoreimage"
    chown root:wheel "$support/nocoreimage"
    chmod go-w "$support/nocoreimage"
fi
rm -f /Library/LaunchAgents/org.radeonni.activate-qe.plist
rm -rf "/Library/Application Support/RadeonNI/ActivateQE.app"
# Avoid oversized system-wide archives; standard timestamp invalidation.
touch "$SLE"
sync
committed=1
echo "Installed RadeonNI ($profile). Restart manually. No Open Firmware or ROM flashing was performed."
echo "Rollback: sudo sh rollback.sh '$backup'"
echo "If boot fails, use your recovery volume and rollback.sh with --volume /Volumes/<target>."
echo "If acceleration is imperfect, reinstall with --no-backing-surfaces or without --accel."
