import keyring
import pytest
from keyring.backend import KeyringBackend


class MemoryBackend(KeyringBackend):
    priority = 1

    def __init__(self):
        self.store = {}

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def get_password(self, service, username):
        return self.store.get((service, username))

    def delete_password(self, service, username):
        from keyring.errors import PasswordDeleteError
        if (service, username) not in self.store:
            raise PasswordDeleteError("missing")
        del self.store[(service, username)]


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch, tmp_path):
    backend = MemoryBackend()
    keyring.set_keyring(backend)
    monkeypatch.setenv("AICORD_ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.chdir(tmp_path)
    yield backend


@pytest.fixture(autouse=True)
def reset_branding_state():
    from aicord import cli
    cli._flags["no_branding"] = False
    yield
    cli._flags["no_branding"] = False
