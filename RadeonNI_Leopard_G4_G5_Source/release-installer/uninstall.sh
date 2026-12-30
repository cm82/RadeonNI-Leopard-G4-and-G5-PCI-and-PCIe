#!/bin/sh
# Remove only our managed files after a complete backup.
set -e
here=$(cd "$(dirname "$0")" && pwd)
. "$here/backup-functions.sh"
[ "$(id -u)" = 0 ] || { echo "Run sudo sh uninstall.sh" >&2; exit 1; }
case "$(uname -p)" in powerpc|ppc) ;; *) echo "PowerPC only"; exit 1;; esac
printf 'Remove RadeonNI from this boot volume? Type REMOVE: '
read answer
[ "$answer" = REMOVE ] || { echo "Cancelled"; exit 1; }
backup=$(make_backup /)
echo "Preserved prior files in: $backup"
managed_paths | while IFS= read -r rel; do
    if exists "/$rel"; then rm -rf "/$rel" || exit 1; fi
done
touch /System/Library/Extensions
sync
echo "Removed RadeonNI. Restart normally. Rollback uses the backup path above."
