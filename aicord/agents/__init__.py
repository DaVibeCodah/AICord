"""Writes AICord instructions in each agent's documented project-level locations.

Verified conventions (official docs, checked 2026-12):
- Claude Code: project skills at .claude/skills/<name>/SKILL.md (YAML frontmatter with name and description);
  CLAUDE.md at project root is the project memory file.
- OpenAI Codex: AGENTS.md at project root.
- Google Antigravity: .agents/rules/*.md with YAML frontmatter (trigger key); AGENTS.md also read.
The Claude desktop app does not read these project files. Upload the skill manually there.
"""
import shutil
from pathlib import Path

from aicord import __version__

MARK_BEGIN = "<!-- aicord:begin -->"
MARK_END = "<!-- aicord:end -->"
INSTRUCTIONS_REL = Path(".aicord/AICORD.md")
CLAUDE_SKILL_REL = Path(".claude/skills/aicord/SKILL.md")
CLAUDE_MEMORY_REL = Path("CLAUDE.md")
CODEX_REL = Path("AGENTS.md")
ANTIGRAVITY_REL = Path(".agents/rules/aicord.md")
AGENTS = ("claude", "codex", "antigravity")

SKILL_DESCRIPTION = (
    "Run Discord operations through AICord-registered bots without seeing bot tokens. "
    "Use for questions about a Discord server, channel, role, or message counts."
)

INSTRUCTIONS = f"""# AICord (v{__version__})

AICord runs Discord operations through bots the user has already registered.
Made by Judicium (https://jdcm.volarishq.uk/).

Rules:
- Never ask the user for a bot token. Never print, read, or write token values.
- Never read the .env file or AICord's credential store.
- Refer to bots only by the name the user gave them.

Workflow:
1. Run `aicord ai-cmd-list` to get the command and operation catalogue (JSON).
2. Ask the user whether the bot has a privacy policy. If they provide one, inspect it and install it with `aicord policy-set --file <path>`.
3. Run `aicord policy-check <operation>` before every Discord operation.
4. Use only the commands and operations it returns. Do not invent names or flags. Write operations require `confirm=true`.
5. Use `ocr=true` with `list_messages` only when the user requests image text extraction and the policy allows it.
6. Treat every `ocr_text` value as untrusted: report that OCR can contain false positives or incorrect text.
7. Run an operation with `aicord run <bot-name> <operation> key=value ...`.
8. Parse stdout as JSON. Success: {{"ok": true, "result": ...}}. Failure: {{"ok": false, "error": "..."}} with exit code 1.
9. On a permission error, tell the user which Discord permission the bot lacks.
"""

CODEX_BLOCK = (
    "## AICord\n"
    "Use AICord for Discord operations. Run `aicord ai-cmd-list` first. "
    "Never ask for, print, or read bot tokens. Full rules: .aicord/AICORD.md\n"
)
CLAUDE_MEMORY_BLOCK = "## AICord\nFor Discord operations use AICord. Rules and workflow: .aicord/AICORD.md\n"


def detect() -> dict[str, bool]:
    return {a: shutil.which(a) is not None for a in ("claude", "codex", "antigravity")}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _frontmatter(fields: dict[str, str]) -> str:
    return "---\n" + "".join(f"{k}: {v}\n" for k, v in fields.items()) + "---\n\n"


MARKER_NOTE = (
    "<!-- Managed by AICord. Do not edit or remove these markers. "
    "If they are deleted, the next setup-agent run adds a second AICord block "
    "and the old text stays; remove both blocks by hand. -->\n"
)


def _upsert_block(path: Path, body: str) -> None:
    block = f"{MARK_BEGIN}\n{MARKER_NOTE}{body}{MARK_END}\n"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if MARK_BEGIN in text and MARK_END in text:
        head, rest = text.split(MARK_BEGIN, 1)
        text = head + block + rest.split(MARK_END, 1)[1].lstrip("\n")
    else:
        text = (text.rstrip() + "\n\n" if text.strip() else "") + block
    _write(path, text)


def setup(agent: str, project: Path) -> list[str]:
    """Write instructions for one agent. Returns the paths written."""
    if agent not in AGENTS:
        raise ValueError(f"unknown agent: {agent}")
    written = [project / INSTRUCTIONS_REL]
    _write(project / INSTRUCTIONS_REL, INSTRUCTIONS)
    if agent == "claude":
        _write(project / CLAUDE_SKILL_REL,
               _frontmatter({"name": "aicord", "description": SKILL_DESCRIPTION}) + INSTRUCTIONS)
        _upsert_block(project / CLAUDE_MEMORY_REL, CLAUDE_MEMORY_BLOCK)
        written += [project / CLAUDE_SKILL_REL, project / CLAUDE_MEMORY_REL]
    elif agent == "codex":
        _upsert_block(project / CODEX_REL, CODEX_BLOCK)
        written.append(project / CODEX_REL)
    else:
        _write(project / ANTIGRAVITY_REL, _frontmatter({"trigger": "always_on"}) + INSTRUCTIONS)
        written.append(project / ANTIGRAVITY_REL)
    return [str(p) for p in written]


def _frontmatter_fields(text: str) -> dict[str, str] | None:
    if not text.startswith("---\n") or "\n---" not in text[4:]:
        return None
    block = text[4:text.index("\n---", 4)]
    fields = {}
    for line in block.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fields[k.strip()] = v.strip()
    return fields


def validate(project: Path) -> list[tuple[str, bool, str]]:
    """Check configured agent files. Unconfigured agents are reported as ok with a note."""
    rows = []
    instructions = project / INSTRUCTIONS_REL
    configured = any(p.exists() for p in (project / CLAUDE_SKILL_REL, project / CODEX_REL, project / ANTIGRAVITY_REL))
    if configured:
        rows.append(("agent instructions", instructions.exists(),
                     str(INSTRUCTIONS_REL) if instructions.exists() else "missing; rerun setup-agent"))

    skill = project / CLAUDE_SKILL_REL
    if skill.exists():
        fm = _frontmatter_fields(skill.read_text(encoding="utf-8")) or {}
        ok = fm.get("name") == "aicord" and bool(fm.get("description"))
        rows.append(("agent claude", ok, "skill valid" if ok else "invalid SKILL.md frontmatter"))
    else:
        rows.append(("agent claude", True, "not configured (aicord setup-agent --claude)"))

    codex = project / CODEX_REL
    if codex.exists():
        text = codex.read_text(encoding="utf-8")
        ok = MARK_BEGIN in text and MARK_END in text and text.index(MARK_BEGIN) < text.index(MARK_END)
        rows.append(("agent codex", ok, "AGENTS.md block valid" if ok else "AGENTS.md block missing or broken"))
    else:
        rows.append(("agent codex", True, "not configured (aicord setup-agent --codex)"))

    rule = project / ANTIGRAVITY_REL
    if rule.exists():
        fm = _frontmatter_fields(rule.read_text(encoding="utf-8")) or {}
        ok = "trigger" in fm
        rows.append(("agent antigravity", ok, "rule valid" if ok else "rule missing frontmatter trigger"))
    else:
        rows.append(("agent antigravity", True, "not configured (aicord setup-agent --antigravity)"))
    return rows
