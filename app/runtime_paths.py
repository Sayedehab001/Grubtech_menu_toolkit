"""
Path helpers that behave correctly both when the app runs from source
(`python main.py`) and when it's packaged into a single executable with
PyInstaller.

Three different "base directories" matter for a frozen app, and mixing
them up is the #1 cause of "works from source, breaks after packaging"
bugs:

- app_base_dir()        Where the .exe itself lives. Good for auto-
                         discovering user-provided files that sit next
                         to the executable (Payload.json, *.html, *.xlsx
                         — see MainWindow._autodetect_defaults).
- bundled_resource_dir() Where PyInstaller unpacked any files listed in
                         the .spec's `datas` (a temp dir referenced by
                         sys._MEIPASS in --onefile mode). Read-only,
                         wiped after the process exits. Only use this
                         for assets bundled *into* the build.
- user_data_dir()/logs_dir()
                         A real, permanent, writable per-user folder
                         (e.g. %LOCALAPPDATA%\\MenuToolkit on Windows) —
                         where logs, exported manifests, and anything
                         else the app needs to persist should go. Never
                         write inside bundled_resource_dir(): in
                         --onefile mode it may not even be writable, and
                         its contents disappear once the app closes.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "MenuToolkit"


def is_frozen() -> bool:
    """True when running as a PyInstaller-built executable."""
    return bool(getattr(sys, "frozen", False))


def app_base_dir() -> Path:
    """Folder containing the running app: the .exe's folder when frozen,
    otherwise the project root (two levels up from this file)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def bundled_resource_dir() -> Path:
    """Folder holding read-only assets bundled *inside* the build via
    the .spec file's `datas`. Falls back to the project root in dev."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def user_data_dir(app_name: str = APP_NAME) -> Path:
    """A real, writable, persistent per-user folder — safe to write logs,
    manifests, or caches to whether running from source or frozen."""
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA") or os.getenv("APPDATA") or str(Path.home())
        d = Path(base) / app_name
    elif sys.platform == "darwin":
        d = Path.home() / "Library" / "Application Support" / app_name
    else:
        base = os.getenv("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        d = Path(base) / app_name
    d.mkdir(parents=True, exist_ok=True)
    return d


def logs_dir() -> Path:
    d = user_data_dir() / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d
