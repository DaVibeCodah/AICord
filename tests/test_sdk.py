import json
import subprocess

import pytest

from aicord import AICordError, config, connect, sdk
from aicord.sdk import Bot


@pytest.fixture
def registered(tmp_path):
    config.set_values({config.env_key("my-bot", "TOKEN"): "cipher"})
    return "my-bot"


class Done:
    def __init__(self, stdout, returncode=0):
        self.stdout = stdout
        self.returncode = returncode


def test_connect_accepts_plain_and_bracketed_names(registered):
    assert connect("my-bot").name == "my-bot"
    assert connect("<my-bot>").name == "my-bot"


def test_connect_unknown_bot(registered):
    with pytest.raises(AICordError, match="no bot registered"):
        connect("<nobody>")


def test_connect_rejects_invalid_names(registered):
    with pytest.raises(AICordError):
        connect("<ai_bridge.judicium>")


def test_call_builds_subprocess_and_returns_result(registered, monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        seen["kw"] = kw
        return Done(json.dumps({"ok": True, "result": {"count": 3}}))

    monkeypatch.setattr(sdk.subprocess, "run", fake_run)
    out = connect("my-bot").guild("1").channel("2").count_images(max_pages=4)
    assert out == {"count": 3}
    i = seen["cmd"].index("run")
    assert seen["cmd"][i:i + 3] == ["run", "my-bot", "count_images"]
    assert "channel_id=2" in seen["cmd"]
    assert "max_pages=4" in seen["cmd"]
    assert seen["kw"].get("shell") is None


def test_error_is_raised_without_secrets(registered, monkeypatch):
    monkeypatch.setattr(sdk.subprocess, "run",
                        lambda cmd, **kw: Done(json.dumps({"ok": False, "error": "Discord denied access"}), 1))
    with pytest.raises(AICordError, match="Discord denied access"):
        connect("my-bot").guild("1").info()


def test_invalid_output_raises(registered, monkeypatch):
    monkeypatch.setattr(sdk.subprocess, "run", lambda cmd, **kw: Done("not json"))
    with pytest.raises(AICordError, match="invalid output"):
        connect("my-bot").list_guilds()


def test_timeout_raises(registered, monkeypatch):
    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 1)
    monkeypatch.setattr(sdk.subprocess, "run", boom)
    with pytest.raises(AICordError, match="timed out"):
        connect("my-bot").list_guilds()


def test_bot_exposes_no_token_attribute(registered):
    bot = connect("my-bot")
    assert isinstance(bot, Bot)
    public = [a for a in dir(bot) if not a.startswith("_")]
    assert not any("token" in a.lower() for a in public)
    assert not any("token" in a.lower() for a in dir(sdk))


def test_bracket_name_round_trip_for_underscore_rejected():
    with pytest.raises(config.ConfigError):
        config.validate_name("my_bot")
