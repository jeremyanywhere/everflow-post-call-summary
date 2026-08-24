#!/usr/bin/env python3
"""
Minimal error-oriented logger writing to the install root's logs/logs.txt.

This exists alongside the control panel's own log capture. The control panel
only redirects stdout/stderr for processes *it* starts (run_command), but
this MCP server is normally launched by Claude Desktop over stdio, so nothing
would otherwise land in logs/logs.txt during real usage. Tool functions and
the status/reset CLI call the functions here directly so failures are still
visible in the Logs tab.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Any

import load_config as config_module


LEVELS = ["debug", "info", "warning", "error"]
DEFAULT_LEVEL = "info"

INSTALL_ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = INSTALL_ROOT / "logs" / "logs.txt"


def _configured_level() -> str:
    try:
        config = config_module.load_config()
    except Exception:
        return DEFAULT_LEVEL

    level = str(config.get("log_level", DEFAULT_LEVEL)).lower()
    return level if level in LEVELS else DEFAULT_LEVEL


def _should_log(level: str, configured_level: str) -> bool:
    try:
        return LEVELS.index(level) >= LEVELS.index(configured_level)
    except ValueError:
        return True


def log(level: str, message: Any) -> None:
    level = level.lower() if level.lower() in LEVELS else "info"

    if not _should_log(level, _configured_level()):
        return

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{timestamp} {level.upper()} {message}\n"

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(line)


def log_debug(message: Any) -> None:
    log("debug", message)


def log_info(message: Any) -> None:
    log("info", message)


def log_warning(message: Any) -> None:
    log("warning", message)


def log_error(message: Any) -> None:
    log("error", message)
