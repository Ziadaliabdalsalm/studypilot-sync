from agent_brain.provider.fake import FakeProvider
from agent_brain.schemas import Plan, TaskRequest


def test_fake_provider_returns_configured_plan():
    plan = Plan()
    provider = FakeProvider(plan)
    assert provider.generate_plan(TaskRequest("test"), (), ()) is plan
    assert provider.TEST_ONLY is True
