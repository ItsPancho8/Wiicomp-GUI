#!/usr/bin/env python3
"""Tkinter user interface for WiiCompiled GUI."""

from __future__ import annotations

import base64
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

from wii_core import (
    ADVANCED_FIELDS, APP_NAME, APP_TITLE, APP_VERSION,
    CLI_REFERENCE_LINUX, CLI_REFERENCE_WINDOWS, DEFAULT_SETTINGS,
    LAUNCH_ACTIONS, RELEASES_URL, ProbeCancelled, TaskWorker,
    base_command, build_command, cancel_probe, check_binary_for_platform,
    default_install_dir, display_command, ensure_executable, expand_path,
    file_sha256, format_products_report, host_platform, host_variant,
    launch_binary_for, load_settings, looks_like_fuse_error, parse_ndjson_line,
    platform_rule, probe_binary_with_fuse_fallback, save_settings,
)

PAYLOAD_CHOICES = (
    ("Download current payload (online)", "download"),
    ("Skip payload (offline)", "skip"),
)
# Crisp 18x18 check icons embedded so the GUI has no extra asset dependency.
CHECK_ICON_LIGHT_OFF = (
    "iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAABp0lEQVR42s2UMWsUURSFz7lv5hnHpImCEBbRRSJqLCSxsbSwcEHS2FtMIYi1nSzpBDsRLKawtwlCGv+CkRRmVzbIYhEEwS5xjG/23WuxsyEiLmbZwgMXXvMdHod7LgHAzEjSAODN5mZ20P82U1UDK8uSOKIsyyxNE840zxzcXVkpj7IcPZ4+LxZixBMhbwN2SlUJ4DcjACYiBvC7mr11DmuPH+VfzIw0M7549fpsub//7uqVS43LF8/D+wT8w6N2giGEAT5++oxOt7ebzc7eeHj/3teEpK09e9levn6tcefWzZ8APP5BF84tBACN91sf2iQfSFGszzlBa2mxaQB8jJFmNnZijATglxab5gStolifS9JUvVBOpqljnQFIjv2NiAAA0tRxyKqXEAYGQM1wbNWMhjAwGQYIYkKNWMGU9J8aEbBJDUaseJ8QgHCCuGtGvE+YVJUENf1RVdEAQFUP9+RvUlU451BV0YasBMnz1b2o2Nje6RNAcM4ZybHjnDMAYXunz6jYyPPVvaQubbvT7bUAHKe0Jzrd3u786fn2Yfunckamddh+AaWcDBK41T91AAAAAElFTkSuQmCC"
)
CHECK_ICON_LIGHT_ON = (
    "iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAAC1ElEQVR42q2UwWtcVRTGf+e++968mfHNGNs0aRpwWezaFiyIO0uJhmwEDREUbKGK0G2llGD/Aau1DbqT2hYELYEIZiGuzEKrO0VcuLBpGU2b0JeZN/Peu/d08TLtpN32wLe693zc757vOwIAKiAKwMlfG2xuxISlUvSE0QobSmGFsb19vnixN9orD0lmr06FJj6n8CpKE/U7Z6MlihhF6AqsFr7/Mcvzt0GluvzGyoQtil9Msn/aRHUwBlSBx3hQRARBcf0eLr1zqwzDw3wz0zEgGgyyRZNMTQfJ+EBqTZWwrhI1VKL6LphaQ9XG2tNYTTI+MMnUdDDIFitpszcSS/GHHT94QGoN0FLAALpblAjOKXEkvDAZcfPfQoMio/z/r/WS8JDB+AiljsiOjqEceYhKDgxyZWlhkrWPnuedoy36mYoNpI7xkSEsFRE/bA1MhdEyAt2u48t3J3nzSELa96zfKwksqOIJS7XDEQpQesj7HozQjA1ewQaQbjk+OD7Gey+32dh2zH66ztrffRqxId+qJmsq/eBVSSLhq5P7Ofv6HrqpoxYK6X3HqWNjXJyfAODDqx3W/uzSagV4/+jVdviReaEcnIp4+6U2AJs9z+ffbXDitT1cWqhI3r/S4frP90nalqLcLd8CeK/ENcPNf/qcvvYfn7y1j4vz+zjQtpx4pSI+daXD0uomSSug9PqExezQsaoQWOHC93fJnXJpYYIzM88B8NmPWyz9cI/k2ZDSKU+4HcVSWEGdgcrMrbbl8uomCpyf28u3v21z+usOz7Qszj9OAqgaCisWb3LEZagqQOE9zSRg6actbvy+zUbqiCLBKyjD2OiQRBEyvMkNy3OpworPMwHJEaseo83Y6t2eahQFaoJAVYwiwU5orYLkPs9EYYXludSCiqutLEp6ewa0Cq0YHIoVwbvRtOiOVzw+z2o+vXPL1eqLj9L/dNbI01lsDwBz7Wn7B3d5LAAAAABJRU5ErkJggg=="
)
CHECK_ICON_DARK_OFF = (
    "iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAABy0lEQVR42s2Uv2tTURTHz/fc925+WeTRSlQC6uDgVFviv+CiY4cOnTIUMXNH5eEmmRzqUCSTg4OjXZwFEUUcRRyLEmxMoSSv7968+3UIkRZMxZLBDxy4y/fLuecXRERIAgBFRO5ublbrtUtle5TTuRxyDGtLdOUSesPvR692dkbHtZg+Wu2tyxeW6g/J4va4KGrCAApOGEFIgTIyZgiY1z/2e4+6251vJAEhcb+d1itJ6f1gMGh8+vhBxmMvOOnxG5ISRbHcXG1KkiR72SC/9XQ77UUCsPbgcdrv7zdevnieqzF2YkL5MxCS8vXLZ7e2vtFYXFxKBbhnWq2thfK50pN3b98sHBz8NJVKFaoKY6IZYWCtRVGMjXO5XLl67eKN66vPIu9HNvB8xXsPAAwhCDkrmwkhBAEg3nsEhor3I6vWWgIaZtXkNAAIoMFaS522UM7IVKsyJ/5To+l6nIWpVp1zIIP+reWzppwM6pxDFMdVp9AsjmOSFFWVEMLp31AVkhLHMSfaqtNut3OoanaXV5oIRXBZltE5R+fyGeGYZRlDEdzyShOqZrfb7RxGQmLYTtMkSe6srW/8y9KWkiTZG/ZHqZCY4xmZ02H7BXyaNzrahjXLAAAAAElFTkSuQmCC"
)
CHECK_ICON_DARK_ON = (
    "iVBORw0KGgoAAAANSUhEUgAAABIAAAASCAYAAABWzo5XAAACs0lEQVR42q2UPYhUVxSAv3Pvfe/tzOyMu+huiFkRUgoSMVgZCEKwSNQQSSBtIojEIo1WYnZcCASMYGORIpImkHQBNUX8gYASgk2wUJsUko0SZXV+nJl97917j8VzXHeNnQcO3B/Od345AoCqIKIAr89rfbrHxOOsqzHvCc+JyVo6ma+TRy2W752Q4fO2Mj5sOnxnoyStrwTZrRoaaBCUVSAERayK2IGiv2nZW/jnzOa7qIqAyuYj91/Dp9ez5tRcIgWy2vwFEYE8pCz3O4viih13vp39z4CoFtLOWlNzdTfKExfVmTVqo1oTNbFRjYla+KB1N8onWlNzWkgbRGX90QfNRq43m9Pr3khMREFeFoUPMJHAmzPCrbtRI5b+o+6/g0y2mGyYp0BNXgIYQwBGJbT3Jfx8MOOj7Y7+SMUaatkwT41JowKxqiVYA2YN0gh0h/DN/oQPtloGBdzrKs4KqkSTRjVVCyunPkJ3BI/zFZgz8KAPn+20fPy2pTNUPv8h58rtwGQGMVaZmHHoQaGWwqlPEg7vcjwcKKmDpQEceMdyfE8CwMJ5zx9/R6YbQtSVqN0YtFzCW5uED7dZAHoj5fQlzxe7HPN7K8iJcyW//BWYbQrer07fAcQIzRRuLEa+/rXk2PsJx/ckzDSFT3e4Z5Cz1wIbJqsSrO2MG0+sAqkVvvvd4wPM70049G71/eOfnu+vBmabFeSFaQdcLIwYW9VKFWabwtlrAVX48j3HxZuRhXOeDZMQ4v9Oh4mFEZfXs8LlOlIqso+wvgE/XQ9cvh14OIAsqZzoGsLTp1FezwqzdHKmD1woNRXQQqo0tZGhnaFq5lBrUEBlrIKCFpUNF5ZOzvQNqEiq7bzXWRz6WlZ6Iz4YKbwRwUoZqruPK1p6I0Nfy/JeZ1FSbT9lv7I18moW2xNV8HedHtZcyAAAAABJRU5ErkJggg=="
)
UI_POLL_MS = 20
LOG_FLUSH_MS = 40
PROGRESS_UI_MS = 100
LOG_VIEW_MAX_LINES = 20000
LOG_LINES_KEEP = 30000


def _human_size(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{num} B"


class MainWindow:
    """The application window (welcome picker + main tabs + live log)."""

    def __init__(self, root: tk.Tk | None = None):
        self.root = root or tk.Tk()
        self._owns_root = root is None
        self._closing = False
        self._events: queue.Queue = queue.Queue()
        self._poll_after = None
        self._progress_timer = None
        self._log_flush_after = None
        self._hide_progress_after = None
        self._progress_visible = False
        self._latest_progress = None
        self._last_progress_ui = 0.0

        self.settings = load_settings()
        self.platform = host_platform()
        self.variant = host_variant(self.platform)
        self.binary_path = ""
        self.binary_version = ""
        self.binary_sha256 = ""
        self.auto_install_dir = ""
        self.worker: TaskWorker | None = None
        self.busy = False
        self.pending_action: str | None = None
        self.result_payload: dict | None = None
        self.products_report: dict | None = None
        self._active_task: dict | None = None
        self._task_fuse_hint = False
        self._task_extract_mode = False
        self._probe: dict | None = None
        self._advanced_visible = False
        self._restoring = False

        self.log_lines: list[str] = []
        self._pending_log: list[tuple[str, str]] = []
        self._log_file = tempfile.TemporaryFile(
            mode="w+", encoding="utf-8", errors="replace", newline="\n"
        )
        self._log_file_dirty = False

        self._setup_style()
        self.root.title(APP_TITLE)
        self.root.geometry("980x820")
        self.root.minsize(760, 600)

        self.container = ttk.Frame(self.root)
        self.container.pack(fill="both", expand=True)
        self.container.grid_rowconfigure(0, weight=1)
        self.container.grid_columnconfigure(0, weight=1)
        self.welcome_page = self._build_welcome_page()
        self.main_page = self._build_main_page()
        self.welcome_page.grid(row=0, column=0, sticky="nsew")
        self.main_page.grid(row=0, column=0, sticky="nsew")
        self.current_page = self.welcome_page

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._restore_settings()
        self._poll_after = self.root.after(UI_POLL_MS, self._drain_events)
        self.root.after(0, self._bootstrap)

    # ------------------------------------------------------------------ style
    def _setup_style(self) -> None:
        self.style = ttk.Style(self.root)
        try:
            bg = self.style.lookup("TFrame", "background") or self.root.cget("background")
            fg = self.style.lookup("TLabel", "foreground") or "black"
        except tk.TclError:
            bg, fg = self.root.cget("background"), "black"
        self.bg = bg or "#f0f0f0"
        self.fg = fg or "#1f2328"
        self.text_bg = self.style.lookup("TEntry", "fieldbackground") or "#ffffff"
        self.dim_fg = "#6e7781" if not self._is_dark() else "#8b949e"
        try:
            base = tkfont.nametofont("TkDefaultFont")
            self.font_base = base
            self.font_title = base.copy()
            self.font_title.configure(size=20, weight="bold")
            self.font_header = base.copy()
            self.font_header.configure(size=14, weight="bold")
            self.font_bold = base.copy()
            self.font_bold.configure(weight="bold")
            self.font_small = base.copy()
            self.font_small.configure(size=max(8, int(base.actual("size")) - 1))
            self.font_mono = tkfont.nametofont("TkFixedFont").copy()
            self.font_mono.configure(size=max(9, int(base.actual("size")) - 1))
        except tk.TclError:
            self.font_base = self.font_title = self.font_header = None
            self.font_bold = self.font_small = self.font_mono = None
        self._check_icons = {}
        try:
            for name, off_b64, on_b64 in (
                ("light", CHECK_ICON_LIGHT_OFF, CHECK_ICON_LIGHT_ON),
                ("dark", CHECK_ICON_DARK_OFF, CHECK_ICON_DARK_ON),
            ):
                self._check_icons[name] = {
                    "off": tk.PhotoImage(data=off_b64, master=self.root),
                    "on": tk.PhotoImage(data=on_b64, master=self.root),
                }
        except tk.TclError:
            self._check_icons = {}

    def _icon_checkbutton(self, parent, text: str, variable,
                          **kwargs) -> tk.Checkbutton:
        """A flat checkbox with custom rounded/checked image indicators."""
        icons = self._check_icons.get("dark" if self._is_dark() else "light", {})
        options = dict(
            text="  " + text,
            variable=variable,
            indicatoron=False,
            onvalue=True,
            offvalue=False,
            compound="left",
            bg=self.bg,
            fg=self.fg,
            activebackground=self.bg,
            activeforeground=self.fg,
            selectcolor=self.bg,
            disabledforeground=self.dim_fg,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            padx=0,
            pady=2,
            anchor="w",
            cursor="hand2",
            font=self.font_base,
        )
        if icons:
            options.update(image=icons["off"], selectimage=icons["on"])
        options.update(kwargs)
        return tk.Checkbutton(parent, **options)

    def _is_dark(self) -> bool:
        try:
            r, g, b = self.root.winfo_rgb(self.bg)
            return (0.299 * r + 0.587 * g + 0.114 * b) / 65535.0 < 0.5
        except (tk.TclError, AttributeError):
            return False

    def _color(self, kind: str) -> str:
        if self._is_dark():
            colors = {
                "normal": "#d4d4d4", "dim": "#8b949e", "cmd": "#79c0ff",
                "progress": "#d2a8ff", "success": "#7ee787", "error": "#ff7b72",
                "warn": "#e3b341", "heading": "#ffa657", "stderr": "#9da5b4",
                "info": "#a5d6ff",
            }
        else:
            colors = {
                "normal": "#1f2328", "dim": "#6e7781", "cmd": "#0969da",
                "progress": "#8250df", "success": "#1a7f37", "error": "#cf222e",
                "warn": "#9a6700", "heading": "#953800", "stderr": "#57606a",
                "info": "#0550ae",
            }
        return colors.get(kind, colors["normal"])

    def _tk_label(self, parent, text: str = "", **kwargs) -> tk.Label:
        kwargs.setdefault("bg", self.bg)
        kwargs.setdefault("fg", self.fg)
        kwargs.setdefault("anchor", "w")
        kwargs.setdefault("justify", "left")
        return tk.Label(parent, text=text, **kwargs)

    # ------------------------------------------------------------------ pages
    def _show_page(self, page) -> None:
        self.current_page = page
        page.tkraise()

    def _select_tab(self, tab) -> None:
        try:
            self.notebook.select(tab)
        except tk.TclError:
            pass

    def _rule(self) -> dict:
        return platform_rule(self.platform)

    def _build_welcome_page(self) -> ttk.Frame:
        rule = self._rule()
        page = ttk.Frame(self.container)
        page.grid_rowconfigure(0, weight=1)
        page.grid_rowconfigure(2, weight=2)
        page.grid_columnconfigure(0, weight=1)
        page.grid_columnconfigure(2, weight=1)

        card = ttk.Frame(page, padding=(28, 24))
        card.grid(row=1, column=1, sticky="ew")
        card.grid_columnconfigure(0, weight=1)
        self.welcome_card = card
        row = 0

        self.welcome_title_label = self._tk_label(
            card, f"WiiCompiled GUI — {rule['name']}", font=self.font_title
        )
        self.welcome_title_label.grid(row=row, column=0, sticky="w")
        row += 1

        self.welcome_subtitle_label = self._tk_label(
            card,
            "This app does not include, copy or remember the WiiCompiled Setup "
            f"binary: download the {rule['name']} build from the Releases page "
            f"({RELEASES_URL}) and choose its path below each time you start. "
            "The GUI wraps its command-line installer, maintenance and launch commands.",
            wraplength=640, cursor="hand2",
        )
        self.welcome_subtitle_label.grid(row=row, column=0, sticky="ew", pady=(10, 0))
        self.welcome_subtitle_label.bind(
            "<Button-1>", lambda _e: webbrowser.open(RELEASES_URL)
        )
        row += 1

        self.welcome_binary_label = self._tk_label(
            card, f"WiiCompiled binary ({rule['label']})", font=self.font_bold
        )
        self.welcome_binary_label.grid(row=row, column=0, sticky="w", pady=(16, 4))
        row += 1

        binary_row = ttk.Frame(card)
        binary_row.grid(row=row, column=0, sticky="ew")
        binary_row.grid_columnconfigure(0, weight=1)
        self.welcome_binary_var = tk.StringVar()
        self.welcome_binary_edit = ttk.Entry(
            binary_row, textvariable=self.welcome_binary_var
        )
        self.welcome_binary_edit.grid(row=0, column=0, sticky="ew")
        self.welcome_binary_edit.bind("<Return>", lambda _e: self._welcome_continue())
        self.welcome_browse_btn = ttk.Button(
            binary_row, text="Browse…", command=self._browse_welcome_binary
        )
        self.welcome_browse_btn.grid(row=0, column=1, padx=(8, 0))
        row += 1

        detect_row = ttk.Frame(card)
        detect_row.grid(row=row, column=0, sticky="ew", pady=(10, 0))
        detect_row.grid_columnconfigure(1, weight=1)
        self.welcome_detect_btn = ttk.Button(
            detect_row, text="Auto-detect", command=self._auto_detect_binary
        )
        self.welcome_detect_btn.grid(row=0, column=0, sticky="w")
        self.welcome_detect_hint = self._tk_label(
            detect_row, "Looks in Downloads, Desktop and PATH", fg=self.dim_fg
        )
        self.welcome_detect_hint.grid(row=0, column=1, sticky="w", padx=(10, 0))
        row += 1

        self.welcome_formats_label = self._tk_label(
            card, rule["formats"], font=self.font_small, fg=self.dim_fg,
            wraplength=640, pady=8,
        )
        self.welcome_formats_label.grid(row=row, column=0, sticky="ew", pady=(10, 0))
        row += 1

        self.welcome_status_label = self._tk_label(
            card, "", wraplength=640, justify="left", anchor="w"
        )
        self.welcome_status_label.grid(row=row, column=0, sticky="ew", pady=(4, 4))
        row += 1

        button_row = ttk.Frame(card)
        button_row.grid(row=row, column=0, sticky="ew", pady=(8, 0))
        button_row.grid_columnconfigure(0, weight=1)
        self.welcome_cancel_probe_btn = ttk.Button(
            button_row, text="Cancel check", command=self._cancel_probe
        )
        self.welcome_cancel_probe_btn.grid(row=0, column=1, padx=(0, 8))
        self.welcome_cancel_probe_btn.grid_remove()
        self.welcome_continue_btn = ttk.Button(
            button_row, text="Continue", command=self._welcome_continue
        )
        self.welcome_continue_btn.grid(row=0, column=2)
        self.welcome_continue_btn.configure(width=18)
        return page

    def _build_main_page(self) -> ttk.Frame:
        page = ttk.Frame(self.container, padding=(12, 10))
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)

        header = ttk.Frame(page)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        header.grid_columnconfigure(0, weight=1)
        titles = ttk.Frame(header)
        titles.grid(row=0, column=0, sticky="ew")
        titles.grid_columnconfigure(0, weight=1)
        self.header_title = self._tk_label(
            titles, "WiiCompiled Setup", font=self.font_header
        )
        self.header_title.grid(row=0, column=0, sticky="w")
        self.header_subtitle = self._tk_label(
            titles, "", wraplength=760, fg=self.dim_fg
        )
        self.header_subtitle.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.change_binary_btn = ttk.Button(
            header, text="Change binary…", command=self._change_binary
        )
        self.change_binary_btn.grid(row=0, column=1, sticky="ne", padx=(10, 0))

        self.paned = ttk.Panedwindow(page, orient="vertical")
        self.paned.grid(row=1, column=0, sticky="nsew")

        tabs_holder = ttk.Frame(self.paned)
        tabs_holder.grid_rowconfigure(0, weight=1)
        tabs_holder.grid_columnconfigure(0, weight=1)
        self.notebook = ttk.Notebook(tabs_holder)
        self.notebook.grid(row=0, column=0, sticky="nsew")
        self.install_tab = self._build_install_tab()
        self.manage_tab = self._build_manage_tab()
        self.reference_tab = self._build_reference_tab()
        self.notebook.add(self.install_tab, text="Install & Compile")
        self.notebook.add(self.manage_tab, text="Manage Installation")
        self.notebook.add(self.reference_tab, text="CLI Commands")
        self.paned.add(tabs_holder, weight=3)
        self.paned.add(self._build_log_panel(), weight=2)
        return page

    def _build_install_tab(self) -> ttk.Frame:
        tab = ttk.Frame(self.notebook)
        tab.grid_rowconfigure(0, weight=1)
        tab.grid_columnconfigure(0, weight=1)
        canvas = tk.Canvas(tab, highlightthickness=0, bg=self.bg)
        vsb = ttk.Scrollbar(tab, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.grid(row=0, column=1, sticky="ns")
        canvas.grid(row=0, column=0, sticky="nsew")
        inner = ttk.Frame(canvas, padding=(14, 14, 14, 14))
        window = canvas.create_window((0, 0), window=inner, anchor="nw")

        def on_inner(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas(event):
            canvas.itemconfigure(window, width=event.width)

        inner.bind("<Configure>", on_inner)
        canvas.bind("<Configure>", on_canvas)

        inner.bind_all("<MouseWheel>", lambda e: self._wheel_event_if_inside(canvas, e), add="+")
        inner.bind_all("<Button-4>", lambda _e: self._wheel_if_inside(canvas, -2), add="+")
        inner.bind_all("<Button-5>", lambda _e: self._wheel_if_inside(canvas, 2), add="+")
        self._install_canvas = canvas
        self._install_inner = inner

        inner.grid_columnconfigure(1, weight=1)
        row = 0
        self.game_var = tk.StringVar()
        self.retro_var = tk.StringVar()
        self.payload_var = tk.StringVar(value=PAYLOAD_CHOICES[0][0])
        self.install_dir_var = tk.StringVar()
        self.portable_var = tk.BooleanVar(value=False)
        self.force_clean_var = tk.BooleanVar(value=False)

        # Mario Kart Wii disc image
        game_label = ttk.Label(inner, text="Mario Kart Wii disc image:")
        self.game_tooltip = (
            "Clean PAL RMCP01, NTSC-U RMCE01 or NTSC-J RMCJ01 disc image "
            "(.iso, .gcm, .gcz, .ciso, .wbfs, .wia, .rvz)"
        )
        game_label.configure(cursor="question_arrow")
        self.game_edit = ttk.Entry(inner, textvariable=self.game_var)
        self.game_browse_btn = ttk.Button(
            inner, text="Browse…", command=self._browse_game
        )
        game_label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        self.game_edit.grid(row=row, column=1, sticky="ew", pady=4)
        self.game_browse_btn.grid(row=row, column=2, sticky="w", padx=(10, 0), pady=4)
        row += 1

        # Retro Rewind folder
        self.retro_label = ttk.Label(inner, text="Retro Rewind folder (optional):")
        self.retro_edit = ttk.Entry(inner, textvariable=self.retro_var)
        self.retro_browse_btn = ttk.Button(
            inner, text="Browse…", command=self._browse_retro
        )
        self.retro_label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        self.retro_edit.grid(row=row, column=1, sticky="ew", pady=4)
        self.retro_browse_btn.grid(row=row, column=2, sticky="w", padx=(10, 0), pady=4)
        row += 1

        # Retro-WFC payload
        payload_label = ttk.Label(inner, text="Retro-WFC payload:")
        self.payload_combo = ttk.Combobox(
            inner, textvariable=self.payload_var, state="readonly", width=30,
            values=[label for label, _mode in PAYLOAD_CHOICES],
        )
        self.payload_hint = self._tk_label(
            inner, "Only used when a Retro Rewind folder is set",
            font=self.font_small, fg=self.dim_fg,
        )
        payload_label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        self.payload_combo.grid(row=row, column=1, sticky="w", pady=4)
        self.payload_hint.grid(row=row, column=2, columnspan=2, sticky="w",
                               padx=(10, 0), pady=4)
        row += 1

        # Install directory
        install_label = ttk.Label(inner, text="Install directory:")
        self.install_dir_edit = ttk.Entry(inner, textvariable=self.install_dir_var)
        self.install_dir_browse_btn = ttk.Button(
            inner, text="Browse…", command=self._browse_install_dir
        )
        self.install_dir_default_btn = ttk.Button(
            inner, text="Default", command=self._reset_install_dir
        )
        install_label.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        self.install_dir_edit.grid(row=row, column=1, sticky="ew", pady=4)
        self.install_dir_browse_btn.grid(row=row, column=2, sticky="w",
                                         padx=(10, 0), pady=4)
        self.install_dir_default_btn.grid(row=row, column=3, sticky="w",
                                          padx=(6, 0), pady=4)
        row += 1

        # Variant-specific checkboxes
        check_row = ttk.Frame(inner)
        check_row.grid(row=row, column=0, columnspan=4, sticky="ew", pady=(6, 4))
        self.portable_check = self._icon_checkbutton(
            check_row, "Portable installation (--portable)", self.portable_var
        )
        self.portable_check.grid(row=0, column=0, sticky="w")
        self.force_clean_check = self._icon_checkbutton(
            check_row, "Force clean rebuild (--force-clean-build)",
            self.force_clean_var,
        )
        self.force_clean_check.grid(row=0, column=1, sticky="w", padx=(16, 0))
        row += 1

        # Action buttons
        buttons = ttk.Frame(inner)
        buttons.grid(row=row, column=0, columnspan=4, sticky="ew", pady=(6, 6))
        self.install_btn = ttk.Button(
            buttons, text="Compile / Install", command=lambda: self._launch_action("install")
        )
        self.install_btn.grid(row=0, column=0, sticky="w", ipadx=12, ipady=4)
        self.verify_btn = ttk.Button(
            buttons, text="Verify Inputs", command=lambda: self._launch_action("verify")
        )
        self.verify_btn.grid(row=0, column=1, sticky="w", padx=(8, 0), ipadx=8, ipady=4)
        row += 1

        preview_label = ttk.Label(inner, text="Command preview (Compile / Install):")
        preview_label.grid(row=row, column=0, columnspan=4, sticky="w", pady=(4, 2))
        row += 1
        self.preview_edit = tk.Text(
            inner, height=3, wrap="word", font=self.font_mono,
            bg=self.text_bg, fg=self.fg, relief="solid", borderwidth=1,
            highlightthickness=0, padx=6, pady=4,
        )
        self.preview_edit.grid(row=row, column=0, columnspan=4, sticky="ew")
        self.preview_edit.configure(state="disabled")
        row += 1

        # Collapsible advanced Linux/macOS overrides
        self.advanced_toggle = ttk.Button(
            inner, text="▸ Advanced options", command=self._toggle_advanced
        )
        self.advanced_toggle.grid(row=row, column=0, columnspan=4, sticky="w",
                                  pady=(10, 4))
        row += 1
        self.advanced_group = ttk.Frame(inner, padding=(16, 4, 0, 4))
        self.advanced_group.grid(row=row, column=0, columnspan=4, sticky="ew")
        self.advanced_group.grid_columnconfigure(1, weight=1)
        self.advanced_vars: dict[str, tk.StringVar] = {}
        self.advanced_edits: dict[str, ttk.Entry] = {}
        self.advanced_browse_btns: list[ttk.Button] = []
        for index, (key, label_text, browse_mode, tooltip) in enumerate(ADVANCED_FIELDS):
            label = ttk.Label(self.advanced_group, text=label_text)
            label.grid(row=index, column=0, sticky="w", padx=(0, 10), pady=3)
            var = tk.StringVar()
            edit = ttk.Entry(self.advanced_group, textvariable=var)
            edit.grid(row=index, column=1, sticky="ew", pady=3)
            self.advanced_vars[key] = var
            self.advanced_edits[key] = edit
            var.trace_add("write", lambda *_a: self._update_preview())
            if browse_mode:
                browse = ttk.Button(
                    self.advanced_group, text="Browse…",
                    command=lambda k=key, m=browse_mode: self._browse_advanced(k, m),
                )
                browse.grid(row=index, column=2, sticky="w", padx=(10, 0), pady=3)
                self.advanced_browse_btns.append(browse)
        self.advanced_group.grid_remove()
        row += 1
        inner.grid_rowconfigure(row, weight=1)
        inner.grid_rowconfigure(row + 1, weight=1)

        # Traces / events
        self.game_var.trace_add("write", lambda *_a: self._update_preview())
        self.install_dir_var.trace_add("write", lambda *_a: self._update_preview())
        self.retro_var.trace_add("write", lambda *_a: self._on_retro_changed())
        self.portable_var.trace_add("write", lambda *_a: self._update_preview())
        self.force_clean_var.trace_add("write", lambda *_a: self._update_preview())
        self.payload_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_payload_changed())
        return tab

    @staticmethod
    def _pointer_over_canvas(canvas: tk.Canvas) -> bool:
        try:
            x, y = canvas.winfo_pointerxy()
            widget = canvas.winfo_containing(x, y)
        except (tk.TclError, AttributeError):
            return False
        while widget is not None:
            if widget is canvas:
                return True
            widget = getattr(widget, "master", None)
        return False

    @classmethod
    def _wheel_event_if_inside(cls, canvas: tk.Canvas, event) -> None:
        if not cls._pointer_over_canvas(canvas):
            return
        delta = -2 if event.delta > 0 else 2
        canvas.yview_scroll(delta, "units")

    @classmethod
    def _wheel_if_inside(cls, canvas: tk.Canvas, units: int) -> None:
        if cls._pointer_over_canvas(canvas):
            canvas.yview_scroll(units, "units")

    def _build_manage_tab(self) -> ttk.Frame:
        page = ttk.Frame(self.notebook, padding=(14, 14))
        page.grid_columnconfigure(0, weight=1)
        page.grid_columnconfigure(1, weight=1)
        info = ttk.Label(
            page,
            text=("These buttons run the maintenance and launch commands of the "
                  "selected binary. The Install directory and Retro Rewind folder "
                  "are taken from the Install & Compile tab."),
            wraplength=760, justify="left",
        )
        info.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        self.check_btn = ttk.Button(
            page, text="Check Products", command=lambda: self._launch_action("check")
        )
        self.repair_btn = ttk.Button(
            page, text="Repair Products", command=lambda: self._launch_action("repair")
        )
        self.launch_base_btn = ttk.Button(
            page, text="Launch WiiCompiled (base game)",
            command=lambda: self._launch_action("launch_base"),
        )
        self.launch_retro_btn = ttk.Button(
            page, text="Launch Retro Rewind",
            command=lambda: self._launch_action("launch_retro"),
        )
        self.uninstall_btn = ttk.Button(
            page, text="Uninstall WiiCompiled…",
            command=lambda: self._launch_action("uninstall"),
        )
        self.check_btn.grid(row=1, column=0, sticky="ew", padx=(0, 5), pady=5,
                            ipady=5)
        self.repair_btn.grid(row=1, column=1, sticky="ew", padx=(5, 0), pady=5,
                             ipady=5)
        self.launch_base_btn.grid(row=2, column=0, sticky="ew", padx=(0, 5), pady=5,
                                  ipady=5)
        self.launch_retro_btn.grid(row=2, column=1, sticky="ew", padx=(5, 0), pady=5,
                                   ipady=5)
        self.uninstall_btn.grid(row=3, column=0, sticky="ew", padx=(0, 5), pady=5,
                                ipady=5)
        self.manage_note = ttk.Label(page, text="", wraplength=760, justify="left")
        self.manage_note.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        return page

    def _build_reference_tab(self) -> ttk.Frame:
        page = ttk.Frame(self.notebook, padding=(14, 14))
        page.grid_rowconfigure(1, weight=1)
        page.grid_columnconfigure(0, weight=1)
        label = ttk.Label(
            page,
            text=("Commands supported by the selected WiiCompiled Setup binary. "
                  "The GUI passes the fields above to these exact commands."),
            wraplength=760, justify="left",
        )
        label.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        text_frame = ttk.Frame(page)
        text_frame.grid(row=1, column=0, sticky="nsew")
        text_frame.grid_rowconfigure(0, weight=1)
        text_frame.grid_columnconfigure(0, weight=1)
        self.reference_edit = tk.Text(
            text_frame, wrap="word", font=self.font_mono, bg=self.text_bg,
            fg=self.fg, relief="solid", borderwidth=1, highlightthickness=0,
            padx=6, pady=4,
        )
        ref_sb = ttk.Scrollbar(text_frame, orient="vertical",
                               command=self.reference_edit.yview)
        self.reference_edit.configure(yscrollcommand=ref_sb.set)
        self.reference_edit.grid(row=0, column=0, sticky="nsew")
        ref_sb.grid(row=0, column=1, sticky="ns")
        self.reference_edit.configure(state="disabled")
        return page

    def _build_log_panel(self) -> ttk.LabelFrame:
        group = ttk.LabelFrame(self.paned, text="Log", padding=(10, 8))
        group.grid_rowconfigure(1, weight=1)
        group.grid_columnconfigure(0, weight=1)

        status_row = ttk.Frame(group)
        status_row.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        status_row.grid_columnconfigure(0, weight=1)
        self.status_label = self._tk_label(status_row, "Ready", anchor="w")
        self.status_label.grid(row=0, column=0, sticky="ew")
        self.progress_bar = ttk.Progressbar(
            status_row, orient="horizontal", mode="indeterminate", maximum=100
        )
        self.progress_bar.grid(row=0, column=1, sticky="e", padx=(8, 8))
        self.progress_bar.configure(length=190)
        self.progress_bar.grid_remove()
        self.cancel_btn = ttk.Button(
            status_row, text="Cancel", command=self._cancel_clicked, state="disabled"
        )
        self.cancel_btn.grid(row=0, column=2, sticky="e")

        log_frame = ttk.Frame(group)
        log_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_view = tk.Text(
            log_frame, wrap="none", height=10, state="disabled",
            font=self.font_mono, bg=self.text_bg, fg=self.fg, relief="solid",
            borderwidth=1, highlightthickness=0, padx=6, pady=4,
            undo=False, insertwidth=0,
        )
        log_sb = ttk.Scrollbar(log_frame, orient="vertical", command=self.log_view.yview)
        self.log_view.configure(yscrollcommand=log_sb.set)
        self.log_view.grid(row=0, column=0, sticky="nsew")
        log_sb.grid(row=0, column=1, sticky="ns")
        for kind in ("normal", "dim", "cmd", "progress", "success", "error",
                     "warn", "heading", "stderr", "info"):
            self.log_view.tag_configure(kind, foreground=self._color(kind))

        tools = ttk.Frame(group)
        tools.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        tools.grid_columnconfigure(2, weight=1)
        self.clear_log_btn = ttk.Button(tools, text="Clear Log", command=self._clear_log)
        self.clear_log_btn.grid(row=0, column=0, sticky="w")
        self.save_log_btn = ttk.Button(tools, text="Save Log…", command=self._save_log)
        self.save_log_btn.grid(row=0, column=1, sticky="w", padx=(8, 0))
        self.autoscroll_var = tk.BooleanVar(value=True)
        self.autoscroll_check = self._icon_checkbutton(
            tools, "Auto-scroll", self.autoscroll_var
        )
        self.autoscroll_check.grid(row=0, column=3, sticky="e")
        return group

    # ----------------------------------------------------------- settings
    def _restore_settings(self) -> None:
        self._restoring = True
        try:
            settings = self.settings
            self.game_var.set(str(settings.get("game", "")))
            self.retro_var.set(str(settings.get("retro_dir", "")))
            mode = str(settings.get("payload_mode", "download"))
            self._set_payload_mode(mode)
            self.install_dir_var.set(str(settings.get("install_dir", "")))
            self.portable_var.set(bool(settings.get("portable", False)))
            self.force_clean_var.set(bool(settings.get("force_clean", False)))
            for key, var in self.advanced_vars.items():
                var.set(str(settings.get(key, "") or ""))
            self.autoscroll_var.set(bool(settings.get("autoscroll", True)))
            geometry = settings.get("geometry")
            if isinstance(geometry, str) and re.match(
                r"^\d+x\d+([+-]-?\d+[+-]-?\d+)?$", geometry
            ):
                try:
                    self.root.geometry(geometry)
                except tk.TclError:
                    pass
            self.auto_install_dir = default_install_dir(
                self.variant, bool(self.retro_var.get().strip())
            )
        finally:
            self._restoring = False
        self._update_preview()

    def _collect_settings(self, include_geometry: bool = False) -> dict:
        data = dict(self.settings)
        data.pop("binary", None)
        data.pop("binary_version", None)
        data.update({
            "game": self.game_var.get().strip(),
            "retro_dir": self.retro_var.get().strip(),
            "payload_mode": self._payload_mode(),
            "install_dir": self.install_dir_var.get().strip(),
            "portable": bool(self.portable_var.get()),
            "force_clean": bool(self.force_clean_var.get()),
            "autoscroll": bool(self.autoscroll_var.get()),
        })
        for key, var in self.advanced_vars.items():
            data[key] = var.get().strip()
        if include_geometry:
            try:
                data["geometry"] = self.root.geometry()
            except tk.TclError:
                pass
        return data

    def _save_current_settings(self, include_geometry: bool = False) -> None:
        self.settings = self._collect_settings(include_geometry=include_geometry)
        save_settings(self.settings)

    def _set_payload_mode(self, mode: str) -> None:
        index = 1 if mode == "skip" else 0
        self.payload_var.set(PAYLOAD_CHOICES[index][0])

    def _payload_mode(self) -> str:
        value = self.payload_var.get()
        for label, mode in PAYLOAD_CHOICES:
            if value == label:
                return mode
        return "download"

    # ------------------------------------------------------------ bootstrap
    def _bootstrap(self) -> None:
        # Always ask for the setup binary: it is never bundled, copied or
        # remembered from a previous run.
        self.binary_path = ""
        self.binary_version = ""
        self.binary_sha256 = ""
        self.welcome_binary_var.set("")
        self._set_welcome_status("", "normal")
        self._show_page(self.welcome_page)
        if not self._closing:
            try:
                self.welcome_binary_edit.focus_set()
            except tk.TclError:
                pass

    # ---------------------------------------------------------- welcome page
    def _welcome_start_dir(self) -> str:
        current = expand_path(self.welcome_binary_var.get())
        if current and os.path.isfile(current):
            return os.path.dirname(current)
        for candidate in (os.path.expanduser("~/Downloads"),
                          os.path.expanduser("~/Desktop"),
                          os.path.expanduser("~")):
            if os.path.isdir(candidate):
                return candidate
        return os.getcwd()

    @staticmethod
    def _filetypes(filter_text: str) -> list[tuple[str, str]]:
        match = re.search(r"\(([^)]*)\)", filter_text)
        patterns = match.group(1).strip() if match else "*"
        return [(filter_text.split(" (")[0], patterns), ("All files", "*")]

    def _browse_welcome_binary(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title=f"Select {self._rule()['expected']}",
            initialdir=self._welcome_start_dir(),
            filetypes=self._filetypes(self._rule()["filter"]),
        )
        if path:
            self.welcome_binary_var.set(path)
            self._set_welcome_status("", "normal")
            self.welcome_continue_btn.focus_set()

    def _find_binary_candidates(self) -> list[str]:
        rule = self._rule()
        seen: set[str] = set()
        found: list[str] = []

        def add(path: str) -> None:
            try:
                real = os.path.realpath(os.path.abspath(os.path.expanduser(path)))
            except OSError:
                return
            if real in seen or not os.path.isfile(real):
                return
            if check_binary_for_platform(real, self.platform) is not None:
                return
            seen.add(real)
            found.append(real)

        for name in rule["names"]:
            located = shutil.which(name)
            if located:
                add(located)
        for directory in (os.path.expanduser("~/Downloads"),
                          os.path.expanduser("~/Desktop"), os.getcwd()):
            try:
                with os.scandir(directory) as entries:
                    for entry in entries:
                        try:
                            if entry.is_file():
                                add(entry.path)
                        except OSError:
                            continue
            except OSError:
                continue

        def mtime(path: str) -> float:
            try:
                return os.path.getmtime(path)
            except OSError:
                return 0.0

        found.sort(key=mtime, reverse=True)
        return found

    def _choose_candidate(self, candidates: list[str]) -> str | None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Select WiiCompiled binary")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        ttk.Label(dialog, text="Found several candidates:").pack(
            anchor="w", padx=12, pady=(12, 6)
        )
        listbox = tk.Listbox(dialog, height=min(8, len(candidates)), width=72,
                             exportselection=False)
        for item in candidates:
            listbox.insert("end", item)
        listbox.selection_set(0)
        listbox.pack(fill="both", expand=True, padx=12)
        chosen: dict[str, str | None] = {"value": None}

        def accept(_event=None):
            selection = listbox.curselection()
            if selection:
                chosen["value"] = candidates[selection[0]]
            dialog.destroy()

        buttons = ttk.Frame(dialog)
        buttons.pack(anchor="e", padx=12, pady=10)
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(
            side="right", padx=(6, 0)
        )
        ttk.Button(buttons, text="Select", command=accept).pack(side="right")
        listbox.bind("<Double-Button-1>", accept)
        dialog.grab_set()
        self.root.wait_window(dialog)
        return chosen["value"]

    def _auto_detect_binary(self) -> None:
        rule = self._rule()
        candidates = self._find_binary_candidates()
        if not candidates:
            self._set_welcome_status(
                f"No {rule['expected']} was found in Downloads, Desktop or PATH. "
                "Use Browse… to select it manually.",
                "error",
            )
            return
        if len(candidates) == 1:
            chosen = candidates[0]
        else:
            chosen = self._choose_candidate(candidates)
            if not chosen:
                return
        self.welcome_binary_var.set(chosen)
        self._set_welcome_status(f"Found: {chosen}\nClick Continue to use it.", "normal")

    def _set_welcome_status(self, text: str, kind: str) -> None:
        self.welcome_status_label.configure(
            text=text, fg=self._color(kind) if text else self.fg
        )

    # ------------------------------------------------------------- probing
    def _welcome_continue(self) -> None:
        if self._probe is not None:
            return
        rule = self._rule()
        raw = self.welcome_binary_var.get().strip()
        if not raw:
            self._set_welcome_status(
                f"Choose the downloaded {rule['expected']} first.", "error"
            )
            return
        path = expand_path(raw)
        if not os.path.isfile(path):
            self._set_welcome_status(f"File not found:\n{path}", "error")
            return
        problem = check_binary_for_platform(path, self.platform)
        if problem:
            self._set_welcome_status(problem, "error")
            return
        note = ""
        try:
            if ensure_executable(path):
                note = "Made the binary executable (set +x)."
        except OSError as exc:
            self._set_welcome_status(
                f"Could not make the binary executable:\n{exc}", "error"
            )
            return
        self._start_probe(path, "welcome", note)

    def _change_binary(self) -> None:
        if self._probe is not None:
            return
        rule = self._rule()
        start = self._welcome_start_dir()
        if self.binary_path and os.path.isfile(self.binary_path):
            start = os.path.dirname(self.binary_path)
        path = filedialog.askopenfilename(
            parent=self.root,
            title=f"Select {rule['expected']}",
            initialdir=start,
            filetypes=self._filetypes(rule["filter"]),
        )
        if not path:
            return
        path = expand_path(path)
        problem = check_binary_for_platform(path, self.platform)
        if problem:
            messagebox.showwarning(
                "Unsupported binary", problem, parent=self.root
            )
            return
        note = ""
        try:
            if ensure_executable(path):
                note = "Made the binary executable (set +x)."
        except OSError as exc:
            messagebox.showwarning(
                "Could not use this binary",
                f"Could not make the binary executable:\n{exc}",
                parent=self.root,
            )
            return
        self._start_probe(path, "change", note)

    def _start_probe(self, path: str, context: str, note: str = "") -> None:
        problem = check_binary_for_platform(path, self.platform)
        if problem:
            if context == "welcome":
                self._set_welcome_status(problem, "error")
            else:
                self._set_status("Binary rejected.", "error")
                messagebox.showwarning(
                    "Unsupported binary", problem, parent=self.root
                )
            return
        probe = {
            "path": path,
            "context": context,
            "note": note,
            "cancel": threading.Event(),
            "holder": {},
        }
        self._probe = probe
        if context == "welcome":
            self._set_welcome_status("Checking the binary with --version…", "normal")
            for widget in (self.welcome_binary_edit, self.welcome_browse_btn,
                           self.welcome_detect_btn, self.welcome_continue_btn):
                widget.configure(state="disabled")
            self.welcome_cancel_probe_btn.grid()
            self.welcome_cancel_probe_btn.configure(state="normal")
        else:
            self._set_status("Checking binary with --version…", "normal")
            self._set_inputs_enabled(False)
            self.cancel_btn.configure(text="Cancel check", state="normal")
        thread = threading.Thread(target=self._probe_thread, args=(probe,), daemon=True)
        probe["thread"] = thread
        thread.start()

    def _probe_thread(self, probe: dict) -> None:
        try:
            version, note = probe_binary_with_fuse_fallback(
                probe["path"], cancel_event=probe["cancel"],
                proc_holder=probe["holder"],
            )
            digest = file_sha256(probe["path"], cancel_event=probe["cancel"])
            self._events.put(("probe_ok", probe, version, note, digest))
        except ProbeCancelled:
            self._events.put(("probe_cancelled", probe))
        except Exception as exc:
            self._events.put(("probe_error", probe, str(exc)))

    def _cancel_probe(self) -> None:
        if self._probe is None:
            return
        probe = self._probe
        cancel_probe(probe)
        if probe["context"] == "welcome":
            self._set_welcome_status("Cancelling check…", "normal")
            self.welcome_cancel_probe_btn.configure(state="disabled")
        else:
            self._set_status("Cancelling binary check…", "warn")
            self.cancel_btn.configure(state="disabled")

    def _finish_probe_ui(self, probe: dict) -> None:
        if probe is not self._probe:
            return
        self._probe = None
        if probe["context"] == "welcome":
            for widget in (self.welcome_binary_edit, self.welcome_browse_btn,
                           self.welcome_detect_btn, self.welcome_continue_btn):
                widget.configure(state="normal")
            self.welcome_cancel_probe_btn.grid_remove()
        else:
            self._set_inputs_enabled(True)
            self.cancel_btn.configure(text="Cancel")
            if not self.busy:
                self.cancel_btn.configure(state="disabled")

    def _handle_probe_ok(self, probe: dict, version: str,
                         fuse_note: str, digest: str) -> None:
        if probe is not self._probe:
            return
        context = probe["context"]
        note = probe["note"]
        self._finish_probe_ui(probe)
        self._apply_selected_binary(probe["path"], version, note, fuse_note, digest)
        if context == "welcome":
            self._show_page(self.main_page)
            self._append_log("=" * 72, "dim")
            self._append_log(f"Selected binary: {probe['path']}", "cmd")
            rule = self._rule()
            self._append_log(
                f"Reported version: {version}  ({rule['name']} build, {rule['cli']})",
                "dim",
            )
            self._append_log(f"SHA-256: {digest}", "dim")
            if fuse_note:
                self._append_log(f"! {fuse_note}", "warn")
            if note:
                self._append_log(f"! {note}", "warn")
            self._set_status("Ready", "normal")
        else:
            self._append_log("=" * 72, "dim")
            self._append_log(
                f"Switched binary to: {probe['path']}  (version {version})", "cmd"
            )
            self._append_log(f"SHA-256: {digest}", "dim")
            if fuse_note:
                self._append_log(f"! {fuse_note}", "warn")
            if note:
                self._append_log(f"! {note}", "warn")
            self._set_status(f"Using WiiCompiled Setup {version}", "normal")

    def _handle_probe_error(self, probe: dict, message: str) -> None:
        if probe is not self._probe:
            return
        context = probe["context"]
        self._finish_probe_ui(probe)
        if context == "welcome":
            self._set_welcome_status(
                f"Could not use this binary:\n\n{message}", "error"
            )
        else:
            self._set_status("Binary check failed.", "error")
            messagebox.showwarning(
                "Could not use this binary", message, parent=self.root
            )

    def _handle_probe_cancelled(self, probe: dict) -> None:
        if probe is not self._probe:
            return
        context = probe["context"]
        self._finish_probe_ui(probe)
        if context == "welcome":
            self._set_welcome_status("Binary check cancelled.", "normal")
        else:
            self._set_status("Binary check cancelled.", "warn")

    def _apply_selected_binary(self, path: str, version: str, note: str,
                               fuse_note: str, digest: str) -> None:
        self.binary_path = path
        self.variant = host_variant(self.platform)
        self.binary_version = version
        self.binary_sha256 = digest
        self._apply_variant()
        self._update_auto_install_dir()
        self._update_binary_header()
        self._update_preview()
        self._save_current_settings()

    # ------------------------------------------------------------ variants
    def _apply_variant(self) -> None:
        windows = self.variant == "windows"
        if windows:
            self.verify_btn.grid()
            self.repair_btn.grid()
            self.portable_check.grid()
            self.force_clean_check.grid_remove()
            self.advanced_toggle.grid_remove()
            self.advanced_group.grid_remove()
        else:
            self.verify_btn.grid_remove()
            self.repair_btn.grid_remove()
            self.portable_check.grid_remove()
            self.force_clean_check.grid()
            self.advanced_toggle.grid()
            if self._advanced_visible:
                self.advanced_group.grid()
            else:
                self.advanced_group.grid_remove()
        self._set_text(self.reference_edit,
                       CLI_REFERENCE_WINDOWS if windows else CLI_REFERENCE_LINUX)
        if windows:
            self.manage_note.configure(
                text=("Notes:\n"
                      "• Check Products, Repair Products and Uninstall use the Install "
                      "directory above.\n"
                      "• Launch uses WiiCompiled-Setup.exe inside the install directory "
                      "when it exists, otherwise the selected binary.\n"
                      "• Launch waits until the game exits; its log appears here.")
            )
        else:
            self.manage_note.configure(
                text=("Notes:\n"
                      "• check-products and uninstall operate on the products recorded "
                      "by the installer (~/.local/share/WiiCompiled/install-state.json).\n"
                      "• Launch commands wait until the game exits; their output appears here.\n"
                      "• Verify Inputs and Repair Products are Windows-only commands and "
                      "are hidden for this binary.")
            )
        self._on_retro_changed()

    def _update_binary_header(self) -> None:
        version = f"v{self.binary_version}" if self.binary_version else "version unknown"
        digest = self.binary_sha256
        subtitle = f"{self._rule()['cli']} — {self.binary_path}"
        if digest:
            subtitle += f"\nSHA-256: {digest}"
        self.header_title.configure(text=f"WiiCompiled Setup {version}")
        self.header_subtitle.configure(text=subtitle)
        self.root.title(f"{APP_TITLE} — WiiCompiled Setup {version}")

    def _update_auto_install_dir(self) -> None:
        if not self.variant:
            return
        new_default = default_install_dir(
            self.variant, bool(self.retro_var.get().strip())
        )
        current = self.install_dir_var.get().strip()
        if not current or (self.auto_install_dir and current == self.auto_install_dir):
            self.install_dir_var.set(new_default)
        self.auto_install_dir = new_default

    def _reset_install_dir(self) -> None:
        if self.variant:
            self.auto_install_dir = default_install_dir(
                self.variant, bool(self.retro_var.get().strip())
            )
            self.install_dir_var.set(self.auto_install_dir)

    def _on_retro_changed(self) -> None:
        has_retro = bool(self.retro_var.get().strip())
        if not self.busy:
            self.payload_combo.configure(state="readonly" if has_retro else "disabled")
        self.payload_hint.configure(
            foreground=self.fg if has_retro else self.dim_fg
        )
        if self.variant and not self._restoring:
            self._update_auto_install_dir()
        self._update_preview()

    def _on_payload_changed(self) -> None:
        self._update_preview()

    def _toggle_advanced(self) -> None:
        self._advanced_visible = not self._advanced_visible
        if self._advanced_visible and self.variant != "windows":
            self.advanced_group.grid()
            self.advanced_toggle.configure(text="▾ Advanced options")
        else:
            self.advanced_group.grid_remove()
            self.advanced_toggle.configure(text="▸ Advanced options")
        self.root.after_idle(self._refresh_scroll_region)

    def _refresh_scroll_region(self) -> None:
        try:
            self._install_canvas.configure(
                scrollregion=self._install_canvas.bbox("all")
            )
        except (tk.TclError, AttributeError):
            pass

    # ------------------------------------------------------------- browsing
    def _start_dir_for(self, var: tk.StringVar) -> str:
        value = expand_path(var.get())
        if value:
            if os.path.isdir(value):
                return value
            parent = os.path.dirname(value)
            if parent and os.path.isdir(parent):
                return parent
        for candidate in (os.path.expanduser("~/Downloads"),
                          os.path.expanduser("~/Desktop"),
                          os.path.expanduser("~")):
            if os.path.isdir(candidate):
                return candidate
        return os.getcwd()

    def _browse_game(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Select Mario Kart Wii disc image",
            initialdir=self._start_dir_for(self.game_var),
            filetypes=[("Wii disc images",
                        "*.iso *.gcm *.gcz *.ciso *.wbfs *.wia *.rvz"),
                       ("All files", "*")],
        )
        if path:
            self.game_var.set(path)

    def _browse_retro(self) -> None:
        path = filedialog.askdirectory(
            parent=self.root,
            title="Select RetroRewind6 folder or its parent folder",
            initialdir=self._start_dir_for(self.retro_var),
        )
        if path:
            self.retro_var.set(path)
            if not self._retro_folder_has_code(path):
                self._append_log(
                    f"! No Binaries/Code.pul found directly under {path}; the "
                    "installer expects the RetroRewind6 folder or its parent.",
                    "warn",
                )

    @staticmethod
    def _retro_folder_has_code(path: str) -> bool:
        candidates = [
            os.path.join(path, "Binaries", "Code.pul"),
            os.path.join(path, "RetroRewind6", "Binaries", "Code.pul"),
        ]
        try:
            for child in os.scandir(path):
                if child.is_dir():
                    candidates.append(
                        os.path.join(child.path, "RetroRewind6", "Binaries", "Code.pul")
                    )
        except OSError:
            return False
        return any(os.path.isfile(candidate) for candidate in candidates)

    def _browse_install_dir(self) -> None:
        path = filedialog.askdirectory(
            parent=self.root,
            title="Select install directory",
            initialdir=self._start_dir_for(self.install_dir_var),
        )
        if path:
            self.install_dir_var.set(path)

    def _browse_advanced(self, key: str, mode: str) -> None:
        var = self.advanced_vars[key]
        start = self._start_dir_for(var)
        if mode == "dir":
            path = filedialog.askdirectory(
                parent=self.root,
                title=f"Select path for --{key.replace('_', '-')}",
                initialdir=start,
            )
        else:
            path = filedialog.askopenfilename(
                parent=self.root,
                title=f"Select file for --{key.replace('_', '-')}",
                initialdir=start,
                filetypes=[("All files", "*")],
            )
        if path:
            var.set(path)

    # -------------------------------------------------------------- command
    def _form_config(self) -> dict:
        cfg = {
            "game": expand_path(self.game_var.get()),
            "retro_dir": expand_path(self.retro_var.get()),
            "payload_mode": self._payload_mode(),
            "install_dir": expand_path(self.install_dir_var.get()),
            "portable": bool(self.portable_var.get()),
            "force_clean": bool(self.force_clean_var.get()),
            "progress": True,
        }
        for key, _label, _mode, _tooltip in ADVANCED_FIELDS:
            raw = self.advanced_vars[key].get().strip()
            if key == "fuse_ld":
                cfg[key] = raw
            else:
                cfg[key] = expand_path(raw) if raw else ""
        return cfg

    def _update_preview(self) -> None:
        if not hasattr(self, "preview_edit"):
            return
        if not self.variant:
            return
        cfg = self._form_config()
        binary = self.binary_path or "<binary>"
        try:
            cmd = build_command(self.variant, binary, "install", cfg)
            text = display_command(cmd)
        except Exception as exc:
            text = f"(cannot build command: {exc})"
        self._set_text(self.preview_edit, text)

    @staticmethod
    def _set_text(widget: tk.Text, text: str) -> None:
        state = str(widget.cget("state"))
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state=state)

    def _validate_action(self, action: str) -> bool:
        cfg = self._form_config()
        problems: list[str] = []
        if action == "install":
            if not cfg["game"]:
                problems.append("• Choose the Mario Kart Wii disc image.")
            elif not os.path.isfile(cfg["game"]):
                problems.append(f"• Game image not found:\n  {cfg['game']}")
            if not cfg["install_dir"]:
                problems.append("• Choose an install directory.")
        elif action == "verify":
            if not cfg["game"]:
                problems.append("• Choose the Mario Kart Wii disc image.")
            elif not os.path.isfile(cfg["game"]):
                problems.append(f"• Game image not found:\n  {cfg['game']}")
        elif action == "repair":
            if not cfg["install_dir"]:
                problems.append("• Choose an install directory.")
            if not cfg["retro_dir"]:
                problems.append(
                    "• Choose the Retro Rewind folder (Repair Products needs it)."
                )
        elif action == "uninstall" and self.variant == "windows":
            if not cfg["install_dir"]:
                problems.append("• Choose the install directory to uninstall.")

        if cfg["retro_dir"] and not os.path.isdir(cfg["retro_dir"]):
            problems.append(f"• Retro Rewind folder not found:\n  {cfg['retro_dir']}")

        if problems:
            self._show_error("Please fix the following before continuing:\n\n" +
                             "\n".join(problems))
            return False
        return True

    def _show_error(self, message: str) -> None:
        self._append_log(f"! {message}", "error")
        self._set_status("Error: " + message.splitlines()[-1][:180], "error")
        messagebox.showwarning(APP_TITLE, message, parent=self.root)

    # --------------------------------------------------------------- actions
    def _launch_action(self, action: str) -> None:
        if self.busy or self._probe is not None:
            return
        if not self.binary_path or not os.path.isfile(self.binary_path):
            messagebox.showwarning(
                APP_TITLE, "Choose a valid WiiCompiled Setup binary first.",
                parent=self.root,
            )
            return
        if not self._validate_action(action):
            return

        cfg = self._form_config()
        if action == "uninstall":
            if self.variant == "windows":
                text = (
                    "Uninstall WiiCompiled from this installation?\n\n"
                    f"{cfg['install_dir'] or '(default install directory)'}\n\n"
                    "The installer removes the whole install directory. "
                    "This cannot be undone."
                )
            else:
                text = (
                    "Uninstall the products recorded by the WiiCompiled installer?\n\n"
                    "This removes their install directories and desktop entries. "
                    "This cannot be undone."
                )
            if not messagebox.askyesno(
                "Uninstall WiiCompiled", text, parent=self.root
            ):
                return

        try:
            if ensure_executable(self.binary_path):
                self._append_log("! Made the binary executable (set +x).", "warn")
        except OSError as exc:
            self._show_error(f"Could not make the binary executable:\n{exc}")
            return

        binary = self.binary_path
        if action in LAUNCH_ACTIONS:
            binary = launch_binary_for(self.variant, binary, cfg["install_dir"])
        try:
            cmd = build_command(self.variant, binary, action, cfg)
        except Exception as exc:
            self._show_error(str(exc))
            return

        labels = {
            "install": "Compile / Install",
            "verify": "Verify Inputs",
            "check": "Check Products",
            "repair": "Repair Products",
            "launch_base": "Launch WiiCompiled (base game)",
            "launch_retro": "Launch Retro Rewind",
            "uninstall": "Uninstall WiiCompiled",
        }
        self._save_current_settings()
        self._start_task(action, cmd, labels.get(action, action))

    def _start_task(self, action: str, cmd: list[str], label: str,
                    env_extra: dict | None = None,
                    retry_note: str = "") -> None:
        self.busy = True
        self.pending_action = action
        self.result_payload = None
        self.products_report = None
        self._active_task = {
            "action": action, "cmd": list(cmd), "label": label,
            "env_extra": dict(env_extra or {}),
        }
        self._task_fuse_hint = False
        self._task_extract_mode = bool(env_extra and env_extra.get("APPIMAGE_EXTRACT_AND_RUN"))
        self._set_inputs_enabled(False)
        self.cancel_btn.configure(text="Cancel", state="normal")
        self._show_busy_progress()
        self._set_status(f"{label}…", "normal")

        self._append_log("", "normal")
        self._append_log("=" * 72, "dim")
        self._append_log(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {label}", "heading")
        if retry_note:
            self._append_log(f"! {retry_note}", "warn")
        self._append_log(f"$ {display_command(cmd)}", "cmd")

        holder: dict = {}
        worker = TaskWorker(
            cmd,
            lambda stream, line: self._events.put(
                ("task_line", holder.get("worker"), stream, line)
            ),
            lambda code, cancelled, elapsed: self._events.put(
                ("task_done", holder.get("worker"), code, cancelled, elapsed)
            ),
            env_extra=env_extra,
            # Windows --uninstall spawns a background --uninstall-worker that
            # must survive after the launcher process exits.
            allow_background_children=(
                action == "uninstall" and self.variant == "windows"
            ),
        )
        holder["worker"] = worker
        self.worker = worker
        worker.start()

    def _set_inputs_enabled(self, enabled: bool) -> None:
        widgets = [
            self.change_binary_btn,
            self.game_edit, self.game_browse_btn,
            self.retro_edit, self.retro_browse_btn,
            self.install_dir_edit, self.install_dir_browse_btn,
            self.install_dir_default_btn,
            self.portable_check, self.force_clean_check,
            self.advanced_toggle,
            self.install_btn, self.verify_btn,
            self.check_btn, self.repair_btn,
            self.launch_base_btn, self.launch_retro_btn,
            self.uninstall_btn,
        ]
        state = "normal" if enabled else "disabled"
        for widget in widgets:
            widget.configure(state=state)
        for edit in self.advanced_edits.values():
            edit.configure(state=state)
        for button in self.advanced_browse_btns:
            button.configure(state=state)
        if enabled:
            has_retro = bool(self.retro_var.get().strip())
            self.payload_combo.configure(state="readonly" if has_retro else "disabled")
        else:
            self.payload_combo.configure(state="disabled")

    def _cancel_clicked(self) -> None:
        if self._probe is not None:
            self._cancel_probe()
            return
        if not self.busy or self.worker is None:
            return
        self.cancel_btn.configure(state="disabled")
        self._append_log("! Cancellation requested — stopping the process…", "warn")
        self._set_status("Cancelling…", "warn")
        self.worker.cancel()

    # ------------------------------------------------------------ event pump
    def _drain_events(self) -> None:
        if self._closing:
            return
        if self._poll_after is not None:
            try:
                self.root.after_cancel(self._poll_after)
            except tk.TclError:
                pass
            self._poll_after = None
        try:
            for _ in range(600):
                try:
                    event = self._events.get_nowait()
                except queue.Empty:
                    break
                kind = event[0]
                if kind == "task_line":
                    _, worker, stream, line = event
                    self._handle_task_line(worker, stream, line)
                elif kind == "task_done":
                    _, worker, code, cancelled, elapsed = event
                    self._handle_task_done(worker, code, cancelled, elapsed)
                elif kind == "probe_ok":
                    _, probe, version, fuse_note, digest = event
                    self._handle_probe_ok(probe, version, fuse_note, digest)
                elif kind == "probe_error":
                    _, probe, message = event
                    self._handle_probe_error(probe, message)
                elif kind == "probe_cancelled":
                    _, probe = event
                    self._handle_probe_cancelled(probe)
        except tk.TclError:
            return
        if not self._closing:
            try:
                self._poll_after = self.root.after(UI_POLL_MS, self._drain_events)
            except tk.TclError:
                pass

    # ------------------------------------------------------------ worker I/O
    def _handle_task_line(self, worker, stream: str, line: str) -> None:
        if worker is not self.worker:
            return
        if not self._task_extract_mode and looks_like_fuse_error(line):
            self._task_fuse_hint = True
        if stream == "error":
            self._append_log(f"! {line}", "error")
            return
        if stream == "stdout":
            event = parse_ndjson_line(line)
            if event is not None:
                self._handle_event(event)
                return
            if line.strip():
                self._append_log(line, "normal")
        elif stream == "stderr":
            if line.strip():
                self._append_log(line, "stderr")

    def _handle_event(self, event: dict) -> None:
        etype = event.get("type")
        if etype == "progress":
            try:
                percent = int(event.get("percent", 0))
            except (TypeError, ValueError):
                percent = 0
            percent = max(0, min(100, percent))
            stage = str(event.get("stage", "") or "").strip()
            message = str(event.get("message", "") or "").strip()
            suffix = ""
            if stage and stage.lower() not in message.lower():
                suffix = f"  [{stage}]"
            self._append_log(f"[{percent:3d}%] {message}{suffix}", "progress")
            self._latest_progress = (percent, message)
            self._schedule_progress_ui()
        elif etype == "result":
            self.result_payload = event
            if event.get("success"):
                install_dir = str(event.get("installDir") or "")
                version = str(event.get("version") or "")
                extra = f" -> {install_dir}" if install_dir else ""
                ver = f" (setup {version})" if version else ""
                self._append_log(f"== SUCCESS =={extra}{ver}", "success")
            else:
                error = str(event.get("error") or "Unknown error")
                code = event.get("code")
                suffix = f" [{code}]" if code else ""
                self._append_log(f"== FAILED == {error}{suffix}", "error")
        elif etype == "products":
            self.products_report = event
            self._append_log("== Products report ==", "heading")
            self._append_log(format_products_report(event), "info")

    # ------------------------------------------------------------- progress
    def _show_busy_progress(self) -> None:
        if self._hide_progress_after is not None:
            try:
                self.root.after_cancel(self._hide_progress_after)
            except tk.TclError:
                pass
            self._hide_progress_after = None
        if self._progress_timer is not None:
            try:
                self.root.after_cancel(self._progress_timer)
            except tk.TclError:
                pass
            self._progress_timer = None
        self._latest_progress = None
        self._last_progress_ui = 0.0
        self.progress_bar.stop()
        self.progress_bar.configure(mode="indeterminate", maximum=100, value=0)
        if not self._progress_visible:
            self.progress_bar.grid()
            self._progress_visible = True
        self.progress_bar.start(12)

    def _schedule_progress_ui(self) -> None:
        now = time.monotonic()
        if now - self._last_progress_ui >= PROGRESS_UI_MS / 1000.0:
            self._apply_progress_ui()
        elif self._progress_timer is None:
            delay = max(1, int(PROGRESS_UI_MS - (now - self._last_progress_ui) * 1000))
            try:
                self._progress_timer = self.root.after(delay, self._apply_progress_ui)
            except tk.TclError:
                self._progress_timer = None

    def _apply_progress_ui(self) -> None:
        self._progress_timer = None
        if self._latest_progress is None:
            return
        percent, message = self._latest_progress
        self._latest_progress = None
        self._last_progress_ui = time.monotonic()
        try:
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate", maximum=100, value=percent)
        except tk.TclError:
            return
        self._set_status(f"{percent}% — {message}", "normal")

    def _finish_progress(self, success: bool = False) -> None:
        if self._progress_timer is not None:
            try:
                self.root.after_cancel(self._progress_timer)
            except tk.TclError:
                pass
            self._progress_timer = None
        self._latest_progress = None
        try:
            self.progress_bar.stop()
            self.progress_bar.configure(mode="determinate", maximum=100)
            if success:
                self.progress_bar.configure(value=100)
        except tk.TclError:
            pass
        self._hide_progress_after = self.root.after(2500, self._hide_progress_if_idle)

    def _hide_progress_if_idle(self) -> None:
        self._hide_progress_after = None
        if not self.busy and self._probe is None and self._progress_visible:
            self.progress_bar.grid_remove()
            self._progress_visible = False

    def _handle_task_done(self, worker, code: int, cancelled: bool, elapsed: float) -> None:
        if worker is not self.worker:
            return
        task = self._active_task or {}
        if (not cancelled and code != 0 and self._task_fuse_hint
                and not self._task_extract_mode and self.platform == "linux"
                and self.binary_path.lower().endswith(".appimage")):
            self._append_log(
                "! AppImage could not mount (FUSE unavailable); retrying with "
                "APPIMAGE_EXTRACT_AND_RUN=1…",
                "warn",
            )
            self._start_task(
                task.get("action", "install"), task.get("cmd", []),
                task.get("label", "WiiCompiled"), env_extra={"APPIMAGE_EXTRACT_AND_RUN": "1"},
                retry_note="Retry using AppImage extraction mode (APPIMAGE_EXTRACT_AND_RUN=1).",
            )
            return

        action = self.pending_action or ""
        result = self.result_payload
        products = self.products_report

        self._append_log(
            f"-- process exited with code {code} in {elapsed:.1f}s"
            + (" (cancelled)" if cancelled else ""),
            "dim",
        )

        kind = "normal"
        status = ""
        success = False
        if cancelled:
            status = "Cancelled."
            kind = "warn"
            self._set_status(status, kind)
        elif result is not None:
            if result.get("success"):
                if action == "install":
                    dest = str(result.get("installDir") or "")
                    status = "Compilation complete" + (
                        f" — installed to {dest}" if dest else "."
                    )
                elif action == "verify":
                    status = "Inputs verified successfully."
                elif action == "check":
                    if products and products.get("rebuildRequired"):
                        status = "Check complete — rebuild/repair required."
                        kind = "warn"
                    else:
                        status = "Check complete — everything is up to date."
                elif action == "repair":
                    status = "Repair complete."
                else:
                    status = "Done."
                if kind == "normal":
                    kind = "success"
                success = True
            else:
                error = str(result.get("error") or "Unknown error")
                status = "Failed: " + (
                    error.splitlines()[0][:180] if error else "Unknown error"
                )
                kind = "error"
        elif code != 0:
            if code == 127:
                status = "Failed: the binary could not be started (see log)."
            else:
                status = f"Failed: process exited with code {code}."
            kind = "error"
            self._append_log(f"! Process exited with code {code}.", "error")
        elif action == "launch_base":
            status = "WiiCompiled exited."
            kind = "success"
            success = True
        elif action == "launch_retro":
            status = "Retro Rewind exited."
            kind = "success"
            success = True
        elif action == "uninstall":
            status = ("Uninstall started in the background."
                      if self.variant == "windows" else "Uninstall complete.")
            kind = "success"
            success = True
        elif action == "check":
            status = ("Check complete. See the log for details."
                      if self.variant == "linux" else "Check complete.")
            kind = "success"
            success = True
        else:
            status = "Done."
            kind = "success"
            success = True

        self._set_status(status, kind)
        if success and action == "install":
            self._select_tab(self.manage_tab)
        self._finish_progress(success=success and kind != "warn")
        self.busy = False
        self.pending_action = None
        self._active_task = None
        self.cancel_btn.configure(text="Cancel", state="disabled")
        self.worker = None
        self._set_inputs_enabled(True)

    # ------------------------------------------------------------------- log
    def _append_log(self, text: str, kind: str = "normal") -> None:
        for line in (text.splitlines() or [""]):
            self._pending_log.append((line, kind))
            try:
                self._log_file.write(line + "\n")
                self._log_file_dirty = True
            except (OSError, ValueError):
                pass
        if len(self._pending_log) > 60000:
            del self._pending_log[:len(self._pending_log) - 60000]
        if self._log_flush_after is None and not self._closing:
            try:
                self._log_flush_after = self.root.after(LOG_FLUSH_MS, self._flush_log)
            except tk.TclError:
                self._log_flush_after = None

    def _flush_log(self) -> None:
        self._log_flush_after = None
        if self._closing or not self._pending_log:
            return
        batch = self._pending_log[:800]
        del self._pending_log[:800]
        # Group consecutive lines with the same tag.
        chunks: list[tuple[str, list[str]]] = []
        for text, kind in batch:
            self.log_lines.append(text)
            if chunks and chunks[-1][0] == kind:
                chunks[-1][1].append(text)
            else:
                chunks.append((kind, [text]))
        if len(self.log_lines) > LOG_LINES_KEEP:
            self.log_lines = self.log_lines[-LOG_LINES_KEEP:]
        try:
            self.log_view.configure(state="normal")
            for kind, lines in chunks:
                self.log_view.insert("end", "\n".join(lines) + "\n", kind)
            line_count = int(self.log_view.index("end-1c").split(".")[0])
            if line_count > LOG_VIEW_MAX_LINES:
                self.log_view.delete("1.0", f"{line_count - LOG_VIEW_MAX_LINES + 1}.0")
            if self.autoscroll_var.get():
                self.log_view.see("end")
            self.log_view.configure(state="disabled")
        except tk.TclError:
            return
        if self._pending_log and not self._closing:
            try:
                self._log_flush_after = self.root.after(LOG_FLUSH_MS, self._flush_log)
            except tk.TclError:
                self._log_flush_after = None

    def _clear_log(self) -> None:
        self._pending_log.clear()
        self.log_lines.clear()
        try:
            self.log_view.configure(state="normal")
            self.log_view.delete("1.0", "end")
            self.log_view.configure(state="disabled")
        except tk.TclError:
            pass
        try:
            self._log_file.seek(0)
            self._log_file.truncate(0)
            self._log_file_dirty = False
        except (OSError, ValueError):
            pass

    def _save_log(self) -> None:
        default_name = f"wiicompiled-gui-{datetime.now():%Y%m%d-%H%M%S}.log"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save log",
            initialdir=os.path.expanduser("~"),
            initialfile=default_name,
            defaultextension=".log",
            filetypes=[("Log files", "*.log *.txt"), ("All files", "*")],
        )
        if not path:
            return
        self._save_log_to(path)

    def _save_log_to(self, path: str) -> bool:
        try:
            self._log_file.flush()
            self._log_file.seek(0)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                shutil.copyfileobj(self._log_file, handle)
        except (OSError, ValueError) as exc:
            messagebox.showwarning(
                "Could not save log", str(exc), parent=self.root
            )
            return False
        self._append_log(f"Log saved to {path}", "dim")
        return True

    def _log_size(self) -> int:
        return len(self.log_lines)

    def _set_status(self, text: str, kind: str = "normal") -> None:
        try:
            self.status_label.configure(
                text=text, fg=self._color(kind) if kind != "normal" else self.fg
            )
        except tk.TclError:
            pass

    # ------------------------------------------------------------ window
    def _on_close(self) -> None:
        if self._closing:
            return
        if self.busy and self.worker is not None:
            if not messagebox.askyesno(
                "Task still running",
                "A WiiCompiled task is still running. Stop it and quit?",
                parent=self.root,
            ):
                return
            self.worker.cancel()
            if not self.worker.join(4.5):
                self.worker.kill_now()
                self.worker.join(1.0)
        if self._probe is not None:
            cancel_probe(self._probe)
            thread = self._probe.get("thread")
            if thread is not None:
                thread.join(2.0)
            self._probe = None
        self._closing = True
        self._save_current_settings(include_geometry=True)
        for after_id in (self._poll_after, self._log_flush_after,
                         self._progress_timer, self._hide_progress_after):
            if after_id is not None:
                try:
                    self.root.after_cancel(after_id)
                except tk.TclError:
                    pass
        self._poll_after = self._log_flush_after = None
        self._progress_timer = self._hide_progress_after = None
        try:
            self._log_file.close()
        except Exception:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # Backwards-friendly aliases used by tests/tools.
    def close(self) -> None:
        self._on_close()

    def update(self) -> None:
        self.root.update()


def main() -> int:
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
