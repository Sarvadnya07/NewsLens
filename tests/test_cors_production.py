"""CORS regression tests for Vercel frontend + Render backend deployment."""

import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.main import create_app


def test_vercel_cors_preflight_and_unapproved_origin_rejection(monkeypatch):
    vercel_origin = "https://news-lens-sarvadnya07s-projects.vercel.app"
    branch_origin = "https://news-lens-git-main-sarvadnya07s-projects.vercel.app"
    parsed = settings.parse_cors_origins(f"{vercel_origin}/, {branch_origin}")
    monkeypatch.setattr(settings, "CORS_ORIGINS", parsed)

    app = create_app()
    client = TestClient(app)

    preflight = client.options(
        "/api/v1/health/ready",
        headers={
            "Origin": vercel_origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type,x-api-key",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == vercel_origin
    assert preflight.headers.get("access-control-allow-credentials") == "true"

    rejected = client.options(
        "/api/v1/health/ready",
        headers={
            "Origin": "https://unauthorized.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert rejected.status_code == 400
    assert rejected.headers.get("access-control-allow-origin") is None


def test_wildcard_cors_rejected_in_production(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "APP_DEBUG", False)
    monkeypatch.setattr(settings, "ADMIN_API_KEY", "test-production-admin-key-16")
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["*"])

    with pytest.raises(RuntimeError, match="wildcard"):
        create_app()
