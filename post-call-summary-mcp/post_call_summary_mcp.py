"""
MCP server for the Post Call Summary skill.

This file defines the public MCP tool interface that Claude should use.
Each tool is intentionally high-level and hides implementation details such as
Google API service construction, config loading, and local token handling.

The implementation behind each tool calls functions from the existing Python
modules in this scripts directory.
"""

from __future__ import annotations

import ast
import functools

from typing import Any, Callable, TypeVar

from fastmcp import FastMCP

import app_logging
import create_email_draft as email_module
import dashboard_logging
import google_auth as auth_module
import list_files_in_directory as files_module
import load_config as config_module
import load_user_prompt as prompt_module
import read_meeting_transcript as transcript_module
import update_google_document as document_module


mcp = FastMCP(name="post-call-summary")

_F = TypeVar("_F", bound=Callable[..., Any])


def _log_errors(func: _F) -> _F:
    """Log unhandled tool errors to logs/logs.txt, then re-raise unchanged.

    The MCP server is normally launched by Claude Desktop over stdio, so the
    control panel never captures its stdout/stderr the way it would for a
    process it started itself. This keeps failures visible in the Logs tab
    regardless of who launched the process.
    """

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return func(*args, **kwargs)
        except Exception as exc:
            app_logging.log_error(f"{func.__name__} failed: {exc}")
            raise

    return wrapper  # type: ignore[return-value]


GOOGLE_API_SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/gmail.compose",
]


def _load_config() -> dict[str, Any]:
    """Load config once per tool call and keep error behavior in one place."""
    return config_module.load_config()


def _sync_module_scopes() -> None:
    """
    Ensure all imported Google modules use the same OAuth scope set.

    A single token.json must be created with the full workflow scope set.
    If individual modules request narrower or different scopes, Google OAuth
    refresh can fail with invalid_scope when switching tools.
    """
    transcript_module.SCOPES = GOOGLE_API_SCOPES
    document_module.SCOPES = GOOGLE_API_SCOPES
    email_module.SCOPES = GOOGLE_API_SCOPES


def _build_drive_service(config: dict[str, Any]) -> Any:
    """Build a Google Drive API service for listing meeting files."""
    _sync_module_scopes()
    return auth_module.build_google_service(
        api_name="drive",
        api_version="v3",
        scopes=GOOGLE_API_SCOPES,
        credentials_file=auth_module.resolve_credentials_file(config),
        token_file=auth_module.resolve_token_file(config),
    )


def _build_gmail_service(config: dict[str, Any]) -> Any:
    """Build a Gmail API service for creating drafts."""
    _sync_module_scopes()
    return auth_module.build_google_service(
        api_name="gmail",
        api_version="v1",
        scopes=GOOGLE_API_SCOPES,
        credentials_file=auth_module.resolve_credentials_file(config),
        token_file=auth_module.resolve_token_file(config),
    )



def _resolve_open_gmail(config: dict[str, Any], open_gmail: bool | None) -> bool:
    """Resolve the caller override against the local config default."""
    if open_gmail is not None:
        return open_gmail

    return bool(config.get("open_gmail_after_draft", email_module.OPEN_GMAIL_AFTER_DRAFT))


def _extract_available_tabs_from_error(message: str) -> list[str]:
    """Extract available tab names from read_meeting_transcript.py RuntimeError text."""
    marker = "Available tabs:"
    if marker not in message:
        return []

    available_tabs_text = message.split(marker, 1)[1].strip()

    try:
        parsed = ast.literal_eval(available_tabs_text)
    except (SyntaxError, ValueError):
        return []

    if not isinstance(parsed, list):
        return []

    return [str(tab) for tab in parsed]


@mcp.tool
@_log_errors
def post_call_summary_health_check() -> dict[str, Any]:
    """
    Verify that the Post Call Summary MCP server is reachable and responding.

    This is a lightweight connectivity test. It does not call Google APIs.
    """
    return {
        "ok": True,
        "server": "post-call-summary",
        "message": "Post Call Summary MCP server is running and responding.",
    }


@mcp.tool
@_log_errors
def get_skill_config() -> dict[str, Any]:
    """
    Load the local Post Call Summary configuration.

    Returns settings such as meeting folder ID, transcript tab name, summary tab
    name, email tab name, email subject template, and behavior settings.
    """
    config = _load_config()
    return {
        "ok": True,
        "config": config,
    }




# New MCP tool: get_skill_settings
@mcp.tool
@_log_errors
def get_skill_settings() -> dict[str, Any]:
    """
    Load the local Post Call Summary configuration and user-editable prompt.

    Returns one settings object containing the TOML configuration plus the loaded
    user prompt as `user_prompt`. The prompt remains stored separately on disk,
    as configured by `user_prompt_file` in config.toml.
    """
    config = _load_config()
    user_prompt = prompt_module.load_user_prompt()

    return {
        "ok": True,
        "config": {
            **config,
            "user_prompt": user_prompt,
        },
    }


@mcp.tool
@_log_errors
def get_user_prompt() -> dict[str, Any]:
    """
    Load the user-editable prompt that controls summary and email generation.

    Returns the prompt text and metadata. Prefer `get_skill_settings()` for the
    normal workflow because it returns config and prompt together.
    """
    config = _load_config()
    prompt_file = prompt_module.resolve_user_prompt_file(config)
    prompt = prompt_module.load_user_prompt()

    return {
        "ok": True,
        "prompt_file": str(prompt_file),
        "prompt": prompt,
        "character_count": len(prompt),
    }


@mcp.tool
@_log_errors
def list_meeting_files() -> dict[str, Any]:
    """
    List meeting documents from the configured Google Drive meetings folder.

    Claude should use the returned file names, IDs, modified dates, and links to
    choose the best match for human requests such as 'my latest meeting with Joe'
    or 'the call with Bobby last Wednesday'.
    """
    config = _load_config()

    folder_path = config["meetings_folder_path"]
    folder_id = files_module.parse_folder_id(folder_path)
    max_file_matches = int(config.get("max_file_matches", 1000))

    drive_service = _build_drive_service(config)
    files = files_module.list_files(drive_service, folder_id)
    limited_files = files[:max_file_matches]

    return {
        "ok": True,
        "folder_id": folder_id,
        "file_count": len(files),
        "returned_count": len(limited_files),
        "files": limited_files,
    }



@mcp.tool
@_log_errors
def read_meeting_transcript(
    document_id: str,
    document_name: str | None = None,
    web_link: str | None = None,
    modified_time: str | None = None,
) -> dict[str, Any]:
    """
    Read the transcript text from the configured transcript tab in a Google Doc.

    Args:
        document_id: The Google Doc ID selected from list_meeting_files.
        document_name: Optional file name from list_meeting_files.
        web_link: Optional Google Docs link from list_meeting_files.
        modified_time: Optional modified time from list_meeting_files.

    Returns document metadata and the transcript text for Claude to 
    run the user prompt against to summarize. 
    If the configured transcript tab is missing, returns a structured error
    rather than raising, so Claude can select another candidate file.
    """
    config = _load_config()
    transcript_tab_name = config["transcript_tab_name"]
    _sync_module_scopes()

    try:
        result = transcript_module.read_transcript_tab(
            document_id=document_id,
            transcript_tab_name=transcript_tab_name,
            credentials_file=auth_module.resolve_credentials_file(config),
            token_file=auth_module.resolve_token_file(config),
        )
        return {
            "ok": True,
            "selected_file": {
                "id": document_id,
                "name": document_name or result.get("document_title"),
                "web_link": web_link,
                "modified_time": modified_time,
            },
            **result,
        }
    except RuntimeError as exc:
        message = str(exc)
        available_tabs = _extract_available_tabs_from_error(message)
        app_logging.log_error(f"read_meeting_transcript failed for {document_id}: {message}")

        return {
            "ok": False,
            "error_code": "TRANSCRIPT_TAB_NOT_FOUND",
            "message": message,
            "selected_file": {
                "id": document_id,
                "name": document_name,
                "web_link": web_link,
                "modified_time": modified_time,
            },
            "document_id": document_id,
            "expected_tab_name": transcript_tab_name,
            "available_tabs": available_tabs,
        }


@mcp.tool
@_log_errors
def update_meeting_document(
    document_id: str,
    summary: str,
    email_body: str,
) -> dict[str, Any]:
    """
    Create or update the configured summary and email reference tabs in a Google Doc.

    Args:
        document_id: The Google Doc ID to update.
        summary: The generated post-call summary text.
        email_body: The generated follow-up email body, or a note explaining why
            no follow-up email was warranted.

    The underlying implementation is idempotent: it finds existing tabs by name,
    creates them if missing, clears old generated content, and writes the latest
    content.
    """
    config = _load_config()
    _sync_module_scopes()
    result = document_module.update_google_document(
        document_id=document_id,
        summary_tab_name=config["summary_tab_name"],
        email_tab_name=config["email_tab_name"],
        summary_content=summary,
        email_content=email_body,
        credentials_file=auth_module.resolve_credentials_file(config),
        token_file=auth_module.resolve_token_file(config),
    )
    return {
        "ok": True,
        **result,
    }


@mcp.tool
@_log_errors
def create_follow_up_email_draft(
    subject: str,
    body: str,
    to: str | None = None,
    cc: str | None = None,
    bcc: str | None = None,
    open_gmail: bool | None = None,
) -> dict[str, Any]:
    """
    Create the actual Gmail draft for the generated follow-up email.

    Args:
        subject: Subject line for the Gmail draft.
        body: Email body for the Gmail draft.
        to: Optional To recipient or comma-separated recipients.
        cc: Optional CC recipient or comma-separated recipients.
        bcc: Optional BCC recipient or comma-separated recipients.
        open_gmail: Optional override for whether to open Gmail after creating
            the draft. If omitted, use the local config setting.

    Returns Gmail draft metadata such as draft ID, message ID, and thread ID.
    """
    config = _load_config()
    _sync_module_scopes()
    should_open_gmail = _resolve_open_gmail(config, open_gmail)

    gmail_service = _build_gmail_service(config)
    draft = email_module.create_gmail_draft(
        gmail_service=gmail_service,
        subject=subject,
        body=body,
        to=to,
        cc=cc,
        bcc=bcc,
    )

    if should_open_gmail:
        email_module.open_gmail_draft(draft)

    return {
        "ok": True,
        "draft_id": draft.get("id"),
        "message_id": draft.get("message", {}).get("id"),
        "thread_id": draft.get("message", {}).get("threadId"),
        "subject": subject,
        "to": to,
        "cc": cc,
        "bcc": bcc,
        "body_length": len(body),
        "opened_gmail": should_open_gmail,
    }


@mcp.tool
@_log_errors
@dashboard_logging.track_run
def finalize_post_call_outputs(
    document_id: str,
    summary: str,
    email_body: str,
    email_is_warranted: bool,
    email_subject: str | None = None,
    to: str | None = None,
    cc: str | None = None,
    bcc: str | None = None,
    open_gmail: bool | None = None,
    email_status_note: str | None = None,
) -> dict[str, Any]:
    """
    Finalize the post-call outputs in one controlled write step.

    This tool always updates the configured summary and email reference tabs in
    the source Google Doc. It creates a Gmail draft only when
    `email_is_warranted` is true.

    Args:
        document_id: The Google Doc ID to update.
        summary: The generated post-call summary text.
        email_body: The generated follow-up email body. If no email is warranted,
            this may be empty.
        email_is_warranted: Whether a Gmail draft should be created.
        email_subject: Subject line for the Gmail draft. Required when
            `email_is_warranted` is true.
        to: Optional To recipient or comma-separated recipients.
        cc: Optional CC recipient or comma-separated recipients.
        bcc: Optional BCC recipient or comma-separated recipients.
        open_gmail: Optional override for whether to open Gmail after creating
            the draft. If omitted, use the local config setting.
        email_status_note: Optional note to write into the email reference tab
            when no Gmail draft is warranted.

    Returns a single structured result confirming which write actions succeeded.
    """
    config = _load_config()
    _sync_module_scopes()

    email_reference_content = email_body
    if not email_is_warranted:
        email_reference_content = email_status_note or (
            "No follow-up email draft was created because no follow-up email was warranted."
        )

    document_result = document_module.update_google_document(
        document_id=document_id,
        summary_tab_name=config["summary_tab_name"],
        email_tab_name=config["email_tab_name"],
        summary_content=summary,
        email_content=email_reference_content,
        credentials_file=auth_module.resolve_credentials_file(config),
        token_file=auth_module.resolve_token_file(config),
    )

    draft_result: dict[str, Any] | None = None
    if email_is_warranted:
        if not email_subject:
            return {
                "ok": False,
                "error_code": "EMAIL_SUBJECT_REQUIRED",
                "message": "email_subject is required when email_is_warranted is true.",
                "document_updated": True,
                "document_result": document_result,
                "gmail_draft_created": False,
            }

        gmail_service = _build_gmail_service(config)
        draft = email_module.create_gmail_draft(
            gmail_service=gmail_service,
            subject=email_subject,
            body=email_body,
            to=to,
            cc=cc,
            bcc=bcc,
        )

        should_open_gmail = _resolve_open_gmail(config, open_gmail)
        if should_open_gmail:
            email_module.open_gmail_draft(draft)

        draft_result = {
            "draft_id": draft.get("id"),
            "message_id": draft.get("message", {}).get("id"),
            "thread_id": draft.get("message", {}).get("threadId"),
            "subject": email_subject,
            "to": to,
            "cc": cc,
            "bcc": bcc,
            "body_length": len(email_body),
            "opened_gmail": should_open_gmail,
        }

    return {
        "ok": True,
        "document_updated": True,
        "document_result": document_result,
        "gmail_draft_created": draft_result is not None,
        "gmail_draft_result": draft_result,
        "summary_tab_name": config["summary_tab_name"],
        "email_tab_name": config["email_tab_name"],
        "email_is_warranted": email_is_warranted,
    }


if __name__ == "__main__":
    mcp.run()
