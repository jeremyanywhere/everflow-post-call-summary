#!/usr/bin/env python3
"""
List all files in a Google Drive folder and output JSON.

Setup:
  1. Enable Google Drive API.
  2. Create a Desktop OAuth client.
  3. Save credentials.json in ~/.config/post-call-summary-skill/.
  4. First run creates token.json in ~/.config/post-call-summary-skill/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from googleapiclient.errors import HttpError

import google_auth as auth_module
from google_auth import build_google_service
from load_config import load_config


# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------

GOOGLE_DRIVE_FOLDER = (
    "https://drive.google.com/drive/folders/11XESxjaH3K8rxVavWzC3ueSaWvpeM7Hx"
)


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def parse_folder_id(folder: str) -> str:
    folder = folder.strip()

    if folder == "root":
        return folder

    for pattern in (
        r"/folders/([^/?#]+)",
        r"[?&]id=([^&#]+)",
    ):
        match = re.search(pattern, folder)
        if match:
            return match.group(1)

    if re.fullmatch(r"[-\w]+", folder):
        return folder

    raise ValueError(f"Could not parse folder ID from {folder}")


def list_files(service: Any, folder_id: str) -> list[dict]:

    query = f"'{folder_id}' in parents and trashed=false"

    files = []
    page_token = None

    while True:

        response = (
            service.files()
            .list(
                q=query,
                spaces="drive",
                corpora="allDrives",
                includeItemsFromAllDrives=True,
                supportsAllDrives=True,
                pageSize=1000,
                pageToken=page_token,
                orderBy="modifiedTime desc",
                fields=(
                    "nextPageToken,"
                    "files("
                    "id,"
                    "name,"
                    "mimeType,"
                    "modifiedTime,"
                    "webViewLink"
                    ")"
                ),
            )
            .execute()
        )

        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")

        if not page_token:
            break

    return files


def main() -> int:

    try:
        folder_id = parse_folder_id(GOOGLE_DRIVE_FOLDER)
        config = load_config()

        drive = build_google_service(
            api_name="drive",
            api_version="v3",
            scopes=[
                "https://www.googleapis.com/auth/drive.readonly",
            ],
            credentials_file=auth_module.resolve_credentials_file(config),
            token_file=auth_module.resolve_token_file(config),
        )

        files = list_files(drive, folder_id)

        result = {
            "folder_id": folder_id,
            "file_count": len(files),
            "files": files,
        }

        print(json.dumps(result, indent=2))

        return 0

    except (HttpError, OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())