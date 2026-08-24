---
name: post-call-summary-skill
description: Process Google Docs meeting transcripts into post-call summaries and follow-up Gmail drafts using the local Post Call Summary MCP server. Use when the user asks to summarize, recap, process, or follow up on a meeting or call transcript stored in the configured Google Drive meetings folder, especially when they ask for a post-call summary or refer to a meeting by person, client, file name, date, or recency such as "latest meeting with Bobby". The skill lists available meeting documents, selects the best match, reads the configured transcript tab, applies the user's editable prompt, updates the source Google Doc with summary and email reference tabs, and creates a Gmail draft when appropriate.
---

# Post Call Summary Skill

Use this skill to process a meeting transcript stored in Google Docs and produce two outputs:

1. A post-call summary written back into the source Google Doc.
2. A Gmail follow-up draft when a follow-up email is warranted, with a copy of the drafted email also written into the source Google Doc for reference.

Use the local Post Call Summary MCP server for all Google Drive, Google Docs, Gmail, configuration, and prompt access. Do not run Python scripts directly unless the user is explicitly debugging the MCP server.

## Required MCP Server

The local MCP server should be registered in Claude Desktop as:

```text
post-call-summary
```

Use these MCP tools from that server:

- `post_call_summary_health_check`
- `get_skill_settings`
- `list_meeting_files`
- `read_meeting_transcript`
- `finalize_post_call_outputs`

Lower-level tools such as `update_meeting_document` and `create_follow_up_email_draft` may exist for debugging, but the normal workflow should use `finalize_post_call_outputs` for the final write step.

## User Configuration

The technical settings live outside the skill at:

```text
~/.config/post-call-summary-skill/settings.toml
```

The user-facing extraction prompt is configured by `user_prompt_file` in `settings.toml`, for example:

```toml
user_prompt_file = "user_prompt.md"
```

The MCP tool `get_skill_settings` loads both the TOML settings and the user-editable prompt. The prompt is returned inside the config object as `user_prompt`.

Do not ask the user to edit JSON, schemas, or script arguments. The user should only need to edit normal English instructions in their user prompt file and simple settings in `settings.toml`.

## Workflow

When the user asks to process a meeting, follow this workflow exactly.

### 1. Load skill settings

Call `get_skill_settings` from the `post-call-summary` MCP server.

Use the returned config as the source of truth for:

- `meetings_folder_path`
- `transcript_tab_name`
- `summary_tab_name`
- `email_tab_name`
- `email_subject`
- `email_title`
- `user_prompt`
- `user_prompt_file`
- `open_gmail_after_draft`
- `max_file_matches`

If settings are missing or invalid, explain the issue plainly and stop. Do not guess Google folder IDs, tab names, or prompt content.

### 2. List meeting files

Call `list_meeting_files`.

Use the returned file list to select the best matching meeting document based on the user's request.

Selection signals may include:

- Person or client name
- File name
- Date or time reference
- Recency, such as latest or most recent
- Modified time
- MIME type. Prefer Google Docs files over recordings.

If there is one clear match, proceed without asking.

If there are multiple plausible matches and the wrong choice could matter, ask the user to choose from a short list of the best candidates.

### 3. Read the transcript tab

Call `read_meeting_transcript` with the selected document ID.

When available from `list_meeting_files`, also pass the selected file metadata:

- `document_name`
- `web_link`
- `modified_time`

Use only the transcript text returned from the configured transcript tab. Do not summarize file metadata instead of the transcript.

If `read_meeting_transcript` returns:

```json
{
  "ok": false,
  "error_code": "TRANSCRIPT_TAB_NOT_FOUND"
}
```

then that file is not suitable for this skill. Use the available tab list to explain the issue if needed. If there is another plausible candidate from `list_meeting_files`, try that candidate. If no suitable candidate remains, ask the user to identify a file that contains the configured transcript tab.

### 4. Apply the user prompt

Analyze the transcript using `config.user_prompt` from `get_skill_settings`.

Generate the recap according to the user's requested structure and tone.

Internally separate the result into these fields:

- `summary_content`
- `email_body`
- `email_is_warranted`
- `email_is_optional`
- `email_reason`
- `email_subject`
- `to`
- `cc`
- `bcc`

Do not show this internal structure to the user unless debugging.

## Follow-up Email Decision Rules

The user's prompt may ask for a Follow-Up Email section, but that does not mean a Gmail draft should always be created.

Create a Gmail draft only when the transcript clearly suggests a follow-up email is useful or expected, such as when:

- Someone promised to send information.
- Next steps need to be confirmed.
- A proposal, recap, resource, or link should be sent.
- There is a clear business reason to continue the conversation by email.
- The user's prompt explicitly says a follow-up email is warranted.

Do not create a Gmail draft when:

- The call appears complete and no meaningful follow-up is needed.
- The transcript contains no clear next step or reason to email.
- Creating an email would feel forced or unnecessary.

If it is a judgment call, set `email_is_warranted` to true and `email_is_optional` to true. Create the Gmail draft, but explain in the final response that it was optional and why.

If no Gmail draft is warranted, still write a short note into the configured email reference tab explaining that no follow-up email was drafted and why.

## Recipient Rules

When generating a follow-up email, identify recipients separately from the email body.

Use exact email addresses only when they are explicitly present in the transcript, meeting metadata, or configuration. Do not invent email addresses from names.

If recipients are uncertain, leave `to`, `cc`, and `bcc` blank and mention in the final response that the Gmail draft was created without recipients.

Use these internal fields:

- `to`
- `cc`
- `bcc`

Each field may be `null`, empty, a single email address, or comma-separated email addresses.

## Final Write Step

After the summary and email decision are complete, call `finalize_post_call_outputs` exactly once.

Pass:

- `document_id`
- `summary`
- `email_body`
- `email_is_warranted`
- `email_subject`
- `to`
- `cc`
- `bcc`
- `email_status_note` when no email is warranted

Do not call `finalize_post_call_outputs` with placeholder summary or placeholder email text. Only call it after analysis is complete.

Treat the Gmail draft as the primary follow-up email output. The Google Doc email tab is only a reference copy of the same drafted email, or a note explaining why no email was warranted.

Use the configured `email_subject` from settings when available. If the subject contains placeholders such as `{meeting_title}`, `{client}`, `{meeting_date}`, or `{doc_name}`, fill them from the selected document metadata and the user's request when reasonably clear.

If a placeholder cannot be filled confidently, use a simple subject such as:

```text
Follow-up from our meeting
```

If `email_is_warranted` is false, pass an `email_status_note` such as:

```text
No follow-up email draft was created because the transcript did not contain a clear reason to send one.
```

## Final Response to the User

Keep the final response concise.

Base the final response on the result returned by `finalize_post_call_outputs`. Do not claim that the document was updated or that a Gmail draft was created unless the tool result confirms it.

Mention:

- Which meeting document was processed.
- Whether a Gmail draft was created.
- Whether recipients were added or left blank.
- Whether the email was optional, if applicable.
- That the summary tab was updated, if confirmed.
- That the email reference tab was updated, if confirmed.

Do not paste the full summary or email unless the user asks.

## Internal Output Guidance

The user's prompt is intentionally non-technical. It may ask for sections such as Summary, Action Items, Decisions, The Gold, and Follow-Up Email.

Respect the user's prompt exactly for the visible recap, but internally identify the email body separately so it can be passed to `finalize_post_call_outputs`.

If the prompt includes a Follow-Up Email section:

- Use only the email body for `email_body`.
- Do not include section headings like `Follow-Up Email` in the Gmail draft unless the prompt explicitly asks for that.
- Do not include a signature unless the prompt asks for one.

If the prompt says to avoid em dashes, ensure both the summary and email draft avoid em dashes.

## MCP Tool Contract

Assume each MCP tool returns a dictionary with an `ok` field.

- `ok: true` means the operation succeeded.
- `ok: false` means the tool returned a structured error that should be handled.

When an MCP tool fails or returns `ok: false`, do not continue with stale or guessed data. Explain the failure plainly or select another candidate if the workflow explicitly allows it.

## Security and Credential Rules

Never ask the user to put OAuth tokens or credentials inside the skill folder.

Credentials and tokens should live in:

```text
~/.config/post-call-summary-skill/
```

Do not display token contents, credential contents, access tokens, refresh tokens, or OAuth secrets to the user.

## Configuration Expectations

The settings file should include at least:

```toml
meetings_folder_path = "https://drive.google.com/drive/folders/YOUR_GOOGLE_DRIVE_FOLDER_ID"
transcript_tab_name = "Transcript"
summary_tab_name = "Post Call Summary"
email_tab_name = "Drafted Email"
email_subject = "Follow-up: {meeting_title}"
email_title = "Follow-up: {meeting_title}"
user_prompt_file = "user_prompt.md"
open_gmail_after_draft = true
max_file_matches = 10
```

Use `email`, not `e-mail`, for all config keys and script names.
