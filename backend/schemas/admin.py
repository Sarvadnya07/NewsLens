"""Administration response schemas."""

from pydantic import BaseModel, Field


class AdminSessionResponse(BaseModel):
    """Short-lived operator session token; never a permanent API credential."""

    access_token: str = Field(..., description="Opaque short-lived admin session token.")
    token_type: str = Field(default="admin-session", description="Authorization token type.")
    expires_in_seconds: int = Field(..., ge=1, description="Seconds until this token expires.")
