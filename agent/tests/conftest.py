import pytest

from clouddesk_agent.config import load_config


@pytest.fixture
def make_config():
    """Build a valid Config, overriding any CLOUDDESK_* setting by short name."""
    def _make(**overrides):
        env = {"CLOUDDESK_API_URL": "https://api.example.test",
               "CLOUDDESK_AGENT_KEY": "cd_agent_test", "CLOUDDESK_MAX_RETRIES": "3"}
        env.update({f"CLOUDDESK_{k.upper()}": str(v) for k, v in overrides.items()})
        return load_config(env)
    return _make
