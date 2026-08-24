#!/usr/bin/env python3
"""
Create a simple Gmail draft using the shared Google OAuth helper.

Setup:
  1. Enable the Gmail API in a Google Cloud project.
  2. Create an OAuth client for a Desktop app.
  3. Save credentials.json in ~/.config/post-call-summary-skill/.
  4. First run creates token.json in ~/.config/post-call-summary-skill/.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import webbrowser
from email.message import EmailMessage
from typing import Any

from googleapiclient.errors import HttpError

import google_auth as auth_module
from google_auth import build_google_service
from load_config import load_config


DEFAULT_EMAIL_SUBJECT = "Post-call summary draft"
DEFAULT_EMAIL_BODY = """Hello,

This is a test Gmail draft created by the post-call-summary-skill.

In the full workflow, this draft will contain the follow-up email generated from the selected meeting transcript.
"""
OPEN_GMAIL_AFTER_DRAFT = True

SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
]


def create_gmail_draft(
    gmail_service: Any,
    subject: str,
    body: str,
    to: str | None = None,
    cc: str | None = None,
    bcc: str | None = None,
) -> dict[str, Any]:
    """Create a Gmail draft with optional To, CC, and BCC recipients."""
    message = EmailMessage()
    message["Subject"] = subject
    if to:
        message["To"] = to
    if cc:
        message["Cc"] = cc
    if bcc:
        message["Bcc"] = bcc
    message.set_content(body)

    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
    draft_body = {"message": {"raw": raw_message}}

    return (
        gmail_service.users()
        .drafts()
        .create(userId="me", body=draft_body)
        .execute()
    )


def open_gmail_draft(draft: dict[str, Any]) -> None:
    """Open Gmail drafts in the browser, ideally pointing at the created draft thread."""
    thread_id = draft.get("message", {}).get("threadId")
    url = "https://mail.google.com/mail/u/0/#drafts"
    if thread_id:
        url = f"{url}/{thread_id}"

    webbrowser.open(url)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create a simple Gmail draft for the post-call-summary-skill."
    )
    parser.add_argument(
        "--subject",
        default=DEFAULT_EMAIL_SUBJECT,
        help="Subject line for the draft email.",
    )
    parser.add_argument(
        "--body",
        default=DEFAULT_EMAIL_BODY,
        help="Body text for the draft email.",
    )
    parser.add_argument(
        "--to",
        default=None,
        help="Optional To recipient or comma-separated recipients.",
    )
    parser.add_argument(
        "--cc",
        default=None,
        help="Optional CC recipient or comma-separated recipients.",
    )
    parser.add_argument(
        "--bcc",
        default=None,
        help="Optional BCC recipient or comma-separated recipients.",
    )
    parser.add_argument(
        "--no-open-gmail",
        action="store_true",
        help="Create the draft but do not open Gmail in the browser.",
    )
    args = parser.parse_args()

    try:
        config = load_config()
        gmail_service = build_google_service(
            api_name="gmail",
            api_version="v1",
            scopes=SCOPES,
            credentials_file=auth_module.resolve_credentials_file(config),
            token_file=auth_module.resolve_token_file(config),
        )

        draft = create_gmail_draft(
            gmail_service=gmail_service,
            subject=args.subject,
            body=args.body,
            to=args.to,
            cc=args.cc,
            bcc=args.bcc,
        )

        if OPEN_GMAIL_AFTER_DRAFT and not args.no_open_gmail:
            open_gmail_draft(draft)

        result = {
            "draft_id": draft.get("id"),
            "message_id": draft.get("message", {}).get("id"),
            "thread_id": draft.get("message", {}).get("threadId"),
            "subject": args.subject,
            "to": args.to,
            "cc": args.cc,
            "bcc": args.bcc,
            "body_length": len(args.body),
        }

        print(json.dumps(result, indent=2))
        return 0

    except (HttpError, OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())