"""
Control panel entry point for Post Call Summary.

Only `status` and `reset` are meaningful here. Claude Desktop launches and
owns post_call_summary_mcp.py itself over stdio, so there is no separate
process for a control-panel run/stop command to manage. This script instead
calls the same underlying modules directly as plain function calls, without
going through FastMCP, so status can run synchronously within the control
panel's 15-second timeout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
MCP_DIR = ROOT / "post-call-summary-mcp"
sys.path.insert(0, str(MCP_DIR))

import app_logging  # noqa: E402
import google_auth as auth_module  # noqa: E402
import list_files_in_directory as files_module  # noqa: E402
import load_config as config_module  # noqa: E402
import load_user_prompt as prompt_module  # noqa: E402


GOOGLE_API_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/gmail.compose",
]


def _check_configuration() -> tuple[dict[str, str], dict[str, Any] | None]:
    try:
        config = config_module.load_config()
        return {"name": "Configuration", "status": "ok", "message": "config.toml loaded successfully"}, config
    except Exception as exc:
        return {"name": "Configuration", "status": "error", "message": f"Failed to load config.toml: {exc}"}, None


def _check_credentials(config: dict[str, Any]) -> dict[str, str]:
    credentials_path = auth_module.resolve_credentials_file(config)
    if not credentials_path.exists():
        return {"name": "Credentials", "status": "error", "message": f"Missing credentials file: {credentials_path}"}
    return {"name": "Credentials", "status": "ok", "message": f"{credentials_path.name} found"}


def _check_google_drive(config: dict[str, Any]) -> dict[str, str]:
    """Verify OAuth is valid and the configured Drive folder is actually reachable.

    This is a real network call, not just a file-existence check, so it
    catches expired tokens, revoked access, and a stale/incorrect folder ID.
    """
    token_path = auth_module.resolve_token_file(config)
    creds, problem = auth_module.get_credentials_noninteractive(
        scopes=GOOGLE_API_SCOPES,
        token_file=token_path,
    )
    if problem:
        # First-run authorization can create the token during ordinary MCP use.
        status = "warning" if not token_path.exists() else "error"
        return {"name": "Google Drive connectivity", "status": status, "message": problem}

    try:
        from googleapiclient.discovery import build

        drive_service = build("drive", "v3", credentials=creds, cache_discovery=False)
        folder_path = str(config.get("meetings_folder_path", "root"))
        folder_id = files_module.parse_folder_id(folder_path)

        response = (
            drive_service.files()
            .list(
                q=f"'{folder_id}' in parents and trashed=false",
                spaces="drive",
                corpora="allDrives",
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
                pageSize=1,
                fields="files(id,name)",
            )
            .execute()
        )
        has_files = bool(response.get("files"))
        message = (
            "Connected to Google Drive; meeting folder is reachable"
            + (" and contains files" if has_files else " and is currently empty")
        )
        return {"name": "Google Drive connectivity", "status": "ok", "message": message}
    except Exception as exc:
        return {"name": "Google Drive connectivity", "status": "error", "message": f"Google Drive check failed: {exc}"}


def _check_user_prompt(config: dict[str, Any]) -> dict[str, str]:
    prompt_path = prompt_module.resolve_user_prompt_file(config)
    if not prompt_path.exists():
        return {"name": "User prompt", "status": "error", "message": f"Missing user prompt file: {prompt_path}"}

    try:
        text = prompt_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        return {"name": "User prompt", "status": "error", "message": f"Could not read {prompt_path}: {exc}"}

    if not text:
        return {"name": "User prompt", "status": "error", "message": f"{prompt_path} is empty"}

    return {"name": "User prompt", "status": "ok", "message": f"{prompt_path.name} found ({len(text)} characters)"}


def _claude_desktop_config_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if sys.platform == "win32":
        import os

        return Path(os.environ.get("APPDATA", Path.home())) / "Claude" / "claude_desktop_config.json"
    return Path.home() / ".config" / "Claude" / "claude_desktop_config.json"


def _expected_python_path() -> Path:
    if sys.platform == "win32":
        return ROOT / "venv" / "Scripts" / "python.exe"
    return ROOT / "venv" / "bin" / "python"


def _check_claude_desktop_registration() -> dict[str, str]:
    """Confirm Claude Desktop's MCP config actually points at this tool root.

    Unlike Claude Skills (which have no stable local install path to probe),
    claude_desktop_config.json is a real, fixed local file, so this is a
    reliable check — and it catches drift, e.g. this tool root moving after
    the file was last written by an old installer.
    """
    config_path = _claude_desktop_config_path()
    if not config_path.exists():
        return {
            "name": "Claude Desktop registration",
            "status": "warning",
            "message": f"claude_desktop_config.json not found at {config_path}",
        }

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": "Claude Desktop registration", "status": "error", "message": f"Could not read {config_path}: {exc}"}

    expected_python = _expected_python_path()
    expected_server = MCP_DIR / "post_call_summary_mcp.py"
    fix_instructions = (
        f"In Claude Desktop, go to Settings → Developer and set the 'post-call-summary' "
        f"entry to command \"{expected_python}\" with argument \"{expected_server}\"."
    )

    entry = (data.get("mcpServers") or {}).get("post-call-summary")
    if not entry:
        return {
            "name": "Claude Desktop registration",
            "status": "error",
            "message": (
                "Claude Desktop has no 'post-call-summary' entry, so it cannot launch this "
                f"server yet. {fix_instructions}"
            ),
        }

    registered_command = Path(str(entry.get("command", ""))).expanduser()
    registered_args = [Path(str(a)).expanduser() for a in entry.get("args", [])]

    command_matches = registered_command.exists() and registered_command.resolve() == expected_python.resolve()
    server_matches = any(a.exists() and a.resolve() == expected_server.resolve() for a in registered_args)

    if command_matches and server_matches:
        return {"name": "Claude Desktop registration", "status": "ok", "message": "Registered and pointing at this tool root"}

    current_command = entry.get("command") or "(none)"
    current_args = ", ".join(str(a) for a in entry.get("args", [])) or "(none)"
    return {
        "name": "Claude Desktop registration",
        "status": "error",
        "message": (
            "Claude Desktop is set up to launch a different copy of this server, so changes "
            f"here won't take effect until it's updated. {fix_instructions} It is currently "
            f"set to command \"{current_command}\" with argument \"{current_args}\"."
        ),
    }


def status() -> int:
    checks: list[dict[str, str]] = []

    config_check, config = _check_configuration()
    checks.append(config_check)

    if config is not None:
        credentials_check = _check_credentials(config)
        checks.append(credentials_check)

        if credentials_check["status"] == "ok":
            checks.append(_check_google_drive(config))
        else:
            checks.append({
                "name": "Google Drive connectivity",
                "status": "error",
                "message": "Skipped: credentials file is missing",
            })

        checks.append(_check_user_prompt(config))

    checks.append(_check_claude_desktop_registration())

    statuses = {check["status"] for check in checks}
    if "error" in statuses:
        overall_status = "error"
        summary = "Post Call Summary has a problem — see checks"
        app_logging.log_error(f"Status check reported problems: {summary}")
    elif "warning" in statuses:
        overall_status = "warning"
        summary = "Post Call Summary needs attention — see checks"
        app_logging.log_warning(f"Status check reported warnings: {summary}")
    else:
        overall_status = "ok"
        summary = "Post Call Summary is ready"

    result = {
        "status": overall_status,
        "summary": summary,
        "checks": checks,
    }
    print(json.dumps(result))
    return 0


def reset() -> int:
    _, config = _check_configuration()
    token_path = auth_module.resolve_token_file(config or {})

    try:
        existed = token_path.exists()
        token_path.unlink(missing_ok=True)
    except OSError as exc:
        message = f"Failed to delete token file {token_path}: {exc}"
        app_logging.log_error(message)
        print(message, file=sys.stderr)
        return 1

    if existed:
        print(f"Deleted {token_path}. Google authorization will be requested again on next use.")
    else:
        print(f"No token file at {token_path}; nothing to reset.")
    return 0


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "status"
    actions = {
        "status": status,
        "reset": reset,
    }

    handler = actions.get(action)
    if handler is None:
        print(f"Unknown action: {action}", file=sys.stderr)
        return 2

    try:
        return handler()
    except Exception as exc:
        app_logging.log_error(f"Unhandled error running '{action}': {exc}")
        print(f"Unhandled error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
