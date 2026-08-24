from __future__ import annotations


def get_tool_info() -> dict:
    return {
        "interface_version": "1",
        "id": "post-call-summary",
        "name": "Post Call Summary",
        "description": (
            "Summarizes meeting transcripts from Google Drive and drafts "
            "follow-up emails in Gmail."
        ),
        "execution_type": "service",
        "status_command": ["{python}", "main.py", "status"],
        "reset_command": ["{python}", "main.py", "reset"],
    }
