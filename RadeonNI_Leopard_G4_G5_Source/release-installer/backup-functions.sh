#!/bin/sh
# All paths are relative to the target boot volume. Only RadeonNI-owned files.
managed_paths() {
    printf '%s\n' \
      'System/Library/Extensions/RadeonNI.kext' \
      'System/Library/Extensions/RadeonNIGA.plugin' \
      'System/Library/Extensions/RadeonNIGLDriver.bundle' \
      'System/Library/Extensions/RadeonNIGLDriver1.bundle' \
      'System/Library/Extensions/RadeonNIGLDriver2.bundle' \
      'System/Library/Extensions/RadeonNIGLDriver3.bundle' \
      'Library/LaunchAgents/org.radeonni.activate-qe.plist' \
      'Library/Application Support/RadeonNI/ActivateQE.app' \
      'Library/Application Support/RadeonNI/nocoreimage'
}
exists() { [ -e "$1" ] || [ -L "$1" ]; }
# Outputs the backup path only after a complete copy. No cache or system file is removed.
make_backup() (
    root=${1%/}
    parent="$root/Library/Application Support/RadeonNI-ReleaseBackups"
    umask 077
    mkdir -p "$parent" || exit 1
    [ ! -L "$parent" ] || exit 1
    b=$(mktemp -d "$parent/backup.XXXXXX") || exit 1
    managed_paths > "$b/managed.txt" || exit 1
    : > "$b/present.txt" || exit 1
    while IFS= read -r rel; do
        if exists "$root/$rel"; then
            mkdir -p "$b/files/$(dirname "$rel")" || exit 1
            /usr/bin/ditto "$root/$rel" "$b/files/$rel" || exit 1
            printf '%s\n' "$rel" >> "$b/present.txt" || exit 1
        fi
    done < "$b/managed.txt"
    printf '%s\n' 'RadeonNI-G4-G5-backup-v1' > "$b/COMPLETE" || exit 1
    printf '%s\n' "$b"
)
validate_backup() (
    b=$1
    [ -d "$b" ] && [ -f "$b/COMPLETE" ] && [ -f "$b/managed.txt" ] && [ -f "$b/present.txt" ] || exit 1
    [ "$(cat "$b/COMPLETE")" = 'RadeonNI-G4-G5-backup-v1' ] || exit 1
    [ "$(managed_paths)" = "$(cat "$b/managed.txt")" ] || exit 1
    while IFS= read -r rel; do
        grep -Fxq "$rel" "$b/managed.txt" && exists "$b/files/$rel" || exit 1
    done < "$b/present.txt"
)
restore_backup() (
    b=$1
    root=${2%/}
    validate_backup "$b" || { echo "Invalid or incomplete backup: $b" >&2; exit 1; }
    while IFS= read -r rel; do
        target="$root/$rel"
        if grep -Fxq "$rel" "$b/present.txt"; then
            mkdir -p "$(dirname "$target")" || exit 1
            # Copy first; never erase the existing item if the backup cannot be copied.
            temp=$(mktemp -d "$(dirname "$target")/.RadeonNI-restore.XXXXXX") || exit 1
            /usr/bin/ditto "$b/files/$rel" "$temp/item" || exit 1
            if exists "$target"; then
                mv "$target" "$temp/previous" || exit 1
            fi
            if ! mv "$temp/item" "$target"; then
                if exists "$temp/previous"; then mv "$temp/previous" "$target"; fi
                exit 1
            fi
            rm -rf "$temp" || exit 1
        elif exists "$target"; then
            rm -rf "$target" || exit 1
        fi
    done < "$b/managed.txt"
    touch "$root/System/Library/Extensions" || exit 1
    sync
)
