#!/usr/bin/env python3
"""
Read transcript text from a specific Google Docs tab.

Reads config via load_config (see that module for config.toml's location).

Required setting:
  transcript_tab_name = "Transcript"

For testing, running this script directly without arguments reads:
  11b8H-BhniYbywW1IHjKtfyx_BB5Z3Jq-BuwmVAbQzf8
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
    "https://www.googleapis.com/auth/documents.readonly",
]


def extract_text_from_structural_elements(elements: list[dict[str, Any]]) -> str:
    text_parts: list[str] = []

    for element in elements:
        paragraph = element.get("paragraph")
        if not paragraph:
            continue

        for paragraph_element in paragraph.get("elements", []):
            text_run = paragraph_element.get("textRun")
            if text_run:
                text_parts.append(text_run.get("content", ""))

    return "".join(text_parts).strip()


def find_tab_by_title(document: dict[str, Any], tab_title: str) -> dict[str, Any]:
    for tab in document.get("tabs", []):
        tab_properties = tab.get("tabProperties", {})
        if tab_properties.get("title") == tab_title:
            return tab

    available_tabs = [
        tab.get("tabProperties", {}).get("title")
        for tab in document.get("tabs", [])
    ]

    raise RuntimeError(
        f"Could not find tab named '{tab_title}'. "
        f"Available tabs: {available_tabs}"
    )


def read_transcript_tab(
    document_id: str,
    transcript_tab_name: str,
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

    document = (
        docs_service.documents()
        .get(
            documentId=document_id,
            includeTabsContent=True,
        )
        .execute()
    )

    tab = find_tab_by_title(document, transcript_tab_name)

    tab_document = tab.get("documentTab", {})
    body = tab_document.get("body", {})
    content = body.get("content", [])

    transcript_text = extract_text_from_structural_elements(content)

    return {
        "document_id": document_id,
        "document_title": document.get("title"),
        "transcript_tab_name": transcript_tab_name,
        "transcript_text": transcript_text,
        "character_count": len(transcript_text),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read transcript text from a named Google Docs tab."
    )
    parser.add_argument(
        "--document-id",
        default=DEFAULT_DOCUMENT_ID,
        help="Google Doc ID to read. Defaults to the test document.",
    )
    args = parser.parse_args()

    try:
        config = load_config()

        result = read_transcript_tab(
            document_id=args.document_id,
            transcript_tab_name=config["transcript_tab_name"],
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