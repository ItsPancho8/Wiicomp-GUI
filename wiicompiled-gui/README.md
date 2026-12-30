# WiiCompiled-gui-installer

A small **Tkinter** front-end for the **WiiCompiled Setup** binaries published on
the [WiiCompiled Releases page](https://github.com/patchzyy/Wiicompiled/releases):

- `WiiCompiled-Setup-x86_64.AppImage` / `WiiCompiled-Setup-aarch64.AppImage`
- `WiiCompiled-Setup-macos.run`
- `WiiCompiled-Setup.exe`

The GUI does not bundle, include, copy, remember or download the WiiCompiled
Setup binary, and it does not bundle any game data. You download the setup
binary from the Releases page yourself and pick its path on every launch. Each
build accepts only the setup binary made for its own platform:

| Build | Accepts only | Rejects |
|---|---|---|
| Linux | `WiiCompiled-Setup-*.AppImage` (x86_64 or aarch64) | other `.AppImage` files, `WiiCompiled-GUI.AppImage`, `.exe`, `.run`, `.pkg`, archives |
| Windows | `WiiCompiled-Setup.exe` | `.AppImage`, `.run`, `.pkg`, `.msi` |
| macOS | `WiiCompiled-Setup-macos.run` | `.AppImage`, `.exe`, `.pkg`, `.dmg` |

Auto-detect and manual selection accept only the real setup binary for the
current platform; other AppImages and the GUI application itself are rejected
and never probed. The selected file is checked with `--version` before it is
accepted (and `--version` on the GUI exits immediately without opening a
window). Its path is never written to settings and never copied into the GUI;
every start shows the empty binary picker. After a successful Compile / Install,
the GUI switches to the Manage Installation tab automatically. There is no
Wine fallback: the Linux build will not run the Windows `.exe`, and the Windows
build will not run the Linux AppImage.

## Prebuilt native executables

Self-contained executables are in `dist/` (no Python or Tk installation is
needed on the target machine). They contain the GUI program and a trimmed
Python + Tcl/Tk runtime only — not the WiiCompiled Setup binary. You can list
the archive contents with
`pyi-archive_viewer -l dist/linux/WiiCompiled-GUI`.

| Platform | File | Size |
|---|---|---|
| Linux x86-64 | `dist/linux/WiiCompiled-GUI` (ELF, single file) | ~11 MB |
| Linux x86-64 (AppImage) | `dist/linux/WiiCompiled-GUI.AppImage` (single-file AppImage) | ~11.3 MB |
| Windows x86-64 | `dist/windows/WiiCompiled-GUI.exe` (PE32+, single file, GUI subsystem) | ~7.8 MB |

The build keeps the size down by using Tkinter instead of Qt/PyQt6, building
with `--optimize 2`, and excluding unused Python stdlib modules (SSL, OpenSSL
`_hashlib`, sockets, http/e-mail, decimal/statistics, unittest/doctest/pydoc).
SHA-256 still works through Python's built-in `_sha2` implementation, so no
OpenSSL libraries are bundled. Qt hooks are no longer used.

```bash
# Linux (plain executable)
./dist/linux/WiiCompiled-GUI

# Linux (AppImage)
./dist/linux/WiiCompiled-GUI.AppImage

# Linux AppImage if FUSE is unavailable
APPIMAGE_EXTRACT_AND_RUN=1 ./dist/linux/WiiCompiled-GUI.AppImage
```

The Linux AppImage bundles the GUI in PyInstaller's onedir layout inside the
squashfs image, so it does not unpack itself to `/tmp` on every launch; it still
needs FUSE for normal mounting (or the extraction fallback above). It is built
with a pinned `appimagetool` 1.9.1 (checksum-verified in `build.sh`).

On Windows, double-click `WiiCompiled-GUI.exe`. The executable is not
code-signed, so SmartScreen may show an "unknown publisher" prompt; you can
rebuild it yourself with `./build.sh` or `build.ps1`.

The executables ask for your downloaded WiiCompiled Setup binary on every
launch (the picker starts empty). Only the form fields (game image, Retro Rewind
folder, payload choice, install directory, advanced flags, window geometry and
auto-scroll) are remembered in the per-user config location
(`~/.config/wiicompiled-gui/settings.json` on Linux,
`%APPDATA%\wiicompiled-gui\settings.json` on Windows); the setup binary path is
never stored. A native macOS app bundle can be built from this source on macOS
with `./build.sh macos`; it is not produced on Linux because PyInstaller cannot
cross-compile macOS bundles. macOS builds are unsigned/unnotarized by default,
so Gatekeeper may require an explicit Open/Allow unless you sign and notarize
them yourself.

### SHA-256 and signing notes

When a setup binary is selected, the GUI computes and displays its **SHA-256**
in the log and in the main header, next to the `--version` result. That digest
helps you compare the locally selected file against the checksum of the file
you downloaded; it is not a signature and does not prove who built the setup
binary. Download the setup from the official Releases page and verify its
checksum/signature there when available. The GUI executables themselves are
currently unsigned (SmartScreen on Windows; Gatekeeper on macOS).

### Rebuilding the executables

```bash
./build.sh                 # Linux + Linux AppImage + Windows (adds macOS on macOS)
./build.sh linux           # Linux one-file
./build.sh linux-appimage  # Linux AppImage (alias: ./build.sh appimage)
./build.sh windows         # Windows one-file (cross-built under Wine)
./build.sh macos           # macOS app bundle (must be run on macOS)
./build.sh linux-onedir    # fast-start folder instead of one extracted file
./build.sh windows-onedir
./build.sh macos-onedir
./build.sh all-onedir      # all native onedir targets
```

The default targets are single-file executables (including the Linux AppImage).
The optional `*-onedir` targets produce a folder
(`dist/linux-onedir/WiiCompiled-GUI/`,
`dist/windows-onedir/WiiCompiled-GUI/`) that starts faster because it is not
extracted to a temporary directory on every launch. The AppImage build
downloads `appimagetool-x86_64.AppImage` 1.9.1 into `.build/downloads/` the
first time and verifies its SHA-256; set `APPIMAGETOOL=/path/to/appimagetool`
to use a local copy instead. On Windows you can also run PowerShell natively:

```powershell
pwsh ./build.ps1            # dist\windows\WiiCompiled-GUI.exe
pwsh ./build.ps1 -Onedir    # dist\windows-onedir\WiiCompiled-GUI\
```

Build tooling is pinned in `packaging/requirements-build.txt`
(`pyinstaller==6.22.3`), and the Windows cross-build downloads a pinned
Python `3.12.10` into a dedicated Wine prefix at `.build/wineprefix`. The Linux
build uses PyInstaller in `.build/venv-linux` (with system site packages so the
distro Tk libraries are available). The same commands run in CI
(`.github/workflows/ci.yml`) on Linux, Windows and macOS, including a
`--self-test` smoke check of the built executables. Set `PYTHON=/path/to/python`
to choose the host interpreter for source tests/builds.

## Requirements (running from source)

- Python 3.10+
- Tkinter (standard library GUI module; installed separately on some Linux
  distributions)

Tkinter install examples:

```bash
# Arch / CachyOS / Manjaro
sudo pacman -S tk

# Debian / Ubuntu
sudo apt install python3-tk

# Fedora
sudo dnf install python3-tkinter
```

## Run

```bash
cd wiicompiled-gui
python3 wiicompiled_gui.py
```

Or install a launcher and desktop entry:

```bash
./install.sh            # per-user (~/.local)
./install.sh --system   # system-wide (/usr/local, needs sudo)
```

After installing, start it from the application menu as **WiiCompiled GUI** or
with `wiicompiled-gui`. Remove it with `./uninstall.sh` (add `--purge` to also
delete saved settings).

The source is split into three small files: `wii_core.py` (no GUI dependencies:
platform rules, command building, settings, NDJSON, probe/process helpers),
`wii_ui.py` (the Tkinter window) and `wiicompiled_gui.py` (entry point).

## Selecting the WiiCompiled binary (every launch)

Every launch starts on the picker page and asks for the downloaded WiiCompiled
Setup binary:

- **Browse…** selects it manually (the file picker is filtered to the one
  binary type this build accepts).
- **Auto-detect** looks in `~/Downloads`, `~/Desktop`, `PATH` and the current
  directory for the matching setup binary of this build only:
  `WiiCompiled-Setup*.AppImage` on Linux, `WiiCompiled-Setup.exe` on Windows,
  `WiiCompiled-Setup-macos.run` on macOS.
- **Continue** rejects files of the wrong platform type, then runs
  `<binary> --version` in the background to verify it. The GUI stays responsive
  and shows a **Cancel check** button while probing. On Linux/macOS it also sets
  the executable bit (`chmod +x`) if the AppImage/.run lost it.

The probe runs without a console window on Windows; timeout or cancellation
kills the whole probe process tree. On Linux, if the AppImage cannot mount via
FUSE, the probe automates a retry with `APPIMAGE_EXTRACT_AND_RUN=1` and reports
that extraction mode is in use.

The binary path is never saved, copied or remembered: the picker is empty on
every start and legacy settings containing a binary path are ignored and
stripped on the next save. Only the game/Retro Rewind/install fields are kept in
`~/.config/wiicompiled-gui/settings.json` (or the platform equivalent).
Use **Change binary…** in the main window to switch binaries while running; the
same platform restriction, background probe and cancellation apply.

The command style follows the build, not the file: the Windows build uses the
Windows flag-style CLI (`--silent`, `--verify-inputs`, `--repair-products`, …);
the Linux and macOS builds use the subcommand CLI (`install`, `check-products`,
…).

## Install & Compile tab

Fields map directly to the setup's CLI options:

| GUI field | CLI flag |
|---|---|
| Mario Kart Wii disc image | `--game <image>` |
| Retro Rewind folder (optional) | `--retro-dir <folder>` |
| Retro-WFC payload | `--download-retro-wfc-payload` / `--skip-retro-wfc-payload` |
| Install directory | `--install-dir <dir>` |
| Portable installation (Windows) | `--portable` |
| Force clean rebuild (Linux/macOS) | `--force-clean-build` |
| Advanced options (Linux/macOS) | `--workspace`, `--translator-bin`, `--disc-tool-bin`, `--cc`, `--cxx`, `--fuse-ld`, `--cmake`, `--ninja`, `--native-prebuilt-dir`, `--sysroot` |
| *(always added for install/verify/check/repair)* | `--progress-json` |

The disc image picker accepts `.iso`, `.gcm`, `.gcz`, `.ciso`, `.wbfs`, `.wia`
and `.rvz`. The Retro Rewind folder may be the `RetroRewind6` folder itself or
its parent. When a Retro Rewind folder is set, the payload dropdown chooses
between downloading the current signed payload and skipping it offline; when
it is empty the payload option is disabled and a base-game-only build is
configured.

The install directory prefills the CLI's default for the selected mode
(`~/.local/share/WiiCompiled/Install/Base` or `.../RetroRewind` on Linux/macOS,
`%LOCALAPPDATA%\Programs\WiiCompiled` on Windows) and follows the Retro Rewind
toggle until you edit it. **Default** resets it.

A live **Command preview** shows the exact argv the **Compile / Install**
button will run. **Verify Inputs** is available for the Windows setup
(`--verify-inputs`).

If an AppImage fails because FUSE is unavailable, the install/verify/check
task is automatically retried once with `APPIMAGE_EXTRACT_AND_RUN=1`.

## Manage Installation tab

| Button | Linux/macOS command | Windows command |
|---|---|---|
| Check Products | `check-products` | `--check-products --install-dir <dir> [--retro-dir <dir>]` |
| Repair Products | *(hidden; Windows-only)* | `--repair-products --install-dir <dir> --retro-dir <dir> (--download-retro-wfc-payload \| --skip-retro-wfc-payload)` |
| Launch WiiCompiled (base) | `launch-base` | `--launch-base` |
| Launch Retro Rewind | `launch-retro` | `--launch-retro` |
| Uninstall WiiCompiled | `uninstall` | `--uninstall --install-dir <dir>` |

On Windows, launch commands automatically use the `WiiCompiled-Setup.exe` copy
inside the install directory when present, because the setup's launch command
reads its installation relative to the executable. Windows `--uninstall`
spawns a background `--uninstall-worker`; the GUI's Job Object setup lets that
worker survive the launcher exiting while it removes the installation.

## Log window

The bottom panel is the live log:

- The executed command line is logged when every action starts.
- For install/verify/check/repair, `--progress-json` NDJSON lines are parsed:
  `progress` events drive the progress bar and status label, `products` reports
  are formatted, and the terminal `result` event is shown as `== SUCCESS ==` or
  `== FAILED ==` with its error and failure code. Malformed JSON lines are
  logged as plain output instead of stopping the task.
- Raw stdout lines and stderr diagnostics from the translator/compiler are kept
  in the log (batched so heavy Ninja output does not freeze the UI, with
  progress/status updates throttled to about 10 per second).
- The visible log keeps a capped recent history for speed; the complete log is
  streamed to a temporary file and **Save Log…** exports the full history even
  if the Text widget trimmed older lines.
- **Cancel** asks the setup to stop gracefully (SIGINT to the process group on
  Linux/macOS; the `MKWCOMPILED_CANCEL_EVENT` named event on Windows) and force
  kills the whole process tree after a timeout. On Windows, tasks run inside a
  Job Object with kill-on-close; cancellation/termination uses
  `TerminateJobObject` with a `taskkill /T /F` fallback so cmake/ninja/cl child
  processes cannot be left behind. Closing the window while a task runs stops
  the task and its process tree first.
- **Clear Log** and **Save Log…** manage the log; **Auto-scroll** follows new
  output.

## CLI Commands tab

Shows the complete command synopsis for the build's CLI style, for reference.

## Tests

```bash
python3 test_wiicompiled_gui.py
```

On a headless Linux host, run it with `xvfb-run -a python3
test_wiicompiled_gui.py`; Tkinter must be installed. The suite covers
per-platform binary acceptance rules, command construction for both CLI styles,
NDJSON parsing and product report formatting, settings recovery, SHA-256,
background probe timeout/cancellation with process-tree cleanup, AppImage FUSE
fallback in probes and tasks, malformed/full log save, progress-flood
throttling, graceful and force cancellation, background-child policy, and a
Tkinter GUI flow (first-run binary picker, wrong-platform rejection, fake
install with progress events, check-products and failure reporting). Windows
Job Object and Windows `TaskWorker` tests run on Windows (and under Wine in the
cross-build environment). `GuiFlowTests` use Linux AppImage fixtures and are
skipped on other hosts.

## Notes

- No WiiCompiled Setup binary, Nintendo game data or other WiiCompiled files are
  included, bundled, copied, remembered or downloaded by this GUI or its
  executables. You download the setup binary for your platform and pick it on
  every launch.
- You still need your own legally dumped clean PAL `RMCP01`, NTSC-U `RMCE01` or
  NTSC-J `RMCJ01` disc image.
- A Windows `.exe` setup is only accepted by the Windows build. The Linux build
  accepts only the AppImage and the macOS build only the `.run` binary.
- No third-party artwork is bundled. The AppImage build generates a minimal
  original placeholder icon because `appimagetool` requires one.
- The installer may need ~20 GB of free disk space during a build; that is
  handled by the WiiCompiled setup itself.
