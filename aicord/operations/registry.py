"""Read-only Discord operations. Each takes a DiscordClient and keyword args; all return JSON-safe dicts."""
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from aicord.discord_client import DiscordClient, DiscordError

MAX_PAGES = 20
PAGE = 100


@dataclass(frozen=True)
class Operation:
    name: str
    description: str
    required: tuple[str, ...]
    optional: tuple[str, ...]
    permissions: tuple[str, ...]
    func: Callable[..., Any] = field(compare=False)


def _bot_info(c: DiscordClient) -> dict:
    me = c.get("/users/@me")
    return {"id": str(me["id"]), "username": me.get("username"), "bot": bool(me.get("bot"))}


def _list_guilds(c: DiscordClient) -> list:
    return [{"id": str(g["id"]), "name": g["name"]} for g in c.get("/users/@me/guilds")]


def _guild_info(c: DiscordClient, guild_id: str) -> dict:
    g = c.get(f"/guilds/{guild_id}", {"with_counts": "true"})
    return {
        "id": str(g["id"]), "name": g["name"],
        "approximate_member_count": g.get("approximate_member_count"),
        "approximate_presence_count": g.get("approximate_presence_count"),
        "owner_id": str(g.get("owner_id", "")),
    }


def _member_count(c: DiscordClient, guild_id: str) -> dict:
    g = c.get(f"/guilds/{guild_id}", {"with_counts": "true"})
    return {"guild_id": str(g["id"]), "approximate_member_count": g.get("approximate_member_count"),
            "note": "approximate value reported by Discord; exact counts need the privileged members intent"}


def _list_channels(c: DiscordClient, guild_id: str) -> list:
    return [{"id": str(ch["id"]), "name": ch.get("name"), "type": ch.get("type"), "parent_id": ch.get("parent_id")}
            for ch in c.get(f"/guilds/{guild_id}/channels")]


def _channel_info(c: DiscordClient, channel_id: str) -> dict:
    ch = c.get(f"/channels/{channel_id}")
    return {"id": str(ch["id"]), "name": ch.get("name"), "type": ch.get("type"),
            "guild_id": str(ch.get("guild_id", "")), "topic": ch.get("topic")}


def _list_messages(c: DiscordClient, channel_id: str, limit: int = 50) -> list:
    limit = max(1, min(int(limit), PAGE))
    msgs = c.get(f"/channels/{channel_id}/messages", {"limit": limit})
    return [{"id": str(m["id"]), "author_id": str(m["author"]["id"]), "timestamp": m.get("timestamp"),
             "content": m.get("content", ""), "attachment_count": len(m.get("attachments", []))} for m in msgs]


def _count_messages(c: DiscordClient, channel_id: str, max_pages: int = 5) -> dict:
    total, before, pages = 0, None, 0
    for pages in range(1, min(int(max_pages), MAX_PAGES) + 1):
        params = {"limit": PAGE, **({"before": before} if before else {})}
        batch = c.get(f"/channels/{channel_id}/messages", params)
        total += len(batch)
        if len(batch) < PAGE:
            return {"channel_id": channel_id, "messages_counted": total, "complete": True}
        before = batch[-1]["id"]
    return {"channel_id": channel_id, "messages_counted": total, "complete": False,
            "note": f"stopped after {pages} pages; increase max_pages to count further"}


def _count_images(c: DiscordClient, channel_id: str, max_pages: int = 5) -> dict:
    images, scanned, before, complete = 0, 0, None, False
    for _ in range(min(int(max_pages), MAX_PAGES)):
        params = {"limit": PAGE, **({"before": before} if before else {})}
        batch = c.get(f"/channels/{channel_id}/messages", params)
        scanned += len(batch)
        for m in batch:
            for att in m.get("attachments", []):
                ctype = att.get("content_type") or ""
                if ctype.startswith("image/"):
                    images += 1
        if len(batch) < PAGE:
            complete = True
            break
        before = batch[-1]["id"]
    return {"channel_id": channel_id, "messages_scanned": scanned, "image_attachments": images, "complete": complete}


def _list_roles(c: DiscordClient, guild_id: str) -> list:
    roles = sorted(c.get(f"/guilds/{guild_id}/roles"), key=lambda r: -r.get("position", 0))
    return [{"id": str(r["id"]), "name": r["name"], "position": r.get("position"),
             "managed": bool(r.get("managed"))} for r in roles]


def _role_info(c: DiscordClient, guild_id: str, role_id: str) -> dict:
    for r in c.get(f"/guilds/{guild_id}/roles"):
        if str(r["id"]) == str(role_id):
            return {"id": str(r["id"]), "name": r["name"], "position": r.get("position"),
                    "mentionable": bool(r.get("mentionable")), "managed": bool(r.get("managed"))}
    raise DiscordError("role not found in guild", status=404)


def _guild_stats(c: DiscordClient, guild_id: str) -> dict:
    info = _guild_info(c, guild_id)
    channels = _list_channels(c, guild_id)
    roles = c.get(f"/guilds/{guild_id}/roles")
    text_channels = [ch for ch in channels if ch["type"] in (0, 5)]
    return {"guild_id": info["id"], "name": info["name"], "approximate_member_count": info["approximate_member_count"],
            "channel_count": len(channels), "text_channel_count": len(text_channels),
            "role_count": len(roles)}


OPERATIONS: dict[str, Operation] = {op.name: op for op in [
    Operation("bot_info", "Show the bot's own identity.", (), (), (), _bot_info),
    Operation("list_guilds", "List guilds the bot is in.", (), (), (), _list_guilds),
    Operation("guild_info", "Get guild details and approximate counts.", ("guild_id",), (), (), _guild_info),
    Operation("member_count", "Get approximate member count for a guild.", ("guild_id",), (), (), _member_count),
    Operation("list_channels", "List channels in a guild.", ("guild_id",), (), ("View Channels",), _list_channels),
    Operation("channel_info", "Get channel details.", ("channel_id",), (), ("View Channels",), _channel_info),
    Operation("list_messages", "List recent messages in a channel (max 100).", ("channel_id",), ("limit",),
              ("View Channel", "Read Message History"), _list_messages),
    Operation("count_messages", "Count messages in a channel by paging (bounded by max_pages).",
              ("channel_id",), ("max_pages",), ("View Channel", "Read Message History"), _count_messages),
    Operation("count_images", "Count image attachments in a channel by paging (bounded by max_pages).",
              ("channel_id",), ("max_pages",), ("View Channel", "Read Message History"), _count_images),
    Operation("list_roles", "List roles in a guild.", ("guild_id",), (), (), _list_roles),
    Operation("role_info", "Get details for one role.", ("guild_id", "role_id"), (), (), _role_info),
    Operation("guild_stats", "Basic guild statistics.", ("guild_id",), (), (), _guild_stats),
]}


def run_operation(client: DiscordClient, name: str, args: dict) -> Any:
    op = OPERATIONS.get(name)
    if op is None:
        raise KeyError(f"unknown operation: {name}")
    missing = [a for a in op.required if a not in args]
    if missing:
        raise ValueError(f"missing required argument(s): {', '.join(missing)}")
    allowed = set(op.required) | set(op.optional)
    extra = [a for a in args if a not in allowed]
    if extra:
        raise ValueError(f"unexpected argument(s): {', '.join(extra)}")
    return op.func(client, **args)
