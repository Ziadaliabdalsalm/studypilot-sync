import base64
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from auth0_jwt import Auth0JWTVerifier


def _b64url_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _new_signing_key(kid="key-1"):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(numbers.n),
        "e": _b64url_uint(numbers.e),
    }
    return private_key, jwk


class StaticJWKSVerifier(Auth0JWTVerifier):
    def __init__(self, jwks, *, refreshed_jwks=None, **kwargs):
        super().__init__(
            domain="ci-tenant.auth0.com",
            audience="https://mcp.example.test/mcp",
            **kwargs,
        )
        self.jwks = jwks
        self.refreshed_jwks = refreshed_jwks
        self.jwks_requests = 0

    async def _request_jwks(self):
        self.jwks_requests += 1
        keys = self.jwks
        if self.jwks_requests > 1 and self.refreshed_jwks is not None:
            keys = self.refreshed_jwks
        return {"keys": keys}


def _token(private_key, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://ci-tenant.auth0.com/",
        "aud": "https://mcp.example.test/mcp",
        "sub": "auth0|test-user",
        "azp": "test-client",
        "scope": "browser:inspect",
        "iat": now,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "key-1"})


@pytest.mark.asyncio
async def test_auth0_verifier_accepts_valid_signed_token_and_returns_mcp_access_token():
    private_key, jwk = _new_signing_key()
    verifier = StaticJWKSVerifier([jwk])

    access = await verifier.verify_token(_token(private_key))

    assert access is not None
    assert access.client_id == "test-client"
    assert access.subject == "auth0|test-user"
    assert access.scopes == ["browser:inspect"]
    assert access.resource == "https://mcp.example.test/mcp"
    assert verifier.jwks_requests == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claims",
    [
        {"exp": int(time.time()) - 60},
        {"iss": "https://attacker.example/"},
        {"aud": "https://other.example/mcp"},
        {"sub": ""},
        {"scope": 123},
        {"azp": ""},
    ],
)
async def test_auth0_verifier_rejects_invalid_claims(claims):
    private_key, jwk = _new_signing_key()
    verifier = StaticJWKSVerifier([jwk])

    assert await verifier.verify_token(_token(private_key, **claims)) is None


@pytest.mark.asyncio
async def test_auth0_verifier_rejects_invalid_signature():
    trusted_key, jwk = _new_signing_key()
    attacker_key, _ = _new_signing_key()
    verifier = StaticJWKSVerifier([jwk])

    assert await verifier.verify_token(_token(attacker_key)) is None


@pytest.mark.asyncio
async def test_auth0_verifier_rejects_non_rs256_algorithm():
    _, jwk = _new_signing_key()
    verifier = StaticJWKSVerifier([jwk])
    token = jwt.encode(
        {"sub": "user"},
        "not-a-valid-rsa-key",
        algorithm="HS256",
        headers={"kid": "key-1"},
    )

    assert await verifier.verify_token(token) is None
    assert verifier.jwks_requests == 0


@pytest.mark.asyncio
async def test_auth0_verifier_refreshes_jwks_once_for_signing_key_rotation():
    old_private, old_jwk = _new_signing_key("key-old")
    new_private, new_jwk = _new_signing_key("key-1")
    verifier = StaticJWKSVerifier([old_jwk], refreshed_jwks=[new_jwk])
    token = _token(new_private)

    assert await verifier.verify_token(token) is not None
    assert verifier.jwks_requests == 2
