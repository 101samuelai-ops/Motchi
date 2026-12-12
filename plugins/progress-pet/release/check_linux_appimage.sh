#!/usr/bin/env bash
set -euo pipefail

package="$(realpath "$1")"
fixture="$(mktemp -d)"
export XDG_DATA_HOME="$fixture/data" XDG_CONFIG_HOME="$fixture/config" XDG_CACHE_HOME="$fixture/cache"
export APPIMAGE_EXTRACT_AND_RUN=1 GDK_BACKEND=x11 NO_AT_BRIDGE=1
"$package" > "$fixture/app.log" 2>&1 &
app=$!
trap 'kill "$app" 2>/dev/null || true; wait "$app" 2>/dev/null || true; rm -rf "$fixture"' EXIT
for attempt in {1..30}; do
    if ! kill -0 "$app" 2>/dev/null; then break; fi
    if xdotool search --onlyvisible --name '^Motchi Hub$' >/dev/null; then exit 0; fi
    sleep 1
done
xwininfo -root -tree >&2 || true
tail -50 "$fixture/app.log"
exit 1
