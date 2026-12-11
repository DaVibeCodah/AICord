import httpx
import pytest

from aicord import discord_client as dc
from aicord.discord_client import DiscordClient, DiscordError
from aicord.operations import registry


def make(handler):
    return DiscordClient("FAKE_TOKEN_VALUE", transport=httpx.MockTransport(handler))


def test_auth_header_sent_and_errors_do_not_leak_token():
    seen = {}

    def handler(req):
        seen["auth"] = req.headers["Authorization"]
        return httpx.Response(401, json={"message": "401: Unauthorized"})

    with pytest.raises(DiscordError) as exc:
        make(handler).get("/users/@me")
    assert seen["auth"] == "Bot FAKE_TOKEN_VALUE"
    assert "FAKE_TOKEN_VALUE" not in str(exc.value)
    assert exc.value.status == 401


def test_rate_limit_retries(monkeypatch):
    waits = []
    monkeypatch.setattr(dc.time, "sleep", lambda s: waits.append(s))
    calls = {"n": 0}

    def handler(req):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, json={"retry_after": 0.25})
        return httpx.Response(200, json={"id": "1"})

    assert make(handler).get("/x") == {"id": "1"}
    assert waits == [0.25]


def test_rate_limit_gives_up(monkeypatch):
    monkeypatch.setattr(dc.time, "sleep", lambda s: None)
    with pytest.raises(DiscordError, match="rate limit"):
        make(lambda r: httpx.Response(429, json={"retry_after": 0})).get("/x")


def test_network_error_sanitized():
    def handler(req):
        raise httpx.ConnectError("boom FAKE_TOKEN_VALUE")

    with pytest.raises(DiscordError) as exc:
        make(handler).get("/x")
    assert "FAKE_TOKEN_VALUE" not in str(exc.value)


def test_validate_rejects_user_token():
    def handler(req):
        return httpx.Response(200, json={"id": "9", "username": "human"})

    with pytest.raises(DiscordError, match="user account"):
        dc.validate_bot("FAKE_TOKEN_VALUE", transport=httpx.MockTransport(handler))


def test_count_images_pages_and_counts():
    pages = [
        [{"id": str(100 - i), "attachments": [{"content_type": "image/png"}]} for i in range(100)],
        [{"id": "x", "attachments": [{"content_type": "video/mp4"}]}, {"id": "y", "attachments": []}],
    ]

    def handler(req):
        return httpx.Response(200, json=pages.pop(0))

    with make(handler) as c:
        out = registry.run_operation(c, "count_images", {"channel_id": "1", "max_pages": 5})
    assert out == {"channel_id": "1", "messages_scanned": 102, "image_attachments": 100, "complete": True}


def test_search_guilds_matches_case_insensitively_and_prefers_exact():
    payload = [
        {"id": "1", "name": "Judicium Community"},
        {"id": "2", "name": "Judicium"},
        {"id": "3", "name": "Other Server"},
    ]

    with make(lambda r: httpx.Response(200, json=payload)) as c:
        out = registry.run_operation(c, "search_guilds", {"query": "judicium"})

    assert [guild["id"] for guild in out] == ["2", "1"]


def test_list_messages_includes_embeds():
    payload = [{
        "id": "42",
        "author": {"id": "9"},
        "timestamp": "2026-12-11T12:00:00+00:00",
        "content": "",
        "attachments": [],
        "embeds": [{
            "type": "rich",
            "title": "Raid alert",
            "description": "Suspicious activity detected",
            "url": "https://example.test/alert",
            "color": 16711680,
            "fields": [{"name": "Risk", "value": "High", "inline": True}],
            "footer": {"text": "AICord"},
        }],
    }]

    with make(lambda r: httpx.Response(200, json=payload)) as c:
        out = registry.run_operation(c, "list_messages", {"channel_id": "1", "limit": 1})

    assert out[0]["embeds"] == [{
        "type": "rich",
        "title": "Raid alert",
        "description": "Suspicious activity detected",
        "url": "https://example.test/alert",
        "color": 16711680,
        "fields": [{"name": "Risk", "value": "High", "inline": True}],
        "footer": {"text": "AICord"},
    }]


def test_list_messages_includes_components_v2():
    payload = [{
        "id": "43",
        "author": {"id": "9"},
        "timestamp": "2026-12-11T12:00:00+00:00",
        "content": "",
        "attachments": [],
        "embeds": [],
        "flags": 32768,
        "components": [{
            "type": 17,
            "components": [
                {"type": 10, "content": "Components V2 alert"},
                {"type": 1, "components": [{"type": 2, "label": "Open details", "style": 5}]},
            ],
        }],
    }]

    with make(lambda r: httpx.Response(200, json=payload)) as c:
        out = registry.run_operation(c, "list_messages", {"channel_id": "1", "limit": 1})

    assert out[0]["flags"] == 32768
    assert out[0]["components"] == payload[0]["components"]
    assert out[0]["component_text"] == ["Components V2 alert", "Open details"]


def test_unknown_and_invalid_args():
    c = make(lambda r: httpx.Response(200, json={}))
    with pytest.raises(KeyError):
        registry.run_operation(c, "delete_everything", {})
    with pytest.raises(ValueError, match="missing"):
        registry.run_operation(c, "guild_info", {})
    with pytest.raises(ValueError, match="unexpected"):
        registry.run_operation(c, "bot_info", {"evil": "1"})
