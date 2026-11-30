"""
One place to turn logging on for the whole app.

Why this matters once the app is packaged with PyInstaller: a windowed
(--noconsole) build has nowhere for print()/stderr to go, so without a
file handler any error or warning is completely invisible to the user
and to whoever is debugging their bug report. `setup_logging()` writes
to a rotating log file in a real per-user data folder (see
app.runtime_paths) and also installs a global excepthook so a crash
gets logged instead of silently killing the app with no trace.

Usage:
    from app.logging_config import setup_logging, get_logger
    setup_logging()                      # once, at app startup
    log = get_logger("download_tab")     # anywhere else
    log.info("...")
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from app.runtime_paths import logs_dir

_ROOT_NAME = "menu_toolkit"
_configured = False


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure the app's logger once. Safe to call more than once —
    later calls just return the already-configured logger. Returns the
    root app logger (name: 'menu_toolkit')."""
    global _configured
    logger = logging.getLogger(_ROOT_NAME)

    if _configured:
        return logger

    logger.setLevel(level)
    logger.propagate = False

    fmt = logging.Formatter(
        "%(asctime)s  %(levelname)-7s  %(name)s  %(message)s", "%Y-%m-%d %H:%M:%S"
    )

    log_path = logs_dir() / "menu_toolkit.log"
    file_handler = RotatingFileHandler(
        log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    # Console handler too — a no-op in a --noconsole build (stdout/stderr
    # aren't attached to anything), but useful when running from source.
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    def _log_uncaught(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Uncaught exception — app crashed", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = _log_uncaught

    _configured = True
    logger.info("=== Menu Toolkit logging started — writing to %s ===", log_path)
    return logger


def get_logger(name: str) -> logging.Logger:
    """Child logger under the app's root logger, e.g. get_logger('download_tab')
    -> 'menu_toolkit.download_tab'. Call setup_logging() once at startup
    first so handlers/formatting are attached before anything logs."""
    return logging.getLogger(f"{_ROOT_NAME}.{name}")
