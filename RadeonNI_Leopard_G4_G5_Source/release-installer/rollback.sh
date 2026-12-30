#!/bin/sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/backup-functions.sh"
[ "$(id -u)" = 0 ] || { echo "Usage: sudo sh $0 /path/to/backup [--volume /Volumes/Leopard]" >&2; exit 1; }
[ "$#" -eq 1 ] || [ "$#" -eq 3 ] || { echo "Supply an exact backup directory; optionally --volume /Volumes/Leopard" >&2; exit 1; }
backup=$1
root=/
if [ "$#" -eq 3 ]; then
    [ "$2" = --volume ] || exit 1
    root=$3
fi
case "$root" in /*) ;; *) echo "Use an absolute volume path" >&2; exit 1;; esac
backup=$(cd "$backup" && pwd -P)
root=$(cd "$root" && pwd -P)
[ -d "${root%/}/System/Library/Extensions" ] && [ -f "${root%/}/System/Library/CoreServices/SystemVersion.plist" ] || { echo "Invalid OS X target volume" >&2; exit 1; }
validate_backup "$backup" || { echo "Invalid or incomplete backup" >&2; exit 1; }
echo "Restore RadeonNI-only files from: $backup"
echo "Target volume: $root"
printf 'Type RESTORE to proceed: '
read answer
[ "$answer" = RESTORE ] || { echo "Cancelled"; exit 1; }
restore_backup "$backup" "$root"
echo "Restored. Restart the target system normally. Backup retained."
