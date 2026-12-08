import pytest

from aicord import config


def test_preserves_unrelated_lines(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# comment\nOTHER=1\nAICORD_BOT_A_TOKEN=old\n", encoding="utf-8")
    config.set_values({"AICORD_BOT_B_TOKEN": "new", "AICORD_BOT_A_TOKEN": None}, env)
    text = env.read_text(encoding="utf-8")
    assert "# comment" in text and "OTHER=1" in text
    assert "AICORD_BOT_A_TOKEN" not in text
    assert "AICORD_BOT_B_TOKEN=new" in text


def test_bot_names_from_env(tmp_path):
    env = tmp_path / ".env"
    config.set_values({config.env_key("my-bot", "TOKEN"): "x"}, env)
    assert config.bot_names(env) == ["my-bot"]


@pytest.mark.parametrize("bad", ["", "UPPER", "a b", "../x", "x" * 40])
def test_invalid_names_rejected(bad):
    with pytest.raises(config.ConfigError):
        config.validate_name(bad)


def test_gitignore_appends_without_destroying(tmp_path):
    gi = tmp_path / ".gitignore"
    gi.write_text("node_modules/", encoding="utf-8")
    config.ensure_gitignore(tmp_path)
    config.ensure_gitignore(tmp_path)
    text = gi.read_text(encoding="utf-8")
    assert text.startswith("node_modules/")
    assert text.count(".env\n") == 1
