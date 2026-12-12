"""Minimal Discord REST client. Token lives only in memory and is never included in errors."""
import time

import httpx

from aicord import __version__

API = "https://discord.com/api/v10"
MAX_RETRIES = 3
MAX_WAIT = 30.0
USER_AGENT = f"AICord ({'https://jdcm.volarishq.uk'}, {__version__})"


class DiscordError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class DiscordClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None, is_bot: bool = True):
        self._token = token
        self._is_bot = is_bot
        auth = f"Bot {token}" if is_bot else token
        self._http = httpx.Client(
            base_url=API,
            timeout=15.0,
            transport=transport,
            headers={"Authorization": auth, "User-Agent": USER_AGENT},
        )

    def close(self) -> None:
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def get(self, path: str, params: dict | None = None):
        return self._request("GET", path, params=params)

    def post(self, path: str, payload: dict, params: dict | None = None):
        return self._request("POST", path, params=params, json=payload)

    def patch(self, path: str, payload: dict, params: dict | None = None):
        return self._request("PATCH", path, params=params, json=payload)

    def delete(self, path: str, params: dict | None = None):
        return self._request("DELETE", path, params=params)

    def download(self, url: str) -> bytes:
        try:
            resp = self._http.get(url)
        except httpx.HTTPError as exc:
            raise DiscordError(f"network error downloading attachment: {type(exc).__name__}") from None
        if resp.status_code >= 400:
            raise DiscordError(f"attachment download failed (HTTP {resp.status_code})", status=resp.status_code)
        return resp.content

    def _request(self, method: str, path: str, params: dict | None = None, json: dict | None = None):
        retries = 0
        while True:
            try:
                resp = self._http.request(method, path, params=params, json=json)
            except httpx.HTTPError as exc:
                raise DiscordError(f"network error contacting Discord: {type(exc).__name__}") from None
            if resp.status_code == 429 and retries < MAX_RETRIES:
                retries += 1
                time.sleep(min(_retry_after(resp), MAX_WAIT))
                continue
            if resp.status_code >= 400:
                raise DiscordError(_describe(resp, is_bot=self._is_bot), status=resp.status_code)
            if not resp.content:
                return None
            return resp.json()


def _retry_after(resp: httpx.Response) -> float:
    try:
        return float(resp.json().get("retry_after", 1))
    except (ValueError, AttributeError):
        return 1.0


def _describe(resp: httpx.Response, is_bot: bool = True) -> str:
    messages = {
        401: "Discord rejected the bot token (unauthorized)" if is_bot else "Discord rejected the token (unauthorized)",
        403: ("Discord denied access (missing bot permission or not in guild)"
              if is_bot else "Discord denied access (missing permission or not in guild)"),
        404: "Discord resource not found",
        429: "Discord rate limit still active after retries",
    }
    if resp.status_code in messages:
        return messages[resp.status_code]
    return f"Discord API error (HTTP {resp.status_code})"


def validate_token(token: str, transport: httpx.BaseTransport | None = None) -> dict:
    """Return safe identity info for either a bot token or a user token."""
    cleaned = token.strip()
    if cleaned.startswith("Bot "):
        cleaned = cleaned[4:].strip()
    try:
        with DiscordClient(cleaned, transport=transport, is_bot=True) as client:
            me = client.get("/users/@me")
        return {"id": str(me["id"]), "username": me.get("username", ""), "bot": bool(me.get("bot"))}
    except DiscordError as exc:
        if exc.status != 401:
            raise
    with DiscordClient(cleaned, transport=transport, is_bot=False) as client:
        me = client.get("/users/@me")
    return {"id": str(me["id"]), "username": me.get("username", ""), "bot": bool(me.get("bot"))}


def validate_bot(token: str, transport: httpx.BaseTransport | None = None) -> dict:
    """Return safe bot identity info. Raises DiscordError for invalid or user tokens."""
    with DiscordClient(token, transport=transport) as client:
        me = client.get("/users/@me")
    if not me.get("bot"):
        raise DiscordError("token belongs to a user account; only bot tokens are supported")
    return {"id": str(me["id"]), "username": me.get("username", "")}
