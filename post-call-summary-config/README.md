This directory's contents are deployed to `~/.config/post-call-summary-skill/`:

- `credentials.json` — Google OAuth Desktop client. `token.json` is written
  alongside it after the first authorization.
- `user_prompt.md` — edit this to fine-tune the summary and email generation prompt.

The tool's settings (`config.toml`, including `user_prompt_file` and
`[mcp_configuration]`'s `folder_path`, `credentials_filename`, and
`token_filename`, which point back at the files in this directory) live at
the tool root instead — the project directory registered with the Winwaiv
Control Panel. That is also what the Control Panel's Config tab edits.
