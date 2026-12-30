#!/usr/bin/env bash
#
# Build self-contained native executables with PyInstaller + Tkinter:
#   dist/linux/WiiCompiled-GUI          (ELF x86-64, single file)
#   dist/linux/WiiCompiled-GUI.AppImage (Linux AppImage, x86-64)
#   dist/windows/WiiCompiled-GUI.exe    (PE32+ x86-64, single file, built under Wine)
#   dist/macos/WiiCompiled-GUI.app      (macOS app bundle, must be built on macOS)
#
# Optional onedir ("fast start") variants:
#   ./build.sh linux-onedir | windows-onedir | macos-onedir | all-onedir
#
# Requirements:
#   Linux build : python3 with tkinter (python3-tk / tk), python3-venv
#                 (PyInstaller is installed into .build/venv-linux, pinned)
#   AppImage    : the Linux build requirements plus network access the first
#                 time (downloads a pinned appimagetool into .build/downloads),
#                 or set APPIMAGETOOL=/path/to/appimagetool to override.
#   Windows build: wine + an X display (or existing Wine prefix) and network
#                  access the first time (downloads the Windows Python
#                  installer and PyInstaller).
#   macOS build : run on macOS with python3 + tkinter + python3-venv.
#
# The GUI never bundles the WiiCompiled Setup binary: each build only accepts the
# setup binary made for its own platform (Linux AppImage / Windows .exe / macOS
# .run) and asks the user for its path on every launch.
#
set -euo pipefail
export PYTHONHASHSEED="${PYTHONHASHSEED:-0}"

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
BUILD="$ROOT/.build"
DIST="$ROOT/dist"
PYTHON="${PYTHON:-python3}"
PYTHON_WIN_VERSION="3.12.10"
PYTHON_WIN_URL="https://www.python.org/ftp/python/${PYTHON_WIN_VERSION}/python-${PYTHON_WIN_VERSION}-amd64.exe"
PYINSTALLER_VERSION="6.22.3"
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
APPIMAGETOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"
REQUIREMENTS="$ROOT/packaging/requirements-build.txt"
VENV="$BUILD/venv-linux"
# Stdlib modules pulled in via lazy/optional imports in pathlib, inspect and
# friends, but never used by this GUI. Excluding them keeps OpenSSL, sockets
# and e-mail/http modules out of the bundle.
# Notes:
# - keep `urllib` and `urllib.parse` -- pathlib imports urllib.parse on
#   Python <= 3.13 (used by the PyInstaller runtime via zipfile).
# - keep `hashlib` for SHA-256 verification, but exclude `_hashlib`/`_ssl` so
#   OpenSSL/libcrypto is not bundled; hashlib falls back to the built-in SHA-2
#   implementation (`_sha2`).
EXCLUDE_MODULES=(
    ssl _ssl _hashlib socket _socket http email ftplib
    urllib.request urllib.error urllib.response urllib.robotparser
    statistics fractions decimal _decimal _pydecimal
    unittest doctest pydoc
)
EXCLUDE_ARGS=()
for _mod in "${EXCLUDE_MODULES[@]}"; do
    EXCLUDE_ARGS+=(--exclude-module "$_mod")
done
unset _mod
# Always use a dedicated Wine prefix so the user's ~/.wine is never touched.
WINEPREFIX="$BUILD/wineprefix"

die() { printf 'build.sh: %s\n' "$*" >&2; exit 1; }

usage() {
    cat <<'EOF'
Usage: ./build.sh [TARGET]   (default: all)

Default targets:
  linux          dist/linux/WiiCompiled-GUI
  linux-appimage dist/linux/WiiCompiled-GUI.AppImage  (alias: appimage)
  windows        dist/windows/WiiCompiled-GUI.exe
  macos          dist/macos/WiiCompiled-GUI.app  (macOS host only)
  all            all native targets for this host (includes Linux AppImage)

Faster-starting onedir targets (a folder instead of one extracted file):
  linux-onedir   dist/linux-onedir/WiiCompiled-GUI/
  windows-onedir dist/windows-onedir/WiiCompiled-GUI/
  macos-onedir   dist/macos-onedir/WiiCompiled-GUI.app  (macOS host only)
  all-onedir     all native onedir targets for this host

Each build only runs the setup binary made for its own platform and never
bundles it. Windows is cross-built under Wine; macOS builds must run on macOS.
EOF
}

TARGET="${1:-all}"
case "$TARGET" in
    linux|linux-appimage|appimage|windows|macos|all|linux-onedir|windows-onedir|macos-onedir|all-onedir) ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

prepare_venv() {
    if [ ! -x "$VENV/bin/python" ]; then
        "$PYTHON" -m venv --system-site-packages "$VENV" ||
            die "could not create a virtualenv (install python3-venv?)"
    fi
    "$VENV/bin/python" -c 'import tkinter' >/dev/null 2>&1 || \
        die "Tkinter is required (install python3-tk on Debian/Ubuntu or tk on Arch/Fedora)"
    if ! "$VENV/bin/python" -c \
        "import PyInstaller; raise SystemExit(PyInstaller.__version__ != '$PYINSTALLER_VERSION')" \
        >/dev/null 2>&1; then
        "$VENV/bin/python" -m pip install --quiet --upgrade pip
        "$VENV/bin/python" -m pip install --quiet -r "$REQUIREMENTS" ||
            die "could not install PyInstaller $PYINSTALLER_VERSION"
    fi
    "$VENV/bin/python" -c \
        "import PyInstaller; raise SystemExit(PyInstaller.__version__ != '$PYINSTALLER_VERSION')" \
        >/dev/null 2>&1 || die "PyInstaller $PYINSTALLER_VERSION is required"
}

build_linux_impl() {
    local mode="$1"
    prepare_venv
    local outp
    if [ "$mode" = onedir ]; then
        outp="$DIST/linux-onedir"
        mkdir -p "$outp"
        "$VENV/bin/python" -m PyInstaller \
            --noconfirm --clean --onedir --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$outp" \
            --workpath "$BUILD/pyinstaller-linux-onedir" \
            --specpath "$BUILD/spec-linux-onedir" \
            "$ROOT/wiicompiled_gui.py"
        printf 'Built %s\n' "$outp/WiiCompiled-GUI/WiiCompiled-GUI"
    else
        outp="$DIST/linux"
        mkdir -p "$outp"
        "$VENV/bin/python" -m PyInstaller \
            --noconfirm --clean --onefile --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$outp" \
            --workpath "$BUILD/pyinstaller-linux" \
            --specpath "$BUILD/spec-linux" \
            "$ROOT/wiicompiled_gui.py"
        printf 'Built %s\n' "$outp/WiiCompiled-GUI"
    fi
}

build_linux() { build_linux_impl onefile; }
build_linux_onedir() { build_linux_impl onedir; }

ensure_appimagetool() {
    if [ -n "${APPIMAGETOOL:-}" ]; then
        [ -x "$APPIMAGETOOL" ] || die "APPIMAGETOOL=$APPIMAGETOOL is not executable"
        printf '%s\n' "$APPIMAGETOOL"
        return
    fi
    local tool="$BUILD/downloads/appimagetool-x86_64.AppImage"
    if [ ! -f "$tool" ]; then
        mkdir -p "$BUILD/downloads"
        curl -fL --retry 3 -o "$tool" "$APPIMAGETOOL_URL" ||
            die "could not download appimagetool (set APPIMAGETOOL=/path/to/appimagetool to use a local copy)"
    fi
    local actual
    actual="$(sha256sum "$tool" | awk '{print $1}')"
    if [ "$actual" != "$APPIMAGETOOL_SHA256" ]; then
        die "appimagetool checksum mismatch: expected $APPIMAGETOOL_SHA256, got $actual (delete $tool and retry)"
    fi
    chmod +x "$tool"
    printf '%s\n' "$tool"
}

build_linux_appimage() {
    [ "$(uname -s)" = "Linux" ] ||
        die "Linux AppImage builds must be made on Linux (current host: $(uname -s))."
    prepare_venv
    local tool
    tool="$(ensure_appimagetool)"
    local stage="$BUILD/appimage"
    local appdir="$stage/AppDir"
    local out="$DIST/linux/WiiCompiled-GUI.AppImage"
    rm -rf "$stage"
    mkdir -p "$stage/dist"
    # Build PyInstaller's onedir layout inside the AppImage: it starts faster
    # than a one-file binary (no inner /tmp extraction on every launch) and
    # compresses slightly smaller inside the squashfs image.
    "$VENV/bin/python" -m PyInstaller \
        --noconfirm --clean --onedir --windowed --optimize 2 \
        --name WiiCompiled-GUI \
        "${EXCLUDE_ARGS[@]}" \
        --distpath "$stage/dist" \
        --workpath "$BUILD/pyinstaller-linux-appimage" \
        --specpath "$BUILD/spec-linux-appimage" \
        "$ROOT/wiicompiled_gui.py"
    mkdir -p "$appdir/usr/bin" "$appdir/usr/share/applications" \
             "$appdir/usr/share/icons/hicolor/256x256/apps"
    cp -a "$stage/dist/WiiCompiled-GUI/." "$appdir/usr/bin/"
    # appimagetool requires an icon. Generate a minimal original placeholder
    # with the standard library instead of shipping third-party artwork.
    "$PYTHON" - "$appdir/wiicompiled-gui.png" <<'ICONPY'
import struct, sys, zlib

size = 256
scale = 2
big = size * scale
bg = (31, 111, 235)
fg = (255, 255, 255)

def inside_round(x, y, lo, hi, radius):
    if x < lo or x >= hi or y < lo or y >= hi:
        return False
    cx = min(max(x, lo + radius), hi - radius - 1)
    cy = min(max(y, lo + radius), hi - radius - 1)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2

def seg_dist2(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    qx, qy = ax + t * dx, ay + t * dy
    return (px - qx) ** 2 + (py - qy) ** 2

pts = [(64, 84), (96, 172), (128, 120), (160, 172), (192, 84)]
radius = 7
mask = [[False] * big for _ in range(big)]
for y in range(big):
    for x in range(big):
        if not inside_round(x, y, 16 * scale, 240 * scale, 48 * scale):
            continue
        for a, b in zip(pts, pts[1:]):
            if seg_dist2(x, y, a[0] * scale, a[1] * scale,
                         b[0] * scale, b[1] * scale) <= (radius * scale) ** 2:
                mask[y][x] = True
                break

rows = []
for y in range(size):
    row = bytearray([0])
    for x in range(size):
        rs = gs = bs = as_ = 0
        for dy in range(scale):
            for dx in range(scale):
                bx, by = x * scale + dx, y * scale + dy
                if not inside_round(bx, by, 16 * scale, 240 * scale, 48 * scale):
                    r = g = b = 0
                elif mask[by][bx]:
                    r, g, b = fg
                else:
                    r, g, b = bg
                rs += r; gs += g; bs += b; as_ += 255 if (r or g or b) else 0
        n = scale * scale
        row += bytes((rs // n, gs // n, bs // n, as_ // n))
    rows.append(bytes(row))

def chunk(kind, data):
    return (struct.pack(">I", len(data)) + kind + data +
            struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff))

raw = zlib.compress(b"".join(rows), 9)
png = (b"\x89PNG\r\n\x1a\n" +
       chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
       chunk(b"IDAT", raw) + chunk(b"IEND", b""))
with open(sys.argv[1], "wb") as handle:
    handle.write(png)
ICONPY
    cp "$appdir/wiicompiled-gui.png" "$appdir/.DirIcon"
    cp "$appdir/wiicompiled-gui.png" \
       "$appdir/usr/share/icons/hicolor/256x256/apps/wiicompiled-gui.png"
    cat > "$appdir/wiicompiled-gui.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=WiiCompiled GUI
Comment=Front-end for the WiiCompiled Setup binaries
Exec=WiiCompiled-GUI
Icon=wiicompiled-gui
Terminal=false
Categories=Game;Utility;
DESKTOP
    cp "$appdir/wiicompiled-gui.desktop" \
       "$appdir/usr/share/applications/wiicompiled-gui.desktop"
    cat > "$appdir/AppRun" <<'APPRUN'
#!/bin/sh
set -eu
HERE="${APPDIR:-$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)}"
exec "$HERE/usr/bin/WiiCompiled-GUI" "$@"
APPRUN
    chmod +x "$appdir/AppRun" "$appdir/usr/bin/WiiCompiled-GUI"
    mkdir -p "$DIST/linux"
    ARCH=x86_64 "$tool" --appimage-extract-and-run --no-appstream \
        "$appdir" "$out"
    printf 'Built %s\n' "$out"
}

prepare_windows_python() {
    command -v wine >/dev/null 2>&1 || die "wine is required to build the Windows .exe on Linux"
    export WINEPREFIX WINEDEBUG="${WINEDEBUG:--all}"
    # Wine's registry does not advertise Python's Tcl/Tk directories to _tkinter,
    # so point it at the Windows paths explicitly. (Any Linux TCL_LIBRARY/
    # TK_LIBRARY in the caller's environment must not leak into Wine Python.)
    export TCL_LIBRARY='C:\Python312\tcl\tcl8.6'
    export TK_LIBRARY='C:\Python312\tcl\tk8.6'

    local winpy="$WINEPREFIX/drive_c/Python312/python.exe"
    if [ ! -f "$winpy" ]; then
        mkdir -p "$BUILD/downloads" "$WINEPREFIX"
        local installer="$BUILD/downloads/python-${PYTHON_WIN_VERSION}-amd64.exe"
        if [ ! -f "$installer" ]; then
            curl -fL --retry 3 -o "$installer" "$PYTHON_WIN_URL" ||
                die "could not download the Windows Python installer"
        fi
        wineboot -i >/dev/null 2>&1 || true
        wine "$installer" /quiet InstallAllUsers=0 'TargetDir=C:\Python312' \
            Include_test=0 Include_launcher=0 Include_tcltk=1 Include_pip=1 \
            PrependPath=0 Shortcuts=0 \
            >"$BUILD/wine-python-install.log" 2>&1
        [ -f "$winpy" ] || die "Windows Python install under Wine failed (see $BUILD/wine-python-install.log)"
    fi

    wine "$winpy" -c 'import tkinter' >/dev/null 2>&1 ||
        die "Windows Python is missing Tkinter (needed to bundle the GUI)"
    if ! wine "$winpy" -c \
        "import PyInstaller; raise SystemExit(PyInstaller.__version__ != '$PYINSTALLER_VERSION')" \
        >/dev/null 2>&1; then
        wine "$winpy" -m pip install --no-warn-script-location \
            --disable-pip-version-check --quiet --upgrade pip \
            >"$BUILD/wine-pip.log" 2>&1 || true
        wine "$winpy" -m pip install --no-warn-script-location \
            --disable-pip-version-check --quiet "pyinstaller==$PYINSTALLER_VERSION" \
            >"$BUILD/wine-pip.log" 2>&1 ||
            die "could not install PyInstaller $PYINSTALLER_VERSION into the Windows Python (see $BUILD/wine-pip.log)"
    fi
    wine "$winpy" -c \
        "import PyInstaller; raise SystemExit(PyInstaller.__version__ != '$PYINSTALLER_VERSION')" \
        >/dev/null 2>&1 || die "PyInstaller $PYINSTALLER_VERSION is required in the Windows Python"
}

build_windows_impl() {
    local mode="$1"
    prepare_windows_python
    export WINEPREFIX WINEDEBUG="${WINEDEBUG:--all}"
    export TCL_LIBRARY='C:\Python312\tcl\tcl8.6'
    export TK_LIBRARY='C:\Python312\tcl\tk8.6'
    local winpy="$WINEPREFIX/drive_c/Python312/python.exe"
    local wroot='Z:\'"${ROOT#/}"
    wroot="${wroot//\//\\}"

    if [ "$mode" = onedir ]; then
        mkdir -p "$DIST/windows-onedir"
        wine "$winpy" -m PyInstaller \
            --noconfirm --clean --onedir --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$wroot\\dist\\windows-onedir" \
            --workpath "$wroot\\.build\\pyinstaller-windows-onedir" \
            --specpath "$wroot\\.build\\spec-windows-onedir" \
            "$wroot\\wiicompiled_gui.py"
        printf 'Built %s\n' "$DIST/windows-onedir/WiiCompiled-GUI/WiiCompiled-GUI.exe"
    else
        mkdir -p "$DIST/windows"
        wine "$winpy" -m PyInstaller \
            --noconfirm --clean --onefile --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$wroot\\dist\\windows" \
            --workpath "$wroot\\.build\\pyinstaller-windows" \
            --specpath "$wroot\\.build\\spec-windows" \
            "$wroot\\wiicompiled_gui.py"
        printf 'Built %s\n' "$DIST/windows/WiiCompiled-GUI.exe"
    fi
}

build_windows() { build_windows_impl onefile; }
build_windows_onedir() { build_windows_impl onedir; }

build_macos_impl() {
    local mode="$1"
    [ "$(uname -s)" = "Darwin" ] ||
        die "macOS builds must be made on macOS (PyInstaller cannot cross-compile them from $(uname -s))."
    prepare_venv
    if [ "$mode" = onedir ]; then
        mkdir -p "$DIST/macos-onedir"
        "$VENV/bin/python" -m PyInstaller \
            --noconfirm --clean --onedir --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$DIST/macos-onedir" \
            --workpath "$BUILD/pyinstaller-macos-onedir" \
            --specpath "$BUILD/spec-macos-onedir" \
            "$ROOT/wiicompiled_gui.py"
        printf 'Built %s\n' "$DIST/macos-onedir/WiiCompiled-GUI.app"
    else
        mkdir -p "$DIST/macos"
        "$VENV/bin/python" -m PyInstaller \
            --noconfirm --clean --onefile --windowed --optimize 2 \
            --name WiiCompiled-GUI \
            "${EXCLUDE_ARGS[@]}" \
            --distpath "$DIST/macos" \
            --workpath "$BUILD/pyinstaller-macos" \
            --specpath "$BUILD/spec-macos" \
            "$ROOT/wiicompiled_gui.py"
        printf 'Built %s\n' "$DIST/macos/WiiCompiled-GUI.app"
    fi
}

build_macos() { build_macos_impl onefile; }
build_macos_onedir() { build_macos_impl onedir; }

case "$TARGET" in
    linux) build_linux ;;
    linux-appimage|appimage) build_linux_appimage ;;
    windows) build_windows ;;
    macos) build_macos ;;
    linux-onedir) build_linux_onedir ;;
    windows-onedir) build_windows_onedir ;;
    macos-onedir) build_macos_onedir ;;
    all)
        build_linux
        if [ "$(uname -s)" = "Linux" ]; then
            build_linux_appimage
        fi
        build_windows
        if [ "$(uname -s)" = "Darwin" ]; then
            build_macos
        else
            printf 'Skipping macOS build (must be built on macOS).\n'
        fi
        ;;
    all-onedir)
        build_linux_onedir
        build_windows_onedir
        if [ "$(uname -s)" = "Darwin" ]; then
            build_macos_onedir
        else
            printf 'Skipping macOS build (must be built on macOS).\n'
        fi
        ;;
esac
