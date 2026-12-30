#!/usr/bin/env python3
"""Platform rules, command building, process/probe helpers and settings for
WiiCompiled GUI.  This module has no GUI dependencies so it can be tested
without a display."""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shlex
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime

APP_NAME = "wiicompiled-gui"
APP_TITLE = "WiiCompiled GUI"
APP_VERSION = "1.2"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
RELEASES_URL = "https://github.com/patchzyy/Wiicompiled/releases"

# The WiiCompiled Setup binary path is intentionally NOT stored: it is never
# bundled, copied or remembered by the GUI. The user selects it on every launch.
DEFAULT_SETTINGS = {
    "game": "",
    "retro_dir": "",
    "payload_mode": "download",
    "install_dir": "",
    "portable": False,
    "force_clean": False,
    "workspace": "",
    "translator_bin": "",
    "disc_tool_bin": "",
    "cc": "",
    "cxx": "",
    "fuse_ld": "",
    "cmake": "",
    "ninja": "",
    "native_prebuilt_dir": "",
    "sysroot": "",
    "autoscroll": True,
}

# Advanced Linux/macOS install flags exposed in the collapsible section.
# (settings key, label, browse mode or None, placeholder/tooltip)
ADVANCED_FIELDS = [
    ("workspace", "Workspace (--workspace)", "dir",
     "Override the writable workspace cache directory"),
    ("translator_bin", "Translator binary (--translator-bin)", "file",
     "Override the bundled translator-cli"),
    ("disc_tool_bin", "Disc tool (--disc-tool-bin)", "file",
     "Override the bundled nodtool binary"),
    ("cc", "C compiler (--cc)", "file", "Override the bundled clang"),
    ("cxx", "C++ compiler (--cxx)", "file", "Override the bundled clang++"),
    ("fuse_ld", "Linker (--fuse-ld)", None, "Name or path, for example: lld"),
    ("cmake", "CMake (--cmake)", "file", "Override the bundled cmake"),
    ("ninja", "Ninja (--ninja)", "file", "Override the bundled ninja"),
    ("native_prebuilt_dir", "Native prebuilt dir (--native-prebuilt-dir)", "dir",
     "Override the bundled aurora/third-party prebuilt package"),
    ("sysroot", "Sysroot (--sysroot)", "dir", "Optional CMake sysroot"),
]

CLI_REFERENCE_LINUX = """\
WiiCompiled Setup — Linux / macOS command set

  wiicompiled-setup --version

  wiicompiled-setup install [--game ISO_PATH] [--install-dir DIR]
      [--retro-dir DIR {--download-retro-wfc-payload | --skip-retro-wfc-payload}]
      [--force-clean-build] [--translator-bin PATH] [--disc-tool-bin PATH]
      [--cc PATH] [--cxx PATH] [--fuse-ld NAME_OR_PATH] [--cmake PATH] [--ninja PATH]
      [--native-prebuilt-dir DIR] [--sysroot PATH] [--progress-json] [--workspace DIR]

  wiicompiled-setup uninstall
  wiicompiled-setup launch-base
  wiicompiled-setup launch-retro
  wiicompiled-setup check-products

Notes:
• --retro-dir accepts the RetroRewind6 folder or its parent. When it is given,
  exactly one of --download-retro-wfc-payload or --skip-retro-wfc-payload is required.
• --game is optional in the raw CLI (it can reuse already-extracted assets), but
  this GUI requires a disc image for installs.
• --progress-json makes the setup emit one JSON object per line on stdout; this
  GUI reads those events to drive the progress bar and log.
• The AppImage/.run launcher injects --workspace and the bundled tool paths
  itself; leave Advanced options empty unless you need to override them.
• If an AppImage cannot use FUSE, it is retried with APPIMAGE_EXTRACT_AND_RUN=1.
• launch-base / launch-retro wait until the game exits.
"""

CLI_REFERENCE_WINDOWS = """\
WiiCompiled Setup — Windows command set

  WiiCompiled-Setup.exe --version

  WiiCompiled-Setup.exe --silent --game <image> --install-dir <dir>
      [--retro-dir <folder>]
      (--download-retro-wfc-payload | --skip-retro-wfc-payload)
      [--portable] [--progress-json]

  WiiCompiled-Setup.exe --verify-inputs --game <image> [--retro-dir <folder>]
      [--progress-json]
  WiiCompiled-Setup.exe --check-products [--install-dir <dir>]
      [--retro-dir <folder>] [--progress-json]
  WiiCompiled-Setup.exe --repair-products --install-dir <dir> --retro-dir <folder>
      (--download-retro-wfc-payload | --skip-retro-wfc-payload) [--progress-json]
  WiiCompiled-Setup.exe --launch-retro | --launch-base
  WiiCompiled-Setup.exe --uninstall --install-dir <dir>
  WiiCompiled-Setup.exe --uninstall-worker --install-dir <dir>  (spawned by --uninstall)

Notes:
• --retro-dir accepts the RetroRewind6 folder or its parent. When it is given,
  exactly one of --download-retro-wfc-payload or --skip-retro-wfc-payload is required.
• --portable requires --install-dir; the parent folder becomes the portable root.
• --check-products exits with 2 when a rebuild/repair is required (not an error);
  its --progress-json output includes a "products" report.
• --progress-json makes the setup emit one JSON object per line on stdout; this
  GUI reads those events to drive the progress bar and log.
• --launch-base / --launch-retro use the setup copied into the install directory
  when it exists; this GUI prefers that installed copy automatically.
"""

LAUNCH_ACTIONS = {"launch_base", "launch_retro"}

FUSE_ERROR_MARKERS = (
    "libfuse",
    "cannot mount appimage",
    "fuse setup",
    "fusermount",
    "failed to mount appimage",
    "appimage extract_and_run",
)

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


# ---------------------------------------------------------------------------
# small platform / config helpers
# ---------------------------------------------------------------------------
def config_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, APP_NAME)
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~/Library/Application Support"), APP_NAME)
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_NAME)


def settings_path() -> str:
    return os.path.join(config_dir(), "settings.json")


def load_settings() -> dict:
    data = dict(DEFAULT_SETTINGS)
    try:
        with open(settings_path(), "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            data.update(loaded)
    except (OSError, ValueError):
        pass
    # Drop keys saved by older versions that remembered the setup binary.
    for legacy in ("binary", "binary_version"):
        data.pop(legacy, None)
    return data


def save_settings(data: dict) -> None:
    path = settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp = path + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(temp, path)
    except OSError:
        pass


def host_platform() -> str:
    """The platform this build runs on: linux, windows or macos."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


# Each build accepts exactly one kind of WiiCompiled Setup binary: the one made
# for its own operating system. The setup binary is never bundled with the GUI.
PLATFORM_RULES = {
    "linux": {
        "name": "Linux",
        "label": "Linux AppImage",
        "cli": "Linux CLI (AppImage)",
        "suffix": ".appimage",
        "expected": "Linux AppImage (WiiCompiled-Setup-*.AppImage)",
        "placeholder": "/path/to/WiiCompiled-Setup-x86_64.AppImage",
        "filter": "WiiCompiled Setup AppImage (WiiCompiled-Setup-*.AppImage WiiCompiled-Setup-*.appimage)",
        "names": ("WiiCompiled-Setup-x86_64.AppImage",
                  "WiiCompiled-Setup-aarch64.AppImage"),
        "formats": "Linux build — accepts only the Linux AppImage:\n"
                   "WiiCompiled-Setup-x86_64.AppImage / WiiCompiled-Setup-aarch64.AppImage",
    },
    "windows": {
        "name": "Windows",
        "label": "Windows .exe",
        "cli": "Windows CLI (.exe)",
        "suffix": ".exe",
        "expected": "Windows executable (WiiCompiled-Setup.exe)",
        "placeholder": r"C:\Users\<you>\Downloads\WiiCompiled-Setup.exe",
        "filter": "WiiCompiled Setup for Windows (WiiCompiled-Setup.exe)",
        "names": ("WiiCompiled-Setup.exe", "wiicompiled-setup.exe"),
        "formats": "Windows build — accepts only the Windows .exe:\n"
                   "WiiCompiled-Setup.exe",
    },
    "macos": {
        "name": "macOS",
        "label": "macOS binary",
        "cli": "macOS CLI (.run)",
        "suffix": ".run",
        "expected": "macOS binary (WiiCompiled-Setup-macos.run)",
        "placeholder": "/path/to/WiiCompiled-Setup-macos.run",
        "filter": "WiiCompiled Setup for macOS (WiiCompiled-Setup-macos.run)",
        "names": ("WiiCompiled-Setup-macos.run",),
        "formats": "macOS build — accepts only the macOS binary:\n"
                   "WiiCompiled-Setup-macos.run",
    },
}


def platform_rule(platform: str | None = None) -> dict:
    return PLATFORM_RULES[platform or host_platform()]


def host_variant(platform: str | None = None) -> str:
    """The .exe setup uses flag commands (--silent); Linux/macOS use subcommands."""
    return "windows" if (platform or host_platform()) == "windows" else "linux"


def detect_variant(binary_path: str = "") -> str:
    """Command style follows the host build; each build accepts only its own binary."""
    return host_variant()


def _path_basename(path: str) -> str:
    """Basename that also works for Windows-style paths on POSIX hosts."""
    return os.path.basename(path.replace("\\", "/").rstrip("/"))


def _same_path(first: str, second: str) -> bool:
    if not first or not second:
        return False
    try:
        return os.path.samefile(first, second)
    except OSError:
        pass
    try:
        a = os.path.normcase(os.path.realpath(os.path.abspath(first)))
        b = os.path.normcase(os.path.realpath(os.path.abspath(second)))
    except OSError:
        return False
    return a == b


def is_self_binary(path: str) -> bool:
    """True when path is this GUI executable/AppImage itself."""
    if not path:
        return False
    candidates = [
        sys.executable,
        sys.argv[0] if sys.argv else "",
        os.environ.get("APPIMAGE", ""),
    ]
    for candidate in candidates:
        if candidate and _same_path(path, candidate):
            return True
    return False


def is_gui_binary(path: str) -> bool:
    """True for this GUI app itself, including renamed copies of it."""
    if is_self_binary(path):
        return True
    name = _path_basename(path).lower()
    return name.startswith("wiicompiled-gui")


def _is_linux_setup_appimage_name(name: str) -> bool:
    prefix = "wiicompiled-setup-"
    suffix = ".appimage"
    return (
        name.startswith(prefix)
        and name.endswith(suffix)
        and len(name) > len(prefix) + len(suffix)
    )


def check_binary_for_platform(path: str, platform: str | None = None) -> str | None:
    """Return an error message if path is not the setup binary type for platform."""
    platform = platform or host_platform()
    rule = PLATFORM_RULES[platform]
    low = path.lower()
    name = _path_basename(path).lower()

    if is_gui_binary(path):
        return (
            "That is the WiiCompiled GUI application itself, not the "
            f"WiiCompiled Setup binary. This {rule['name']} build only accepts "
            f"the {rule['expected']}."
        )

    if platform == "linux":
        if name.endswith(".appimage"):
            if _is_linux_setup_appimage_name(name):
                return None
            return (
                "That AppImage is not a WiiCompiled Setup binary. This Linux "
                "build only accepts the Linux AppImage "
                "(WiiCompiled-Setup-*.AppImage, for example "
                "WiiCompiled-Setup-x86_64.AppImage)."
            )
        if low.endswith((".zip", ".7z", ".tar.gz", ".tgz")):
            return (
                f"That is an archive, not the runnable setup. This {rule['name']} build "
                f"only accepts the {rule['expected']}."
            )
        if low.endswith((".exe", ".run")):
            return (
                "That is the WiiCompiled Setup for Windows or macOS, not Linux. "
                "This Linux build only accepts the Linux AppImage "
                "(WiiCompiled-Setup-x86_64.AppImage or WiiCompiled-Setup-aarch64.AppImage)."
            )
        return (
            "This Linux build only accepts the Linux AppImage "
            "(WiiCompiled-Setup-*.AppImage)."
        )

    if platform == "windows":
        if low.endswith((".zip", ".7z", ".tar.gz", ".tgz")):
            return (
                f"That is an archive, not the runnable setup. This {rule['name']} build "
                f"only accepts the {rule['expected']}."
            )
        if name == "wiicompiled-setup.exe":
            return None
        if name.endswith(".exe"):
            return (
                "That .exe is not a WiiCompiled Setup binary. This Windows "
                "build only accepts the Windows executable WiiCompiled-Setup.exe."
            )
        if low.endswith(".pkg"):
            return (
                "That is an installer package, not the runnable setup. This Windows "
                "build only accepts WiiCompiled-Setup.exe."
            )
        return (
            "This Windows build only accepts the Windows executable "
            "WiiCompiled-Setup.exe. AppImage and macOS .run binaries are not "
            "supported by the Windows build."
        )

    if name == "wiicompiled-setup-macos.run":
        return None
    if low.endswith(".run"):
        return (
            "That .run file is not a WiiCompiled Setup binary. This macOS "
            "build only accepts WiiCompiled-Setup-macos.run."
        )
    if low.endswith((".zip", ".7z", ".tar.gz", ".tgz")):
        return (
            f"That is an archive, not the runnable setup. This {rule['name']} build "
            f"only accepts the {rule['expected']}."
        )
    if low.endswith(".pkg"):
        return (
            "That is an installer package, not the runnable binary. This macOS "
            "build only accepts WiiCompiled-Setup-macos.run."
        )
    return (
        "This macOS build only accepts the macOS binary "
        "WiiCompiled-Setup-macos.run. AppImage, .pkg and .exe files are not "
        "supported by the macOS build."
    )


def base_command(binary_path: str) -> list[str]:
    expanded = binary_path
    # Keep Windows drive paths intact (e.g. in command-builder tests on another host).
    if not (os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", expanded)):
        expanded = os.path.abspath(os.path.expanduser(expanded))
    return [expanded]


def ensure_executable(binary_path: str) -> bool:
    """Set the executable bit on POSIX runnable binaries (AppImages/.run often lack it)."""
    if os.name == "nt":
        return False
    if not binary_path.lower().endswith((".appimage", ".run")):
        return False
    if os.access(binary_path, os.X_OK):
        return False
    mode = os.stat(binary_path).st_mode
    os.chmod(binary_path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return True


def default_install_dir(variant: str, has_retro: bool) -> str:
    if variant == "windows":
        base = os.environ.get("LOCALAPPDATA")
        if not base:
            base = os.path.join(os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "Programs", "WiiCompiled")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    profile = "RetroRewind" if has_retro else "Base"
    return os.path.join(base, "WiiCompiled", "Install", profile)


def expand_path(text: str) -> str:
    value = text.strip()
    if not value:
        return ""
    if value.startswith("~"):
        value = os.path.expanduser(value)
    # Leave Windows drive paths untouched (e.g. command-builder tests on another host).
    if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", value):
        return value
    return os.path.abspath(value)


def display_command(cmd: list[str]) -> str:
    if os.name == "nt":
        return subprocess.list2cmdline(cmd)
    return shlex.join(cmd)


def launch_binary_for(variant: str, binary_path: str, install_dir: str) -> str:
    """On Windows, launch commands work from the setup copied into the install dir."""
    if variant == "windows" and install_dir:
        installed = os.path.join(install_dir, "WiiCompiled-Setup.exe")
        if os.path.isfile(installed):
            return installed
    return binary_path


def build_command(variant: str, binary_path: str, action: str, cfg: dict) -> list[str]:
    """Build the exact argv for one WiiCompiled Setup command."""
    base = base_command(binary_path)
    payload = cfg.get("payload_mode", "download")
    payload_flag = ("--download-retro-wfc-payload" if payload != "skip"
                    else "--skip-retro-wfc-payload")
    game = cfg.get("game", "")
    retro = cfg.get("retro_dir", "")
    install_dir = cfg.get("install_dir", "")
    progress = cfg.get("progress", True)

    if action == "version":
        return base + ["--version"]

    if variant == "windows":
        if action == "install":
            cmd = base + ["--silent"]
            if game:
                cmd += ["--game", game]
            if install_dir:
                cmd += ["--install-dir", install_dir]
            if retro:
                cmd += ["--retro-dir", retro, payload_flag]
            if cfg.get("portable"):
                cmd += ["--portable"]
            if progress:
                cmd += ["--progress-json"]
            return cmd
        if action == "verify":
            cmd = base + ["--verify-inputs"]
            if game:
                cmd += ["--game", game]
            if retro:
                cmd += ["--retro-dir", retro]
            if progress:
                cmd += ["--progress-json"]
            return cmd
        if action == "check":
            cmd = base + ["--check-products"]
            if install_dir:
                cmd += ["--install-dir", install_dir]
            if retro:
                cmd += ["--retro-dir", retro]
            if progress:
                cmd += ["--progress-json"]
            return cmd
        if action == "repair":
            cmd = base + ["--repair-products"]
            if install_dir:
                cmd += ["--install-dir", install_dir]
            if retro:
                cmd += ["--retro-dir", retro, payload_flag]
            if progress:
                cmd += ["--progress-json"]
            return cmd
        if action == "launch_base":
            return base + ["--launch-base"]
        if action == "launch_retro":
            return base + ["--launch-retro"]
        if action == "uninstall":
            cmd = base + ["--uninstall"]
            if install_dir:
                cmd += ["--install-dir", install_dir]
            return cmd
        raise ValueError(f"Unknown action: {action}")

    # Linux / macOS command set (AppImage, .run, wiicompiled-setup)
    if action == "install":
        cmd = base + ["install"]
        if game:
            cmd += ["--game", game]
        if install_dir:
            cmd += ["--install-dir", install_dir]
        if retro:
            cmd += ["--retro-dir", retro, payload_flag]
        if cfg.get("force_clean"):
            cmd += ["--force-clean-build"]
        for key, flag in (
            ("workspace", "--workspace"),
            ("translator_bin", "--translator-bin"),
            ("disc_tool_bin", "--disc-tool-bin"),
            ("cc", "--cc"),
            ("cxx", "--cxx"),
            ("fuse_ld", "--fuse-ld"),
            ("cmake", "--cmake"),
            ("ninja", "--ninja"),
            ("native_prebuilt_dir", "--native-prebuilt-dir"),
            ("sysroot", "--sysroot"),
        ):
            value = cfg.get(key, "")
            if value:
                cmd += [flag, value]
        if progress:
            cmd += ["--progress-json"]
        return cmd
    if action == "check":
        return base + ["check-products"]
    if action == "launch_base":
        return base + ["launch-base"]
    if action == "launch_retro":
        return base + ["launch-retro"]
    if action == "uninstall":
        return base + ["uninstall"]
    raise ValueError(f"Unknown action: {action}")


def parse_ndjson_line(line: str) -> dict | None:
    text = line.strip()
    if not text.startswith("{"):
        return None
    try:
        obj = json.loads(text)
    except (ValueError, TypeError):
        return None
    if isinstance(obj, dict) and obj.get("type") in ("progress", "result", "products"):
        return obj
    return None


def format_products_report(obj: dict) -> str:
    lines = []
    install_dir = obj.get("installDir") or obj.get("install_dir") or ""
    if install_dir:
        lines.append(f"Install directory: {install_dir}")
    for key, label in (("base", "base"), ("retroRewind", "retro-rewind")):
        item = obj.get(key)
        if isinstance(item, dict):
            status = item.get("status", "?")
            detail = (item.get("detail") or "").strip()
            line = f"  {label}: {status}"
            if detail:
                line += f" — {detail}"
            lines.append(line)
    rebuild = obj.get("rebuildRequired")
    if rebuild is not None:
        lines.append(f"  Rebuild required: {'yes' if rebuild else 'no'}")
    version = obj.get("setupVersion")
    if version:
        lines.append(f"  Setup version: {version}")
    return "\n".join(lines) if lines else json.dumps(obj, indent=2)


# ---------------------------------------------------------------------------
# AppImage FUSE detection / SHA-256
# ---------------------------------------------------------------------------
def looks_like_fuse_error(text: str) -> bool:
    low = (text or "").lower()
    return any(marker in low for marker in FUSE_ERROR_MARKERS)


def file_sha256(path: str, cancel_event: threading.Event | None = None) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise ProbeCancelled("Cancelled")
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Windows Job Object helpers (process-tree cleanup)
# ---------------------------------------------------------------------------
if os.name == "nt":  # pragma: no cover - exercised on Windows only
    import ctypes
    from ctypes import wintypes

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JobObjectExtendedLimitInformation = 9
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_TERMINATE = 0x0001

    def _win_kernel32():
        """Return kernel32 with explicit prototypes (handles are 64-bit on x64)."""
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.SetInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD
        ]
        k32.SetInformationJobObject.restype = wintypes.BOOL
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k32.AssignProcessToJobObject.restype = wintypes.BOOL
        k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k32.TerminateJobObject.restype = wintypes.BOOL
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        k32.CloseHandle.restype = wintypes.BOOL
        k32.CreateEventW.argtypes = [
            ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR
        ]
        k32.CreateEventW.restype = wintypes.HANDLE
        k32.SetEvent.argtypes = [wintypes.HANDLE]
        k32.SetEvent.restype = wintypes.BOOL
        return k32

    class WindowsJob:
        """Job object for a process tree.

        With kill_on_close=True (the default) closing the last handle also
        terminates any descendants that are still running.  Background workers
        (notably the Windows uninstall helper spawned by --uninstall) use
        kill_on_close=False so they can outlive the setup process; explicit
        cancellation still terminates the whole job tree.
        """

        def __init__(self, kill_on_close: bool = True):
            self.handle = None
            self.assigned = False
            self.kill_on_close = kill_on_close
            self._lock = threading.Lock()
            kernel32 = _win_kernel32()
            handle = kernel32.CreateJobObjectW(None, None)
            if not handle:
                return
            if kill_on_close:
                info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                ok = kernel32.SetInformationJobObject(
                    handle,
                    JobObjectExtendedLimitInformation,
                    ctypes.byref(info),
                    ctypes.sizeof(info),
                )
                if not ok:
                    kernel32.CloseHandle(handle)
                    return
            self.handle = handle

        def assign(self, proc: subprocess.Popen) -> bool:
            with self._lock:
                handle = self.handle
            if not handle:
                return False
            kernel32 = _win_kernel32()
            proc_handle = kernel32.OpenProcess(
                PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, proc.pid
            )
            if not proc_handle:
                return False
            try:
                ok = bool(kernel32.AssignProcessToJobObject(handle, proc_handle))
                if ok:
                    with self._lock:
                        self.assigned = True
                return ok
            finally:
                kernel32.CloseHandle(proc_handle)

        def terminate(self, code: int = 1) -> bool:
            with self._lock:
                handle = self.handle
                assigned = self.assigned
            if not handle or not assigned:
                return False
            return bool(_win_kernel32().TerminateJobObject(handle, code))

        def close(self) -> None:
            with self._lock:
                handle = self.handle
                self.handle = None
            if handle:
                try:
                    _win_kernel32().CloseHandle(handle)
                except Exception:
                    pass
else:
    class WindowsJob:  # pragma: no cover - placeholder on non-Windows hosts
        handle = None
        assigned = False

        def __init__(self, kill_on_close: bool = True):
            self.kill_on_close = kill_on_close

        def assign(self, proc) -> bool:
            return False

        def terminate(self, code: int = 1) -> bool:
            return False

        def close(self) -> None:
            return None


def _windows_creationflags() -> int:
    return CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP


def kill_process_tree(proc: subprocess.Popen, job=None) -> None:
    """Kill a process and all of its children (best effort, never raises)."""
    if proc is None:
        return
    if os.name == "nt":  # pragma: no cover - Windows only
        terminated = False
        if job is not None:
            try:
                terminated = job.terminate()
            except Exception:
                terminated = False
        try:
            proc.kill()
        except OSError:
            pass
        if not terminated:
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                    timeout=10,
                )
            except Exception:
                pass
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# binary --version probe
# ---------------------------------------------------------------------------
class ProbeCancelled(RuntimeError):
    pass


def probe_binary(binary_path: str, timeout: float = 60.0,
                 env_extra: dict | None = None,
                 cancel_event: threading.Event | None = None,
                 proc_holder: dict | None = None) -> str:
    """Run '<binary> --version' and return the reported version line.

    Runs without a console window on Windows and kills the whole process tree
    on timeout or cancellation.
    """
    if cancel_event is not None and cancel_event.is_set():
        raise ProbeCancelled("Cancelled")
    if is_gui_binary(binary_path):
        raise RuntimeError(
            "Refusing to run the WiiCompiled GUI application as the setup binary."
        )
    cmd = base_command(binary_path) + ["--version"]
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    kwargs = dict(
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    job = None
    if os.name == "nt":  # pragma: no cover - Windows only
        kwargs["creationflags"] = _windows_creationflags()
    else:
        kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kwargs)
    except OSError as exc:
        raise RuntimeError(f"Could not run the binary: {exc}") from exc
    if proc_holder is not None:
        proc_holder["proc"] = proc
    if os.name == "nt":  # pragma: no cover - Windows only
        job = WindowsJob()
        job.assign(proc)
        if proc_holder is not None:
            proc_holder["job"] = job
    if cancel_event is not None and cancel_event.is_set():
        # Cancellation raced with Popen/holder registration.
        kill_process_tree(proc, job)
    cancelled = False
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            kill_process_tree(proc, job)
            try:
                proc.communicate(timeout=3)
            except Exception:
                pass
            raise RuntimeError(
                "Timed out while running the binary with --version."
            ) from exc
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            kill_process_tree(proc, job)
            raise ProbeCancelled("Cancelled")
    except BaseException:
        if proc.poll() is None:
            kill_process_tree(proc, job)
        raise
    finally:
        if proc_holder is not None:
            proc_holder.pop("proc", None)
            proc_holder.pop("job", None)
        if job is not None:
            job.close()
    if cancelled:
        raise ProbeCancelled("Cancelled")
    if proc.returncode != 0:
        detail = (stderr or stdout or "").strip()
        message = f"The binary exited with code {proc.returncode} for --version."
        if detail:
            message += "\n\n" + detail[-1200:]
        raise RuntimeError(message)
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("The binary did not print a version for --version.")
    version_line = lines[-1]
    if version_line.lower().startswith("usage:"):
        raise RuntimeError(
            "The binary printed its usage text instead of a version; it does not "
            "look like WiiCompiled Setup."
        )
    if version_line.lower().startswith("wiicompiled gui"):
        raise RuntimeError(
            "This is the WiiCompiled GUI application itself, not the "
            "WiiCompiled Setup binary."
        )
    return version_line


def probe_binary_with_fuse_fallback(binary_path: str, timeout: float = 60.0,
                                    cancel_event: threading.Event | None = None,
                                    proc_holder: dict | None = None
                                    ) -> tuple[str, str]:
    """Probe a binary; retry an AppImage once with extraction mode if FUSE fails.

    Returns (version, note).
    """
    try:
        return probe_binary(binary_path, timeout=timeout,
                            cancel_event=cancel_event, proc_holder=proc_holder), ""
    except ProbeCancelled:
        raise
    except RuntimeError as exc:
        is_appimage = binary_path.lower().endswith(".appimage")
        if not (is_appimage and looks_like_fuse_error(str(exc))):
            raise
        if cancel_event is not None and cancel_event.is_set():
            raise ProbeCancelled("Cancelled")
        try:
            version = probe_binary(
                binary_path, timeout=timeout,
                env_extra={"APPIMAGE_EXTRACT_AND_RUN": "1"},
                cancel_event=cancel_event, proc_holder=proc_holder,
            )
        except RuntimeError as retry_exc:
            raise RuntimeError(
                "AppImage FUSE mount failed and extraction mode also failed.\n\n"
                f"{retry_exc}"
            ) from retry_exc
        return version, (
            "AppImage FUSE mount unavailable — using extraction mode "
            "(APPIMAGE_EXTRACT_AND_RUN=1)."
        )


def cancel_probe(probe: dict | None) -> None:
    """Cancel an in-flight background probe (must be called from any thread).

    The actual terminate/kill runs on a short-lived daemon thread so a GUI
    caller (or Windows taskkill fallback) never blocks the event loop.
    """
    if not probe:
        return
    event = probe.get("cancel")
    if event is not None:
        event.set()
    holder = probe.get("holder") or {}
    proc = holder.get("proc")
    if proc is not None and proc.poll() is None:
        job = holder.get("job")
        threading.Thread(
            target=kill_process_tree, args=(proc, job), daemon=True
        ).start()


# ---------------------------------------------------------------------------
# background process runner
# ---------------------------------------------------------------------------
class TaskWorker:
    """Runs a command in a daemon thread, reporting lines and completion.

    On POSIX the child gets its own process group; on Windows it is placed in
    a Job Object so cancellation and window close terminate the full process
    tree (including cmake/ninja/cl children).  A normal exit also stops
    leftover descendants that would otherwise keep stdout/stderr open and
    hang the UI.  ``allow_background_children`` opts out for tasks such as
    the Windows uninstaller, which intentionally spawns a background worker.
    """

    FORCE_KILL_DELAY = 6.0

    def __init__(self, cmd: list[str], on_line, on_done,
                 env_extra: dict | None = None,
                 allow_background_children: bool = False):
        self.cmd = list(cmd)
        self.on_line = on_line
        self.on_done = on_done
        self.env_extra = dict(env_extra or {})
        self.allow_background_children = bool(allow_background_children)
        self._process: subprocess.Popen | None = None
        self._job = None
        self._cancelled = False
        self._lock = threading.Lock()
        self._cancel_handle = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self.run, daemon=True)
        self._thread.start()

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def join(self, timeout: float | None = None) -> bool:
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def run(self) -> None:
        started = time.monotonic()
        env = os.environ.copy()
        env.update(self.env_extra)
        if os.name == "nt":  # pragma: no cover - Windows only
            # The Windows setup listens for MKWCOMPILED_CANCEL_EVENT (a named
            # event) to cancel its build gracefully, the same contract Wheel
            # Wizard uses.
            # Avoid the uuid module (it pulls hashlib/OpenSSL into the bundle).
            event_name = f"WiiCompiledGuiCancel-{os.getpid()}-{os.urandom(16).hex()}"
            kernel32 = _win_kernel32()
            handle = kernel32.CreateEventW(None, True, False, event_name)
            if handle:
                self._cancel_handle = handle
                env["MKWCOMPILED_CANCEL_EVENT"] = event_name
        try:
            kwargs = dict(
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                env=env,
            )
            if os.name == "nt":  # pragma: no cover - Windows only
                kwargs["creationflags"] = _windows_creationflags()
            else:
                kwargs["start_new_session"] = True
            proc = subprocess.Popen(self.cmd, **kwargs)
        except OSError as exc:
            self._close_cancel_handle()
            self.on_line("error", f"Could not start process: {exc}")
            self.on_done(127, self._cancelled, time.monotonic() - started)
            return

        if os.name == "nt":  # pragma: no cover - Windows only
            job = WindowsJob(kill_on_close=not self.allow_background_children)
            job.assign(proc)
            with self._lock:
                self._job = job

        with self._lock:
            self._process = proc
            cancelled_before = self._cancelled
        if cancelled_before:
            self._signal_stop(proc)
            self._schedule_force_kill(proc)

        lines: queue.Queue = queue.Queue()

        def reader(pipe, name: str) -> None:
            try:
                for raw in iter(pipe.readline, ""):
                    lines.put((name, raw.rstrip("\r\n")))
            except Exception:
                pass
            finally:
                try:
                    pipe.close()
                except Exception:
                    pass
                lines.put((name, None))

        threads = [
            threading.Thread(target=reader, args=(proc.stdout, "stdout"), daemon=True),
            threading.Thread(target=reader, args=(proc.stderr, "stderr"), daemon=True),
        ]
        for thread in threads:
            thread.start()

        pending = len(threads)
        exit_code: int | None = None
        drain_deadline: float | None = None
        while pending:
            try:
                name, line = lines.get(timeout=0.1)
            except queue.Empty:
                if exit_code is None:
                    exit_code = proc.poll()
                    if exit_code is not None:
                        # The setup process exited. Stop leftover descendants
                        # (or let an intentional background worker live) so
                        # inherited pipe handles cannot keep us waiting forever.
                        self._cleanup_after_exit(proc)
                        if self.allow_background_children:
                            break
                        drain_deadline = time.monotonic() + 1.0
                elif (drain_deadline is not None
                      and time.monotonic() >= drain_deadline):
                    break
                continue
            if line is None:
                pending -= 1
            else:
                self.on_line(name, line)

        # Daemon reader threads may still be blocked on a pipe held open by a
        # surviving background child. They exit on EOF and never block the
        # worker thread or interpreter shutdown.

        try:
            code = proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            kill_process_tree(proc, self._job)
            try:
                code = proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                code = proc.poll() if proc.poll() is not None else 1
        except Exception:
            code = proc.poll() if proc.poll() is not None else 1
        with self._lock:
            self._process = None
            job = self._job
            self._job = None
        if job is not None:
            job.close()
        self._close_cancel_handle()
        with self._lock:
            cancelled = self._cancelled
        self.on_done(code, cancelled, time.monotonic() - started)

    def _cleanup_after_exit(self, proc: subprocess.Popen) -> None:
        with self._lock:
            job = self._job
            self._job = None
        if job is not None:
            # kill_on_close jobs terminate lingering children here; jobs for
            # allow_background_children just release the handle.
            job.close()
        elif os.name != "nt" and not self.allow_background_children:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass

    def _close_cancel_handle(self) -> None:
        handle = self._cancel_handle
        self._cancel_handle = None
        if handle and os.name == "nt":  # pragma: no cover - Windows only
            try:
                _win_kernel32().CloseHandle(handle)
            except Exception:
                pass

    def _schedule_force_kill(self, proc: subprocess.Popen) -> None:
        threading.Thread(
            target=self._force_kill_after,
            args=(proc, self.FORCE_KILL_DELAY),
            daemon=True,
        ).start()

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            proc = self._process
            job = self._job
        if proc is not None and proc.poll() is None:
            self._signal_stop(proc)
            self._schedule_force_kill(proc)

    def kill_now(self) -> None:
        with self._lock:
            self._cancelled = True
            proc = self._process
            job = self._job
        if proc is None or proc.poll() is not None:
            return
        kill_process_tree(proc, job)

    def _signal_stop(self, proc: subprocess.Popen) -> None:
        if os.name == "nt":  # pragma: no cover - Windows only
            handle = self._cancel_handle
            if handle:
                try:
                    _win_kernel32().SetEvent(handle)
                    return
                except Exception:
                    pass
            try:
                proc.terminate()
            except OSError:
                pass
            return
        try:
            os.killpg(proc.pid, signal.SIGINT)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.terminate()
            except OSError:
                pass

    def _force_kill_after(self, proc: subprocess.Popen, seconds: float) -> None:
        time.sleep(seconds)
        if proc.poll() is not None:
            return
        with self._lock:
            job = self._job
        kill_process_tree(proc, job)
