import json
from pathlib import Path


class PolicyError(Exception):
    pass


def path(project: Path | None = None) -> Path:
    return (project or Path.cwd()) / ".aicord" / "policy.json"


def load(project: Path | None = None) -> dict:
    target = path(project)
    if not target.exists():
        return {"allow": [], "deny": [], "source": None}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PolicyError(f"invalid policy file: {exc}") from None
    if not isinstance(data, dict):
        raise PolicyError("policy must be a JSON object")
    allow = data.get("allow", [])
    deny = data.get("deny", [])
    if not isinstance(allow, list) or not all(isinstance(item, str) for item in allow):
        raise PolicyError("policy allow must be a list of operation names")
    if not isinstance(deny, list) or not all(isinstance(item, str) for item in deny):
        raise PolicyError("policy deny must be a list of operation names")
    return {**data, "allow": allow, "deny": deny, "source": str(target)}


def save(data: dict, project: Path | None = None) -> Path:
    target = path(project)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return target


def check(operation, project: Path | None = None) -> None:
    data = load(project)
    name = operation.name
    if name in data["deny"]:
        raise PolicyError(f"operation '{name}' is denied by the bot privacy policy")
    if name not in data["allow"]:
        if not data["allow"] and not operation.write:
            return
        raise PolicyError(f"operation '{name}' is not allowed by the bot privacy policy")
