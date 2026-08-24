#!/usr/bin/env python3
"""
Load configuration for the post-call-summary-skill.

Reads:
  config.toml, directly under the install root (the parent of this file's
  mcp_server/ directory). This is also the file the Winwaiv Control Panel's
  Config tab edits directly, so its location must not change without also
  updating tool_interface.py and the installer.

Prints the loaded config as JSON.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path
from typing import Any


CONFIG_FILE = Path(__file__).resolve().parent.parent / "config.toml"


def load_config() -> dict[str, Any]:
    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"Missing config file: {CONFIG_FILE}. "
            "Create it before running the skill."
        )

    with CONFIG_FILE.open("rb") as file:
        raw = tomllib.load(file)

    return _flatten(raw)


def _flatten(raw: dict[str, Any]) -> dict[str, Any]:
    """Merge one-level grouping tables (e.g. [GoogleDrive], [email]) to the top level.

    config.toml is organized into tables for readability in the control
    panel's Config tab, but the rest of the codebase reads settings as flat
    keys (config["summary_tab_name"], etc.). This keeps the two in sync
    without every caller needing to know which table a setting lives under.
    """
    flattened = dict(raw)

    for value in raw.values():
        if isinstance(value, dict):
            flattened.update(value)

    return flattened


def main() -> int:
    try:
        config = load_config()

        print(json.dumps(config, indent=2))
        return 0

    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
