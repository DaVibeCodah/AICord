"""Python SDK. Runs operations through the `aicord run` subprocess, so the token never enters this process.

Usage:
    from aicord import connect
    bot = connect("<my-bot>")
    print(bot.guild("123").info())
    print(bot.guild("123").channel("456").count_images())

The SDK has no method that returns a token. Results are plain JSON-compatible values.
"""
import json
import os
import subprocess
import sys
from typing import Any

from aicord import config

TIMEOUT_SECONDS = 180


class AICordError(Exception):
    pass


def _parse_ref(ref: str) -> str:
    name = ref.strip()
    if name.startswith("<") and name.endswith(">"):
        name = name[1:-1]
    try:
        config.validate_name(name)
    except config.ConfigError as exc:
        raise AICordError(str(exc)) from None
    return name


class Bot:
    def __init__(self, name: str):
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    def call(self, operation: str, **args: Any) -> Any:
        cmd = [sys.executable, "-m", "aicord.cli", "run", self._name, operation]
        cmd += [f"{k}={v}" for k, v in args.items()]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SECONDS,
                                  env=os.environ.copy(), check=False)
        except subprocess.TimeoutExpired:
            raise AICordError("aicord run timed out") from None
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            raise AICordError("aicord returned invalid output") from None
        if not data.get("ok"):
            raise AICordError(data.get("error", "unknown error"))
        return data["result"]

    def guild(self, guild_id: str) -> "Guild":
        return Guild(self, str(guild_id))

    def list_guilds(self) -> list:
        return self.call("list_guilds")


class Guild:
    def __init__(self, bot: Bot, guild_id: str):
        self._bot = bot
        self.id = guild_id

    def info(self) -> dict:
        return self._bot.call("guild_info", guild_id=self.id)

    def member_count(self) -> dict:
        return self._bot.call("member_count", guild_id=self.id)

    def stats(self) -> dict:
        return self._bot.call("guild_stats", guild_id=self.id)

    def channels(self) -> list:
        return self._bot.call("list_channels", guild_id=self.id)

    def roles(self) -> list:
        return self._bot.call("list_roles", guild_id=self.id)

    def role(self, role_id: str) -> dict:
        return self._bot.call("role_info", guild_id=self.id, role_id=str(role_id))

    def channel(self, channel_id: str) -> "Channel":
        return Channel(self._bot, str(channel_id))


class Channel:
    def __init__(self, bot: Bot, channel_id: str):
        self._bot = bot
        self.id = channel_id

    def info(self) -> dict:
        return self._bot.call("channel_info", channel_id=self.id)

    def messages(self, limit: int = 50) -> list:
        return self._bot.call("list_messages", channel_id=self.id, limit=limit)

    def count_messages(self, max_pages: int = 5) -> dict:
        return self._bot.call("count_messages", channel_id=self.id, max_pages=max_pages)

    def count_images(self, max_pages: int = 5) -> dict:
        return self._bot.call("count_images", channel_id=self.id, max_pages=max_pages)


def connect(ref: str) -> Bot:
    """Return a Bot for a registered name. Accepts 'my-bot' or '<my-bot>'."""
    name = _parse_ref(ref)
    if name not in config.bot_names():
        raise AICordError(f"no bot registered as '{name}'")
    return Bot(name)
