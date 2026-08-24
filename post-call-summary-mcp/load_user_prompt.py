#!/usr/bin/env python3
"""
Load the user-editable prompt for the post-call-summary-skill.

Reads config.toml via load_config (see that module for its location), then
loads the prompt file it names:
  user_prompt_file = "user_prompt.md"

The prompt file itself lives in the user data directory
(~/.config/post-call-summary-skill/), not next to config.toml, since it is
installed alongside credentials rather than into the control panel's tool
root.
"""

from __future__ import annotations

import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import google_auth as auth_module
from load_config import load_config


DEFAULT_USER_PROMPT_FILE = "user_prompt.md"


def resolve_user_prompt_file(config: dict[str, Any]) -> Path:
    user_prompt_file = config.get("user_prompt_file", DEFAULT_USER_PROMPT_FILE)
    return auth_module.resolve_user_data_path(str(user_prompt_file))


def load_user_prompt() -> str:
    config = load_config()
    prompt_file = resolve_user_prompt_file(config)

    if not prompt_file.exists():
        raise FileNotFoundError(
            f"Missing user prompt file: {prompt_file}. "
            "Create it before running the skill."
        )

    return prompt_file.read_text(encoding="utf-8").strip()


def main() -> int:
    try:
        config = load_config()
        prompt_file = resolve_user_prompt_file(config)
        prompt = load_user_prompt()

        result = {
            "prompt_file": str(prompt_file),
            "prompt": prompt,
            "character_count": len(prompt),
        }

        print(json.dumps(result, indent=2))
        return 0

    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())