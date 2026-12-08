"""Shared HTTP transport for outbound ingestion.

One process-wide pooled client per provider family, explicit timeouts, bounded
body reads, and sanitized error strings. Adapters classify outcomes themselves;
this module never logs or returns credentials.

The public ``get``/``post`` helpers return a ``requests.Response``-shaped object
so adapters can keep using ``.status_code``/``.json()``/``.iter_content()``.

Tests intercept outbound calls by patching ``src.ingestion.transport.get``.
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any, Dict, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter

logger = logging.getLogger(__name__)

DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_READ_TIMEOUT = 20.0
#: Hard cap on a JSON API body. GDELT/NewsData responses for 250 records are
#: measured in hundreds of kilobytes; 12 MiB is a generous ceiling that still
#: prevents a hostile or broken upstream from exhausting memory.
DEFAULT_MAX_JSON_BYTES = 12 * 1024 * 1024
#: Maximum simultaneous outbound sockets per pool.
DEFAULT_POOL_MAXSIZE = 10

_session: Optional[requests.Session] = None
_session_lock = threading.Lock()
_session_pool_size = DEFAULT_POOL_MAXSIZE


class ResponseTooLarge(Exception):
    """Raised when a provider body exceeds the configured ceiling."""


def get_session() -> requests.Session:
    """Returns the process-wide pooled session, creating it once.

    ``max_retries=0`` on the adapter is deliberate: retry policy belongs to each
    adapter so that every attempt is counted, timed and recorded in telemetry.
    A transport-level retry would be invisible to the orchestrator.
    """
    global _session
    if _session is not None:
        return _session
    with _session_lock:
        if _session is None:
            session = requests.Session()
            adapter = HTTPAdapter(
                pool_connections=_session_pool_size,
                pool_maxsize=_session_pool_size,
                max_retries=0,
                pool_block=False,
            )
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            _session = session
    return _session


def configure_pool(maxsize: int) -> None:
    """Applies a pool size before first use (tests and non-default deployments)."""
    global _session, _session_pool_size
    with _session_lock:
        if _session is not None:
            logger.debug("HTTP pool already initialised; pool size change ignored")
            return
        _session_pool_size = max(int(maxsize), 1)


def reset_session() -> None:
    """Closes and drops the pooled session. Used by tests and shutdown."""
    global _session
    with _session_lock:
        if _session is not None:
            try:
                _session.close()
            except Exception:  # pragma: no cover - defensive close
                pass
        _session = None


def timeout_tuple(
    connect: Optional[float] = None, read: Optional[float] = None
) -> Tuple[float, float]:
    return (
        float(connect if connect is not None else DEFAULT_CONNECT_TIMEOUT),
        float(read if read is not None else DEFAULT_READ_TIMEOUT),
    )


def get(url: str, **kwargs: Any) -> requests.Response:
    """Issues a pooled GET. Callers handle status codes and exceptions."""
    return get_session().get(url, **kwargs)


def post(url: str, **kwargs: Any) -> requests.Response:
    """Issues a pooled POST. Callers handle status codes and exceptions."""
    return get_session().post(url, **kwargs)


def _bounded_body(response: requests.Response, max_bytes: int) -> bytes:
    """Returns the body as bytes, refusing anything over ``max_bytes``.

    Prefers an already-buffered ``.content`` (checking its real length), then
    falls back to streaming ``iter_content`` and, finally, to the parsed JSON
    payload for response objects that expose only ``.json()`` (test doubles).
    """
    declared = header_value(response, "Content-Length")
    if declared and declared.strip().isdigit() and int(declared.strip()) > max_bytes:
        raise ResponseTooLarge(f"Response body exceeded {max_bytes} bytes")

    try:
        content = response.content
    except Exception:
        content = None
    if isinstance(content, (bytes, bytearray)):
        if len(content) > max_bytes:
            raise ResponseTooLarge(f"Response body exceeded {max_bytes} bytes")
        return bytes(content)
    if isinstance(content, str):
        encoded = content.encode("utf-8", errors="replace")
        if len(encoded) > max_bytes:
            raise ResponseTooLarge(f"Response body exceeded {max_bytes} bytes")
        return encoded

    chunks = bytearray()
    try:
        for chunk in response.iter_content(chunk_size=65536):
            if not isinstance(chunk, (bytes, bytearray)) or not chunk:
                continue
            chunks.extend(chunk)
            if len(chunks) > max_bytes:
                raise ResponseTooLarge(f"Response body exceeded {max_bytes} bytes")
    except ResponseTooLarge:
        raise
    except Exception:
        chunks = bytearray()
    if chunks:
        return bytes(chunks)

    # Last resort: a response object that only implements .json().
    try:
        payload = response.json()
    except Exception as exc:
        raise ValueError("Response body was not valid JSON") from exc
    if isinstance(payload, dict):
        return json.dumps(payload).encode("utf-8")
    raise ValueError("Response body was not a JSON object")


def read_bounded_json(
    response: requests.Response,
    max_bytes: int = DEFAULT_MAX_JSON_BYTES,
) -> Dict[str, Any]:
    """Decodes a JSON object body without trusting its declared length.

    Enforces a real byte ceiling. Raises ``ResponseTooLarge`` when the body
    exceeds it, ``ValueError`` when the payload is not a JSON object, and lets
    ``requests`` exceptions propagate for the caller to classify as transport
    failures.
    """
    body = _bounded_body(response, max_bytes)
    if not body:
        # Some providers answer 200 with an empty body for "no results".
        return {}

    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Response body was not valid JSON") from exc

    if not isinstance(payload, dict):
        raise ValueError("Response body was not a JSON object")
    return payload


def content_type_of(response: requests.Response) -> str:
    """Lower-cased media type without parameters."""
    try:
        headers: Any = response.headers or {}
        raw = headers.get("content-type") or ""
    except Exception:  # pragma: no cover - mocks without headers
        return ""
    if not isinstance(raw, str):
        # Test doubles and odd clients can return non-string header values;
        # an untyped body must not be treated as an unparseable one.
        return ""
    return raw.split(";")[0].strip().lower()


def looks_like_json(response: requests.Response) -> bool:
    """True when the declared media type is JSON-ish (or absent)."""
    ctype = content_type_of(response)
    if not ctype:
        return True  # untyped bodies are still parsed and validated
    return "json" in ctype


def looks_like_html(response: requests.Response) -> bool:
    return "html" in content_type_of(response)


def header_value(response: requests.Response, name: str) -> Optional[str]:
    """Case-insensitive header lookup that tolerates plain-dict mocks."""
    try:
        headers: Any = response.headers or {}
    except Exception:  # pragma: no cover
        return None
    try:
        value = headers.get(name)
        if isinstance(value, str):
            return value
    except Exception:  # pragma: no cover
        pass
    lowered = name.lower()
    try:
        for key, value in headers.items():
            if str(key).lower() == lowered:
                return value if isinstance(value, str) else None
    except Exception:  # pragma: no cover
        return None
    return None


def parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Parses a ``Retry-After`` header as delay-seconds.

    Only the delay-seconds form is supported. The HTTP-date form, and any
    malformed value, yield ``None`` so the caller falls back to its own
    conservative cooldown instead of guessing.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except (TypeError, ValueError):
        return None
    if seconds < 0 or seconds != seconds:  # negative or NaN
        return None
    return seconds


def sanitize_url(url: str) -> str:
    """Strips query strings so credentials in URLs never reach logs."""
    base = str(url or "")
    return base.split("?", 1)[0]
