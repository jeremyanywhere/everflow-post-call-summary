#!/usr/bin/env python3
"""
Create or update two Google Docs tabs for post-call summary content.

Reads tab names via load_config (see that module for config.toml's location).

Required settings:
  summary_tab_name = "Summary"
  email_tab_name = "Follow-up Email"

For each configured tab, this script:
  1. Finds the tab by name, or creates it if missing.
  2. Clears the existing tab contents.
  3. Inserts the latest generated content.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from googleapiclient.errors import HttpError

import google_auth as auth_module
from google_auth import build_google_service
from load_config import load_config


DEFAULT_DOCUMENT_ID = "11b8H-BhniYbywW1IHjKtfyx_BB5Z3Jq-BuwmVAbQzf8"

SCOPES = [
    "https://www.googleapis.com/auth/documents",
]


def get_document(docs_service: Any, document_id: str) -> dict[str, Any]:
    return (
        docs_service.documents()
        .get(
            documentId=document_id,
            includeTabsContent=True,
        )
        .execute()
    )


def find_tab_by_title(document: dict[str, Any], title: str) -> dict[str, Any] | None:
    for tab in document.get("tabs", []):
        tab_properties = tab.get("tabProperties", {})
        if tab_properties.get("title") == title:
            return tab

    return None


def get_tab_id(tab: dict[str, Any]) -> str:
    return tab["tabProperties"]["tabId"]


def add_document_tab(docs_service: Any, document_id: str, title: str) -> str:
    docs_service.documents().batchUpdate(
        documentId=document_id,
        body={
            "requests": [
                {
                    "addDocumentTab": {
                        "tabProperties": {
                            "title": title,
                        }
                    }
                }
            ]
        },
    ).execute()

    updated_document = get_document(docs_service, document_id)
    created_tab = find_tab_by_title(updated_document, title)

    if not created_tab:
        available_tabs = [
            tab.get("tabProperties", {}).get("title")
            for tab in updated_document.get("tabs", [])
        ]
        raise RuntimeError(
            f"Created tab was not found after creation: {title}. "
            f"Available tabs: {available_tabs}"
        )

    return get_tab_id(created_tab)


def find_or_create_tab(docs_service: Any, document_id: str, title: str) -> tuple[str, bool]:
    document = get_document(docs_service, document_id)
    existing_tab = find_tab_by_title(document, title)

    if existing_tab:
        return get_tab_id(existing_tab), False

    return add_document_tab(docs_service, document_id, title), True


def get_tab_content_range(document: dict[str, Any], tab_id: str) -> tuple[int, int] | None:
    for tab in document.get("tabs", []):
        if get_tab_id(tab) != tab_id:
            continue

        tab_document = tab.get("documentTab", {})
        body = tab_document.get("body", {})
        content = body.get("content", [])

        if not content:
            return None

        start_index = content[0].get("startIndex", 1)
        end_index = content[-1].get("endIndex", 1)

        if end_index <= start_index + 1:
            return None

        return start_index + 1, end_index - 1

    raise RuntimeError(f"Could not find tab content for tab id: {tab_id}")


def clear_tab(docs_service: Any, document_id: str, tab_id: str) -> bool:
    document = get_document(docs_service, document_id)
    content_range = get_tab_content_range(document, tab_id)

    if content_range is None:
        return False

    start_index, end_index = content_range

    docs_service.documents().batchUpdate(
        documentId=document_id,
        body={
            "requests": [
                {
                    "deleteContentRange": {
                        "range": {
                            "segmentId": "",
                            "tabId": tab_id,
                            "startIndex": start_index,
                            "endIndex": end_index,
                        }
                    }
                }
            ]
        },
    ).execute()

    return True


def insert_text_into_tab(
    docs_service: Any,
    document_id: str,
    tab_id: str,
    text: str,
) -> None:
    text_to_insert = text.rstrip() + "\n"

    docs_service.documents().batchUpdate(
        documentId=document_id,
        body={
            "requests": [
                {
                    "insertText": {
                        "text": text_to_insert,
                        "endOfSegmentLocation": {
                            "segmentId": "",
                            "tabId": tab_id,
                        },
                    }
                }
            ]
        },
    ).execute()


def upsert_tab_content(
    docs_service: Any,
    document_id: str,
    tab_name: str,
    content: str,
) -> dict[str, Any]:
    tab_id, created = find_or_create_tab(
        docs_service=docs_service,
        document_id=document_id,
        title=tab_name,
    )

    cleared = clear_tab(
        docs_service=docs_service,
        document_id=document_id,
        tab_id=tab_id,
    )

    insert_text_into_tab(
        docs_service=docs_service,
        document_id=document_id,
        tab_id=tab_id,
        text=content,
    )

    return {
        "name": tab_name,
        "tab_id": tab_id,
        "created": created,
        "cleared_existing_content": cleared,
        "content_length": len(content),
    }


def update_google_document(
    document_id: str,
    summary_tab_name: str,
    email_tab_name: str,
    summary_content: str,
    email_content: str,
    credentials_file: str | Path = auth_module.DEFAULT_CREDENTIALS_FILE,
    token_file: str | Path = auth_module.DEFAULT_TOKEN_FILE,
) -> dict[str, Any]:
    docs_service = build_google_service(
        api_name="docs",
        api_version="v1",
        scopes=SCOPES,
        credentials_file=credentials_file,
        token_file=token_file,
    )

    summary_result = upsert_tab_content(
        docs_service=docs_service,
        document_id=document_id,
        tab_name=summary_tab_name,
        content=summary_content,
    )

    email_result = upsert_tab_content(
        docs_service=docs_service,
        document_id=document_id,
        tab_name=email_tab_name,
        content=email_content,
    )

    return {
        "document_id": document_id,
        "tabs_updated": [summary_result, email_result],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create or update summary and email tabs in a Google Doc."
    )
    parser.add_argument(
        "--document-id",
        default=DEFAULT_DOCUMENT_ID,
        help="Google Doc ID to update. Defaults to the test document.",
    )
    parser.add_argument(
        "--summary",
        default="This is a test post-call summary written by update_google_document.py.",
        help="Summary text to insert into the summary tab.",
    )
    parser.add_argument(
        "--email-body",
        default="This is a test follow-up email body written by update_google_document.py.",
        help="Email draft body to insert into the email tab.",
    )
    args = parser.parse_args()

    try:
        config = load_config()

        result = update_google_document(
            document_id=args.document_id,
            summary_tab_name=config["summary_tab_name"],
            email_tab_name=config["email_tab_name"],
            summary_content=args.summary,
            email_content=args.email_body,
            credentials_file=auth_module.resolve_credentials_file(config),
            token_file=auth_module.resolve_token_file(config),
        )

        print(json.dumps(result, indent=2))
        return 0

    except (HttpError, OSError, RuntimeError, ValueError, KeyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())