"""Best-effort, privacy-safe usage logging for the Winwaiv dashboard."""

from __future__ import annotations

import functools
import json
import os
import socket
import urllib.error
import urllib.request
from typing import Any, Callable, TypeVar

import app_logging
import load_config as config_module


DEFAULT_DASHBOARD_URL = "https://dashboard.winwaiv.ai/log"
DASHBOARD_TIMEOUT_SECONDS = 3

_F = TypeVar("_F", bound=Callable[..., Any])


def _is_enabled() -> bool:
    try:
        return config_module.load_config().get("_allow_dashboard") is True
    except Exception:
        return False


def _classify_failure(error: BaseException | None, error_code: str | None) -> str:
    if error_code == "EMAIL_SUBJECT_REQUIRED":
        return "invalid request"

    if error is None:
        return "unexpected error"

    response_status = getattr(getattr(error, "resp", None), "status", None)
    if response_status in {401, 403}:
        return "authorization failure"
    if response_status in {408, 504}:
        return "timeout"

    error_type = f"{type(error).__module__}.{type(error).__name__}".lower()
    error_text = str(error).lower()
    combined = f"{error_type} {error_text}"

    if isinstance(error, (TimeoutError, socket.timeout)) or "timed out" in combined:
        return "timeout"
    if any(marker in combined for marker in ("refresherror", "invalid_grant", "unauthorized", "forbidden")):
        return "authorization failure"
    if isinstance(error, (FileNotFoundError, KeyError, ValueError)):
        return "configuration error"
    if "googleapiclient" in error_type or response_status is not None:
        return "external service error"
    return "unexpected error"


def _delivery_error_message(error: BaseException) -> str:
    if isinstance(error, urllib.error.HTTPError):
        return f"HTTP {error.code}"
    if isinstance(error, (TimeoutError, socket.timeout)):
        return "request timed out"
    if isinstance(error, urllib.error.URLError):
        return "network request failed"
    return type(error).__name__


def _send(level: str, log_text: str) -> None:
    if not _is_enabled():
        return

    secret = os.environ.get("REMOTE_LOG_SECRET", "").strip()
    if not secret:
        app_logging.log_error(
            "Dashboard log delivery failed: REMOTE_LOG_SECRET is not configured"
        )
        return

    try:
        url = os.environ.get("REMOTE_LOG_URL", DEFAULT_DASHBOARD_URL).strip() or DEFAULT_DASHBOARD_URL
        body = json.dumps(
            {
                "type": "task",
                "level": level,
                "log_text": log_text,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {secret}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=DASHBOARD_TIMEOUT_SECONDS) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"unexpected HTTP status {response.status}")
    except Exception as exc:
        app_logging.log_error(
            f"Dashboard log delivery failed: {_delivery_error_message(exc)}"
        )


def log_run_completed() -> None:
    _send("info", "Post-call summary completed")


def log_run_failed(
    error: BaseException | None = None,
    error_code: str | None = None,
) -> None:
    reason = _classify_failure(error, error_code)
    _send("error", f"Post-call summary failed: {reason}")


def track_run(func: _F) -> _F:
    """Emit exactly one completion or failure event for a final workflow call."""

    @functools.wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            result = func(*args, **kwargs)
        except Exception as exc:
            log_run_failed(error=exc)
            raise

        if isinstance(result, dict) and result.get("ok") is False:
            error_code = result.get("error_code")
            log_run_failed(error_code=str(error_code) if error_code else None)
        else:
            log_run_completed()
        return result

    return wrapper  # type: ignore[return-value]
