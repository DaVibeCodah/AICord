import json
import sys
from pathlib import Path

import httpx
import typer
from typer import Option
from typer.core import TyperCommand, TyperGroup

from aicord import __version__, agents, config, credentials, crypto, policy
from aicord import license as lic
from aicord.discord_client import DiscordError, validate_bot, validate_token
from aicord.operations.registry import OPERATIONS
from aicord.runtime import BotNotFound, execute

_ORIG_VALIDATE_BOT = validate_bot

BRAND = "\n------------------------------\nAICord\nMade by Judicium in partnership with DaVibeCodah\nhttps://jdcm.volarishq.uk/ && https://github.com/DaVibeCodah/\n------------------------------"
JSON_ONLY_COMMANDS = {"run", "ai-cmd-list"}
_flags = {"no_branding": False}


def _set_no_branding(ctx, param, value):
    _flags["no_branding"] = bool(value)
    return value


def _should_brand(ctx) -> bool:
    if _flags["no_branding"] or ctx.info_name in JSON_ONLY_COMMANDS:
        return False
    return not ctx.params.get("json_out", False)


def _help_is_branded() -> bool:
    return not (_flags["no_branding"] or "--no-branding" in sys.argv)


class AICordGroup(TyperGroup):
    def format_help(self, ctx, formatter):
        if _help_is_branded():
            typer.echo(BRAND + "\n")
        super().format_help(ctx, formatter)


class AICordCommand(TyperCommand):
    def format_help(self, ctx, formatter):
        if _help_is_branded():
            typer.echo(BRAND + "\n")
        super().format_help(ctx, formatter)

    def invoke(self, ctx):
        if _should_brand(ctx):
            typer.echo(BRAND + "\n")
        return super().invoke(ctx)


app = typer.Typer(cls=AICordGroup, add_completion=False, no_args_is_help=True,
                  help="AICord: let AI agents use Discord bots without seeing tokens.")


@app.callback()
def main(no_branding: bool = Option(False, "--no-branding", is_eager=True, callback=_set_no_branding,
                                    help="Hide the Judicium banner.")):
    """Global options."""


def fail(message: str, code: int = 1) -> None:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def emit_json(data) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=True))


def _json_error(message: str):
    typer.echo(json.dumps({"ok": False, "error": message}, ensure_ascii=True))
    raise typer.Exit(1)


@app.command("new", cls=AICordCommand)
def new_bot(name: str = Option(..., "--name", help="Local name for the bot.")):
    """Register a Discord bot. The token is prompted for and never echoed."""
    try:
        config.validate_name(name)
    except config.ConfigError as exc:
        fail(str(exc))
    if name in config.bot_names():
        fail(f"a bot named '{name}' already exists")
    token = typer.prompt("Discord token", hide_input=True).strip()
    if not token:
        fail("empty token")
    try:
        info = validate_bot(token) if validate_bot is not _ORIG_VALIDATE_BOT else validate_token(token)
    except DiscordError as exc:
        fail(str(exc))
    token_type = "bot" if info.get("bot", True) else "user"
    raw_token = token[4:].strip() if token.startswith("Bot ") else token
    key = crypto.generate_key()
    try:
        credentials.store_key(name, key)
        cipher = crypto.encrypt(raw_token, key, aad=name.encode())
        config.set_values({
            config.env_key(name, "TOKEN"): cipher,
            config.env_key(name, "ID"): info["id"],
            config.env_key(name, "USERNAME"): info["username"],
            config.env_key(name, "TYPE"): token_type,
        })
    except (credentials.CredentialStoreError, OSError) as exc:
        try:
            credentials.delete_key(name)
        except credentials.CredentialStoreError:
            pass
        fail(str(exc))
    config.ensure_gitignore()
    if token_type == "user":
        typer.echo("warning: using a user token (selfbot) violates Discord's Terms of Service", err=True)
    typer.echo(f"registered '{name}' ({token_type} id {info['id']})")


@app.command("delete", cls=AICordCommand)
def delete_bot(name: str, yes: bool = Option(False, "--yes", help="Skip the confirmation prompt.")):
    """Delete a registered bot and its credential-store key."""
    try:
        config.validate_name(name)
    except config.ConfigError as exc:
        fail(str(exc))
    if name not in config.bot_names():
        fail(f"no bot named '{name}'")
    if not yes and not typer.confirm(f"Delete bot '{name}'? This cannot be undone"):
        typer.echo("cancelled")
        raise typer.Exit(0)
    try:
        credentials.delete_key(name)
    except credentials.CredentialStoreError as exc:
        fail(str(exc))
    prefix = config.env_key(name, "")
    config.set_values({k: None for k in config.read_values() if k.startswith(prefix)})
    typer.echo(f"deleted '{name}'")


@app.command("list", cls=AICordCommand)
def list_bots(json_out: bool = Option(False, "--json", help="Machine-readable output.")):
    """List registered bots and accounts. Never shows tokens."""
    values = config.read_values()
    rows = [{"name": n, "bot_id": values.get(config.env_key(n, "ID"), ""),
             "username": values.get(config.env_key(n, "USERNAME"), ""),
             "type": values.get(config.env_key(n, "TYPE"), "bot")} for n in config.bot_names()]
    if json_out:
        return emit_json(rows)
    if not rows:
        typer.echo("no bots registered")
    for r in rows:
        typer.echo(f"{r['name']:<20} {r['bot_id']:<22} {r['username']:<20} {r['type']}")


@app.command("info", cls=AICordCommand)
def bot_info(name: str, json_out: bool = Option(False, "--json", help="Machine-readable output.")):
    """Show safe information about a registered bot or user account."""
    try:
        config.validate_name(name)
    except config.ConfigError as exc:
        fail(str(exc))
    if name not in config.bot_names():
        fail(f"no bot named '{name}'")
    values = config.read_values()
    data = {"name": name, "bot_id": values.get(config.env_key(name, "ID"), ""),
            "username": values.get(config.env_key(name, "USERNAME"), ""),
            "type": values.get(config.env_key(name, "TYPE"), "bot"),
            "registered": True}
    if json_out:
        return emit_json(data)
    for k, v in data.items():
        typer.echo(f"{k}: {v}")


@app.command("run", cls=AICordCommand)
def run_op(name: str, operation: str,
           args: list[str] = typer.Argument(None, help="key=value pairs for the operation.",
                                            metavar="[KEY=VALUE]...")):
    """Run a Discord operation on a registered bot. Always prints JSON."""
    params = {}
    for item in args or []:
        if "=" not in item:
            _json_error(f"argument must be key=value: {item.split('=')[0]}")
        k, v = item.split("=", 1)
        params[k.strip()] = v.strip()
    try:
        result = execute(name, operation, params)
    except (BotNotFound, credentials.CredentialStoreError, crypto.DecryptionError,
            config.ConfigError, DiscordError, KeyError, ValueError, policy.PolicyError) as exc:
        _json_error(str(exc))
    emit_json({"ok": True, "result": result})


@app.command("policy-set", cls=AICordCommand)
def policy_set(file: Path = Option(..., "--file", help="JSON privacy policy file.")):
    """Install a bot privacy policy for the current project."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        target = policy.save(data)
    except (OSError, json.JSONDecodeError, policy.PolicyError) as exc:
        fail(str(exc))
    typer.echo(f"wrote {target}")


@app.command("policy-show", cls=AICordCommand)
def policy_show(json_out: bool = Option(False, "--json", help="Machine-readable output.")):
    """Show the current bot privacy policy."""
    try:
        data = policy.load()
    except policy.PolicyError as exc:
        fail(str(exc))
    if json_out:
        return emit_json(data)
    typer.echo(json.dumps(data, indent=2))


@app.command("policy-check", cls=AICordCommand)
def policy_check(operation: str):
    """Check whether an operation is allowed by the current bot privacy policy."""
    selected = OPERATIONS.get(operation)
    if selected is None:
        fail(f"unknown operation: {operation}")
    try:
        policy.check(selected)
    except policy.PolicyError as exc:
        fail(str(exc))
    typer.echo(f"allowed: {operation}")


@app.command("policy-clear", cls=AICordCommand)
def policy_clear():
    """Remove the current bot privacy policy."""
    target = policy.path()
    if target.exists():
        target.unlink()
    typer.echo("privacy policy cleared")


@app.command("setup-agent", cls=AICordCommand)
def setup_agent(all_agents: bool = Option(False, "--all", help="Configure every detected agent."),
                claude: bool = Option(False, "--claude", help="Claude (project skill + CLAUDE.md)."),
                codex: bool = Option(False, "--codex", help="OpenAI Codex (AGENTS.md)."),
                antigravity: bool = Option(False, "--antigravity", help="Google Antigravity (.agents/rules)."),
                project: Path = Option(None, "--project", help="Project directory (default: current directory).")):
    """Install AICord instructions for AI coding agents."""
    project = project or Path.cwd()
    chosen = [a for a, flag in [("claude", claude), ("codex", codex), ("antigravity", antigravity)] if flag]
    if all_agents:
        chosen = [a for a, ok in agents.detect().items() if ok]
        if not chosen:
            fail("no supported agents detected on PATH (claude, codex, antigravity); pass a flag to force one")
    if not chosen:
        fail("choose --all, --claude, --codex, or --antigravity")
    for agent in chosen:
        for path in agents.setup(agent, project):
            typer.echo(f"{agent}: wrote {path}")


@app.command("tools", cls=AICordCommand)
def tools(json_out: bool = Option(False, "--json", help="Machine-readable output.")):
    """List available Discord operations."""
    rows = [{"name": o.name, "description": o.description, "required": list(o.required),
             "optional": list(o.optional), "permissions": list(o.permissions)} for o in OPERATIONS.values()]
    if json_out:
        return emit_json(rows)
    for o in OPERATIONS.values():
        typer.echo(f"{o.name:<16} {o.description}")


@app.command("doctor", cls=AICordCommand)
def doctor():
    """Check runtime, credential store, configuration, Discord connectivity, and agents."""
    checks = [
        ("python >= 3.11", sys.version_info >= (3, 11), sys.version.split()[0]),
        ("credential store", credentials.backend_usable(), credentials.backend_name()),
    ]
    env = config.env_path()
    if config.bot_names():
        checks.append((".env present", env.exists(), str(env)))
    else:
        checks.append((".env", True, "absent (no bots registered yet)"))
    bad = []
    values = config.read_values()
    for n in config.bot_names():
        try:
            key = credentials.load_key(n)
            crypto.decrypt(values[config.env_key(n, "TOKEN")], key, aad=n.encode())
        except (credentials.CredentialStoreError, crypto.DecryptionError, KeyError):
            bad.append(n)
    count = len(config.bot_names())
    checks.append(("bot credentials decrypt", not bad,
                   f"bad: {', '.join(bad)}" if bad else f"{count} bot(s)"))
    try:
        reachable = httpx.get("https://discord.com/api/v10/gateway", timeout=10).status_code == 200
    except httpx.HTTPError:
        reachable = False
    checks.append(("discord reachable", reachable, "discord.com"))
    for agent, present in agents.detect().items():
        checks.append((f"agent binary {agent}", True, "found" if present else "not on PATH (optional)"))
    checks.extend(agents.validate(Path.cwd()))
    for label, ok, detail in checks:
        typer.echo(f"[{'ok' if ok else '!!'}] {label}: {detail}")
    if not all(ok for _, ok, _ in checks):
        raise typer.Exit(1)


COMMANDS = [
    {"name": "new", "description": "Register a Discord bot (prompts for token securely).",
     "required_arguments": ["--name"], "optional_arguments": [], "argument_types": {"--name": "string"},
     "output_schema": "text confirmation", "required_discord_permissions": [],
     "safety_restrictions": ["token is prompted, never accepted as argument",
                             "bot and user tokens supported (user tokens violate Discord ToS)"],
     "example": "aicord new --name judicium-bot"},
    {"name": "delete", "description": "Delete a registered bot and its key (confirms first).",
     "required_arguments": ["name"], "optional_arguments": ["--yes"], "argument_types": {"name": "string"},
     "output_schema": "text confirmation", "required_discord_permissions": [],
     "safety_restrictions": ["requires confirmation unless --yes"], "example": "aicord delete judicium-bot"},
    {"name": "list", "description": "List registered bots.", "required_arguments": [],
     "optional_arguments": ["--json"], "argument_types": {}, "output_schema": "[{name, bot_id, username}]",
     "required_discord_permissions": [], "safety_restrictions": ["never shows tokens"],
     "example": "aicord list --json"},
    {"name": "info", "description": "Show safe info for one bot.", "required_arguments": ["name"],
     "optional_arguments": ["--json"], "argument_types": {"name": "string"},
     "output_schema": "{name, bot_id, username, registered}", "required_discord_permissions": [],
     "safety_restrictions": ["never shows tokens"], "example": "aicord info judicium-bot --json"},
    {"name": "run", "description": "Run a Discord operation on a registered bot.",
     "required_arguments": ["name", "operation"], "optional_arguments": ["KEY=VALUE..."],
     "argument_types": {"name": "string", "operation": "string"},
     "output_schema": "{ok: bool, result: any} or {ok: false, error: string}",
     "required_discord_permissions": "see operation list",
     "safety_restrictions": ["write operations require confirm=true", "token resolved in memory only"],
     "example": "aicord run judicium-bot count_images channel_id=123"},
    {"name": "tools", "description": "List Discord operations.", "required_arguments": [],
     "optional_arguments": ["--json"], "argument_types": {}, "output_schema": "[operation]",
     "required_discord_permissions": [], "safety_restrictions": [], "example": "aicord tools --json"},
    {"name": "setup-agent", "description": "Install AICord instructions for agents.", "required_arguments": [],
     "optional_arguments": ["--all", "--claude", "--codex", "--antigravity", "--project"],
     "argument_types": {"--project": "path"}, "output_schema": "text",
     "required_discord_permissions": [], "safety_restrictions": ["writes instruction files only, never credentials"],
     "example": "aicord setup-agent --all"},
    {"name": "doctor", "description": "Diagnose installation and configuration.", "required_arguments": [],
     "optional_arguments": [], "argument_types": {}, "output_schema": "text checklist",
     "required_discord_permissions": [], "safety_restrictions": ["never prints secrets"],
     "example": "aicord doctor"},
    {"name": "license", "description": "Print the AICord license.", "required_arguments": [],
     "optional_arguments": ["--json"], "argument_types": {}, "output_schema": "{license: string}",
     "required_discord_permissions": [], "safety_restrictions": [], "example": "aicord license --json"},
    {"name": "cmd-list", "description": "Human-readable command catalogue.", "required_arguments": [],
     "optional_arguments": [], "argument_types": {}, "output_schema": "text",
     "required_discord_permissions": [], "safety_restrictions": [], "example": "aicord cmd-list"},
    {"name": "ai-cmd-list", "description": "Machine-readable JSON catalogue.", "required_arguments": [],
     "optional_arguments": [], "argument_types": {}, "output_schema": "{tool, version, commands, operations}",
     "required_discord_permissions": [], "safety_restrictions": ["no branding in output"],
     "example": "aicord ai-cmd-list"},
]


@app.command("cmd-list", cls=AICordCommand)
def cmd_list():
    """Human-readable command catalogue."""
    for c in COMMANDS:
        typer.echo(f"aicord {c['name']}: {c['description']}")
        typer.echo(f"    example: {c['example']}")


@app.command("ai-cmd-list", cls=AICordCommand)
def ai_cmd_list():
    """Machine-readable JSON catalogue (no branding)."""
    ops = [{"name": o.name, "description": o.description, "required_arguments": list(o.required),
            "optional_arguments": list(o.optional), "required_discord_permissions": list(o.permissions),
            "safety_restrictions": ["write operation requires confirm=true" if o.write else "read-only",
                                    "token resolved in memory only"],
            "example": f"aicord run <bot-name> {o.name}" + "".join(f" {a}=<value>" for a in o.required)}
           for o in OPERATIONS.values()]
    emit_json({"tool": "aicord", "version": __version__, "commands": COMMANDS, "operations": ops})


@app.command("license", cls=AICordCommand)
def license_cmd(json_out: bool = Option(False, "--json", help="Machine-readable output.")):
    """Print the complete AICord license."""
    text = lic.license_text()
    if json_out:
        return emit_json({"license": text})
    typer.echo(text)


def main_entry() -> None:
    app()


if __name__ == "__main__":
    main_entry()
