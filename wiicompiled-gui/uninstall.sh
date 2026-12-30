#!/usr/bin/env bash
#
# Remove an installed wiicompiled-gui. User settings are kept unless --purge is given.
#
set -euo pipefail

APP_NAME="wiicompiled-gui"
MODE="user"
MODE_SET=0
PREFIX=""
PURGE=0

usage() {
    cat <<'EOF'
Usage: ./uninstall.sh [options]

Options:
  --user              Remove a per-user install (default).
  --system            Remove a system-wide install (usually needs sudo).
  --prefix PATH       Remove an install under PATH.
  --purge             Also delete saved GUI settings (~/.config/wiicompiled-gui).
  -h, --help          Show this help.
EOF
}

die() { printf 'uninstall.sh: %s\n' "$*" >&2; exit 1; }

while [ "$#" -gt 0 ]; do
    case "$1" in
        --user) MODE="user"; MODE_SET=1 ;;
        --system) MODE="system"; MODE_SET=1 ;;
        --prefix)
            [ "$#" -ge 2 ] || die "--prefix needs a path"
            PREFIX="$2"; shift ;;
        --prefix=*) PREFIX="${1#*=}" ;;
        --purge) PURGE=1 ;;
        -h|--help) usage; exit 0 ;;
        *) die "unknown option: $1 (use --help)" ;;
    esac
    shift
done

if [ "$MODE_SET" -eq 0 ] && [ "$(id -u)" -eq 0 ]; then
    MODE="system"
fi
if [ -z "$PREFIX" ]; then
    if [ "$MODE" = "system" ]; then PREFIX="/usr/local"; else PREFIX="$HOME/.local"; fi
fi
PREFIX="${PREFIX%/}"
case "$PREFIX" in
    /*) ;;
    *) die "the prefix must be an absolute path: $PREFIX" ;;
esac
DESTDIR="${DESTDIR:-}"
DESTDIR="${DESTDIR%/}"

if [ "$MODE" = "system" ] && [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    die "system uninstall needs root; run: sudo $0 --system"
fi

stage() { printf '%s%s' "$DESTDIR" "$1"; }

rm -f "$(stage "$PREFIX/bin/$APP_NAME")"
rm -f "$(stage "$PREFIX/share/applications/$APP_NAME.desktop")"
rm -f "$(stage "$PREFIX/share/icons/hicolor/256x256/apps/$APP_NAME.png")"
rm -rf "$(stage "$PREFIX/lib/$APP_NAME")"

if [ "$PURGE" -eq 1 ] && [ -z "$DESTDIR" ]; then
    CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/$APP_NAME"
    rm -rf "$CONFIG_DIR"
    printf 'Removed settings: %s\n' "$CONFIG_DIR"
fi

printf 'Uninstalled %s from %s\n' "$APP_NAME" "$(stage "$PREFIX")"
