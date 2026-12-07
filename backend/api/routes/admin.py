"""Administrative session exchange and revocation endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Header, Request

from backend.api.schemas.admin import AdminSessionResponse
from backend.api.schemas.common import APIResponse

router = APIRouter(prefix="/admin", tags=["Administration"])


def _limit_session_attempts(request: Request) -> None:
    """Rate-limit admin session creation by the transport peer."""
    from backend.main import enforce_rate_limit

    enforce_rate_limit(request, scope="admin:session")


def _authorize_admin(
    request: Request,
    x_admin_key: Optional[str] = Header(None, alias="X-Admin-Key"),
    x_admin_session: Optional[str] = Header(None, alias="X-Admin-Session"),
) -> bool:
    """Delegate to the shared admin key/session authorization policy."""
    from backend.main import verify_admin_access

    return verify_admin_access(
        request=request,
        x_admin_key=x_admin_key,
        x_admin_session=x_admin_session,
    )


@router.post("/session", response_model=APIResponse[AdminSessionResponse])
def create_admin_session(
    request: Request,
    _rate_limit: None = Depends(_limit_session_attempts),
    _authorized: bool = Depends(_authorize_admin),
):
    """Exchange the server admin key for a 15-minute browser session token."""
    from backend.main import ADMIN_SESSION_TTL_SECONDS, issue_admin_session

    return APIResponse(
        data=AdminSessionResponse(
            access_token=issue_admin_session(),
            expires_in_seconds=ADMIN_SESSION_TTL_SECONDS,
        ),
        message="Administrative session created.",
    )


@router.delete("/session", response_model=APIResponse[dict])
def delete_admin_session(
    _authorized: bool = Depends(_authorize_admin),
    x_admin_session: Optional[str] = Header(None, alias="X-Admin-Session"),
):
    """Revoke the current browser session token."""
    from backend.main import revoke_admin_session

    revoked = revoke_admin_session(x_admin_session)
    return APIResponse(
        data={"revoked": revoked},
        message="Administrative session revoked." if revoked else "No active session was found.",
    )
