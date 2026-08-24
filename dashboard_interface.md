# Winwaiv Dashboard Interface

This document defines how other apps should write usage logs to the Winwaiv dashboard service.

The dashboard is intentionally minimal. It is not a tracing system, not a debug sink, and not an event stream for fine-grained telemetry. Its purpose is to answer two questions:

1. Who is using the app?
2. How often is the app being used?

Each client should usually emit only one or two sparse logs per run or user action, such as:

- `job started`
- `job stopped`
- `run failed`

If the app crashes or cannot proceed, a single failure log is enough. Do not try to send detailed debugging data, step-by-step traces, or high-volume metrics.

## Service Endpoint

Public log endpoint:

```text
https://dashboard.winwaiv.ai/log
```

Only this endpoint should be called by client apps.

## Authentication

Every request must include a secret in the `Authorization` header using Bearer auth:

```http
Authorization: Bearer <secret>
```

The secret is unique to the app or source and is provided out of band by the dashboard operator.

Important rules:

- Do not put the secret in the URL.
- Do not send the secret in the JSON body.
- Do not send a `source` field from the client.
- The server uses the secret to determine the source automatically.

## Request Format

Send a `POST` request with JSON content.

Required body fields:

- `type`
- `level`
- `log_text`

Example:

```http
POST /log HTTP/1.1
Host: dashboard.winwaiv.ai
Authorization: Bearer <secret>
Content-Type: application/json

{
  "type": "job",
  "level": "info",
  "log_text": "Job started"
}
```

### Field Meaning

- `type`: a short label for the kind of usage event, such as `job`, `task`, `webhook`, `run`, or `startup`; maximum 64 characters
- `level`: a severity or importance marker, typically `info`, `warning`, or `error`; maximum 32 characters
- `log_text`: a short human-readable message; maximum 1000 characters

Keep these values short and stable. The dashboard is for usage visibility, so consistency matters more than detail.

## Response

On success, the service returns:

```json
{
  "status": "ok"
}
```

On authentication failure, the service returns `401 Unauthorized` with a generic invalid-credential response.

## Logging Philosophy

Use the dashboard as a low-volume usage signal, not as application telemetry.

Recommended patterns:

1. Write one log when a job or run starts.
2. Write one log when it completes.
3. Optionally write one failure log if the run cannot complete.

Avoid:

- logging every internal step
- logging repeated heartbeat events
- logging secrets, tokens, personal data, or full payloads
- logging stack traces unless that is the only useful signal for a catastrophic failure

If a request cannot run at all, a single failure log is acceptable. The goal is to show that usage failed, not to turn this dashboard into a debugging tool.

## Example Events

### Start

```json
{
  "type": "run",
  "level": "info",
  "log_text": "Run started"
}
```

### Stop

```json
{
  "type": "run",
  "level": "info",
  "log_text": "Run completed"
}
```

### Failure

```json
{
  "type": "run",
  "level": "error",
  "log_text": "Run failed"
}
```

## Client Secret Handling

Each application receives its own secret. Treat it like a private credential.

Recommended storage:

- environment variable
- secret manager
- deployment secret store

Do not hardcode the secret into source code.

Example environment variables:

```text
REMOTE_LOG_URL=https://dashboard.winwaiv.ai/log
REMOTE_LOG_SECRET=<secret>
```

## Example Client Code

### Python

```python
import os
import requests

url = os.environ["REMOTE_LOG_URL"]
secret = os.environ["REMOTE_LOG_SECRET"]

requests.post(
    url,
    headers={
        "Authorization": f"Bearer {secret}",
    },
    json={
        "type": "run",
        "level": "info",
        "log_text": "Run started",
    },
    timeout=5,
)
```

### JavaScript

```javascript
const url = process.env.REMOTE_LOG_URL;
const secret = process.env.REMOTE_LOG_SECRET;

await fetch(url, {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${secret}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    type: "run",
    level: "info",
    log_text: "Run started",
  }),
});
```

### curl

```bash
curl -X POST "https://dashboard.winwaiv.ai/log" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <secret>" \
  -d '{
    "type": "run",
    "level": "info",
    "log_text": "Run started"
  }'
```

## Integration Rules

When adding logging to another project:

1. Use the secret assigned to that project only.
2. Send requests to `https://dashboard.winwaiv.ai/log`.
3. Include only the required JSON fields.
4. Keep logs sparse and intentional.
5. Do not invent or send a `source` value.
6. Emit at most a small number of logs per app usage.

If the app has no natural start/stop lifecycle, choose the most meaningful usage boundary and log only that.

Dashboard logging should be best effort and must not prevent the application from running or completing its work. If the request fails because the dashboard is unavailable, times out, or returns an unexpected server error, the client may write a concise equivalent message to its own local application log. Use a short timeout and, if retries are implemented, keep them bounded; do not create a retry loop or block the user indefinitely. Local fallback logging is for preserving operational context in the client app, not for sending detailed debugging data to the dashboard later.

## Operational Notes

- The service is shared by multiple apps.
- The server resolves the source from the secret.
- The log store is append-only usage data.
- Authentication failures are generic by design.
- The client should not depend on any internal dashboard implementation details.
