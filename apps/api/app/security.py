"""Authenticate Supabase bearer tokens before constructing a request-scoped role."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import jwt
import psycopg
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic_settings import BaseSettings, SettingsConfigDict

ALGORITHMS = ("ES256", "RS256", "EdDSA")
bearer = HTTPBearer(auto_error=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_service_role_key: str = ""
    cors_origins: str = "http://localhost:3000"
    portfolioiq_env: Literal["development", "production"] = "development"

    @property
    def allowed_origins(self):
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def require_production_settings(self):
        if not self.database_url or not self.supabase_publishable_key or not self.supabase_service_role_key:
            raise ValueError("Production requires database and Supabase credentials.")
        if not self.allowed_origins or not https_origin(self.supabase_url.rstrip("/")) or not all(
                https_origin(origin) for origin in self.allowed_origins):
            raise ValueError("Production Auth and CORS require explicit HTTPS origins.")
        try:
            info = psycopg.conninfo.conninfo_to_dict(self.database_url)
        except psycopg.Error:
            raise ValueError("Production DATABASE_URL is invalid.") from None
        if not info.get("host") or not info.get("user") or info.get("sslmode") != "verify-full":
            raise ValueError("Production database requires an explicit host, login and sslmode=verify-full.")

    @property
    def issuer(self):
        return self.supabase_url.rstrip("/") + "/auth/v1"


@lru_cache
def settings():
    return Settings()


def https_origin(value):
    try:
        parts = urlsplit(value)
        return (parts.scheme == "https" and parts.hostname is not None and parts.port != 0
                and parts.hostname not in {"localhost", "127.0.0.1", "::1"}
                and not (parts.path or parts.query or parts.fragment or parts.username or parts.password))
    except ValueError:
        return False


@lru_cache
def jwks(issuer):
    return jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)


def validate_token(token, config):
    if len(token) > 8192:
        raise jwt.InvalidTokenError("Token too long.")
    header = jwt.get_unverified_header(token)
    if header.get("alg") == "HS256" and config.supabase_publishable_key:
        # Supabase Auth verifies legacy symmetric signatures without giving this service the JWT secret.
        response = httpx.get(
            config.issuer + "/user", timeout=5,
            headers={"Authorization": f"Bearer {token}", "apikey": config.supabase_publishable_key},
        )
        response.raise_for_status()
        claims = jwt.decode(
            token, issuer=config.issuer, audience="authenticated",
            options={"verify_signature": False, "verify_exp": True, "verify_nbf": True,
                     "verify_iss": True, "verify_aud": True, "require": ["sub", "exp", "iss", "aud"]},
        )
        if str(response.json().get("id")) != claims["sub"]:
            raise jwt.InvalidTokenError("User mismatch.")
    else:
        if header.get("alg") not in ALGORITHMS:
            raise jwt.InvalidTokenError("Unsupported signing algorithm.")
        signing_key = jwks(config.issuer).get_signing_key_from_jwt(token)
        if signing_key.algorithm_name != header["alg"]:
            raise jwt.InvalidTokenError("Signing key algorithm mismatch.")
        claims = jwt.decode(
            token, signing_key.key, algorithms=[signing_key.algorithm_name], issuer=config.issuer, audience="authenticated",
            options={"require": ["sub", "exp", "iss", "aud"]},
        )
    if claims.get("role") != "authenticated" or claims.get("is_anonymous", False):
        raise jwt.InvalidTokenError("An authenticated account is required.")
    return UUID(claims["sub"])


def current_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, "Sign in to access your portfolios.", headers={"WWW-Authenticate": "Bearer"})
    config = settings()
    if not config.supabase_url:
        raise HTTPException(503, "Supabase Auth is not configured on this server.")
    try:
        user_id = validate_token(credentials.credentials, config)
    except (jwt.PyJWTError, ValueError, TypeError, OverflowError, httpx.HTTPError) as error:
        raise HTTPException(401, "Your session could not be verified.", headers={"WWW-Authenticate": "Bearer"}) from error
    path = request.url.path
    if config.database_url and (request.method != "GET" or path in ("/workspace", "/quality", "/prices")
                                or path.startswith("/reports/")):
        from .database import consume_request_budget

        bucket, limit = ("deletion", 5) if path == "/account/delete" else ("workspace", 60)
        consume_request_budget(user_id, bucket, limit)
    return user_id
