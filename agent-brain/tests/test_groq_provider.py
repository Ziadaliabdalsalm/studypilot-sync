import json

import pytest

from agent_brain.provider.groq import GroqProvider, ProviderError
from agent_brain.schemas import TaskRequest, ToolDefinition


def completion(content, finish_reason="stop"):
    return {"choices": [{"finish_reason": finish_reason, "message": {"content": content}}]}


def fake_transport_for(response_box):
    def transport(url, headers, body, timeout):
        assert url == GroqProvider.DEFAULT_BASE_URL
        assert headers["Authorization"] == "Bearer test-secret"
        request = json.loads(body)
        assert request["model"] == "openai/gpt-oss-20b"
        assert request["response_format"]["json_schema"]["strict"] is True
        response_box["request"] = request
        return response_box["response"]
    return transport


def test_groq_provider_parses_plan_without_network():
    box = {"response": completion(json.dumps({
        "calls": [{"name": "inspect_page", "arguments": {"url": "https://example.com"}}],
        "rationale": "Read the supplied public page.",
    }))}
    provider = GroqProvider("test-secret", transport=fake_transport_for(box))
    plan = provider.generate_plan(
        TaskRequest("Inspect example.com"),
        (),
        [ToolDefinition("inspect_page", "Read a public page", {"type": "object"})],
    )
    assert plan.calls[0].name == "inspect_page"
    assert plan.calls[0].arguments == {"url": "https://example.com"}
    assert box["request"]["stream"] is False


def test_groq_provider_rejects_refusal():
    box = {"response": {"choices": [{
        "finish_reason": "stop",
        "message": {"content": "{}", "refusal": "not allowed"},
    }]}}
    provider = GroqProvider("test-secret", transport=fake_transport_for(box))
    with pytest.raises(ProviderError, match="refused"):
        provider.generate_plan(TaskRequest("Do task"), (), [ToolDefinition("inspect_page")])


def test_groq_provider_rejects_truncated_completion():
    box = {"response": completion('{"calls":[],"rationale":""}', "length")}
    provider = GroqProvider("test-secret", transport=fake_transport_for(box))
    with pytest.raises(ProviderError, match="not finished"):
        provider.generate_plan(TaskRequest("Do task"), (), [ToolDefinition("inspect_page")])


def test_groq_provider_rejects_extra_plan_fields():
    box = {"response": completion('{"calls":[],"rationale":"","execute_now":true}')}
    provider = GroqProvider("test-secret", transport=fake_transport_for(box))
    with pytest.raises(ProviderError, match="invalid shape"):
        provider.generate_plan(TaskRequest("Do task"), (), [ToolDefinition("inspect_page")])


def test_groq_provider_rejects_more_than_five_calls():
    calls = [{"name": "inspect_page", "arguments": {"url": "https://example.com"}}] * 6
    box = {"response": completion(json.dumps({"calls": calls, "rationale": ""}))}
    provider = GroqProvider("test-secret", transport=fake_transport_for(box))
    with pytest.raises(ProviderError, match="tool-call limit"):
        provider.generate_plan(TaskRequest("Do task"), (), [ToolDefinition("inspect_page")])


def test_groq_provider_requires_explicit_key():
    with pytest.raises(ValueError, match="API key"):
        GroqProvider("")
