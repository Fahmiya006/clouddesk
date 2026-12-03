import pytest

from clouddesk_agent.config import ConfigError, load_config, read_env_file

BASE = {"CLOUDDESK_API_URL": "https://api.example.test", "CLOUDDESK_AGENT_KEY": "cd_agent_abc"}


def test_defaults():
    cfg = load_config(BASE)
    assert cfg.interval_seconds == 30
    assert cfg.heartbeat_seconds == 300
    assert cfg.disk_path == "/"


def test_overrides_and_trailing_slash():
    cfg = load_config({**BASE, "CLOUDDESK_API_URL": "https://x.test/",
                       "CLOUDDESK_INTERVAL_SECONDS": "60", "CLOUDDESK_LOG_LEVEL": "debug"})
    assert cfg.api_url == "https://x.test"
    assert cfg.interval_seconds == 60
    assert cfg.log_level == "DEBUG"


@pytest.mark.parametrize("env, message", [
    ({"CLOUDDESK_AGENT_KEY": "cd_agent_abc"}, "API_URL is required"),
    ({"CLOUDDESK_API_URL": "https://a.test"}, "AGENT_KEY"),
    ({**BASE, "CLOUDDESK_AGENT_KEY": "wrong"}, "cd_agent_"),
    ({**BASE, "CLOUDDESK_API_URL": "http://remote.example"}, "https"),
    ({**BASE, "CLOUDDESK_INTERVAL_SECONDS": "1"}, "at least"),
    ({**BASE, "CLOUDDESK_INTERVAL_SECONDS": "abc"}, "number"),
])
def test_invalid_settings(env, message):
    with pytest.raises(ConfigError, match=message):
        load_config(env)


def test_plain_http_allowed_for_localhost():
    assert load_config({**BASE, "CLOUDDESK_API_URL": "http://localhost:8000"})


def test_key_from_file(tmp_path):
    key_file = tmp_path / "key"
    key_file.write_text("cd_agent_fromfile\n")
    cfg = load_config({"CLOUDDESK_API_URL": "https://a.test",
                       "CLOUDDESK_AGENT_KEY_FILE": str(key_file)})
    assert cfg.agent_key == "cd_agent_fromfile"


def test_key_never_shown_in_repr():
    assert "cd_agent_abc" not in repr(load_config(BASE))


def test_read_env_file(tmp_path):
    f = tmp_path / "agent.env"
    f.write_text('# comment\nCLOUDDESK_API_URL="https://a.test"\n\nCLOUDDESK_AGENT_KEY=cd_agent_x\n')
    assert read_env_file(f) == {"CLOUDDESK_API_URL": "https://a.test",
                                "CLOUDDESK_AGENT_KEY": "cd_agent_x"}
