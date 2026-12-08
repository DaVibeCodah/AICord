import keyring
import pytest

from aicord import credentials, crypto


class NullLike(keyring.backend.KeyringBackend):
    priority = 0


def test_store_load_delete_key():
    key = crypto.generate_key()
    credentials.store_key("bot1", key)
    assert credentials.load_key("bot1") == key
    credentials.delete_key("bot1")
    with pytest.raises(credentials.CredentialStoreError):
        credentials.load_key("bot1")


def test_delete_missing_is_noop():
    credentials.delete_key("nope")


def test_fails_closed_without_secure_backend(monkeypatch):
    monkeypatch.setattr(credentials, "backend_usable", lambda: False)
    with pytest.raises(credentials.CredentialStoreError, match="will not fall back"):
        credentials.store_key("bot1", crypto.generate_key())
