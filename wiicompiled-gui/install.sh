#!/usr/bin/env bash
#
# Install wiicompiled-gui as a normal desktop application while keeping the source
# runnable with: python3 wiicompiled_gui.py
#
set -euo pipefail

APP_NAME="wiicompiled-gui"
APP_TITLE="WiiCompiled GUI"
SRC_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"

MODE="user"
MODE_SET=0
PREFIX=""
SKIP_DEPS=0

usage() {
    cat <<'EOF'
Usage: ./install.sh [options]

Installs wiicompiled-gui, its launcher and desktop entry. The Python source
stays runnable from the project folder with: python3 wiicompiled_gui.py

Options:
  --user              Install for the current user (default).
  --system            Install system-wide (usually needs sudo; default with sudo).
  --prefix PATH       Install under PATH instead of ~/.local or /usr/local.
  --skip-deps         Do not check for python3/Tkinter (useful for packaging).
  -h, --help          Show this help.

Environment:
  PYTHON=/path/to/python   Python interpreter to embed in the launcher.
  DESTDIR=/staging/root    Stage files under this directory (packaging).
EOF
}

die() {
    printf 'install.sh: %s\n' "$*" >&2
    exit 1
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --user) MODE="user"; MODE_SET=1 ;;
        --system) MODE="system"; MODE_SET=1 ;;
        --prefix)
            [ "$#" -ge 2 ] || die "--prefix needs a path"
            PREFIX="$2"; shift ;;
        --prefix=*) PREFIX="${1#*=}" ;;
        --skip-deps) SKIP_DEPS=1 ;;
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
    die "system install needs root; run: sudo $0 --system"
fi

APP_DIR="$PREFIX/lib/$APP_NAME"
BIN_DIR="$PREFIX/bin"
DESKTOP_DIR="$PREFIX/share/applications"
LAUNCHER="$BIN_DIR/$APP_NAME"
DESKTOP_FILE="$DESKTOP_DIR/$APP_NAME.desktop"

stage() { printf '%s%s' "$DESTDIR" "$1"; }

[ -f "$SRC_DIR/wiicompiled_gui.py" ] || die "wiicompiled_gui.py was not found next to this script"

if [ -n "${PYTHON:-}" ]; then
    command -v "$PYTHON" >/dev/null 2>&1 || die "PYTHON=$PYTHON was not found"
    PYTHON_BIN="$(command -v "$PYTHON")"
else
    command -v python3 >/dev/null 2>&1 || die "python3 was not found; install Python 3 first"
    PYTHON_BIN="$(command -v python3)"
fi
case "$PYTHON_BIN" in
    /*) ;;
    *) PYTHON_BIN="$(CDPATH= cd -- "$(dirname -- "$PYTHON_BIN")" && printf '%s/%s' "$PWD" "$(basename -- "$PYTHON_BIN")")" ;;
esac

if [ "$SKIP_DEPS" -eq 0 ]; then
    if ! "$PYTHON_BIN" -c 'import tkinter' >/dev/null 2>&1; then
        cat >&2 <<EOF
install.sh: Tkinter is missing for $PYTHON_BIN

Install it with your package manager, for example:
  Arch / CachyOS / Manjaro : sudo pacman -S tk
  Debian / Ubuntu          : sudo apt install python3-tk
  Fedora                   : sudo dnf install python3-tkinter
  openSUSE                 : sudo zypper install python3-tk

Or install with a virtual environment using system site packages and pass its interpreter:
  python3 -m venv --system-site-packages .venv
  PYTHON=.venv/bin/python ./install.sh --user
EOF
        exit 1
    fi
fi

if [ -n "$DESTDIR" ]; then
    mkdir -p "$(stage "$APP_DIR")" "$(stage "$BIN_DIR")" "$(stage "$DESKTOP_DIR")"
else
    install -d "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR"
fi

for module in wiicompiled_gui.py wii_core.py wii_ui.py; do
    [ -f "$SRC_DIR/$module" ] || die "$module was not found next to this script"
    install -m 0644 "$SRC_DIR/$module" "$(stage "$APP_DIR/$module")"
done
if [ -f "$SRC_DIR/README.md" ]; then
    install -m 0644 "$SRC_DIR/README.md" "$(stage "$APP_DIR/README.md")"
fi

{
    printf '#!/usr/bin/env bash\n'
    printf 'exec %q %q "$@"\n' "$PYTHON_BIN" "$APP_DIR/wiicompiled_gui.py"
} > "$(stage "$LAUNCHER")"
chmod 0755 "$(stage "$LAUNCHER")"

cat > "$(stage "$DESKTOP_FILE")" <<EOF
[Desktop Entry]
Type=Application
Name=$APP_TITLE
Comment=Front-end for the WiiCompiled Setup binaries
Exec=$APP_NAME
Terminal=false
Categories=Game;Utility;
EOF
chmod 0644 "$(stage "$DESKTOP_FILE")"

if [ -z "$DESTDIR" ]; then
    command -v update-desktop-database >/dev/null 2>&1 && \
        update-desktop-database "$DESKTOP_DIR" >/dev/null 2>&1 || true
fi

printf 'Installed %s (%s)\n' "$APP_NAME" "$APP_TITLE"
printf '  Launcher: %s\n' "$(stage "$LAUNCHER")"
printf '  Desktop entry: %s\n' "$(stage "$DESKTOP_FILE")"
printf 'Run it with: %s\n' "$APP_NAME"
