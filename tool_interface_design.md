# Winwaiv Control Panel Tool Interface Contract

This document defines the current contract that an application must satisfy to
be discovered, loaded, displayed, configured, monitored, initialized, started,
stopped, and reset by the Winwaiv Control Panel.

It is intended both as implementation documentation and as a prompt that can be
given to an AI coding agent when adapting an existing application.

## 1. Contract overview

A compatible tool is a directory registered with the control panel. The
directory must contain, at minimum:

```text
tool-root/
├── config.toml
└── tool_interface.py
```

The recommended complete layout is:

```text
tool-root/
├── config.toml                 # Required: editable tool settings
├── tool_interface.py           # Required: discovery metadata and commands
├── main.py                     # Recommended: command-line entry point
├── README.md                   # Optional: displayed in the Instructions tab
├── requirements.txt            # Optional: tool dependencies
├── venv/                       # Optional: tool-specific virtual environment
│   └── ...
└── logs/
    └── logs.txt                # Strongly recommended: tool-owned log displayed read-only by the panel
```

The control panel registry stores the directory, not the tool's metadata or
settings. Metadata comes from `tool_interface.py`; settings come from the tool's
own `config.toml`.

## 2. Registering a tool

The control panel's root `config.toml` uses an array of tables:

```toml
[[tools]]
base_path = "/absolute/path/to/tool-root"
enabled = true
```

Relative paths are also accepted:

```toml
[[tools]]
base_path = "./tools/image-processor"
enabled = true
```

A relative `base_path` is resolved relative to the directory containing the
control panel's registry file—not relative to the user's terminal directory.
Home-directory expansion such as `~/Tools/image-processor` is supported.

Each `[[tools]]` entry currently supports exactly two fields:

| Field | Required | Type | Meaning |
|---|---:|---|---|
| `base_path` | Yes | String | Tool root containing `config.toml` and `tool_interface.py` |
| `enabled` | No | Boolean | Whether the control panel may operate the tool; defaults to `true` |

Extra fields make the registry entry invalid. Tool names, descriptions,
commands, and tool-specific settings must not be placed in the registry.

The **+** button in the interface opens a cross-platform directory navigator.
The selected directory is inspected before it is added. An invalid selection is
rejected and is not written to the registry. A registry entry added manually is
still inspected; if invalid, it appears under **Invalid Entries** with a
diagnostic instead of appearing as a usable tool.

The `enabled` registry flag is distinct from any `enabled` setting inside the
tool's own `config.toml`:

- Registry `enabled = false` disables control-panel operations for the tool.
- A tool-local `enabled` setting belongs to the tool and has whatever meaning
  the tool assigns to it.

## 3. Discovery and validation sequence

For every registry entry, the control panel performs these steps:

1. Confirm `base_path` is a non-empty string.
2. Expand `~`, resolve relative paths, and produce an absolute path.
3. Confirm the path exists.
4. Confirm the path is a directory.
5. Confirm `config.toml` exists directly inside the directory.
6. Parse `config.toml` using Python's TOML parser.
7. Confirm `tool_interface.py` exists directly inside the directory.
8. Import `tool_interface.py` as Python code.
9. Find `get_tool_info` in the imported module.
10. Confirm `get_tool_info` is callable.
11. Call `get_tool_info()`.
12. Confirm the result is a dictionary.
13. Validate all required metadata fields.
14. Validate all declared command fields.
15. Confirm the tool ID does not duplicate another loaded tool ID.

Any failure makes that entry invalid. A failure is isolated to the affected
tool and should not crash discovery of the remaining tools.

Typical diagnostics include:

```text
base_path does not exist
config.toml is missing
config.toml is invalid: ...
tool_interface.py is missing
tool_interface.py failed to import: ...
get_tool_info() is missing or not callable
get_tool_info() failed: ...
get_tool_info() is missing required field: name
duplicate tool id: image-processor
```

## 4. `tool_interface.py`

`tool_interface.py` is imported by the control panel's Python process during
discovery. It must expose:

```python
def get_tool_info() -> dict:
    ...
```

### 4.1 Import-safety requirements

Importing `tool_interface.py` executes its top-level Python code. Therefore:

- Do not start the tool during import.
- Do not open windows, prompt for input, or perform network requests at import.
- Do not mutate data or configuration at import.
- Avoid expensive initialization.
- Keep the module lightweight and deterministic.
- Prefer a self-contained interface module using only the Python standard
  library.
- If it imports sibling modules, those imports run in the control panel's
  Python environment, not automatically in the tool's virtual environment.

The tool directory is temporarily placed on `sys.path` during interface import,
so ordinary imports of sibling Python modules can work. Those modules must still
have all of their import-time dependencies available to the control panel
interpreter. Tool runtime dependencies may instead remain isolated in the
tool's own `venv` or `.venv` because commands use that Python interpreter when
available.

Only trusted tools should be registered. Importing `tool_interface.py` permits
the tool to execute arbitrary Python code with the same permissions as the
control panel.

### 4.2 Required metadata

The recommended minimal interface is:

```python
def get_tool_info() -> dict:
    return {
        "interface_version": "1",
        "id": "image-processor",
        "name": "Image Processor",
        "description": "Processes and optimizes product images.",
        "execution_type": "job",
    }
```

Required or normalized fields are:

| Field | Type | Rules | Current use |
|---|---|---|---|
| `interface_version` | String | Must be non-empty; use `"1"` for new tools | Displayed in the tool heading |
| `id` | String | Unique; lowercase letters, digits, hyphens, and underscores only; first character must be a letter or digit | Stable runtime/process identity |
| `name` | String | Must be non-empty | Tool list and page title |
| `description` | String | Must be non-empty | Tool summary |
| `execution_type` | String | Must be non-empty; currently defaults to `"job"` when omitted | Display badge; reserved for future behavior differences |

Although a missing `execution_type` is currently normalized to `"job"`, new
tools should declare it explicitly. Common values are:

```python
"execution_type": "job"
```

or:

```python
"execution_type": "service"
```

At present, `execution_type` is descriptive. It does not change process
management semantics.

`interface_version` is currently validated as a non-empty string. The loader
does not yet negotiate or reject unknown string versions. New tools should use
`"1"` so future version negotiation can be introduced cleanly. Numeric values
such as `1` are invalid; quote the value.

Valid IDs include:

```text
image-processor
post_call_summary
renderer2
```

Invalid IDs include uppercase letters, spaces, punctuation, or a leading
hyphen:

```text
Image Processor
image.processor
-renderer
```

IDs must be unique across the entire control panel registry. Two paths that
return the same ID cannot both load as compatible tools.

## 5. Declaring commands

The interface may declare five commands:

```python
def get_tool_info() -> dict:
    return {
        "interface_version": "1",
        "id": "image-processor",
        "name": "Image Processor",
        "description": "Processes and optimizes product images.",
        "execution_type": "job",
        "run_command": ["{python}", "main.py", "run"],
        "status_command": ["{python}", "main.py", "status"],
        "initialize_command": ["{python}", "main.py", "initialize"],
        "stop_command": ["{python}", "main.py", "stop"],
        "reset_command": ["{python}", "main.py", "reset"],
    }
```

Each command is optional, but when present it must be a non-empty list of
strings. A command must not be a single shell string:

```python
# Correct
"run_command": ["{python}", "main.py", "run"]

# Incorrect
"run_command": "python main.py run"
```

Each list item is one process argument. Commands are executed directly without
a shell. Do not include shell quoting, pipes, redirects, `&&`, environment
assignments, or command substitutions. Direct execution is safer and preserves
paths containing spaces.

All commands run with the tool root as their working directory:

```text
cwd = base_path
```

This permits tool code to resolve conventional relative paths such as
`config.toml`, `logs/logs.txt`, and `./output` relative to the tool root.

### 5.1 Supported placeholders

Two placeholders are currently expanded:

| Placeholder | Replacement |
|---|---|
| `{python}` | Tool-local Python interpreter; source-mode development may fall back to the control panel interpreter |
| `{base_path}` | Absolute path of the tool root |

Placeholders are replaced only when the entire argument equals the placeholder.
They are not interpolated inside a larger string.

```python
# Expanded
["{python}", "main.py", "--root", "{base_path}"]

# Not expanded; avoid this form
["--root={base_path}"]
```

For `{python}`, the control panel checks these locations in order and uses the
first interpreter that exists:

```text
venv/Scripts/python.exe       # Windows
.venv/Scripts/python.exe      # Windows
venv/bin/python               # macOS/Linux
.venv/bin/python              # macOS/Linux
```

If none exists while running from source, the control panel uses its own Python
interpreter. A packaged control panel cannot do that because its executable is
the application bundle, not a general-purpose Python interpreter. Packaged
tools that use `{python}` must therefore include `venv` or `.venv`; otherwise
their command fails safely and health becomes a blocking error.

For cross-platform tools, prefer `{python}` instead of hardcoding `python`,
`python3`, a virtual-environment path, or an OS-specific absolute path.

## 6. Run command contract

`run_command` enables the **Start** button.

When Start is selected, the control panel:

1. Refuses to start a disabled tool.
2. Refuses to start a tool with no `run_command`.
3. Refuses to start a second tracked instance of the same tool ID.
4. Starts the process with the tool root as its working directory.
5. Tracks the child process by tool ID.

The control panel does not capture or redirect the run command's stdout or
stderr. It does not create, open for writing, append, truncate, rotate, or
otherwise modify the tool's log file. Tools are strongly encouraged to
implement logging at `logs/logs.txt`; the tool itself must configure and own
that behavior.

The run command itself has no 15-second timeout. It may represent either:

- A one-shot job that exits when complete; or
- A long-running service that remains active until stopped.

The process should return exit code `0` on success and a non-zero exit code on
failure. JSON output is not required for `run_command`. Anything written to
stdout or stderr is the tool process's responsibility and is not used as the
control panel log.

A long-running process should respond cleanly to normal termination signals.
On Windows, ensure the program handles ordinary process termination as well as
its design reasonably allows.

Example command dispatcher:

```python
from __future__ import annotations

import sys


def run() -> int:
    print("Image Processor started", flush=True)
    # Perform a job or enter a service loop.
    return 0


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "run"
    if action == "run":
        raise SystemExit(run())
```

## 7. Status command contract

`status_command` enables health checks and the **Refresh status** control. Its
output format is always JSON; a `--json` argument is unnecessary and has no
special meaning to the control panel. The command itself identifies this as a
machine-readable status operation.

The control panel also checks status after discovery/reload and after start,
initialize, stop, or reset operations.

Unlike `run_command`, a status command is synchronous and has a 15-second
timeout. It must:

1. Complete within 15 seconds.
2. Exit with code `0` when status was obtained successfully.
3. Write exactly one valid JSON object to stdout.
4. Avoid progress messages, banners, logging, or other text on stdout.
5. Use stderr and a non-zero exit code for command-level failures.

The JSON object must contain a non-empty string `status`:

```json
{
  "status": "ok"
}
```

The recommended complete response is:

```json
{
  "status": "ok",
  "summary": "Image Processor is ready",
  "checks": [
    {
      "name": "Configuration",
      "status": "ok",
      "message": "config.toml loaded successfully"
    },
    {
      "name": "Input directory",
      "status": "ok",
      "message": "3 files are waiting"
    }
  ]
}
```

Status response fields are:

| Field | Required | Type | Behavior |
|---|---:|---|---|
| `status` | Yes | String | One of `"ok"`, `"warning"`, or `"error"` (case-insensitive) |
| `summary` | No | Any, preferably String | Converted to text and shown beneath the overall status |
| `checks` | No | List of dictionaries | Invalid entries are ignored; a non-list becomes an empty list |

Each health-check dictionary should contain:

| Field | Required | Type | Behavior |
|---|---:|---|---|
| `name` | Recommended | Any | Converted to text; defaults to `"Unnamed check"` |
| `status` | Recommended | Any | `"ok"`, `"warning"`, or `"error"`; unsupported values are treated as errors |
| `message` | Optional | Any | Converted to text and displayed as detail |

The three status values have defined UI and execution semantics:

| Status | Display | Start behavior | Meaning |
|---|---|---|---|
| `ok` | Green | Enabled | Ready to run |
| `warning` | Yellow | Enabled | Runnable, but attention or first-run work may be needed |
| `error` | Red | Disabled | A blocking problem prevents a safe start |

Do not use values such as `stopped`, `starting`, or `unknown` as the top-level
status. A stopped but startable tool should normally report `ok`, or `warning`
when the stopped condition deserves attention. The `status` field is a
readiness result, not merely a process-state label.

A missing prerequisite that the ordinary run command can create—for example a
Google token obtained through first-run OAuth—should be a `warning`. If the
prerequisite must be created by `initialize_command` before the tool can run,
it should be an `error`; the control panel disables Start but leaves Initialize
available.

The overall status must reflect the most severe individual check. The control
panel enforces this convention: a warning check promotes an overall `ok` to
`warning`, and an error check promotes either `ok` or `warning` to `error`.

If the command exits non-zero, the control panel produces an error status using
stderr, stdout, or the exit code. If stdout is not a JSON object, it produces:

```text
Status command did not return a JSON object
```

If the JSON lacks a non-empty string `status`, it produces:

```text
Status result is missing a string 'status' field
```

If the status value is not `ok`, `warning`, or `error`, the control panel
converts it to a blocking error and explains the unsupported value.

Python implementation example:

```python
import json


def status() -> int:
    result = {
        "status": "ok",
        "summary": "Image Processor is ready",
        "checks": [
            {
                "name": "Configuration",
                "status": "ok",
                "message": "Configuration loaded",
            }
        ],
    }
    print(json.dumps(result))
    return 0
```

Do not use `print` for diagnostic logging before or after the JSON. Send such
diagnostics to stderr or the conventional log file instead.

## 8. Initialize command contract

`initialize_command` is optional. When declared for an enabled tool, it enables
the **Initialize** button. It is intended for explicit preparation that may
resolve a blocking health error, such as:

- Completing Google OAuth and storing a token.
- Creating required directories or initial configuration.
- Downloading required models or support files.
- Preparing a database or applying a required migration.

Initialization runs directly from the tool root, without a shell. It may take
up to five minutes so interactive browser-based authorization can complete. It
should exit `0` on success and non-zero on failure. Plain-text stdout may
contain a short success message; failures should be explained on stderr. JSON
is not required.

After initialization finishes, the control panel automatically reruns the
status command. A successful initializer should therefore leave the tool able
to report `ok` or `warning`. Initialization should be idempotent where
practical. If repeating it could replace credentials, erase data, or otherwise
be destructive, the tool's README must say so clearly.

Initialize is disabled while a process started by the control panel is still
running. A tool that does not need a separate preparation step should omit
`initialize_command`; its ordinary Start command may perform first-run work and
its status should report a non-blocking `warning` until that work is complete.

## 9. Stop command contract

`stop_command` is optional. It is the tool's explicit declaration that the tool
can be stopped from the control panel. When it is absent, the Stop button is
gray and disabled, even when the control panel started and is tracking the
tool's process.

When a stop command is declared, the control panel runs it synchronously with a
15-second timeout. The command should return exit code `0` when the stop request
succeeds. Plain-text stdout may contain a short result message. JSON is not
required.

The control panel runs only the declared command. It does not subsequently send
terminate or kill signals to a process it is tracking, and it does not provide
an implicit process-termination fallback when the command is absent, fails, or
times out. The tool owns its shutdown semantics, including graceful cleanup and
the decision about whether it is stoppable at all.

After the command completes, the control panel refreshes status. A non-zero exit
or timeout is reported as a stop failure without attempting a different
shutdown mechanism.

The stop command should be idempotent where practical: requesting a stop when
already stopped should preferably exit successfully with a clear message.

## 10. Reset command contract

`reset_command` is optional. When declared for an enabled tool, it enables the
Reset button.

The reset command:

- Runs synchronously from the tool root.
- Has a 15-second timeout.
- Should exit `0` on success and non-zero on failure.
- May return a short plain-text message on stdout.
- May explain failures on stderr.
- Does not need to return JSON.

Reset semantics are tool-specific. Examples include clearing a failed job,
rebuilding transient state, clearing a queue, restoring runtime state, or
deleting a stored credential/token file (e.g. `token.json`) so the tool
re-authenticates on next run. It should not silently delete user data unless
the tool's own documentation makes that behavior explicit.

## 11. Logs contract

Logging is owned exclusively by the tool. The control panel is a read-only log
viewer and never writes to a tool's log location.

Every tool that implements this interface should own its own log files,
implement useful operational logging, and create and maintain this exact
conventional current-log location:

```text
tool-root/logs/logs.txt
```

The filename is `logs.txt`, not `log.txt` or `logfile.txt`. A tool should create
both `logs/` and `logs.txt` during initialization or on first run, even if the
file is initially empty, so operators can consistently use the Logs tab. If a
tool needs additional log files, those are also owned by the tool, not the
control panel.

The path remains optional for interface compatibility: its absence does not
make a tool invalid, but it means the Logs tab is unavailable and is discouraged
for production tools.

The control panel:

- Checks whether `logs/logs.txt` exists when the tool page is constructed.
- Enables the Logs tab when the file exists.
- Opens the file only for reading when displaying or refreshing the log view.
- Reads only the newest 200,000 bytes for display.
- Adds an “earlier log content omitted” notice when truncation occurs.
- Decodes text as UTF-8 and replaces invalid bytes rather than crashing.

The control panel never creates `logs/`, never creates `logs.txt`, never writes
a start marker, never redirects tool output, and never appends, truncates,
rotates, deletes, or otherwise modifies the file. It also does not configure
the tool's logging library.

The tool is responsible for creating the directory and file, choosing when and
what to log, handling concurrent access, and applying any rotation or retention
policy. UTF-8 text, append-style logging, timestamps, and levels are strongly
recommended:

```text
2026-08-02T14:35:10Z INFO Processing receipt-1042.pdf
2026-08-02T14:35:11Z WARNING OCR confidence below threshold
```

If a tool rotates logs, preserve `logs/logs.txt` as the current log so the
control panel's Logs tab remains useful.

Tools should also expose a top-level `log_level` property in `config.toml`.
Its default value should be `"info"`:

```toml
log_level = "info"
```

The tool owns the meaning and enforcement of this setting. It should treat a
missing or blank `log_level` as `"info"` for backward compatibility. The
control panel only displays and saves the property like any other supported
configuration value; it does not configure logging itself.

## 12. Tool `config.toml`

Every tool requires a valid `config.toml` directly in its root. This file drives
the Config tab. The control panel reads it when the tool page is constructed and
generates controls from its values.

Example:

```toml
input_path = "./incoming"
output_path = "./processed"
model = "example-model"
timeout_seconds = 180
log_level = "info"

[processing]
enabled = true
max_workers = 4
quality = 88

[logging]
preserve_history = true
```

Currently supported value types are:

| TOML value | Control |
|---|---|
| Boolean | On/off switch |
| Integer | Integer number field |
| Float | Number field |
| String | Text field |
| Scalar list | Comma-separated text field |
| String key ending in `_path` | Text field plus cross-platform folder navigator |
| String key ending in `_file` | Text field plus cross-platform file navigator (browses into folders and selects individual files) |
| String key ending in `_url` | Text field plus an Open button for valid HTTP(S) URLs |

Top-level scalar settings and one level of TOML tables are rendered. Keep tool
configuration intentionally simple. Avoid deeply nested tables, arrays of
tables, inline tables, dates, times, and custom data structures unless the
control panel is extended to support them.

Two naming conventions affect how settings are shown:

- Any key that starts with `_` is treated as private metadata. It is preserved
  in `config.toml`, but it is not exposed in the Config tab.
- If a setting is followed immediately by a sibling key named `{setting}_tt`,
  the `{setting}_tt` value is used as that control's tooltip. Tooltip keys are
  metadata only and are not shown as editable settings.

List controls are currently parsed from comma-separated text and saved as a
list of strings. Do not use numeric, Boolean, nested, or mixed-type lists when
the configuration will be edited through the control panel.

Path fields should use names ending in `_path`:

```toml
input_path = "./incoming"
output_path = "./processed"
```

Fields that must point at a single file, rather than a folder, should instead
use names ending in `_file`:

```toml
classifier_prompt_file = "./prompts/classifier.txt"
output_schema_file = "./schemas/receipt_result.schema.json"
```

Both naming conventions automatically give the setting a Browse button backed
by the same navigator. The navigator browses the filesystem of the machine
running the control panel and supports Home and Project shortcuts, POSIX
filesystem roots, Windows drive discovery, and directly typed Windows UNC
paths. For `_path` fields, the navigator selects the currently browsed folder.
For `_file` fields, the navigator also lists files in the current folder, and
selecting one chooses that file.

Web addresses should use names ending in `_url`:

```toml
service_url = "https://example.com/status"
```

The Config tab displays the editable value with an **Open** button that opens a
valid absolute HTTP or HTTPS URL in a new browser tab. The button updates as the
field is edited and is disabled when the value is blank, relative, malformed,
or uses another URL scheme.

Relative paths in tool configuration should normally be interpreted by the
tool relative to its own root. The picker itself begins from the nearest
existing directory relative to the tool root. A path chosen with the navigator
is stored as an absolute path.

Saving is atomic: the control panel writes a temporary file in the same
directory and replaces `config.toml`. However, the current serializer rebuilds
the TOML document. Comments and original formatting are not preserved after a
save. Tools must not rely on comments as machine-readable data.
Private `_` keys and `*_tt` tooltip keys are preserved across saves.

The tool should reload configuration at an appropriate boundary. The control
panel does not currently send an automatic “configuration changed” signal.
Depending on the tool, new settings may take effect on the next job, next status
request, reset, or process restart.

## 13. Optional `README.md`

If this file exists:

```text
tool-root/README.md
```

the Instructions tab is enabled and renders it as Markdown. If it is absent,
the tab is disabled. A useful README should include:

- What the tool does.
- Required dependencies or external services.
- Configuration guidance.
- Initialize, start, stop, and reset behavior.
- Input/output locations.
- Troubleshooting information.
- Any destructive behavior or data-retention rules.

## 14. Enablement and UI behavior

The registry's `enabled` flag controls whether the control panel can operate a
tool:

- Disabled tools remain visible but are visually muted.
- Disabled tools are not included in health checks.
- Start, Initialize, Stop, Reset, and Refresh Status are disabled.
- The tool remains discoverable and its settings remain viewable.
- Re-enabling the tool triggers registry reload and health checking.

Command availability is also determined by metadata and runtime state:

| Control | Enabled when |
|---|---|
| Start | Tool enabled, `run_command` declared, no tracked instance running, and either no status command exists or its completed health is `ok`/`warning` |
| Initialize | Tool enabled, `initialize_command` declared, and no tracked instance running |
| Stop | Tool enabled and `stop_command` declared; process tracking alone never enables it |
| Reset | Tool enabled and `reset_command` declared |
| Refresh status | Tool enabled; without a status command it reports tracker-only state |
| Logs tab | `logs/logs.txt` exists |
| Instructions tab | `README.md` exists |

## 15. Complete reference implementation

### `tool_interface.py`

```python
from __future__ import annotations


def get_tool_info() -> dict:
    return {
        "interface_version": "1",
        "id": "example-tool",
        "name": "Example Tool",
        "description": "Demonstrates the Winwaiv tool contract.",
        "execution_type": "job",
        "run_command": ["{python}", "main.py", "run"],
        "status_command": ["{python}", "main.py", "status"],
        "initialize_command": ["{python}", "main.py", "initialize"],
        "stop_command": ["{python}", "main.py", "stop"],
        "reset_command": ["{python}", "main.py", "reset"],
    }
```

### `config.toml`

```toml
input_path = "./input"
output_path = "./output"
log_level = "info"

[processing]
enabled = true
max_workers = 2
```

### `main.py`

```python
from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).parent
STOP_FILE = ROOT / ".stop-requested"
INITIALIZED_FILE = ROOT / ".initialized"
LOG_PATH = ROOT / "logs" / "logs.txt"


def write_log(message: str) -> None:
    """Tool-owned logging; the control panel never calls or configures this."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(message + "\n")


def run() -> int:
    STOP_FILE.unlink(missing_ok=True)
    write_log("INFO Example Tool started")
    print("Example Tool started", flush=True)
    # Replace this example with the actual job or service loop.
    return 0


def status() -> int:
    config_exists = (ROOT / "config.toml").is_file()
    initialized = INITIALIZED_FILE.is_file()
    ready = config_exists and initialized
    result = {
        "status": "ok" if ready else "error",
        "summary": "Ready" if ready else "Initialization is required",
        "checks": [
            {
                "name": "Configuration",
                "status": "ok" if config_exists else "error",
                "message": "config.toml found" if config_exists else "config.toml missing",
            },
            {
                "name": "Initialization",
                "status": "ok" if initialized else "error",
                "message": "Initialized" if initialized else "Select Initialize before Start",
            },
        ],
    }
    print(json.dumps(result))
    return 0


def initialize() -> int:
    INITIALIZED_FILE.write_text("initialized\n", encoding="utf-8")
    print("Initialization completed")
    return 0


def stop() -> int:
    STOP_FILE.write_text("stop", encoding="utf-8")
    print("Stop requested")
    return 0


def reset() -> int:
    STOP_FILE.unlink(missing_ok=True)
    print("Transient state reset")
    return 0


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "run"
    actions = {
        "run": run,
        "status": status,
        "initialize": initialize,
        "stop": stop,
        "reset": reset,
    }
    handler = actions.get(action)
    if handler is None:
        print(f"Unknown action: {action}", file=sys.stderr)
        return 2
    return handler()


if __name__ == "__main__":
    raise SystemExit(main())
```

### `README.md`

```markdown
# Example Tool

Example Tool demonstrates the Winwaiv Control Panel interface.

## Configuration

Configure `input_path` and `output_path` in the Config tab.

## Operation

Use Initialize once to prepare the tool. Then use Start to run it, Refresh
Status to inspect health, and Logs to review runtime output.
```

## 16. Compatibility checklist

Use this checklist before registering a tool:

### Directory and files

- [ ] The selected `base_path` exists and is a directory.
- [ ] `config.toml` exists directly under `base_path` and parses as TOML.
- [ ] `tool_interface.py` exists directly under `base_path` and imports cleanly.
- [ ] `tool_interface.py` performs no side effects at import time.
- [ ] `README.md` exists if an Instructions tab is desired.
- [ ] The tool itself creates and owns `logs/logs.txt`.

### Metadata

- [ ] `get_tool_info()` exists and is callable.
- [ ] It returns a dictionary.
- [ ] `interface_version` is a non-empty string, preferably `"1"`.
- [ ] `id` is unique and matches `^[a-z0-9][a-z0-9_-]*$`.
- [ ] `name` is a non-empty display name.
- [ ] `description` is a non-empty short description.
- [ ] `execution_type` is a non-empty string such as `"job"` or `"service"`.

### Commands

- [ ] Every declared command is a non-empty list of strings.
- [ ] Commands do not rely on shell syntax.
- [ ] Python commands use `{python}`.
- [ ] Paths that need the tool root use a separate `{base_path}` argument.
- [ ] Command paths are valid when the working directory is the tool root.
- [ ] The tool configures its own logging; it does not expect the control panel to capture output.
- [ ] The tool itself creates and writes `logs/logs.txt`.
- [ ] Status completes within 15 seconds.
- [ ] Status exits zero and prints exactly one JSON object to stdout.
- [ ] Status JSON includes a non-empty string `status`.
- [ ] Status uses only `"ok"`, `"warning"`, or `"error"`.
- [ ] Warnings are non-blocking; errors mean Start must be disabled.
- [ ] `initialize_command` is declared when a separate preparation step is required.
- [ ] Initialize exits zero on success, finishes within five minutes, and is reasonably idempotent.
- [ ] Stop is declared only when the tool owns a safe shutdown implementation.
- [ ] Stop and reset exit zero on success and are reasonably idempotent.

### Configuration

- [ ] Settings use supported scalar types or scalar lists.
- [ ] Configuration is top-level or uses only one level of tables.
- [ ] Folder settings end in `_path` and single-file settings end in `_file`
      to receive Browse controls.
- [ ] Web-address settings end in `_url` to receive a validated Open control.
- [ ] Private metadata keys begin with `_` and tooltip metadata uses
      `{setting}_tt` immediately after the associated setting.
- [ ] The tool reads relative paths from its own root.
- [ ] The tool can tolerate comments/formatting being rewritten when saved.
- [ ] The tool has a documented strategy for applying changed settings.
- [ ] The top-level `log_level` setting exists and defaults to `"info"`.

### Platform and security

- [ ] The tool works with direct process execution rather than shell parsing.
- [ ] The command definition works with paths containing spaces.
- [ ] OS-specific behavior is handled inside tool code when necessary.
- [ ] A Windows virtual environment uses `venv/Scripts/python.exe` or `.venv/Scripts/python.exe`.
- [ ] A macOS/Linux virtual environment uses `venv/bin/python` or `.venv/bin/python`.
- [ ] The tool and its interface code are trusted by the machine owner.

## 17. Prompt for adapting another tool

The following can be used as a starting prompt for an AI coding agent:

> Adapt this application to the Winwaiv Control Panel Tool Interface Contract.
> Add a lightweight, import-safe `tool_interface.py` at the project root with a
> callable `get_tool_info()` returning string `interface_version`, unique
> lowercase `id`, non-empty `name`, `description`, explicit `execution_type`,
> and appropriate command arrays. Ensure a valid root-level `config.toml`
> exists and uses only supported scalar values, scalar lists, and one-level
> tables; name folder fields with the `_path` suffix, single-file fields with
> the `_file` suffix, and HTTP(S) web-address fields with the `_url` suffix.
> Implement command-line
> actions for run, status, initialize, stop, and reset where appropriate. A
> status command always returns JSON; do not add a `--json` flag merely to
> select its output format. Status must finish
> within 15 seconds, exit zero, and print only one JSON object with `status`,
> `summary`, and optional `checks`; use only `"ok"`, `"warning"`, or `"error"`.
> Warnings are non-blocking and errors prevent Start. Declare an optional
> `initialize_command` for separate first-run preparation such as OAuth; make
> it reasonably idempotent and ensure status is refreshed afterward. Make the
> tool itself create, write, rotate, and retain
> `logs/logs.txt`; the control panel only reads that file and never captures or
> redirects tool output. Add a top-level `log_level = "info"` setting to
> `config.toml`, treat `"info"` as the default, and have the tool enforce the
> setting. Add a root `README.md` for the
> Instructions tab. Use `{python}` and `{base_path}` as separate command tokens,
> avoid shell syntax, work from the project root, and support paths containing
> spaces and Windows/macOS/Linux execution. Do not start services, perform
> network operations, or mutate state when `tool_interface.py` is imported.
