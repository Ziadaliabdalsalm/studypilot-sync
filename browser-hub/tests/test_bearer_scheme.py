"""Regression tests for strict Browser Hub bearer authentication."""
import pytest
from fastapi import HTTPException

from app.main import require_api_key


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "authorization",
    [
        "correct-synthetic-key",
        "Basic correct-synthetic-key",
        "Bearer",
        "Bearer ",
        "Bearer wrong-synthetic-key",
    ],
)
async def test_browser_hub_rejects_missing_or_non_bearer_authorization(
    monkeypatch, authorization
):
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "correct-synthetic-key")
    with pytest.raises(HTTPException) as exc:
        await require_api_key(authorization)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_browser_hub_accepts_bearer_scheme_case_insensitively(monkeypatch):
    monkeypatch.setenv("BROWSER_HUB_API_KEY", "correct-synthetic-key")
    assert await require_api_key("bearer correct-synthetic-key") is None
