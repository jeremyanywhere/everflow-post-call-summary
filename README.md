# Post Call Summary

This tool reads a meeting transcript from Google Drive, writes a summary and a
follow-up email into tabs of the same Google Doc, and optionally creates a
Gmail draft for the follow-up email. It runs as an MCP server that Claude
Desktop connects to directly. This allows Claude to make the decisions about how it summarizes a meeting and whether to send mail, using the user prompt, but importantly, Google is used to record the meeting transcript, and for the e-mail sending. T

## Dependencies

- A Google Cloud OAuth Desktop client (`credentials.json`), installed into
  `~/.config/post-call-summary-skill/`.
- Google Drive, Docs, and Gmail APIs enabled on that project.
- Python 3.11+ and the packages in `post-call-summary-mcp/requirements.txt`
  (installed into `venv/`).
- The associated Skill installed into Claude so that it understands how to use the MCP server to achieve its goal
- A custom prompt with business specific instructions like "Finding the Gold". This is the *only* thing which should be user editible. 

## Configuration

Edit `config.toml` in this directory (the Config tab does this for you).
Key settings:

- `meetings_folder_path` — the Google Drive folder URL the tool lists transcripts from.
- `summary_tab_name`, `email_tab_name`, `transcript_tab_name` — Google Doc tab names.
- `open_gmail_after_draft` — whether to open Gmail after creating a draft.
- `[mcp_configuration] folder_path` — the directory `credentials_filename` and
  `token_filename` are looked up in. Defaults to
  `~/.config/post-call-summary-skill/`, where the installer places
  `credentials.json`; `token.json` is written there after first
  authorization. Change this one setting to relocate both files together.
- `user_prompt_file` — always resolved against
  `~/.config/post-call-summary-skill/` (not `folder_path`), where the
  installer places `user_prompt.md`.
- `log_level` — one of `debug`, `info`, `warning`, `error`. Controls how
  much detail is written to `logs/logs.txt`; errors are always logged
  regardless of this setting.
- `_allow_dashboard` — when `true`, sends one privacy-safe completion or failure
  event for each final post-call write. Defaults to `false`.

Dashboard logging also requires `REMOTE_LOG_SECRET` in the MCP server's
environment. `REMOTE_LOG_URL` may override the default dashboard endpoint.
Delivery is best effort; failures are written to `logs/logs.txt` and do not
affect the post-call workflow.

## Start / stop / reset

There is no Start or Stop button for this tool. Claude Desktop launches and
owns the MCP server process itself (over stdio, per
`claude_desktop_config.json`) whenever it needs it — a control-panel-started
copy would just be a second, disconnected process.

**Reset** deletes the stored Google OAuth token (`token.json`). Use it if
authorization is broken (revoked access, wrong Google account, corrupted
token) — the next time the tool calls a Google API from Claude, it will
prompt for authorization again. This does not touch `credentials.json`,
`config.toml`, or the user prompt.

## Status

Status runs a real check, not just a file-existence check: it loads
`config.toml`, confirms `credentials.json` is present, and — if a stored
token exists — makes an actual Google Drive API call against the configured
meeting folder. This catches expired/revoked tokens and stale folder IDs, not
just missing files.

## Logs

Written to `logs/logs.txt`. Since Claude Desktop (not the control panel)
normally starts the MCP server, this file only contains what the tool
explicitly logs — mainly errors from tool calls and status checks — not a
full transcript of MCP traffic.

## Troubleshooting

- **Status reports a Drive connectivity error** — the token is likely
  expired or access was revoked. Run Reset, then use the tool once from
  Claude to re-authorize.
- **Status reports missing credentials** — `credentials.json` was not found
  in `~/.config/post-call-summary-skill/`; copy it there manually.
- **Nothing appears in Logs** — expected during idle periods; entries only
  appear when a tool call or status check hits an error.
