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
    write: bool = False


def _bot_info(c: DiscordClient) -> dict:
    me = c.get("/users/@me")
    return {"id": str(me["id"]), "username": me.get("username"), "bot": bool(me.get("bot"))}


def _list_guilds(c: DiscordClient) -> list:
    return [{"id": str(g["id"]), "name": g["name"]} for g in c.get("/users/@me/guilds")]


def _search_guilds(c: DiscordClient, query: str, exact: str = "false") -> list:
    needle = query.casefold().strip()
    if not needle:
        raise ValueError("query cannot be empty")
    guilds = _list_guilds(c)
    matches = [guild for guild in guilds if needle in guild["name"].casefold()]
    if str(exact).lower() == "true":
        matches = [guild for guild in matches if guild["name"].casefold() == needle]
    else:
        matches.sort(key=lambda guild: (guild["name"].casefold() != needle, guild["name"].casefold()))
    return matches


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


def _serialize_embed(embed: dict) -> dict:
    """Return the useful, JSON-safe parts of a Discord message embed."""
    result = {
        key: embed[key]
        for key in ("type", "title", "description", "url", "timestamp", "color")
        if embed.get(key) is not None
    }
    for key in ("author", "footer", "image", "thumbnail", "video", "provider"):
        value = embed.get(key)
        if value:
            result[key] = value
    fields = embed.get("fields")
    if fields:
        result["fields"] = [
            {key: field[key] for key in ("name", "value", "inline") if key in field}
            for field in fields
        ]
    return result


def _component_text(component: dict) -> list[str]:
    """Extract human-readable text from legacy and Components V2 payloads."""
    text = []
    for key in ("content", "label", "placeholder", "description"):
        value = component.get(key)
        if isinstance(value, str) and value:
            text.append(value)
    for field in component.get("fields", []):
        if isinstance(field, dict):
            for key in ("name", "value"):
                value = field.get(key)
                if isinstance(value, str) and value:
                    text.append(value)
    for option in component.get("options", []):
        if isinstance(option, dict):
            for key in ("label", "description"):
                value = option.get(key)
                if isinstance(value, str) and value:
                    text.append(value)
    for child in component.get("components", []):
        if isinstance(child, dict):
            text.extend(_component_text(child))
    accessory = component.get("accessory")
    if isinstance(accessory, dict):
        text.extend(_component_text(accessory))
    return text


def _ocr_image(c: DiscordClient, attachment: dict) -> str:
    try:
        from io import BytesIO
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise ValueError("OCR requires optional dependencies; install with 'pip install -e .[ocr]'") from exc
    try:
        image = Image.open(BytesIO(c.download(attachment["url"])))
        frames = []
        if getattr(image, "format", "") == "GIF" and getattr(image, "n_frames", 1) > 1:
            frame_count = image.n_frames
            indexes = sorted({round(index * (frame_count - 1) / min(frame_count, 6)) for index in range(min(frame_count, 6))})
            for index in indexes:
                image.seek(index)
                frames.append(image.convert("RGB"))
        else:
            frames.append(image)
        texts = []
        for frame in frames:
            text = pytesseract.image_to_string(frame).strip()
            if text and text not in texts:
                texts.append(text)
        return "\n\n".join(texts)
    except Exception as exc:
        raise ValueError(f"OCR failed for attachment '{attachment.get('filename', 'image')}'") from exc


def _serialize_attachments(c: DiscordClient, attachments: list, ocr: bool) -> list:
    result = []
    for attachment in attachments:
        item = {key: attachment.get(key) for key in ("id", "filename", "content_type", "size", "width", "height", "url")
                if attachment.get(key) is not None}
        content_type = attachment.get("content_type") or ""
        if ocr and content_type.startswith("image/"):
            item["ocr_text"] = _ocr_image(c, attachment)
            item["ocr_warning"] = "OCR may contain false positives or incorrect text. Verify against the original image."
        result.append(item)
    return result


def _list_messages(c: DiscordClient, channel_id: str, limit: int = 50, ocr: str = "false") -> list:
    limit = max(1, min(int(limit), PAGE))
    ocr_enabled = str(ocr).lower() == "true"
    msgs = c.get(f"/channels/{channel_id}/messages", {"limit": limit})
    result = []
    for m in msgs:
        components = m.get("components", [])
        attachments = m.get("attachments", [])
        result.append({"id": str(m["id"]), "author_id": str(m["author"]["id"]), "timestamp": m.get("timestamp"),
                       "content": m.get("content", ""), "attachment_count": len(attachments),
                       "attachments": _serialize_attachments(c, attachments, ocr_enabled),
                       "embeds": [_serialize_embed(embed) for embed in m.get("embeds", [])],
                       "flags": m.get("flags", 0), "components": components,
                       "component_text": [text for component in components if isinstance(component, dict)
                                          for text in _component_text(component)]})
    return result


def _serialize_message(m: dict) -> dict:
    components = m.get("components", [])
    return {"id": str(m["id"]), "channel_id": str(m.get("channel_id", "")),
            "author_id": str(m["author"]["id"]), "timestamp": m.get("timestamp"),
            "content": m.get("content", ""), "attachment_count": len(m.get("attachments", [])),
            "embeds": [_serialize_embed(embed) for embed in m.get("embeds", [])],
            "flags": m.get("flags", 0), "components": components,
            "component_text": [text for component in components if isinstance(component, dict)
                               for text in _component_text(component)]}


def _get_message(c: DiscordClient, channel_id: str, message_id: str) -> dict:
    return _serialize_message(c.get(f"/channels/{channel_id}/messages/{message_id}"))


def _search_messages(c: DiscordClient, guild_id: str, content: str | None = None, channel_id: str | None = None,
                     author_id: str | None = None, before: str | None = None, after: str | None = None,
                     limit: int = 25, max_pages: int = 1) -> dict:
    params = {"limit": max(1, min(int(limit), PAGE))}
    for key, value in (("content", content), ("channel_id", channel_id), ("author_id", author_id),
                       ("min_id", after), ("max_id", before)):
        if value:
            params[key] = value
    pages = max(1, min(int(max_pages), MAX_PAGES))
    messages = []
    total_results = 0
    for _ in range(pages):
        data = c.get(f"/guilds/{guild_id}/messages/search", params)
        total_results = data.get("total_results", total_results)
        batch = data.get("messages", [])
        messages.extend(_serialize_message(m[0] if isinstance(m, list) else m) for m in batch)
        if len(batch) < int(params["limit"]):
            break
        last_id = messages[-1]["id"] if messages else None
        if not last_id:
            break
        params["max_id"] = last_id
    return {"guild_id": str(guild_id), "total_results": total_results, "messages": messages}


def _member_info(c: DiscordClient, guild_id: str, user_id: str) -> dict:
    member = c.get(f"/guilds/{guild_id}/members/{user_id}")
    user = member.get("user", {})
    return {"guild_id": str(guild_id), "user_id": str(user.get("id", user_id)),
            "username": user.get("username"), "global_name": user.get("global_name"),
            "bot": bool(user.get("bot")), "joined_at": member.get("joined_at"),
            "roles": [str(role_id) for role_id in member.get("roles", [])],
            "communication_disabled_until": member.get("communication_disabled_until"),
            "nick": member.get("nick")}


def _audit_logs(c: DiscordClient, guild_id: str, limit: int = 50, user_id: str | None = None,
                action_type: str | None = None, before: str | None = None, after: str | None = None) -> dict:
    params = {"limit": max(1, min(int(limit), 100))}
    for key, value in (("user_id", user_id), ("action_type", action_type), ("before", before), ("after", after)):
        if value:
            params[key] = value
    data = c.get(f"/guilds/{guild_id}/audit-logs", params)
    return {"guild_id": str(guild_id), "entries": data.get("audit_log_entries", []),
            "users": data.get("users", []), "webhooks": data.get("webhooks", [])}


def _require_confirmation(confirm: str) -> None:
    if str(confirm).lower() != "true":
        raise ValueError("write operation requires confirm=true")


def _create_role(c: DiscordClient, guild_id: str, name: str, confirm: str, permissions: str = "0",
                color: str = "0", hoist: str = "false", mentionable: str = "false") -> dict:
    _require_confirmation(confirm)
    payload = {"name": name, "permissions": str(permissions), "color": int(color, 0),
               "hoist": str(hoist).lower() == "true", "mentionable": str(mentionable).lower() == "true"}
    return c.post(f"/guilds/{guild_id}/roles", payload)


def _remove_role(c: DiscordClient, guild_id: str, role_id: str, confirm: str) -> dict:
    _require_confirmation(confirm)
    c.delete(f"/guilds/{guild_id}/roles/{role_id}")
    return {"guild_id": str(guild_id), "role_id": str(role_id), "deleted": True}


def _timeout_member(c: DiscordClient, guild_id: str, user_id: str, confirm: str,
                    until: str | None = None, duration_seconds: str | None = None) -> dict:
    _require_confirmation(confirm)
    if not until and not duration_seconds:
        raise ValueError("timeout requires until or duration_seconds")
    if until and duration_seconds:
        raise ValueError("timeout accepts either until or duration_seconds, not both")
    if duration_seconds:
        from datetime import datetime, timedelta, timezone
        until = (datetime.now(timezone.utc) + timedelta(seconds=int(duration_seconds))).isoformat()
    return c.patch(f"/guilds/{guild_id}/members/{user_id}", {"communication_disabled_until": until})


def _send_message(c: DiscordClient, channel_id: str, content: str, confirm: str) -> dict:
    _require_confirmation(confirm)
    return c.post(f"/channels/{channel_id}/messages", {"content": content})


def _reply_to_message(c: DiscordClient, channel_id: str, message_id: str, content: str, confirm: str) -> dict:
    _require_confirmation(confirm)
    return c.post(f"/channels/{channel_id}/messages", {"content": content,
                                                        "message_reference": {"message_id": message_id}})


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
    Operation("search_guilds", "Search the bot's guilds by name.", ("query",), ("exact",), (), _search_guilds),
    Operation("guild_info", "Get guild details and approximate counts.", ("guild_id",), (), (), _guild_info),
    Operation("member_count", "Get approximate member count for a guild.", ("guild_id",), (), (), _member_count),
    Operation("list_channels", "List channels in a guild.", ("guild_id",), (), ("View Channels",), _list_channels),
    Operation("channel_info", "Get channel details.", ("channel_id",), (), ("View Channels",), _channel_info),
    Operation("get_message", "Get one message including embeds and Components V2.", ("channel_id", "message_id"), (),
              ("View Channel", "Read Message History"), _get_message),
    Operation("list_messages", "List recent messages in a channel (max 100).", ("channel_id",), ("limit", "ocr"),
              ("View Channel", "Read Message History"), _list_messages),
    Operation("search_messages", "Search messages in a guild with pagination.", ("guild_id",),
              ("content", "channel_id", "author_id", "before", "after", "limit", "max_pages"),
              ("View Channels", "Read Message History"), _search_messages),
    Operation("count_messages", "Count messages in a channel by paging (bounded by max_pages).",
              ("channel_id",), ("max_pages",), ("View Channel", "Read Message History"), _count_messages),
    Operation("count_images", "Count image attachments in a channel by paging (bounded by max_pages).",
              ("channel_id",), ("max_pages",), ("View Channel", "Read Message History"), _count_images),
    Operation("list_roles", "List roles in a guild.", ("guild_id",), (), (), _list_roles),
    Operation("role_info", "Get details for one role.", ("guild_id", "role_id"), (), (), _role_info),
    Operation("guild_stats", "Basic guild statistics.", ("guild_id",), (), (), _guild_stats),
    Operation("member_info", "Get member details and roles.", ("guild_id", "user_id"), (), ("View Server Insights",), _member_info),
    Operation("audit_logs", "Read guild audit log entries.", ("guild_id",), ("limit", "user_id", "action_type", "before", "after"),
              ("View Audit Log",), _audit_logs),
    Operation("create_role", "Create a guild role.", ("guild_id", "name", "confirm"),
              ("permissions", "color", "hoist", "mentionable"), ("Manage Roles",), _create_role, True),
    Operation("remove_role", "Delete a guild role.", ("guild_id", "role_id", "confirm"), (), ("Manage Roles",), _remove_role, True),
    Operation("timeout_member", "Timeout a guild member.", ("guild_id", "user_id", "confirm"),
              ("until", "duration_seconds"), ("Moderate Members",), _timeout_member, True),
    Operation("send_message", "Send a message to a channel.", ("channel_id", "content", "confirm"), (),
              ("View Channel", "Send Messages"), _send_message, True),
    Operation("reply_to_message", "Reply to a message.", ("channel_id", "message_id", "content", "confirm"), (),
              ("View Channel", "Send Messages"), _reply_to_message, True),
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
