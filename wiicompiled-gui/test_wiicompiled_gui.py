#!/usr/bin/env python3
"""Tests for WiiCompiled GUI (core helpers, process handling + Tkinter GUI)."""

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import wii_core as core  # noqa: E402

try:
    import tkinter as tk
    import wii_ui
    import wiicompiled_gui as gui
    GUI_AVAILABLE = True
    GUI_IMPORT_ERROR = ""
except Exception as exc:  # pragma: no cover - depends on host Tk install
    tk = None
    wii_ui = None
    gui = None
    GUI_AVAILABLE = False
    GUI_IMPORT_ERROR = str(exc)


def wait_until(predicate, timeout=10.0, pump=None):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        if pump is not None:
            pump()
        time.sleep(0.01)
    return predicate()


def process_alive(pid: int) -> bool:
    """True if pid exists and is not a zombie (Linux /proc based)."""
    try:
        with open(f"/proc/{pid}/stat", "r", encoding="utf-8") as handle:
            fields = handle.read().split()
        return len(fields) > 2 and fields[2] != "Z"
    except OSError:
        return False


def windows_pid_alive(pid: int) -> bool:
    """True if pid is still running (Windows API based)."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    finally:
        kernel32.CloseHandle(handle)


class CommandBuilderTests(unittest.TestCase):
    def test_host_variant(self):
        self.assertEqual(core.host_variant("windows"), "windows")
        self.assertEqual(core.host_variant("linux"), "linux")
        self.assertEqual(core.host_variant("macos"), "linux")
        self.assertEqual(core.detect_variant("/x/WiiCompiled-Setup.exe"),
                         core.host_variant())

    def test_platform_binary_rules(self):
        # Linux build accepts only the Linux AppImage.
        self.assertIsNone(core.check_binary_for_platform(
            "/dl/WiiCompiled-Setup-x86_64.AppImage", "linux"))
        self.assertIsNone(core.check_binary_for_platform(
            "/dl/WiiCompiled-Setup-aarch64.AppImage", "linux"))
        for wrong in ("/dl/WiiCompiled-Setup.exe",
                      "/dl/WiiCompiled-Setup-macos.run",
                      "/dl/WiiCompiled-Setup.pkg",
                      "/dl/wiicompiled-gui.zip",
                      "/dl/random.bin",
                      "/dl/Other.AppImage",
                      "/dl/WiiCompiled-GUI.AppImage",
                      "/dl/WiiCompiled-GUI"):
            self.assertIsNotNone(core.check_binary_for_platform(wrong, "linux"), wrong)
        # Arbitrary .exe names are rejected on Windows too.
        self.assertIsNotNone(core.check_binary_for_platform(
            r"C:\Download\WiiCompiled-GUI.exe", "windows"))
        self.assertIsNotNone(core.check_binary_for_platform(
            r"C:\Download\Other.exe", "windows"))
        self.assertIsNotNone(core.check_binary_for_platform(
            "/dl/WiiCompiled-GUI.run", "macos"))
        self.assertIsNotNone(core.check_binary_for_platform(
            "/dl/Other.run", "macos"))

        # Windows build accepts only the Windows .exe.
        self.assertIsNone(core.check_binary_for_platform(
            r"C:\Download\WiiCompiled-Setup.exe", "windows"))
        for wrong in ("/dl/WiiCompiled-Setup-x86_64.AppImage",
                      "/dl/WiiCompiled-Setup-macos.run",
                      "/dl/WiiCompiled-Setup.pkg",
                      "/dl/setup.msi"):
            self.assertIsNotNone(core.check_binary_for_platform(wrong, "windows"), wrong)

        # macOS build accepts only the macOS .run binary.
        self.assertIsNone(core.check_binary_for_platform(
            "/dl/WiiCompiled-Setup-macos.run", "macos"))
        for wrong in ("/dl/WiiCompiled-Setup-x86_64.AppImage",
                      "/dl/WiiCompiled-Setup.exe",
                      "/dl/WiiCompiled-Setup.pkg",
                      "/dl/WiiCompiled-Setup.dmg"):
            self.assertIsNotNone(core.check_binary_for_platform(wrong, "macos"), wrong)

    def test_macos_and_windows_platform_branches(self):
        with mock.patch.object(core.sys, "platform", "win32"):
            self.assertEqual(core.host_platform(), "windows")
            with mock.patch.dict(os.environ, {"APPDATA": r"C:\Users\u\AppData\Roaming"}):
                self.assertTrue(core.config_dir().startswith(r"C:\Users\u\AppData\Roaming"))
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Users\u\AppData\Local"}):
                self.assertEqual(core.default_install_dir("windows", False),
                                 os.path.join(r"C:\Users\u\AppData\Local",
                                              "Programs", "WiiCompiled"))
        with mock.patch.object(core.sys, "platform", "darwin"):
            self.assertEqual(core.host_platform(), "macos")
            self.assertEqual(core.host_variant(), "linux")
            self.assertTrue(core.config_dir().replace("\\", "/").endswith(
                f"Library/Application Support/{core.APP_NAME}"))
            self.assertEqual(core.default_install_dir("macos", True),
                             os.path.join(core.default_install_dir("macos", False)
                                          .rsplit(os.sep, 1)[0], "RetroRewind"))

    def test_base_command_has_no_wrapper(self):
        for name in ("WiiCompiled-Setup.exe",
                     "WiiCompiled-Setup-x86_64.AppImage",
                     "WiiCompiled-Setup-macos.run"):
            cmd = core.base_command("/x/" + name)
            self.assertEqual(len(cmd), 1)
            self.assertEqual(cmd[0].replace("\\", "/"), f"/x/{name}"
                             if os.name != "nt" else cmd[0].replace("\\", "/"))
            self.assertTrue(cmd[0].replace("\\", "/").endswith(f"/x/{name}"))
        # Windows drive paths are left untouched even in tests on other hosts.
        self.assertEqual(core.base_command(r"C:\Download\WiiCompiled-Setup.exe"),
                         [r"C:\Download\WiiCompiled-Setup.exe"])

    def test_linux_install_all_flags(self):
        cfg = {
            "game": "/games/mkwii.iso",
            "retro_dir": "/rr/RetroRewind6",
            "payload_mode": "download",
            "install_dir": "/out/RetroRewind",
            "portable": True,          # ignored on Linux
            "force_clean": True,
            "progress": True,
            "workspace": "/ws",
            "translator_bin": "/t/translator-cli",
            "disc_tool_bin": "/t/nodtool",
            "cc": "/tc/clang",
            "cxx": "/tc/clang++",
            "fuse_ld": "lld",
            "cmake": "/tc/cmake",
            "ninja": "/tc/ninja",
            "native_prebuilt_dir": "/np",
            "sysroot": "/sys",
        }
        cmd = core.build_command("linux", "/bin/setup.AppImage", "install", cfg)
        self.assertEqual(cmd, core.base_command("/bin/setup.AppImage") + [
            "install",
            "--game", "/games/mkwii.iso",
            "--install-dir", "/out/RetroRewind",
            "--retro-dir", "/rr/RetroRewind6", "--download-retro-wfc-payload",
            "--force-clean-build",
            "--workspace", "/ws",
            "--translator-bin", "/t/translator-cli",
            "--disc-tool-bin", "/t/nodtool",
            "--cc", "/tc/clang",
            "--cxx", "/tc/clang++",
            "--fuse-ld", "lld",
            "--cmake", "/tc/cmake",
            "--ninja", "/tc/ninja",
            "--native-prebuilt-dir", "/np",
            "--sysroot", "/sys",
            "--progress-json",
        ])

    def test_linux_install_base_only_skip(self):
        cfg = {
            "game": "/games/mkwii.iso",
            "retro_dir": "",
            "payload_mode": "skip",
            "install_dir": "/out/Base",
            "progress": True,
        }
        cmd = core.build_command("linux", "/bin/setup.run", "install", cfg)
        self.assertEqual(cmd, core.base_command("/bin/setup.run") + [
            "install",
            "--game", "/games/mkwii.iso",
            "--install-dir", "/out/Base",
            "--progress-json",
        ])

    def test_linux_retro_skip_payload(self):
        cfg = {
            "game": "/g.iso",
            "retro_dir": "/rr",
            "payload_mode": "skip",
            "install_dir": "/out",
            "progress": True,
        }
        cmd = core.build_command("linux", "/bin/setup", "install", cfg)
        self.assertIn("--retro-dir", cmd)
        self.assertIn("--skip-retro-wfc-payload", cmd)
        self.assertNotIn("--download-retro-wfc-payload", cmd)

    def test_linux_other_commands(self):
        cfg = {}
        base = core.base_command("/bin/s")
        self.assertEqual(core.build_command("linux", "/bin/s", "check", cfg),
                         base + ["check-products"])
        self.assertEqual(core.build_command("linux", "/bin/s", "launch_base", cfg),
                         base + ["launch-base"])
        self.assertEqual(core.build_command("linux", "/bin/s", "launch_retro", cfg),
                         base + ["launch-retro"])
        self.assertEqual(core.build_command("linux", "/bin/s", "uninstall", cfg),
                         base + ["uninstall"])
        self.assertEqual(core.build_command("linux", "/bin/s", "version", cfg),
                         base + ["--version"])
        with self.assertRaises(ValueError):
            core.build_command("linux", "/bin/s", "verify", cfg)

    def test_windows_install(self):
        cfg = {
            "game": r"C:\Games\mkwii.iso",
            "retro_dir": r"C:\RR\RetroRewind6",
            "payload_mode": "skip",
            "install_dir": r"C:\Users\u\AppData\Local\Programs\WiiCompiled",
            "portable": True,
            "progress": True,
        }
        exe = r"C:\Download\WiiCompiled-Setup.exe"
        cmd = core.build_command("windows", exe, "install", cfg)
        self.assertEqual(cmd, core.base_command(exe) + [
            "--silent",
            "--game", r"C:\Games\mkwii.iso",
            "--install-dir", r"C:\Users\u\AppData\Local\Programs\WiiCompiled",
            "--retro-dir", r"C:\RR\RetroRewind6", "--skip-retro-wfc-payload",
            "--portable", "--progress-json",
        ])

    def test_windows_other_commands(self):
        cfg = {
            "game": "/g.iso",
            "retro_dir": "/rr",
            "payload_mode": "download",
            "install_dir": "/inst",
            "progress": True,
        }
        exe = "/x/WiiCompiled-Setup.exe"
        base = core.base_command(exe)
        self.assertEqual(core.build_command("windows", exe, "verify", cfg), base + [
            "--verify-inputs", "--game", "/g.iso", "--retro-dir", "/rr",
            "--progress-json"])
        self.assertEqual(core.build_command("windows", exe, "check", cfg), base + [
            "--check-products", "--install-dir", "/inst", "--retro-dir", "/rr",
            "--progress-json"])
        self.assertEqual(core.build_command("windows", exe, "repair", cfg), base + [
            "--repair-products", "--install-dir", "/inst", "--retro-dir", "/rr",
            "--download-retro-wfc-payload", "--progress-json"])
        self.assertEqual(core.build_command("windows", exe, "launch_base", cfg),
                         base + ["--launch-base"])
        self.assertEqual(core.build_command("windows", exe, "launch_retro", cfg),
                         base + ["--launch-retro"])
        self.assertEqual(core.build_command("windows", exe, "uninstall", cfg),
                         base + ["--uninstall", "--install-dir", "/inst"])
        self.assertEqual(core.build_command("windows", exe, "version", cfg),
                         base + ["--version"])

    def test_launch_binary_prefers_installed_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            installed = os.path.join(tmp, "WiiCompiled-Setup.exe")
            with open(installed, "wb") as handle:
                handle.write(b"x")
            self.assertEqual(
                core.launch_binary_for("windows", "/download/WiiCompiled-Setup.exe", tmp),
                installed)
            self.assertEqual(
                core.launch_binary_for("windows", "/download/WiiCompiled-Setup.exe", "/nope"),
                "/download/WiiCompiled-Setup.exe")
            self.assertEqual(
                core.launch_binary_for("linux", "/bin/setup", tmp),
                "/bin/setup")

    def test_default_install_dir(self):
        old_xdg = os.environ.get("XDG_DATA_HOME")
        os.environ["XDG_DATA_HOME"] = "/tmp/xdg-test"
        try:
            self.assertEqual(
                core.default_install_dir("linux", False),
                os.path.join("/tmp/xdg-test", "WiiCompiled", "Install", "Base"))
            self.assertEqual(
                core.default_install_dir("linux", True),
                os.path.join("/tmp/xdg-test", "WiiCompiled", "Install", "RetroRewind"))
            self.assertTrue(
                core.default_install_dir("windows", False).endswith(
                    os.path.join("Programs", "WiiCompiled")))
        finally:
            if old_xdg is None:
                os.environ.pop("XDG_DATA_HOME", None)
            else:
                os.environ["XDG_DATA_HOME"] = old_xdg

    def test_parse_ndjson_malformed_lines(self):
        self.assertIsNone(core.parse_ndjson_line("plain line"))
        self.assertIsNone(core.parse_ndjson_line("{broken"))
        self.assertIsNone(core.parse_ndjson_line(""))
        self.assertIsNone(core.parse_ndjson_line("{}{}"))
        self.assertIsNone(core.parse_ndjson_line('{"type":"other"}'))
        self.assertIsNone(core.parse_ndjson_line('[1,2,3]'))
        event = core.parse_ndjson_line('{"type":"progress","percent":42}')
        self.assertEqual(event, {"type": "progress", "percent": 42})

    def test_format_products_report(self):
        report = {
            "type": "products",
            "installDir": "/inst",
            "rebuildRequired": True,
            "base": {"status": "current", "detail": "up to date"},
            "retroRewind": {"status": "stale", "detail": "game assets changed"},
            "setupVersion": "1.2.3",
        }
        text = core.format_products_report(report)
        self.assertIn("Install directory: /inst", text)
        self.assertIn("base: current — up to date", text)
        self.assertIn("retro-rewind: stale — game assets changed", text)
        self.assertIn("Rebuild required: yes", text)
        self.assertIn("Setup version: 1.2.3", text)


@unittest.skipUnless(sys.platform.startswith("linux"),
                     "uses Linux/XDG script fixtures")
class SettingsAndProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_env = {k: os.environ.get(k)
                        for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME")}
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self.tmp.name, "config")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp.name, "data")

    def tearDown(self):
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def _script(self, name, body):
        path = os.path.join(self.tmp.name, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("#!/usr/bin/env python3\n" + body)
        os.chmod(path, 0o755)
        return path

    def test_settings_recovery_and_legacy_keys(self):
        # Malformed settings fall back to defaults.
        os.makedirs(os.path.dirname(core.settings_path()), exist_ok=True)
        with open(core.settings_path(), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        self.assertEqual(core.load_settings(), core.DEFAULT_SETTINGS)
        # Legacy binary keys are stripped and non-dict JSON is ignored.
        with open(core.settings_path(), "w", encoding="utf-8") as handle:
            json.dump(["not", "a", "dict"], handle)
        self.assertEqual(core.load_settings(), core.DEFAULT_SETTINGS)
        with open(core.settings_path(), "w", encoding="utf-8") as handle:
            json.dump({"binary": "/secret/AppImage", "binary_version": "1.0",
                       "game": "/g.iso"}, handle)
        loaded = core.load_settings()
        self.assertNotIn("binary", loaded)
        self.assertNotIn("binary_version", loaded)
        self.assertEqual(loaded["game"], "/g.iso")
        # Atomic save leaves no temp file behind.
        core.save_settings(dict(core.DEFAULT_SETTINGS, game="/saved.iso"))
        self.assertFalse(os.path.exists(core.settings_path() + ".tmp"))
        self.assertEqual(core.load_settings()["game"], "/saved.iso")

    def test_ensure_executable(self):
        path = os.path.join(self.tmp.name, "setup.AppImage")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\n")
        os.chmod(path, 0o644)
        self.assertTrue(core.ensure_executable(path))
        self.assertTrue(os.access(path, os.X_OK))
        self.assertFalse(core.ensure_executable(path))

    def test_self_and_gui_binary_rejection(self):
        setup = os.path.join(self.tmp.name, "WiiCompiled-Setup-x86_64.AppImage")
        with open(setup, "wb") as handle:
            handle.write(b"fake")
        # The running AppImage itself is rejected even if renamed like a setup.
        with mock.patch.dict(os.environ, {"APPIMAGE": setup}):
            self.assertTrue(core.is_self_binary(setup))
            self.assertTrue(core.is_gui_binary(setup))
            problem = core.check_binary_for_platform(setup, "linux")
            self.assertIsNotNone(problem)
            self.assertIn("GUI application itself", problem)
            with self.assertRaisesRegex(RuntimeError, "Refusing to run"):
                core.probe_binary(setup)
        with mock.patch.dict(os.environ, {"APPIMAGE": ""}):
            self.assertFalse(core.is_self_binary(setup))
            self.assertIsNone(core.check_binary_for_platform(setup, "linux"))
        self.assertTrue(core.is_gui_binary("/dl/WiiCompiled-GUI.AppImage"))
        self.assertTrue(core.is_gui_binary("/dl/WiiCompiled-GUI.exe"))
        self.assertFalse(core.is_gui_binary(setup))

    def test_probe_success_and_failure_modes(self):
        ok = self._script("ok.AppImage", 'print("WiiCompiled Setup 9.9.9")\n')
        self.assertEqual(core.probe_binary(ok), "WiiCompiled Setup 9.9.9")
        usage = self._script("usage.AppImage",
                             'print("Usage: wiicompiled-setup install")\n')
        with self.assertRaisesRegex(RuntimeError, "usage text"):
            core.probe_binary(usage)
        failing = self._script(
            "fail.AppImage",
            'import sys\nprint("boom", file=sys.stderr)\nsys.exit(3)\n')
        with self.assertRaisesRegex(RuntimeError, "exited with code 3"):
            core.probe_binary(failing)
        gui_like = self._script(
            "gui-version.AppImage", 'print("WiiCompiled GUI 1.2")\n')
        with self.assertRaisesRegex(RuntimeError, "GUI application itself"):
            core.probe_binary(gui_like)

    def test_file_sha256(self):
        path = os.path.join(self.tmp.name, "data.bin")
        payload = b"hello wii" * 1000
        with open(path, "wb") as handle:
            handle.write(payload)
        self.assertEqual(core.file_sha256(path), hashlib.sha256(payload).hexdigest())

    def test_probe_timeout_kills_process_tree(self):
        pidfile = os.path.join(self.tmp.name, "child.pid")
        script = self._script("hang.AppImage", f'''
import subprocess, sys, time
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
time.sleep(30)
''')
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            core.probe_binary(script, timeout=0.5)
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        self.assertTrue(wait_until(lambda: not process_alive(child_pid), timeout=3.0))

    def test_probe_cancel_event_kills_process_tree(self):
        import threading
        pidfile = os.path.join(self.tmp.name, "child.pid")
        script = self._script("hang2.AppImage", f'''
import subprocess, sys, time
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
time.sleep(30)
''')
        cancel = threading.Event()
        holder = {}
        outcome = {}

        def run_probe():
            try:
                core.probe_binary(script, timeout=30, cancel_event=cancel,
                                  proc_holder=holder)
            except BaseException as exc:
                outcome["exc"] = exc

        thread = threading.Thread(target=run_probe, daemon=True)
        thread.start()
        self.assertTrue(wait_until(lambda: os.path.isfile(pidfile), timeout=5.0))
        cancel.set()
        core.cancel_probe({"cancel": cancel, "holder": holder})
        thread.join(timeout=5.0)
        self.assertIsInstance(outcome.get("exc"), core.ProbeCancelled)
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        self.assertTrue(wait_until(lambda: not process_alive(child_pid), timeout=3.0))

    def test_probe_fuse_fallback(self):
        script = self._script("fuse.AppImage", '''
import os, sys
if not os.environ.get("APPIMAGE_EXTRACT_AND_RUN"):
    print("dlopen(): error loading libfuse.so.2", file=sys.stderr)
    print("Cannot mount AppImage, please check your FUSE setup.", file=sys.stderr)
    sys.exit(1)
print("WiiCompiled Setup 1.2.3")
''')
        with self.assertRaises(RuntimeError):
            core.probe_binary(script)
        version, note = core.probe_binary_with_fuse_fallback(script)
        self.assertEqual(version, "WiiCompiled Setup 1.2.3")
        self.assertIn("APPIMAGE_EXTRACT_AND_RUN=1", note)
        self.assertTrue(core.looks_like_fuse_error("Cannot mount AppImage"))
        self.assertFalse(core.looks_like_fuse_error("ordinary error"))

    def test_windows_flags_include_no_window(self):
        flags = core._windows_creationflags()
        self.assertTrue(flags & core.CREATE_NO_WINDOW)
        self.assertTrue(flags & core.CREATE_NEW_PROCESS_GROUP)

    def test_task_worker_env_and_graceful_cancel(self):
        script = self._script("worker.py", '''
import os, sys, time
print("token=" + os.environ.get("WII_TEST_TOKEN", ""), flush=True)
if "--sleep" in sys.argv:
    try:
        time.sleep(30)
    except KeyboardInterrupt:
        print("interrupted", flush=True)
        sys.exit(130)
''')
        lines = []
        done = []
        worker = core.TaskWorker([script], lambda s, l: lines.append((s, l)),
                                 lambda c, x, e: done.append((c, x)),
                                 env_extra={"WII_TEST_TOKEN": "abc123"})
        worker.start()
        self.assertTrue(wait_until(lambda: done, timeout=5.0))
        self.assertIn(("stdout", "token=abc123"), lines)
        self.assertEqual(done[0][0], 0)

        lines.clear()
        done.clear()
        worker = core.TaskWorker([script, "--sleep"],
                                 lambda s, l: lines.append((s, l)),
                                 lambda c, x, e: done.append((c, x)))
        worker.start()
        self.assertTrue(wait_until(lambda: any("token=" in l for _s, l in lines),
                                   timeout=5.0))
        worker.cancel()
        self.assertTrue(worker.join(8.0))
        self.assertTrue(done and done[0][1] is True)

    def test_task_worker_kill_now_kills_child_tree(self):
        pidfile = os.path.join(self.tmp.name, "worker-child.pid")
        script = self._script("tree.py", f'''
import subprocess, sys, time
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
print("started", flush=True)
time.sleep(30)
''')
        done = []
        worker = core.TaskWorker([script], lambda s, l: None,
                                 lambda c, x, e: done.append((c, x)))
        worker.start()
        self.assertTrue(wait_until(lambda: os.path.isfile(pidfile), timeout=5.0))
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        worker.kill_now()
        self.assertTrue(worker.join(5.0))
        self.assertTrue(done and done[0][1] is True)
        self.assertTrue(wait_until(lambda: not process_alive(child_pid), timeout=3.0))

    def test_task_worker_parent_exit_cleans_child_holding_pipes(self):
        pidfile = os.path.join(self.tmp.name, "orphan-child.pid")
        script = self._script("orphan.py", f'''
import subprocess, sys
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
print("parent done", flush=True)
''')
        lines = []
        done = []
        worker = core.TaskWorker(
            [script],
            lambda stream, line: lines.append((stream, line)),
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
        )
        worker.start()
        self.assertTrue(worker.join(5.0), "worker hung on a pipe held by a child")
        self.assertIn(("stdout", "parent done"), lines)
        self.assertEqual(done[0][0], 0)
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        self.assertTrue(wait_until(lambda: not process_alive(child_pid), timeout=3.0))

    def test_task_worker_allows_background_child_when_requested(self):
        pidfile = os.path.join(self.tmp.name, "background-child.pid")
        script = self._script("background.py", f'''
import subprocess, sys
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
print("worker spawned", flush=True)
''')
        lines = []
        done = []
        worker = core.TaskWorker(
            [script],
            lambda stream, line: lines.append((stream, line)),
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
            allow_background_children=True,
        )
        worker.start()
        try:
            self.assertTrue(worker.join(4.0), "worker waited for the background child")
            self.assertIn(("stdout", "worker spawned"), lines)
            self.assertEqual(done[0][0], 0)
            with open(pidfile, "r", encoding="utf-8") as handle:
                child_pid = int(handle.read())
            self.assertTrue(process_alive(child_pid))
        finally:
            try:
                with open(pidfile, "r", encoding="utf-8") as handle:
                    child_pid = int(handle.read())
                os.kill(child_pid, 9)
            except (OSError, ValueError):
                pass

    def test_task_worker_cancel_force_kills_unresponsive_tree(self):
        pidfile = os.path.join(self.tmp.name, "stubborn-child.pid")
        script = self._script("stubborn.py", f'''
import signal, subprocess, sys, time
signal.signal(signal.SIGINT, signal.SIG_IGN)
child = subprocess.Popen(["sleep", "30"])
open({pidfile!r}, "w").write(str(child.pid))
print("ready", flush=True)
time.sleep(30)
''')
        lines = []
        done = []
        worker = core.TaskWorker(
            [script],
            lambda stream, line: lines.append((stream, line)),
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
        )
        old_delay = core.TaskWorker.FORCE_KILL_DELAY
        core.TaskWorker.FORCE_KILL_DELAY = 0.3
        try:
            worker.start()
            self.assertTrue(wait_until(lambda: os.path.isfile(pidfile), timeout=5.0))
            with open(pidfile, "r", encoding="utf-8") as handle:
                child_pid = int(handle.read())
            worker.cancel()
            self.assertTrue(worker.join(6.0))
            self.assertTrue(done and done[0][1] is True)
            self.assertTrue(wait_until(lambda: not process_alive(child_pid), timeout=3.0))
        finally:
            core.TaskWorker.FORCE_KILL_DELAY = old_delay


FAKE_SETUP_TEMPLATE = r'''#!/usr/bin/env python3
import json, os, sys, time
args = sys.argv[1:]
if "--version" in args:
    delay = float(os.environ.get("FAKE_VERSION_DELAY", "0") or "0")
    if delay:
        time.sleep(delay)
    if os.environ.get("FAKE_FUSE") == "1" and not os.environ.get("APPIMAGE_EXTRACT_AND_RUN"):
        print("dlopen(): error loading libfuse.so.2", file=sys.stderr, flush=True)
        print("Cannot mount AppImage, please check your FUSE setup.", file=sys.stderr, flush=True)
        sys.exit(1)
    if os.environ.get("FAKE_USAGE"):
        print("Usage: wiicompiled-setup install")
        sys.exit(0)
    print("9.9.9", flush=True)
    sys.exit(0)
if args and args[0] == "install":
    if os.environ.get("FAKE_FUSE") == "1" and not os.environ.get("APPIMAGE_EXTRACT_AND_RUN"):
        print("dlopen(): error loading libfuse.so.2", file=sys.stderr, flush=True)
        print("Cannot mount AppImage, please check your FUSE setup.", file=sys.stderr, flush=True)
        sys.exit(1)
    print(json.dumps({"type": "progress", "stage": "validate", "message": "Checking the Wii disc image...", "percent": 10}), flush=True)
    print("translator diagnostic line", file=sys.stderr, flush=True)
    if os.environ.get("FAKE_MALFORMED"):
        print("{broken json", flush=True)
        print("plain diagnostic line", flush=True)
    if os.environ.get("FAKE_FLOOD"):
        for i in range(1, 151):
            print(json.dumps({"type": "progress", "stage": "build", "message": f"Step {i}", "percent": min(99, i)}), flush=True)
    print(json.dumps({"type": "progress", "stage": "build", "message": "Compiling the game", "percent": 55}), flush=True)
    if os.environ.get("FAKE_FAIL"):
        print(json.dumps({"type": "result", "success": False, "error": "bad disc image", "code": "damaged-disc-image"}), flush=True)
        sys.exit(1)
    out = None
    for i, a in enumerate(args):
        if a == "--install-dir" and i + 1 < len(args):
            out = args[i + 1]
    print(json.dumps({"type": "result", "success": True, "version": "9.9.9", "installDir": out or ""}), flush=True)
    sys.exit(0)
if args and args[0] == "check-products":
    print(json.dumps({"type": "products", "setupVersion": "9.9.9", "installDir": "/inst",
                      "rebuildRequired": False,
                      "base": {"status": "current", "detail": "ok"},
                      "retroRewind": {"status": "absent", "detail": "not installed"}}), flush=True)
    print(json.dumps({"type": "result", "success": True, "version": "9.9.9", "installDir": "/inst"}), flush=True)
    sys.exit(0)
print("ok")
'''


@unittest.skipUnless(
    GUI_AVAILABLE and sys.platform.startswith("linux"),
    f"Tkinter GUI flow tests require Linux/AppImage fixtures: {GUI_IMPORT_ERROR}",
)
class GuiFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_env = {k: os.environ.get(k) for k in (
            "XDG_CONFIG_HOME", "XDG_DATA_HOME", "FAKE_FAIL", "FAKE_FUSE",
            "FAKE_VERSION_DELAY", "FAKE_MALFORMED", "FAKE_FLOOD", "FAKE_USAGE",
        )}
        os.environ["XDG_CONFIG_HOME"] = os.path.join(self.tmp.name, "config")
        os.environ["XDG_DATA_HOME"] = os.path.join(self.tmp.name, "data")
        for key in ("FAKE_FAIL", "FAKE_FUSE", "FAKE_VERSION_DELAY",
                    "FAKE_MALFORMED", "FAKE_FLOOD", "FAKE_USAGE"):
            os.environ.pop(key, None)
        # The host Linux build only accepts AppImages.
        self.binary = os.path.join(self.tmp.name, "WiiCompiled-Setup-x86_64.AppImage")
        with open(self.binary, "w", encoding="utf-8") as handle:
            handle.write(FAKE_SETUP_TEMPLATE)
        os.chmod(self.binary, os.stat(self.binary).st_mode | stat.S_IXUSR)
        self.game = os.path.join(self.tmp.name, "mkwii.iso")
        with open(self.game, "wb") as handle:
            handle.write(b"fake iso")
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.tmp.cleanup()
            self.skipTest(f"no display available for Tkinter: {exc}")
        self.root.withdraw()
        self.window = gui.MainWindow(self.root)
        self.pump()

    def tearDown(self):
        try:
            if not self.window._closing:
                self.window._on_close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        for key, value in self.old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.tmp.cleanup()

    def pump(self):
        try:
            self.root.update()
        except tk.TclError:
            return
        self.window._drain_events()

    def _wait_probe(self, timeout=15.0):
        wait_until(lambda: self.window._probe is None, timeout=timeout, pump=self.pump)
        for _ in range(8):
            self.pump()
            time.sleep(0.005)
        self.window._flush_log()
        self.pump()

    def _wait_idle(self, timeout=15.0):
        wait_until(lambda: not self.window.busy, timeout=timeout, pump=self.pump)
        # let queued log flushes run
        for _ in range(12):
            self.pump()
            time.sleep(0.015)
        self.window._flush_log()
        self.pump()

    def _select_binary(self, path=None):
        self.window.welcome_binary_var.set(path or self.binary)
        self.window._welcome_continue()
        self._wait_probe()

    def test_first_run_install_flow(self):
        self.assertEqual(core.host_platform(), "linux")
        self.window._bootstrap()
        self.pump()
        self.assertIs(self.window.current_page, self.window.welcome_page)
        self.assertIn(core.platform_rule()["name"],
                      self.window.welcome_title_label.cget("text"))
        self.assertEqual(self.window.welcome_formats_label.cget("text"),
                         core.platform_rule()["formats"])

        self._select_binary()
        self.assertIs(self.window.current_page, self.window.main_page)
        self.assertEqual(self.window.variant, "linux")
        self.assertEqual(self.window.binary_version, "9.9.9")
        self.assertEqual(len(self.window.binary_sha256), 64)
        self.assertIn(self.window.binary_sha256,
                      self.window.header_subtitle.cget("text"))
        self.assertEqual(self.window.verify_btn.winfo_manager(), "")
        self.assertEqual(self.window.repair_btn.winfo_manager(), "")
        self.assertEqual(self.window.portable_check.winfo_manager(), "")
        self.assertNotEqual(self.window.force_clean_check.winfo_manager(), "")
        self.assertEqual(str(self.window.payload_combo.cget("state")), "disabled")

        self.assertEqual(self.window.retro_label.cget("text"),
                         "Retro Rewind folder (optional):")
        self.assertEqual(str(self.window.force_clean_check.cget("indicatoron")), "0")
        self.assertTrue(self.window.force_clean_check.cget("image"))
        self.assertTrue(self.window.force_clean_check.cget("selectimage"))
        self.window.notebook.select(self.window.install_tab)
        self.window.game_var.set(self.game)
        install_dir = os.path.join(self.tmp.name, "out")
        self.window.install_dir_var.set(install_dir)
        self.pump()
        preview = self.window.preview_edit.get("1.0", "end")
        self.assertIn("--progress-json", preview)
        self.assertIn("--game", preview)

        self.window._launch_action("install")
        self.assertIsNotNone(self.window.worker)
        self._wait_idle()

        self.assertIsNone(self.window.worker)
        self.assertIsNotNone(self.window.result_payload)
        self.assertTrue(self.window.result_payload["success"])
        self.assertEqual(float(self.window.progress_bar.cget("value")), 100.0)
        self.assertIn("Compilation complete",
                      self.window.status_label.cget("text"))
        self.assertIn(install_dir, self.window.status_label.cget("text"))
        self.assertEqual(self.window.notebook.select(), str(self.window.manage_tab))
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("[ 10%] Checking the Wii disc image", log_text)
        self.assertIn("[ 55%] Compiling the game", log_text)
        self.assertIn("translator diagnostic line", log_text)
        self.assertIn("== SUCCESS ==", log_text)
        self.assertIn(self.window.binary_sha256, log_text)
        self.assertTrue(os.path.isfile(core.settings_path()))
        saved = core.load_settings()
        self.assertEqual(saved["game"], self.game)
        self.assertEqual(saved["install_dir"], install_dir)
        # The setup binary path is never persisted.
        self.assertNotIn("binary", saved)
        self.assertNotIn("binary_version", saved)
        with open(core.settings_path(), "r", encoding="utf-8") as handle:
            raw_settings = handle.read()
        self.assertNotIn(self.binary, raw_settings)

        # check-products flow
        self.window._launch_action("check")
        self._wait_idle()
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("Products report", log_text)
        self.assertIn("base: current", log_text)
        self.assertIn("everything is up to date",
                      self.window.status_label.cget("text"))

    def test_wrong_binary_type_rejected_on_welcome(self):
        wrong_names = ["WiiCompiled-Setup.exe", "WiiCompiled-Setup-macos.run",
                       "WiiCompiled-Setup.pkg", "Other.AppImage",
                       "WiiCompiled-GUI.AppImage"]
        if core.host_platform() == "linux":
            expected = "only accepts the Linux AppImage"
        elif core.host_platform() == "windows":
            expected = "only accepts the Windows"
        else:
            expected = "only accepts the macOS binary"
        self.window._bootstrap()
        self.pump()
        for name in wrong_names:
            wrong = os.path.join(self.tmp.name, name)
            with open(wrong, "wb") as handle:
                handle.write(b"not really a setup binary")
            os.chmod(wrong, 0o755)
            self.window.welcome_binary_var.set(wrong)
            self.window._welcome_continue()
            self.pump()
            self.assertIs(self.window.current_page, self.window.welcome_page, name)
            self.assertIn(expected,
                          self.window.welcome_status_label.cget("text"), name)
            self.assertEqual(self.window.binary_path, "")
        self.assertIsNone(self.window._probe)

    def test_binary_is_demanded_every_launch_and_never_remembered(self):
        self.window._on_close()
        settings = dict(core.DEFAULT_SETTINGS)
        settings.update({
            "binary": self.binary,
            "binary_version": "9.9.9",
            "game": self.game,
            "install_dir": os.path.join(self.tmp.name, "out"),
        })
        core.save_settings(settings)
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = gui.MainWindow(self.root)
        self.pump()
        self.window._bootstrap()
        self.pump()
        self.assertIs(self.window.current_page, self.window.welcome_page)
        self.assertEqual(self.window.welcome_binary_var.get(), "")
        self.assertEqual(self.window.binary_path, "")
        self.assertNotIn(self.binary,
                         self.window.welcome_status_label.cget("text"))
        self.assertEqual(self.window.game_var.get(), self.game)
        self.window._save_current_settings()
        saved = core.load_settings()
        self.assertNotIn("binary", saved)
        self.assertNotIn("binary_version", saved)
        with open(core.settings_path(), "r", encoding="utf-8") as handle:
            self.assertNotIn(self.binary, handle.read())

        self._select_binary()
        self.assertIs(self.window.current_page, self.window.main_page)
        self.window._on_close()
        with open(core.settings_path(), "r", encoding="utf-8") as handle:
            self.assertNotIn(self.binary, handle.read())

        # A fresh window asks for the binary again.
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = gui.MainWindow(self.root)
        self.pump()
        self.window._bootstrap()
        self.pump()
        self.assertIs(self.window.current_page, self.window.welcome_page)
        self.assertEqual(self.window.welcome_binary_var.get(), "")
        self.assertEqual(self.window.binary_path, "")

    def test_install_failure_reported(self):
        os.environ["FAKE_FAIL"] = "1"
        self.window._on_close()
        settings = dict(core.DEFAULT_SETTINGS)
        settings["game"] = self.game
        settings["install_dir"] = os.path.join(self.tmp.name, "out")
        core.save_settings(settings)
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = gui.MainWindow(self.root)
        self.pump()
        self.window._bootstrap()
        self.pump()
        self._select_binary()
        self.assertIs(self.window.current_page, self.window.main_page)
        self.window.notebook.select(self.window.install_tab)
        self.window._launch_action("install")
        self._wait_idle()
        self.assertIsNotNone(self.window.result_payload)
        self.assertFalse(self.window.result_payload["success"])
        self.assertIn("Failed: bad disc image",
                      self.window.status_label.cget("text"))
        self.assertEqual(self.window.notebook.select(), str(self.window.install_tab))
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("== FAILED == bad disc image [damaged-disc-image]", log_text)

    def test_probe_runs_off_gui_thread_and_can_be_cancelled(self):
        os.environ["FAKE_VERSION_DELAY"] = "15"
        self.window._bootstrap()
        self.pump()
        self.window.welcome_binary_var.set(self.binary)
        started = time.monotonic()
        self.window._welcome_continue()
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.8, "probe must not block the GUI thread")
        self.assertIsNotNone(self.window._probe)
        self.assertEqual(str(self.window.welcome_continue_btn.cget("state")),
                         "disabled")
        self.assertNotEqual(self.window.welcome_cancel_probe_btn.winfo_manager(), "")
        self.window._cancel_probe()
        self._wait_probe(timeout=8.0)
        self.assertIs(self.window.current_page, self.window.welcome_page)
        self.assertEqual(self.window.binary_path, "")
        self.assertIn("cancelled",
                      self.window.welcome_status_label.cget("text").lower())
        self.assertEqual(str(self.window.welcome_continue_btn.cget("state")), "normal")

    def test_appimage_fuse_retry(self):
        os.environ["FAKE_FUSE"] = "1"
        self._select_binary()
        self.window.game_var.set(self.game)
        install_dir = os.path.join(self.tmp.name, "out")
        self.window.install_dir_var.set(install_dir)
        self.window._launch_action("install")
        self._wait_idle()
        self.assertTrue(self.window.result_payload
                        and self.window.result_payload["success"])
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("APPIMAGE_EXTRACT_AND_RUN=1", log_text)
        self.assertIn("Compilation complete",
                      self.window.status_label.cget("text"))

    def test_fuse_error_during_probe_retries_with_extract_env(self):
        os.environ["FAKE_FUSE"] = "1"
        self._select_binary()
        self.assertIs(self.window.current_page, self.window.main_page)
        self.assertEqual(self.window.binary_version, "9.9.9")
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("extraction mode", log_text)

    def test_malformed_ndjson_lines_are_logged_not_fatal(self):
        os.environ["FAKE_MALFORMED"] = "1"
        self._select_binary()
        self.window.game_var.set(self.game)
        self.window.install_dir_var.set(os.path.join(self.tmp.name, "out"))
        self.window._launch_action("install")
        self._wait_idle()
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("{broken json", log_text)
        self.assertIn("plain diagnostic line", log_text)
        self.assertIn("== SUCCESS ==", log_text)

    def test_progress_flood_is_throttled_and_finishes_exact(self):
        os.environ["FAKE_FLOOD"] = "1"
        self._select_binary()
        self.window.game_var.set(self.game)
        self.window.install_dir_var.set(os.path.join(self.tmp.name, "out"))
        self.window._launch_action("install")
        self._wait_idle()
        self.assertEqual(float(self.window.progress_bar.cget("value")), 100.0)
        self.assertIn("Compilation complete",
                      self.window.status_label.cget("text"))
        log_text = "\n".join(self.window.log_lines)
        self.assertIn("Step 150", log_text)

    def test_save_log_keeps_full_history_beyond_ui_cap(self):
        with mock.patch.object(wii_ui, "LOG_VIEW_MAX_LINES", 50), \
                mock.patch.object(wii_ui, "LOG_LINES_KEEP", 20):
            for index in range(140):
                self.window._append_log(f"line-{index:03d}", "normal")
            deadline = time.monotonic() + 2.0
            while (self.window._pending_log or self.window._log_flush_after is not None) \
                    and time.monotonic() < deadline:
                self.pump()
                time.sleep(0.02)
            self.window._flush_log()
            self.pump()
            self.assertLessEqual(len(self.window.log_lines), 20)
            view_text = self.window.log_view.get("1.0", "end")
            self.assertLessEqual(len(view_text.splitlines()), 51)
            target = os.path.join(self.tmp.name, "full.log")
            self.assertTrue(self.window._save_log_to(target))
            with open(target, "r", encoding="utf-8") as handle:
                saved = handle.read()
            self.assertIn("line-000", saved)
            self.assertIn("line-139", saved)
            self.assertNotIn("line-000", view_text)

    def test_auto_detect_ignores_arbitrary_and_gui_appimages(self):
        downloads = os.path.join(self.tmp.name, "downloads")
        desktop = os.path.join(self.tmp.name, "desktop")
        cwd = os.path.join(self.tmp.name, "cwd")
        for directory in (downloads, desktop, cwd):
            os.makedirs(directory, exist_ok=True)

        def write(directory, name):
            path = os.path.join(directory, name)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(FAKE_SETUP_TEMPLATE)
            os.chmod(path, 0o755)
            return path

        setup = write(downloads, "WiiCompiled-Setup-x86_64.AppImage")
        write(downloads, "Other.AppImage")
        write(desktop, "WiiCompiled-GUI.AppImage")
        write(cwd, "WiiCompiled-GUI")

        real_expanduser = os.path.expanduser

        def fake_expanduser(value):
            mapping = {
                "~/Downloads": downloads,
                "~/Desktop": desktop,
            }
            if value in mapping:
                return mapping[value]
            return real_expanduser(value)

        with mock.patch.object(wii_ui.os.path, "expanduser", side_effect=fake_expanduser), \
                mock.patch.object(wii_ui.shutil, "which", return_value=None), \
                mock.patch.object(wii_ui.os, "getcwd", return_value=cwd):
            candidates = self.window._find_binary_candidates()
        self.assertEqual(candidates, [os.path.realpath(setup)])

        # Auto-detect fills the valid setup and rejects probing the GUI itself.
        self.window._bootstrap()
        self.pump()
        with mock.patch.object(wii_ui.os.path, "expanduser", side_effect=fake_expanduser), \
                mock.patch.object(wii_ui.shutil, "which", return_value=None), \
                mock.patch.object(wii_ui.os, "getcwd", return_value=cwd):
            self.window._auto_detect_binary()
        self.assertEqual(self.window.welcome_binary_var.get(),
                         os.path.realpath(setup))

        gui_appimage = os.path.join(desktop, "WiiCompiled-GUI.AppImage")
        self.window.welcome_binary_var.set(gui_appimage)
        self.window._welcome_continue()
        self.assertIsNone(self.window._probe)
        self.assertIs(self.window.current_page, self.window.welcome_page)
        self.assertIn("GUI application itself",
                      self.window.welcome_status_label.cget("text"))

        # Direct probe start also refuses the GUI executable.
        with mock.patch.object(wii_ui.messagebox, "showwarning") as warned:
            self.window._start_probe(gui_appimage, "change")
            self.assertTrue(warned.called)
        self.assertIsNone(self.window._probe)

    def test_gui_version_flag_exits_without_window(self):
        env = dict(os.environ)
        env.pop("DISPLAY", None)
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "wiicompiled_gui.py")
        result = subprocess.run(
            [sys.executable, script, "--version"],
            capture_output=True, text=True, timeout=15, env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"WiiCompiled GUI {core.APP_VERSION}", result.stdout)

    def test_change_binary_flow_uses_background_probe(self):
        self._select_binary()
        self.window.binary_path = self.binary
        # Call the probe-start path directly (avoids a modal file dialog).
        new_binary = os.path.join(self.tmp.name, "WiiCompiled-Setup-aarch64.AppImage")
        with open(new_binary, "w", encoding="utf-8") as handle:
            handle.write(FAKE_SETUP_TEMPLATE)
        os.chmod(new_binary, 0o755)
        self.window._start_probe(new_binary, "change")
        self.assertIsNotNone(self.window._probe)
        self._wait_probe()
        self.assertIs(self.window.current_page, self.window.main_page)
        self.assertEqual(self.window.binary_path, new_binary)
        self.assertEqual(self.window.binary_version, "9.9.9")
        self.assertEqual(str(self.window.change_binary_btn.cget("state")), "normal")
        self.assertIn("Switched binary to", "\n".join(self.window.log_lines))


@unittest.skipUnless(os.name == "nt", "Windows Job Object tests")
class WindowsJobTests(unittest.TestCase):
    def _spawn_child(self, script_body):
        proc = subprocess.Popen(
            [sys.executable, "-c", script_body],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=core._windows_creationflags(),
        )
        self.addCleanup(lambda: (proc.stdout.close(), proc.stderr.close()))
        return proc

    def test_job_kills_child_tree_on_terminate(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pidfile = os.path.join(tmp.name, "child.pid")
        body = (
            "import subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            f"open({pidfile!r}, 'w').write(str(child.pid))\n"
            "print(child.pid, flush=True)\n"
            "time.sleep(30)\n"
        )
        job = core.WindowsJob(kill_on_close=True)
        self.addCleanup(job.close)
        self.assertTrue(job.handle)
        proc = self._spawn_child(body)
        self.assertTrue(job.assign(proc))
        line = proc.stdout.readline().strip()
        self.assertTrue(line.isdigit(), line)
        child_pid = int(line)
        self.assertTrue(job.terminate(1))
        proc.wait(timeout=5)
        self.assertTrue(wait_until(lambda: not windows_pid_alive(child_pid), timeout=5.0))

    def test_job_kill_on_close_and_background_policy(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # kill_on_close=True kills a surviving child when the job is closed.
        job = core.WindowsJob(kill_on_close=True)
        self.assertTrue(job.handle)
        proc = self._spawn_child("import time; time.sleep(30)")
        self.assertTrue(job.assign(proc))
        job.close()
        proc.wait(timeout=5)
        self.assertTrue(wait_until(lambda: not windows_pid_alive(proc.pid), timeout=5.0))
        # kill_on_close=False lets a background worker survive job close.
        job2 = core.WindowsJob(kill_on_close=False)
        self.assertTrue(job2.handle)
        proc2 = self._spawn_child("import time; time.sleep(30)")
        self.assertTrue(job2.assign(proc2))
        job2.close()
        time.sleep(0.3)
        self.assertTrue(windows_pid_alive(proc2.pid))
        proc2.kill()
        proc2.wait(timeout=5)

    def test_task_worker_uses_job_and_background_policy(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pidfile = os.path.join(tmp.name, "worker-child.pid")
        body = (
            "import os, subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            f"open({pidfile!r}, 'w').write(str(child.pid))\n"
            "print('cancel=' + os.environ.get('MKWCOMPILED_CANCEL_EVENT', ''), flush=True)\n"
        )
        lines = []
        done = []
        worker = core.TaskWorker(
            [sys.executable, "-c", body],
            lambda stream, line: lines.append((stream, line)),
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
        )
        worker.start()
        self.assertTrue(wait_until(lambda: done, timeout=8.0))
        self.assertEqual(done[0][0], 0)
        cancel_lines = [line for stream, line in lines if line.startswith("cancel=")]
        self.assertTrue(cancel_lines and len(cancel_lines[0]) > len("cancel="))
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        self.assertTrue(wait_until(lambda: not windows_pid_alive(child_pid), timeout=5.0))

        os.remove(pidfile)
        lines.clear()
        done.clear()
        worker = core.TaskWorker(
            [sys.executable, "-c", body],
            lambda stream, line: lines.append((stream, line)),
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
            allow_background_children=True,
        )
        worker.start()
        self.assertTrue(wait_until(lambda: done, timeout=8.0))
        with open(pidfile, "r", encoding="utf-8") as handle:
            child_pid = int(handle.read())
        self.assertTrue(windows_pid_alive(child_pid))
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(child_pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=core._windows_creationflags())

    def test_task_worker_cancel_terminates_job_tree(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pidfile = os.path.join(tmp.name, "cancel-child.pid")
        body = (
            "import subprocess, sys, time\n"
            "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            f"open({pidfile!r}, 'w').write(str(child.pid))\n"
            "print('ready', flush=True)\n"
            "time.sleep(30)\n"
        )
        done = []
        worker = core.TaskWorker(
            [sys.executable, "-c", body],
            lambda stream, line: None,
            lambda code, cancelled, elapsed: done.append((code, cancelled, elapsed)),
        )
        old_delay = core.TaskWorker.FORCE_KILL_DELAY
        core.TaskWorker.FORCE_KILL_DELAY = 0.3
        try:
            worker.start()
            self.assertTrue(wait_until(lambda: os.path.isfile(pidfile), timeout=6.0))
            with open(pidfile, "r", encoding="utf-8") as handle:
                child_pid = int(handle.read())
            worker.cancel()
            self.assertTrue(wait_until(lambda: done, timeout=8.0))
            self.assertTrue(done[0][1] is True)
            self.assertTrue(wait_until(lambda: not windows_pid_alive(child_pid), timeout=5.0))
        finally:
            core.TaskWorker.FORCE_KILL_DELAY = old_delay


if __name__ == "__main__":
    unittest.main(verbosity=2)
