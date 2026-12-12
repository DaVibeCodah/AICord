"""Executes an operation for a registered bot. The decrypted token exists only inside this function."""
from aicord import config, credentials, crypto, policy
from aicord.discord_client import DiscordClient
from aicord.operations.registry import OPERATIONS, run_operation


class BotNotFound(Exception):
    pass


def execute(name: str, operation: str, args: dict) -> object:
    config.validate_name(name)
    selected = OPERATIONS.get(operation)
    if selected is None:
        raise KeyError(f"unknown operation: {operation}")
    policy.check(selected)
    values = config.read_values()
    cipher = values.get(config.env_key(name, "TOKEN"))
    if not cipher:
        raise BotNotFound(f"no bot registered as '{name}'")
    key = credentials.load_key(name)
    token = crypto.decrypt(cipher, key, aad=name.encode())
    token_type = values.get(config.env_key(name, "TYPE"), "bot")
    if token_type == "user":
        raw_token = token[4:].strip() if token.startswith("Bot ") else token
        with DiscordClient(raw_token, is_bot=False) as client:
            return run_operation(client, operation, args)
    with DiscordClient(token) as client:
        return run_operation(client, operation, args)
