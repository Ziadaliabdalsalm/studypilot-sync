import pytest

from agent_brain.policy import Policy, PolicyDenied
from agent_brain.schemas import Plan, ToolCall


def policy():
    return Policy({"example.org", "docs.example.org"})


def test_allows_exact_https_host():
    policy().validate_plan(Plan((ToolCall("inspect_page", {"url": "https://example.org/a"}),)))


@pytest.mark.parametrize("url", [
    "http://example.org",
    "https://evil.example.org",
    "https://example.org.evil.test",
    "https://user@example.org",
    "https://example.org:8443",
    "https://example.org/#fragment",
])
def test_rejects_unsafe_urls(url):
    with pytest.raises(PolicyDenied):
        policy().validate_call(ToolCall("inspect_page", {"url": url}))


def test_rejects_non_read_only_tool():
    with pytest.raises(PolicyDenied):
        policy().validate_call(ToolCall("click", {"url": "https://example.org"}))


def test_rejects_extra_arguments():
    with pytest.raises(PolicyDenied):
        policy().validate_call(ToolCall("inspect_page", {
            "url": "https://example.org", "javascript": "alert(1)"
        }))


def test_enforces_five_call_limit():
    calls = tuple(ToolCall("inspect_page", {"url": "https://example.org"}) for _ in range(6))
    with pytest.raises(PolicyDenied):
        policy().validate_plan(Plan(calls))
