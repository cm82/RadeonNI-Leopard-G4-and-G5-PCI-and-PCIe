#!/bin/bash
# Interactive launcher for Leopard Terminal. User confirms both CPU and installation.
set -e
cd "$(dirname "$0")"
echo "RadeonNI for PowerPC — G4 / G5"
echo "Experimental GPU driver. Keep a bootable recovery volume and adequate GPU power."
printf 'Renderer [auto/g4/g5] (default auto): '
read -r profile
profile=${profile:-auto}
case "$profile" in auto|g4|g5) ;; *) echo "Invalid CPU choice."; exit 1;; esac
printf 'Mode [accelerated/framebuffer] (default accelerated): '
read -r mode
mode=${mode:-accelerated}
args=("--cpu=$profile")
case "$mode" in
    accelerated) args+=(--accel) ;;
    framebuffer) ;;
    *) echo "Invalid mode."; exit 1 ;;
esac
case "$(sw_vers -productVersion)" in
    10.6.*|10.7.*|10.8.*|10.6|10.7|10.8)
        echo "This is an unqualified newer PowerPC OS; dependencies must pass."
        printf 'Type EXPERIMENTAL to allow the newer OS: '
        read -r answer
        [ "$answer" = EXPERIMENTAL ] || exit 1
        args+=(--experimental-newer-os)
        ;;
esac
printf 'Own card VBIOS file (absolute path, or Return to read card ROM): '
read -r rom
[ -z "$rom" ] || args+=("$rom")
sudo /bin/sh ./install.sh --check "${args[@]}"
printf 'All preflight checks passed. Type INSTALL to change this boot volume: '
read -r answer
[ "$answer" = INSTALL ] || { echo "Cancelled. Nothing installed."; exit 0; }
sudo /bin/sh ./install.sh "${args[@]}"
echo "Done. Restart manually after saving work."
