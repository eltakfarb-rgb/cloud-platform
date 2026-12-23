"""Neon Managed Auth JWT verification for Cloud Platform."""
import os
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Header, HTTPException
from jwt import PyJWKClient


def _auth_urls() -> tuple[str | None, str | None]:
    jwks_url = os.getenv("NEON_AUTH_JWKS_URL") or os.getenv("CLOUD_NEON_AUTH_JWKS_URL")
    issuer = os.getenv("NEON_AUTH_BASE_URL") or os.getenv("CLOUD_NEON_AUTH_BASE_URL")
    return jwks_url, issuer


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True, lifespan=300)


def verify_bearer_token(authorization: str | None) -> dict[str, Any]:
    jwks_url, issuer = _auth_urls()
    if not jwks_url or not issuer:
        raise HTTPException(
            status_code=503,
            detail={"code": "AUTH_NOT_CONFIGURED", "message": "Managed authentication is not configured on this deployment."},
        )
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail={"code": "AUTH_REQUIRED", "message": "A valid Bearer access token is required."},
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "The access token is invalid."})

    try:
        signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["EdDSA"],
            issuer=issuer,
            options={"require": ["exp", "iat", "sub"], "verify_aud": False},
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.strip():
            raise jwt.InvalidTokenError("Missing subject")
        return claims
    except Exception:
        raise HTTPException(
            status_code=401,
            detail={"code": "INVALID_TOKEN", "message": "The access token is invalid or expired."},
            headers={"WWW-Authenticate": "Bearer"},
        )


def current_principal(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    return verify_bearer_token(authorization)
