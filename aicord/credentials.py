"""Per-bot encryption keys in the OS credential store. Fails closed, never falls back to plaintext."""
import base64

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from aicord import crypto

SERVICE = "aicord"


class CredentialStoreError(Exception):
    pass


def backend_name() -> str:
    return type(keyring.get_keyring()).__module__ + "." + type(keyring.get_keyring()).__name__


def backend_usable() -> bool:
    backend = keyring.get_keyring()
    module = type(backend).__module__
    return getattr(backend, "priority", 1) > 0 and "fail" not in module and "null" not in module


def _ensure_backend() -> None:
    if not backend_usable():
        raise CredentialStoreError(
            "no secure OS credential store available (Windows Credential Manager or "
            "Linux Secret Service/libsecret required). AICord will not fall back to plaintext."
        )


def _account(name: str) -> str:
    return f"bot:{name}"


def store_key(name: str, key: bytes) -> None:
    _ensure_backend()
    try:
        keyring.set_password(SERVICE, _account(name), base64.b64encode(key).decode("ascii"))
    except KeyringError as exc:
        raise CredentialStoreError("failed to write key to OS credential store") from exc


def load_key(name: str) -> bytes:
    _ensure_backend()
    try:
        value = keyring.get_password(SERVICE, _account(name))
    except KeyringError as exc:
        raise CredentialStoreError("failed to read key from OS credential store") from exc
    if value is None:
        raise CredentialStoreError(f"no key found for bot '{name}'")
    key = base64.b64decode(value)
    if len(key) != crypto.KEY_BYTES:
        raise CredentialStoreError("stored key has invalid length")
    return key


def delete_key(name: str) -> None:
    _ensure_backend()
    try:
        keyring.delete_password(SERVICE, _account(name))
    except PasswordDeleteError:
        pass
    except KeyringError as exc:
        raise CredentialStoreError("failed to delete key from OS credential store") from exc
