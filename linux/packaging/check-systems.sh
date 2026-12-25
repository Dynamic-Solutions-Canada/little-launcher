#!/usr/bin/env bash
# Starts the AppImage on the oldest systems it supports, without a screen: no library may be missing, and the app
# and its web engine must start. Needs Docker and the network. Run it after `npm run package:linux`:
#   linux/packaging/check-systems.sh [folder holding the AppImage, default .artifacts/linux-appimage]
set -euo pipefail
cd "$(dirname "$0")/../.."

version=$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' Directory.Build.props | head -1)
folder=$(realpath "${1:-.artifacts/linux-appimage}")
image=LittleLauncher-$version-linux-x64.AppImage
[ -f "$folder/$image" ] || { echo "check-systems.sh: $folder/$image is missing; run npm run package:linux" >&2; exit 2; }

# A later start connects to the app's socket, and the app shows Settings and closes the connection. Only an app that is up
# does that: one that stopped at a startup error still runs, with the socket open, but never answers.
answers='import socket, sys
app = socket.socket(socket.AF_UNIX)
app.settimeout(10)
app.connect(sys.argv[1])
sys.exit(app.recv(1) != b"")'

# check SYSTEM PACKAGE...: PACKAGE names what a desktop always has and these small images do not.
check() {
    local system=$1
    shift
    docker run --rm --memory 2g --memory-swap 2g -e PACKAGES="$*" -e ANSWERS="$answers" -v "$folder:/app:ro" "$system" sh -ec '
        { apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends $PACKAGES; } >/tmp/apt.log 2>&1 \
            || { tail -5 /tmp/apt.log; exit 1; }
        export QT_QPA_PLATFORM=offscreen HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/run
        mkdir -p "$HOME"
        mkdir -m700 "$XDG_RUNTIME_DIR"
        cd /tmp
        "/app/$0" --appimage-extract >/dev/null

        find squashfs-root \( -name "*.so*" -o -name electron -o -name "python3*" \) -type f | while read -r file; do
            ldd "$file" 2>/dev/null | grep "not found" | sed "s|$| (needed by $file)|" || true
        done | sort -u >/tmp/missing
        if [ -s /tmp/missing ]; then cat /tmp/missing; exit 1; fi

        dbus-run-session -- squashfs-root/AppRun --background >/tmp/app.log 2>&1 &
        app=$!
        tries=0
        until test -S "$HOME/.config/little-launcher/instance.sock" || [ "$tries" = 60 ]; do sleep 0.5; tries=$((tries + 1)); done
        squashfs-root/usr/bin/python3.11 -I -c "$ANSWERS" "$HOME/.config/little-launcher/instance.sock" 2>/dev/null \
            || { echo "the app never finished starting"; tail -5 /tmp/app.log; exit 1; }
        sleep 2
        kill -0 "$app" 2>/dev/null || { echo "the app ended by itself"; tail -5 /tmp/app.log; exit 1; }

        engine=$(find squashfs-root -type f -name electron | head -1)
        version=$(ELECTRON_RUN_AS_NODE=1 "$engine" -p process.versions.electron) || { echo "the web engine does not run"; exit 1; }
        echo "started, no library missing, Electron $version"
    ' "$image" 2>&1 | sed "s/^/$system: /"
}

common="dbus dbus-x11 libegl1 libgl1 libopengl0 libnss3 libgbm1"
check debian:12-slim $common libgtk-3-0 libasound2 &
debian=$!
check ubuntu:24.04 $common libgtk-3-0t64 libasound2t64 &
ubuntu=$!

result=0
wait "$debian" || result=1
wait "$ubuntu" || result=1
exit "$result"
