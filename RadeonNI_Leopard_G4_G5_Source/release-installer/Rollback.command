#!/bin/bash
set -e
cd "$(dirname "$0")"
echo "RadeonNI rollback (previous installation, not a generic system restore)"
echo "Existing backups on this boot volume:"
sudo ls -1 "/Library/Application Support/RadeonNI-ReleaseBackups" || true
printf 'Enter exact absolute backup directory (without quotes): '
read -r backup
[ -n "$backup" ] || exit 1
printf 'Target mounted system volume path (Return for current boot volume): '
read -r volume
if [ -n "$volume" ]; then
    sudo /bin/sh ./rollback.sh "$backup" --volume "$volume"
else
    sudo /bin/sh ./rollback.sh "$backup"
fi
