#!/usr/bin/env python3
"""WiiCompiled GUI entry point.

A small Tkinter front-end for the WiiCompiled Setup binaries.  It does not
bundle, copy or remember the setup binary: the user chooses the platform's
own WiiCompiled Setup binary on every launch.

Core helpers live in wii_core.py, the Tkinter UI in wii_ui.py.
Run with:  python3 wiicompiled_gui.py
"""

from __future__ import annotations

import sys

if __name__ == "__main__" and any(
    arg in ("--version", "-V") for arg in sys.argv[1:]
):
    from wii_core import APP_VERSION

    print(f"WiiCompiled GUI {APP_VERSION}")
    raise SystemExit(0)

try:
    import tkinter  # noqa: F401
except ImportError as exc:  # pragma: no cover - depends on Python install
    print("Tkinter is required. Install it with python3-tk (Debian/Ubuntu), "
          "tk (Arch/Fedora) or the python.org Windows/macOS installer.")
    raise SystemExit(1) from exc

from wii_core import *  # noqa: F401,F403
from wii_core import (  # noqa: F401
    APP_DIR, APP_NAME, APP_TITLE, APP_VERSION,
    ADVANCED_FIELDS, CLI_REFERENCE_LINUX, CLI_REFERENCE_WINDOWS,
    DEFAULT_SETTINGS, LAUNCH_ACTIONS, RELEASES_URL,
)
from wii_ui import MainWindow, main  # noqa: E402,F401

def _self_test() -> int:
    """Headless sanity check used by build scripts and smoke tests."""
    import hashlib
    from wii_core import build_command, check_binary_for_platform

    def emit(message: str, stream=None) -> None:
        stream = stream or sys.stdout
        if stream is not None:
            print(message, file=stream)

    digest = hashlib.sha256(b"wii").hexdigest()
    if len(digest) != 64 or digest != (
        "1d0f7e15d6ed1142469f27e7990673b80dad8ddf273304dbc7681138c8db9a74"
    ):
        emit("hashlib sha256 failed", sys.stderr)
        return 1
    cmd = build_command("linux", "/tmp/WiiCompiled-Setup-x86_64.AppImage",
                        "install", {"game": "/tmp/game.iso", "progress": True})
    if "--progress-json" not in cmd:
        emit("command builder failed", sys.stderr)
        return 1
    emit(f"WiiCompiled GUI {APP_VERSION} self-test OK (sha256={digest[:12]}...)")
    return 0


if __name__ == "__main__":
    if "--self-test" in sys.argv[1:]:
        raise SystemExit(_self_test())
    raise SystemExit(main())
