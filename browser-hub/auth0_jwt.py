from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier


class Auth0JWTVerifier(TokenVerifier):
    """Verify Auth0 RS256 access tokens against the tenant's rotating JWKS."""

    def __init__(
        self,
        domain: str,
        audience: str,
        *,
        cache_ttl_seconds: int = 300,
        leeway_seconds: int = 30,
        timeout_seconds: float = 5.0,
    ) -> None:
        self.issuer = f"https://{domain}/"
        self.audience = audience
        self.jwks_url = f"https://{domain}/.well-known/jwks.json"
        self.cache_ttl_seconds = cache_ttl_seconds
        self.leeway_seconds = leeway_seconds
        self.timeout_seconds = timeout_seconds
        self._keys: dict[str, dict[str, Any]] = {}
        self._cache_expires_at = 0.0
        self._last_unknown_kid_refresh = 0.0
        self._lock = asyncio.Lock()

    async def _request_jwks(self) -> dict[str, Any]:
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            follow_redirects=False,
        ) as client:
            response = await client.get(self.jwks_url)
            response.raise_for_status()
            document = response.json()
        if not isinstance(document, dict) or not isinstance(document.get("keys"), list):
            raise ValueError("Auth0 JWKS response has an invalid shape.")
        return document

    async def _load_keys(self, *, force: bool = False) -> dict[str, dict[str, Any]]:
        if not force and self._keys and time.monotonic() < self._cache_expires_at:
            return self._keys

        async with self._lock:
            if not force and self._keys and time.monotonic() < self._cache_expires_at:
                return self._keys

            document = await self._request_jwks()
            keys: dict[str, dict[str, Any]] = {}
            for item in document["keys"]:
                if not isinstance(item, dict):
                    continue
                kid = item.get("kid")
                if (
                    isinstance(kid, str)
                    and kid
                    and item.get("kty") == "RSA"
                    and item.get("use", "sig") == "sig"
                    and item.get("alg", "RS256") == "RS256"
                ):
                    # Duplicate key IDs are ambiguous; reject the JWKS document.
                    if kid in keys:
                        raise ValueError("Auth0 JWKS contains duplicate key IDs.")
                    keys[kid] = item

            if not keys:
                raise ValueError("Auth0 JWKS contains no usable RS256 signing keys.")

            self._keys = keys
            self._cache_expires_at = time.monotonic() + self.cache_ttl_seconds
            return self._keys

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != "RS256":
                return None
            kid = header.get("kid")
            if not isinstance(kid, str) or not kid:
                return None

            keys = await self._load_keys()
            jwk_data = keys.get(kid)
            if jwk_data is None:
                # Refresh for key rotation, but throttle unknown-kid refreshes to
                # prevent attacker-controlled tokens from causing a JWKS fetch per request.
                now = time.monotonic()
                if now - self._last_unknown_kid_refresh >= 30:
                    self._last_unknown_kid_refresh = now
                    keys = await self._load_keys(force=True)
                    jwk_data = keys.get(kid)
            if jwk_data is None:
                return None

            public_key = jwt.PyJWK.from_dict(jwk_data, algorithm="RS256").key
            claims = jwt.decode(
                token,
                key=public_key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway_seconds,
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )

            subject = claims.get("sub")
            client_id = claims.get("azp") or claims.get("client_id")
            scope_claim = claims.get("scope")
            if (
                not isinstance(subject, str)
                or not subject
                or not isinstance(client_id, str)
                or not client_id
                or not isinstance(scope_claim, str)
            ):
                return None

            return AccessToken(
                token=token,
                client_id=client_id,
                scopes=scope_claim.split(),
                expires_at=int(claims["exp"]),
                resource=self.audience,
                subject=subject,
                claims={"iss": claims["iss"], "aud": claims["aud"]},
            )
        except (
            jwt.InvalidTokenError,
            jwt.PyJWKError,
            httpx.HTTPError,
            ValueError,
            TypeError,
            KeyError,
        ):
            return None
