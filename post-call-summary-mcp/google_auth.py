from __future__ import annotations

from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build


DEFAULT_CONFIG_DIR = Path.home() / ".config" / "post-call-summary-skill"

DEFAULT_CREDENTIALS_FILE = DEFAULT_CONFIG_DIR / "credentials.json"
DEFAULT_TOKEN_FILE = DEFAULT_CONFIG_DIR / "token.json"


def resolve_user_data_path(value: str | Path) -> Path:
    """Resolve a config.toml path setting against the fixed user data dir.

    config.toml lives in the control panel's tool root, but user_prompt.md is
    installed into ~/.config/post-call-summary-skill/ instead, so a relative
    value from config.toml must resolve there rather than against config.toml
    itself. Credentials and the token file use resolve_mcp_data_path() below
    instead, since their folder is itself configurable via folder_path.
    """
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = DEFAULT_CONFIG_DIR / path
    return path


def resolve_mcp_data_path(
    config: dict[str, Any],
    filename_key: str,
    default_filename: str,
    folder_key: str = "folder_path",
) -> Path:
    """Resolve a credentials/token filename against config's configured folder.

    config.toml's [mcp_configuration] table specifies folder_path once and a
    filename per credential (credentials_filename, token_filename), so both
    can be relocated together by changing folder_path alone. An absolute
    filename overrides the folder entirely.
    """
    folder = Path(str(config.get(folder_key, DEFAULT_CONFIG_DIR))).expanduser()
    filename = str(config.get(filename_key, default_filename))

    path = Path(filename).expanduser()
    if not path.is_absolute():
        path = folder / path
    return path


def resolve_credentials_file(config: dict[str, Any]) -> Path:
    return resolve_mcp_data_path(config, "credentials_filename", "credentials.json")


def resolve_token_file(config: dict[str, Any]) -> Path:
    return resolve_mcp_data_path(config, "token_filename", "token.json")


def get_credentials_noninteractive(
    scopes: list[str],
    token_file: str | Path = DEFAULT_TOKEN_FILE,
) -> tuple[Credentials | None, str | None]:
    """Load and silently refresh stored credentials, never launching the OAuth flow.

    Used by the control panel's status check, which runs synchronously with a
    15-second timeout and must never open a browser window or block waiting
    for user interaction the way get_credentials() does on first run.

    Returns (credentials, None) on success, or (None, problem_message) when
    the tool needs to be re-authorized through normal use in Claude.
    """
    token_path = Path(token_file).expanduser()

    if not token_path.exists():
        return None, (
            f"No token file at {token_path}. Use the tool once in Claude to authorize it."
        )

    try:
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)
    except (OSError, ValueError) as exc:
        return None, f"Could not read token file {token_path}: {exc}"

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as exc:
            return None, (
                f"Failed to refresh stored credentials: {exc}. "
                "Reset, then use the tool once in Claude to re-authorize."
            )
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    if not creds or not creds.valid:
        return None, (
            "Stored credentials are invalid or expired and cannot be refreshed "
            "automatically. Reset, then use the tool once in Claude to re-authorize."
        )

    return creds, None


def get_credentials(
    scopes: list[str],
    credentials_file: str | Path = DEFAULT_CREDENTIALS_FILE,
    token_file: str | Path = DEFAULT_TOKEN_FILE,
) -> Credentials:
    credentials_path = Path(credentials_file).expanduser()
    token_path = Path(token_file).expanduser()

    creds: Credentials | None = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    if not creds or not creds.valid:
        if not credentials_path.exists():
            raise FileNotFoundError(
                f"Missing credentials file: {credentials_path}\n"
                "Create a Google OAuth Desktop app client and save it there."
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(credentials_path),
            scopes,
        )
        creds = flow.run_local_server(port=0)

        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return creds


def build_google_service(
    api_name: str,
    api_version: str,
    scopes: list[str],
    credentials_file: str | Path = DEFAULT_CREDENTIALS_FILE,
    token_file: str | Path = DEFAULT_TOKEN_FILE,
) -> Any:
    creds = get_credentials(
        scopes=scopes,
        credentials_file=credentials_file,
        token_file=token_file,
    )

    return build(
        api_name,
        api_version,
        credentials=creds,
        cache_discovery=False,
    )