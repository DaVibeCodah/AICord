# AICord

AICord is a local CLI that lets AI coding agents (Claude Code, OpenAI Codex, Google Antigravity)
perform authorized Discord operations through registered bots, without the agent ever seeing
the bot token.

Made by [Judicium](https://jdcm.volarishq.uk/) in partnership with [DaVibeCodah](https://github.com/DaVibeCodah)

## Why

Agents are useful at Discord work (reading channel stats, checking roles), but pasting a bot token
into a prompt, config, or log is a leak. AICord keeps the token encrypted on your machine and
exposes only named operations with JSON output.

## Requirements

- Python 3.11+
- A secure OS credential store:
  - Windows: Windows Credential Manager (built in).
  - Linux: Secret Service / libsecret (GNOME Keyring or KWallet via Secret Service). A desktop
    session or a running `gnome-keyring-daemon` is needed.
- Network access to `discord.com`.
  
## Install with an AI agent

Copy the prompt below and paste it into your agent (Claude Code, Codex, or Antigravity). It needs no edits.

```text
Install AICord from https://github.com/DaVibeCodah/AICord into this project. Show me each command before you run it and wait for my approval. Clone the repo, run `pip install -e .` from the repo folder, then run `aicord doctor`. Then run `aicord setup-agent --all` in this project and report what was written. Do not ask me for a Discord bot token and do not run `aicord new`; I will register the bot myself. Never print, read, or store any token.
```

After the agent finishes, register your bot yourself in a terminal with `aicord new --name <name>`.
## Install (without an AI agent)

Windows (PowerShell):
```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e .
aicord doctor
aicord list
```

Run these commands from the repository root. The editable install registers
the `aicord` command in the active virtual environment.

If PowerShell blocks script activation, use the virtual environment directly:

```powershell
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\aicord.exe list
```

Linux:
```bash
python3.11 -m venv .venv
source .venv/bin/activate
sudo apt install libsecret-1-0 gnome-keyring   # Debian/Ubuntu
python -m pip install -e .
aicord doctor
aicord list
```

Check the install:
```bash
aicord doctor
```

### Install a global launcher

The launcher installs `aicord` into the current user's PATH without requiring a system-wide install.
It also installs the Python OCR extras and Tesseract when the platform package manager is available.

Windows PowerShell:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1
```

Linux:
```bash
chmod +x install.sh
./install.sh
```

Restart the shell after installation, then run `aicord doctor` or `aicord list` from any directory.

## Register a bot

Create a bot in the Discord Developer Portal and copy its token. Then:
```bash
aicord new --name my-bot
```
The token is prompted for without echo, validated against Discord, encrypted, and stored.
Run `aicord list` and `aicord info my-bot` to confirm. Tokens are never printed.

Delete a bot (asks for confirmation):
```bash
aicord delete my-bot
```

## Secure credential storage

- Each bot's token is encrypted with AES-256-GCM. The ciphertext goes into `.env` as
  `AICORD_BOT_<NAME>_TOKEN`. Other `.env` lines are preserved.
- The 256-bit key for each bot is stored in the OS credential store, never beside the ciphertext.
- The token is decrypted in memory only for the duration of one Discord request.
- If no secure credential store is available, AICord refuses to store tokens. It never falls back
  to plaintext.
- `.env` and related files are appended to `.gitignore` (existing entries are kept).

### Threat model

AICord protects against accidental exposure of tokens to AI prompts, source files, logs, and
command output. It does not protect against malicious code running as your OS user, which can
read the credential store. Treat the machine as trusted.

## Self-bot warning

This fork can authenticate with either a normal Discord bot token or a user token.

> [!CAUTION]
> Using a user token to automate a personal Discord account is self-bot behavior. Self-bots violate
> Discord's Terms of Service and can result in account termination, loss of access, or other platform
> enforcement. Use this feature only if you understand and accept those risks.

Do not use it to spam, evade moderation, scrape data at scale, impersonate users, or perform actions
that violate Discord's rules or applicable law.

Self-bot support includes:

- Detecting bot tokens and user tokens during registration.
- Storing the token type alongside the encrypted credential.
- Selecting the correct authorization header at runtime.
- Showing whether a registered account is a bot or user account in `aicord list` and `aicord info`.

This project is provided as-is for experimentation and research. The maintainers do not guarantee
that self-bot behavior is permitted, safe, stable, or compatible with future Discord changes. You
are responsible for reviewing Discord's current Terms of Service and accepting all consequences
before enabling or using user-token support. This is not legal advice.

## Agent setup

All files are written into the project directory (default: current directory; use `--project`).
Locations follow each vendor's documented conventions:

| Agent | Files written | Vendor convention |
|---|---|---|
| Claude Code | `.claude/skills/aicord/SKILL.md`, `CLAUDE.md` block | project skills and project memory |
| OpenAI Codex | `AGENTS.md` block | project instructions |
| Google Antigravity | `.agents/rules/aicord.md` (`trigger: always_on`) | workspace rules |

Shared rules are written to `.aicord/AICORD.md`.

```bash
aicord setup-agent --all            # every agent found on PATH
aicord setup-agent --claude         # or --codex, --antigravity
```

`aicord doctor` validates these files. Agents are told to run `aicord ai-cmd-list` first and to use only the returned commands.

### Claude desktop app

The Claude desktop app does not read project files from disk. To use AICord there, upload the
contents of `.aicord/AICORD.md` as a skill or as project instructions in the app's settings. The
desktop app also needs the `aicord` command to be runnable on the machine where the app executes
tools. This setup was not tested end-to-end in this repository.

### Verification status

The file formats above were checked against the vendors' published documentation. Integration with
live agents was not tested in this environment.

## Commands

| Command | Purpose |
|---|---|
| `aicord new --name <name>` | Register a bot |
| `aicord delete <name>` | Delete a bot and its key |
| `aicord list [--json]` | List bots (no secrets) |
| `aicord info <name> [--json]` | Safe bot info |
| `aicord run <name> <operation> [key=value ...]` | Run an operation, JSON output |
| `aicord tools [--json]` | List operations |
| `aicord setup-agent ...` | Install agent instructions |
| `aicord doctor` | Diagnose installation |
| `aicord cmd-list` | Human command catalogue |
| `aicord ai-cmd-list` | Machine-readable JSON catalogue |
| `aicord license [--json]` | Print the license |

Branding: every human-readable command prints this header once, before its output:

```
AICord
Made by Judicium
https://jdcm.volarishq.uk/
```

It is suppressed by `--no-branding` (a global option, placed before the command), and automatically for
`run`, `ai-cmd-list`, and any command given `--json`, so those outputs stay valid JSON.

Example:
```bash
aicord run my-bot count_images channel_id=123456789012345678 max_pages=5
```

## Discord operations

`bot_info`, `list_guilds`, `guild_info`, `member_count`, `list_channels`, `channel_info`,
`list_messages`, `get_message`, `search_guilds`, `search_messages`, `count_messages`, `count_images`, `list_roles`, `role_info`,
`guild_stats`, `member_info`, `audit_logs`, `create_role`, `remove_role`, `timeout_member`, `send_message`,
`reply_to_message`.

Write operations require `confirm=true`. They also require the corresponding Discord permission and are executed
through the registered bot only.

Image OCR is opt-in and requires the optional OCR dependencies plus a Tesseract installation:

```powershell
python -m pip install -e ".[ocr]"
aicord run judicium list_messages channel_id=CHANNEL_ID limit=10 ocr=true
```

OCR output always includes a warning because recognition can produce false positives or incorrect text. Animated GIFs
are sampled across multiple frames.

## Bot privacy policies

AICord can enforce a project-local privacy policy before an agent uses an operation. The policy must contain an
`allow` list and may contain a `deny` list:

```json
{
  "allow": ["list_messages", "count_messages", "audit_logs"],
  "deny": ["send_message", "timeout_member"]
}
```

Install and inspect a policy:

```powershell
aicord policy-set --file privacy-policy.json
aicord policy-show
aicord policy-check list_messages
```

If no policy is installed, read-only operations remain available and write operations are denied.

Notes on what Discord exposes:
- Member counts are approximate values reported by Discord's guild endpoint. Exact counts need
  privileged intents this version does not request.
- Message counts and image counts page through history, bounded by `max_pages` (max 20 pages of
  100). Results report `complete: false` when the limit stops counting.
- Permission errors (missing View Channel, Read Message History) are reported as errors. AICord
  does not bypass them.
- Rate limits: 429 responses are retried up to 3 times, honoring `retry_after`.

Bot tokens and user tokens are supported. User-token automation is self-bot behavior and carries the
Discord Terms of Service and account-enforcement risks described above.

## JSON output

Success: `{"ok": true, "result": ...}`. Failure: `{"ok": false, "error": "..."}` with exit code 1.
Machine-readable commands print no banner, so their output parses as JSON.

## Troubleshooting

- `no secure OS credential store available`: install and start Secret Service on Linux
  (`gnome-keyring`), or run from a logged-in desktop session. Windows should work by default.
- `Discord rejected the bot token`: regenerate the token in the Developer Portal, then delete and
  re-register the bot.
- `discord reachable` fails in `doctor`: check firewall or proxy access to `discord.com`.
- `Discord denied access`: invite the bot to the guild and grant the permission the operation needs.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

Tests mock Discord and use an in-memory credential backend. No real token is needed.

## License

AICord is under a custom source-available license. Copyright (c) 2026 Judicium, an anonymous organization. See `LICENSE`
(also `aicord license`) and `docs/LICENSE_POLICY.md`. It is not an OSI-approved open source license.

## Python SDK

```python
from aicord import connect

bot = connect("<my-bot>")                       # a registered name; "my-bot" also works
print(bot.guild("123456789").info())
print(bot.guild("123456789").channel("987654321").count_images(max_pages=5))
```

The SDK runs each call as a subprocess (`python -m aicord.cli run ...`) and parses its JSON. The token is
decrypted only inside that subprocess, so it never enters your script's memory. The SDK has no method that
returns a token. Errors raise `AICordError` with the message from AICord, which never contains a token.

Limits: the SDK is not a security boundary against code running as your OS user, which can run
`aicord run` directly. It only prevents accidental exposure through the SDK. Bot names may contain only
lowercase letters, digits, and hyphens, so `<ai_bridge.judicium>` is not a valid name; register the bot as
`ai-bridge-judicium` instead.
