"""Security hardening, defensive engineering, SSRF and resilience test suite for NewsLens India.

Validates:
1. Outbound SSRF controls: URL scheme enforcement, userinfo rejection, IP classification
   (private, loopback, link-local, cloud metadata), and DNS pre-resolution.
2. Safe redirect re-validation: intermediate hops to internal networks are rejected.
3. XML entity expansion / XXE defenses with defusedxml.
4. Bounded response streaming and memory exhaustion protection.
5. Administrative authorization fail-closed enforcement and rate limiting.
6. Secret redaction and text log sanitization.
7. HTTP security headers on API responses.
"""

from __future__ import annotations

import ipaddress
import secrets
import socket
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.main import (
    app,
    enforce_rate_limit,
    reset_rate_limits,
    verify_admin_access,
    verify_ingestion_access,
)
from src.config import redact_secret, sanitize_text, settings
from src.ingestion.rss import RssIngestionService, _is_safe_redirect
from src.ingestion.ssrf import (
    is_ip_disallowed,
    is_safe_url,
    resolve_host_ips,
    validate_outbound_url,
)
from src.ingestion.transport import ResponseTooLarge, read_bounded_json

# ---------------------------------------------------------------------------
# 1. SSRF & Outbound Network Validation
# ---------------------------------------------------------------------------


def test_ssrf_valid_public_urls_pass():
    """Valid public HTTPS and HTTP URLs are accepted."""
    assert is_safe_url("https://thehindu.com/news/national") is True
    assert is_safe_url("https://timesofindia.indiatimes.com/rssfeedstopstories.cms") is True
    assert is_safe_url("http://indianexpress.com/feed") is True


@pytest.mark.parametrize(
    "url,reason_fragment",
    [
        ("file:///etc/passwd", "Disallowed URL scheme"),
        ("gopher://127.0.0.1:70/", "Disallowed URL scheme"),
        ("ftp://example.com/file", "Disallowed URL scheme"),
        ("dict://127.0.0.1:2628/", "Disallowed URL scheme"),
        ("data:text/html,payload", "Disallowed URL scheme"),
        ("javascript:alert(1)", "Disallowed URL scheme"),
        ("http://", "Missing hostname"),
        ("", "Empty URL"),
    ],
)
def test_ssrf_rejects_disallowed_schemes_and_empty(url: str, reason_fragment: str):
    valid, reason = validate_outbound_url(url, resolve_dns=False)
    assert valid is False
    assert reason_fragment.lower() in (reason or "").lower()


@pytest.mark.parametrize(
    "url",
    [
        "http://admin:secret@public.com/feed",
        "http://user@example.com/",
        "http://127.0.0.1@public.example/feed",
        "https://guest:pass@thehindu.com/",
    ],
)
def test_ssrf_rejects_embedded_userinfo_credentials(url: str):
    """Userinfo embedded in authority must be refused unconditionally."""
    valid, reason = validate_outbound_url(url, resolve_dns=False)
    assert valid is False
    assert "userinfo" in (reason or "").lower() or "credentials" in (reason or "").lower()


@pytest.mark.parametrize(
    "ip_str",
    [
        # IPv4 Loopback
        "127.0.0.1",
        "127.0.0.2",
        "127.255.255.254",
        # IPv4 RFC 1918 Private
        "10.0.0.1",
        "10.254.1.2",
        "172.16.0.1",
        "172.31.255.254",
        "192.168.0.1",
        "192.168.100.50",
        # Link-local & Cloud Metadata
        "169.254.169.254",
        "169.254.0.1",
        # CGNAT & Unspecified
        "100.64.0.1",
        "0.0.0.0",
        # IPv6
        "::1",
        "::",
        "fc00::1",
        "fd00::1234",
        "fe80::1",
    ],
)
def test_ssrf_blocks_private_and_local_ip_literals(ip_str: str):
    """Direct IP literal targets in private, loopback, or metadata ranges are rejected."""
    addr = ipaddress.ip_address(ip_str)
    assert is_ip_disallowed(addr) is True

    # Test as URL target
    url = f"http://[{ip_str}]/feed" if ":" in ip_str else f"http://{ip_str}/feed"
    valid, reason = validate_outbound_url(url, resolve_dns=False)
    assert valid is False
    assert "disallowed" in (reason or "").lower() or "blocked" in (reason or "").lower()


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "localhost.localdomain",
        "0.0.0.0",
        "metadata.google.internal",
        "instance-data",
        "app.localhost",
    ],
)
def test_ssrf_blocks_local_hostnames(host: str):
    url = f"http://{host}/feed"
    valid, reason = validate_outbound_url(url, resolve_dns=False)
    assert valid is False
    assert "blocked" in (reason or "").lower() or "disallowed" in (reason or "").lower()


def test_ssrf_dns_resolution_blocks_intranet_binding():
    """If a domain resolves via DNS to a private or loopback IP, it must be rejected."""
    fake_dns = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80)),
    ]
    with patch("socket.getaddrinfo", return_value=fake_dns):
        ips = resolve_host_ips("malicious-rebinding.internal")
        assert any(ip.is_loopback for ip in ips)

        valid, reason = validate_outbound_url(
            "http://malicious-rebinding.internal/feed", resolve_dns=True
        )
        assert valid is False
        assert "resolved ip" in (reason or "").lower()


def test_rss_safe_redirect_helper():
    """Backward compatibility helper _is_safe_redirect verifies URLs."""
    assert _is_safe_redirect("https://thehindu.com/rss") is True
    assert _is_safe_redirect("http://127.0.0.1/admin") is False
    assert _is_safe_redirect("http://169.254.169.254/latest/meta-data") is False
    assert _is_safe_redirect("file:///etc/hosts") is False


# ---------------------------------------------------------------------------
# 2. XML Entity Expansion & XXE Defenses
# ---------------------------------------------------------------------------


def test_rss_xml_xxe_payload_is_blocked():
    """RSS service blocks XML documents containing dangerous entity declarations."""
    service = RssIngestionService()
    xxe_xml = (
        b'<?xml version="1.0"?>'
        b'<!DOCTYPE root [<!ENTITY % remote SYSTEM "http://169.254.169.254/xxe">%remote;]>'
        b"<rss><channel><title>Exploit</title></channel></rss>"
    )

    mock_resp = MagicMock()
    mock_resp.url = "https://example.com/rss.xml"
    mock_resp.status_code = 200
    mock_resp.headers = {"content-type": "application/xml"}
    mock_resp.iter_content.return_value = [xxe_xml]
    mock_resp.content = xxe_xml
    mock_resp.history = []

    with patch("src.ingestion.transport.get_session") as mock_session_factory:
        mock_session_factory.return_value.get.return_value.__enter__.return_value = mock_resp
        res = service.fetch_feed_result("XXE Feed", "https://example.com/rss.xml")

    assert res.status == "invalid_response"
    assert (
        "entity declaration" in (res.error_message or "").lower()
        or "dtd" in (res.error_message or "").lower()
    )


# ---------------------------------------------------------------------------
# 3. Response Bounding & Resource Exhaustion Protection
# ---------------------------------------------------------------------------


def test_read_bounded_json_rejects_payload_above_limit():
    """JSON transport bounds response size to prevent memory exhaustion."""
    oversized = MagicMock()
    oversized.headers = {"Content-Length": "20000000"}  # 20MB
    oversized.content = b'{"data": "large"}'
    with pytest.raises(ResponseTooLarge):
        read_bounded_json(oversized, max_bytes=1000)


def test_rss_feed_exceeding_byte_limit_is_refused():
    """RSS service enforces MAX_FEED_BYTES cap on streaming content."""
    service = RssIngestionService(max_bytes=1024)
    huge_bytes = b"<rss>" + (b"X" * 2048) + b"</rss>"

    mock_resp = MagicMock()
    mock_resp.url = "https://example.com/huge.xml"
    mock_resp.status_code = 200
    mock_resp.headers = {"content-type": "application/xml"}
    mock_resp.iter_content.return_value = [huge_bytes]
    mock_resp.content = huge_bytes
    mock_resp.history = []

    with patch("src.ingestion.transport.get_session") as mock_session_factory:
        mock_session_factory.return_value.get.return_value.__enter__.return_value = mock_resp
        res = service.fetch_feed_result("Huge Feed", "https://example.com/huge.xml")

    assert res.status == "invalid_response"
    assert "maximum response size" in (res.error_message or "").lower()


# ---------------------------------------------------------------------------
# 4. API Authentication & Rate Limiting Controls
# ---------------------------------------------------------------------------


def test_admin_access_in_production_fails_closed_without_configured_key():
    """In production, missing ADMIN_API_KEY yields 503 Service Unavailable."""
    mock_req = MagicMock()
    mock_req.headers = {}
    mock_req.client.host = "203.0.113.1"

    with patch.object(settings, "APP_ENV", "production"):
        with patch.object(settings, "ADMIN_API_KEY", None):
            with pytest.raises(Exception) as exc_info:
                verify_admin_access(mock_req, x_admin_key=None)
            assert getattr(exc_info.value, "status_code", None) == 503


def test_admin_access_in_production_rejects_invalid_key():
    """In production, invalid X-Admin-Key yields 401 Unauthorized."""
    mock_req = MagicMock()
    mock_req.headers = {"X-Admin-Key": "wrong-key-value"}
    mock_req.client.host = "203.0.113.1"

    with patch.object(settings, "APP_ENV", "production"):
        with patch.object(settings, "ADMIN_API_KEY", secrets.token_urlsafe(32)):
            with pytest.raises(Exception) as exc_info:
                verify_admin_access(mock_req, x_admin_key="wrong-key-value")
            assert getattr(exc_info.value, "status_code", None) == 401


def test_admin_access_in_production_succeeds_with_correct_key():
    """In production, constant-time match allows access."""
    valid_key = secrets.token_urlsafe(32)
    mock_req = MagicMock()
    mock_req.headers = {"X-Admin-Key": valid_key}
    mock_req.client.host = "203.0.113.1"

    with patch.object(settings, "APP_ENV", "production"):
        with patch.object(settings, "ADMIN_API_KEY", valid_key):
            assert verify_admin_access(mock_req, x_admin_key=valid_key) is True


def test_ingestion_access_in_production_strictly_enforces_admin():
    """Production ingestion triggers fail closed even if REQUIRE_ADMIN_AUTH_FOR_INGESTION is default."""
    mock_req = MagicMock()
    mock_req.headers = {}
    mock_req.client.host = "203.0.113.1"

    with patch.object(settings, "APP_ENV", "production"):
        with patch.object(settings, "ADMIN_API_KEY", secrets.token_urlsafe(32)):
            with patch.object(settings, "REQUIRE_ADMIN_AUTH_FOR_INGESTION", False):
                with pytest.raises(Exception) as exc_info:
                    verify_ingestion_access(mock_req, x_admin_key=None)
                assert getattr(exc_info.value, "status_code", None) == 401


def test_sliding_window_rate_limiter_enforces_budget():
    """Rate limiter raises 429 when client exceeds requests per window."""
    reset_rate_limits()
    mock_req = MagicMock()
    mock_req.client.host = "198.51.100.42"

    with patch.object(settings, "ADMIN_RATE_LIMIT_PER_MINUTE", 2):
        # 2 requests allowed
        enforce_rate_limit(mock_req, scope="test:rate_limit")
        enforce_rate_limit(mock_req, scope="test:rate_limit")

        # 3rd request trips limit
        with pytest.raises(Exception) as exc_info:
            enforce_rate_limit(mock_req, scope="test:rate_limit")
        assert getattr(exc_info.value, "status_code", None) == 429
    reset_rate_limits()


# ---------------------------------------------------------------------------
# 5. Secret Redaction & Log Sanitization
# ---------------------------------------------------------------------------


def test_redact_secret_masks_sensitive_values():
    assert redact_secret(None) == "[Not Configured]"
    assert redact_secret("") == "[Not Configured]"
    assert redact_secret("short") == "***"
    assert redact_secret("my-super-secret-api-key-999") == "my-...999"


def test_sanitize_text_strips_api_keys_and_bearer_tokens():
    raw_log = "GET /api?apiKey=secret12345&foo=bar Authorization: Bearer eyJhbGciOi..."
    cleaned = sanitize_text(raw_log)
    assert "secret12345" not in cleaned
    assert "apiKey=[REDACTED]" in cleaned
    assert "Bearer [REDACTED]" in cleaned


# ---------------------------------------------------------------------------
# 6. HTTP Security Headers
# ---------------------------------------------------------------------------


def test_api_responses_include_defensive_security_headers():
    """Every API endpoint returns essential security headers."""
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200

    headers = response.headers
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in headers.get("Permissions-Policy", "")
    assert "default-src 'self'" in headers.get("Content-Security-Policy", "")
    assert "X-Request-ID" in headers
