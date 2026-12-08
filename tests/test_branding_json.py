import json

import httpx
import pytest
from typer.testing import CliRunner

from aicord import agents, cli, runtime
from aicord.discord_client import DiscordClient, DiscordError

runner = CliRunner()
FAKE = "FAKE_TOKEN_VALUE_987"
HEADER = "AICord\nMade by Judicium\nhttps://jdcm.volarishq.uk/"


def fake_validate(token, transport=None):
    if token != FAKE:
        raise DiscordError("Discord rejected the bot token (unauthorized)", status=401)
    return {"id": "222", "username": "brandbot"}


@pytest.fixture
def bot(monkeypatch):
    monkeypatch.setattr(cli, "validate_bot", fake_validate)
    r = runner.invoke(cli.app, ["new", "--name", "brand"], input=FAKE + "\n")
    assert r.exit_code == 0, r.output
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("offline")))


HUMAN = [
    ["--help"], ["list"], ["info", "brand"], ["tools"], ["doctor"], ["cmd-list"], ["license"],
    ["setup-agent", "--claude"], ["new", "--name", "other"], ["delete", "brand", "--yes"],
]


@pytest.mark.parametrize("args", HUMAN, ids=lambda a: " ".join(a))
def test_header_exactly_once(bot, args, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inp = FAKE + "\n" if args[0] == "new" else None
    r = runner.invoke(cli.app, args, input=inp)
    assert r.output.count(HEADER) == 1, r.output
    assert r.output.startswith(HEADER), r.output[:200]


@pytest.mark.parametrize("args", HUMAN, ids=lambda a: " ".join(a))
def test_no_branding_suppresses_header(bot, args, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    inp = FAKE + "\n" if args[0] == "new" else None
    r = runner.invoke(cli.app, ["--no-branding", *args], input=inp)
    assert HEADER not in r.output
    assert not r.output.startswith("AICord")


def test_help_branding_once_and_suppressible():
    r = runner.invoke(cli.app, ["--help"])
    assert r.output.count(HEADER) == 1
    r2 = runner.invoke(cli.app, ["--no-branding", "--help"])
    assert HEADER not in r2.output


def test_command_help_branded_once():
    r = runner.invoke(cli.app, ["run", "--help"])
    assert r.output.count(HEADER) == 1


@pytest.mark.parametrize("args", [["list", "--json"], ["info", "brand", "--json"], ["tools", "--json"],
                                  ["license", "--json"], ["ai-cmd-list"]])
def test_json_is_pure(bot, args):
    r = runner.invoke(cli.app, args)
    assert r.exit_code == 0, r.output
    assert HEADER not in r.output
    assert not r.output.startswith("AICord")
    json.loads(r.output)


def test_run_output_is_pure_json_even_on_error(bot, monkeypatch):
    r = runner.invoke(cli.app, ["run", "brand", "bot_info"])
    assert "Made by Judicium" not in r.output
    data = json.loads(r.output)
    assert data["ok"] is False or data["ok"] is True


def test_run_error_never_leaks_token(bot, monkeypatch):
    def transport(req):
        assert req.headers["Authorization"] == f"Bot {FAKE}"
        return httpx.Response(401, json={"message": f"401 {FAKE}"})

    monkeypatch.setattr(runtime, "DiscordClient",
                        lambda tok: DiscordClient(tok, transport=httpx.MockTransport(transport)))
    r = runner.invoke(cli.app, ["run", "brand", "bot_info"])
    assert r.exit_code == 1
    assert FAKE not in r.output
    assert json.loads(r.output) == {"ok": False, "error": "Discord rejected the bot token (unauthorized)"}


def test_run_success_json(bot, monkeypatch):
    monkeypatch.setattr(runtime, "DiscordClient", lambda tok: DiscordClient(
        tok, transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"id": "222", "bot": True}))))
    r = runner.invoke(cli.app, ["run", "brand", "bot_info"])
    assert json.loads(r.output) == {"ok": True, "result": {"id": "222", "username": None, "bot": True}}


def test_secrets_absent_from_all_human_output(bot, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    outs = [runner.invoke(cli.app, a).output for a in (["list"], ["info", "brand"], ["doctor"], ["cmd-list"])]
    assert all(FAKE not in o for o in outs)


def test_agent_setup_and_validate(tmp_path):
    for a in ("claude", "codex", "antigravity"):
        agents.setup(a, tmp_path)
    rows = agents.validate(tmp_path)
    assert all(ok for _, ok, _ in rows), rows
    assert (tmp_path / ".claude/skills/aicord/SKILL.md").read_text().startswith("---\nname: aicord\n")
    assert (tmp_path / ".agents/rules/aicord.md").read_text().startswith("---\ntrigger: always_on\n")


def test_agent_validate_detects_broken_skill(tmp_path):
    agents.setup("claude", tmp_path)
    (tmp_path / ".claude/skills/aicord/SKILL.md").write_text("no frontmatter", encoding="utf-8")
    rows = {label: ok for label, ok, _ in agents.validate(tmp_path)}
    assert rows["agent claude"] is False


def test_no_branding_flag_is_still_accepted():
    r = runner.invoke(cli.app, ["--no-branding", "cmd-list"])
    assert r.exit_code == 0


def test_managed_block_has_warning_note(tmp_path):
    agents.setup("codex", tmp_path)
    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert "Do not edit or remove these markers" in text
    assert "deleted" in text
    assert text.index(agents.MARK_BEGIN) < text.index("Do not edit") < text.index(agents.MARK_END)


def test_rerun_keeps_single_note(tmp_path):
    agents.setup("codex", tmp_path)
    agents.setup("codex", tmp_path)
    text = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert text.count("Do not edit or remove these markers") == 1
