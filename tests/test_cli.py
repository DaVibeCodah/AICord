import json

import httpx
from typer.testing import CliRunner

from aicord import agents, cli, config, credentials, runtime
from aicord import license as lic
from aicord.discord_client import DiscordClient, DiscordError

runner = CliRunner()
FAKE = "FAKE_TOKEN_VALUE_123"


def fake_validate(token, transport=None):
    if token != FAKE:
        raise DiscordError("Discord rejected the bot token (unauthorized)", status=401)
    return {"id": "111", "username": "testbot"}


def test_new_list_info_delete(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    r = runner.invoke(cli.app, ["--no-branding", "new", "--name", "mybot"], input=FAKE + "\n")
    assert r.exit_code == 0, r.output
    assert FAKE not in r.output
    env_text = config.env_path().read_text(encoding="utf-8")
    assert FAKE not in env_text
    assert "AICORD_BOT_MYBOT_TOKEN=" in env_text

    listed = runner.invoke(cli.app, ["list", "--json"])
    assert json.loads(listed.output)[0]["bot_id"] == "111"
    assert FAKE not in listed.output

    info = runner.invoke(cli.app, ["info", "mybot", "--json"])
    assert json.loads(info.output)["registered"] is True

    d = runner.invoke(cli.app, ["delete", "mybot", "--yes"])
    assert d.exit_code == 0
    assert config.bot_names() == []


def test_new_rejects_bad_token(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    r = runner.invoke(cli.app, ["new", "--name", "b"], input="wrong\n")
    assert r.exit_code == 1
    assert "wrong" not in r.output
    assert config.bot_names() == []


def test_delete_requires_confirmation(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    runner.invoke(cli.app, ["new", "--name", "keep"], input=FAKE + "\n")
    r = runner.invoke(cli.app, ["delete", "keep"], input="n\n")
    assert "cancelled" in r.output
    assert config.bot_names() == ["keep"]


def test_delete_leaves_other_bots(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    runner.invoke(cli.app, ["new", "--name", "a"], input=FAKE + "\n")
    runner.invoke(cli.app, ["new", "--name", "b"], input=FAKE + "\n")
    runner.invoke(cli.app, ["delete", "a", "--yes"])
    assert config.bot_names() == ["b"]
    credentials.load_key("b")


def test_run_returns_json_and_error_json(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    runner.invoke(cli.app, ["new", "--name", "r"], input=FAKE + "\n")

    def fake_exec(name, op, args):
        return {"echo": op, "args": args}

    monkeypatch.setattr(cli, "execute", fake_exec)
    ok = runner.invoke(cli.app, ["run", "r", "bot_info", "x=1"])
    assert json.loads(ok.output) == {"ok": True, "result": {"echo": "bot_info", "args": {"x": "1"}}}

    monkeypatch.setattr(cli, "execute", lambda *a: (_ for _ in ()).throw(runtime.BotNotFound("no bot")))
    bad = runner.invoke(cli.app, ["run", "zz", "bot_info"])
    assert bad.exit_code == 1
    assert json.loads(bad.output)["ok"] is False


def test_runtime_uses_mocked_discord(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    runner.invoke(cli.app, ["new", "--name", "m"], input=FAKE + "\n")
    monkeypatch.setattr(
        "aicord.runtime.DiscordClient",
        lambda tok: DiscordClient(tok, transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"id": "111", "username": "testbot", "bot": True}))),
    )
    assert runtime.execute("m", "bot_info", {})["id"] == "111"


def test_ai_cmd_list_is_pure_json():
    r = runner.invoke(cli.app, ["ai-cmd-list"])
    data = json.loads(r.output)
    assert "Judicium" not in r.output
    names = {c["name"] for c in data["commands"]}
    assert {"new", "delete", "list", "info", "run", "license"} <= names
    assert all("example" in op for op in data["operations"])


def test_tools_json_contains_read_only_ops():
    data = json.loads(runner.invoke(cli.app, ["tools", "--json"]).output)
    assert any(t["name"] == "count_images" for t in data)


def test_license_matches_root_file():
    root = (__import__("pathlib").Path(__file__).parent.parent / "LICENSE").read_text(encoding="utf-8")
    assert lic.license_text() == root
    r = runner.invoke(cli.app, ["license"])
    assert root.strip() in r.output
    j = json.loads(runner.invoke(cli.app, ["license", "--json"]).output)
    assert j["license"] == root


def test_setup_agent_writes_instructions_and_is_idempotent(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    r1 = runner.invoke(cli.app, ["setup-agent", "--claude", "--codex", "--project", str(proj)])
    assert r1.exit_code == 0, r1.output
    runner.invoke(cli.app, ["setup-agent", "--claude", "--project", str(proj)])
    text = (proj / "CLAUDE.md").read_text(encoding="utf-8")
    assert text.count(agents.MARK_BEGIN) == 1
    instr = (proj / ".aicord" / "AICORD.md").read_text(encoding="utf-8")
    assert "aicord ai-cmd-list" in instr
    assert "token" in instr.lower()


def test_setup_agent_all_none_detected(monkeypatch):
    monkeypatch.setattr(agents, "detect", lambda: {"claude": False, "codex": False, "antigravity": False})
    r = runner.invoke(cli.app, ["setup-agent", "--all"])
    assert r.exit_code == 1


def test_setup_preserves_existing_claude_md(tmp_path):
    (tmp_path / "CLAUDE.md").write_text("# My rules\nkeep me\n", encoding="utf-8")
    agents.setup("claude", tmp_path)
    text = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "keep me" in text and agents.MARK_END in text


def test_gitignore_created_on_new(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    runner.invoke(cli.app, ["new", "--name", "g"], input=FAKE + "\n")
    assert ".env" in (tmp_path / ".gitignore").read_text(encoding="utf-8")
