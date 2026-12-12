"""Reads and writes AICord entries in .env while preserving every other line."""
import os
import re
from pathlib import Path

NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
BOT_PREFIX = "AICORD_BOT_"


class ConfigError(Exception):
    pass


def validate_name(name: str) -> str:
    if not NAME_RE.fullmatch(name or ""):
        raise ConfigError("bot name must be 1-32 chars: lowercase letters, digits, or '-'")
    return name


def env_path() -> Path:
    return Path(os.environ.get("AICORD_ENV_FILE", Path.cwd() / ".env"))


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def _key_of(line: str) -> str | None:
    s = line.strip()
    if not s or s.startswith("#") or "=" not in s:
        return None
    return s.split("=", 1)[0].strip()


def read_values(path: Path | None = None) -> dict[str, str]:
    values = {}
    for line in _lines(path or env_path()):
        key = _key_of(line)
        if key:
            values[key] = line.split("=", 1)[1].strip()
    return values


def bot_names(path: Path | None = None) -> list[str]:
    names = []
    for key in read_values(path):
        if key.startswith(BOT_PREFIX) and key.endswith("_TOKEN"):
            names.append(key[len(BOT_PREFIX):-len("_TOKEN")].lower().replace("_", "-"))
    return sorted(names)


def env_key(name: str, field: str) -> str:
    return f"{BOT_PREFIX}{name.upper().replace('-', '_')}_{field}"


def set_values(updates: dict[str, str | None], path: Path | None = None) -> None:
    """Set keys; None removes a key. Unrelated lines and variables are kept untouched."""
    path = path or env_path()
    out, seen = [], set()
    for line in _lines(path):
        key = _key_of(line)
        if key in updates:
            seen.add(key)
            if updates[key] is not None:
                out.append(f"{key}={updates[key]}")
            continue
        out.append(line)
    out.extend(f"{k}={v}" for k, v in updates.items() if k not in seen and v is not None)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("\n".join(out) + ("\n" if out else ""), encoding="utf-8")
    os.replace(tmp, path)


def ensure_gitignore(directory: Path | None = None) -> None:
    gi = (directory or Path.cwd()) / ".gitignore"
    existing = gi.read_text(encoding="utf-8").splitlines() if gi.exists() else []
    missing = [e for e in (".env", ".env.*", "*.tmp") if e not in existing]
    if missing:
        with gi.open("a", encoding="utf-8") as fh:
            if existing and existing[-1].strip():
                fh.write("\n")
            fh.write("# AICord secrets\n" + "\n".join(missing) + "\n")
