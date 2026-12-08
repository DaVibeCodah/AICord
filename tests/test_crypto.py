import pytest

from aicord import crypto


def test_roundtrip():
    key = crypto.generate_key()
    cipher = crypto.encrypt("secret-value", key, aad=b"bot")
    assert "secret-value" not in cipher
    assert crypto.decrypt(cipher, key, aad=b"bot") == "secret-value"


def test_wrong_key_or_aad_fails():
    key = crypto.generate_key()
    cipher = crypto.encrypt("x", key, aad=b"a")
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(cipher, crypto.generate_key(), aad=b"a")
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt(cipher, key, aad=b"b")


def test_tampering_detected():
    key = crypto.generate_key()
    cipher = list(crypto.encrypt("x", key))
    cipher[-3] = "A" if cipher[-3] != "A" else "B"
    with pytest.raises(crypto.DecryptionError):
        crypto.decrypt("".join(cipher), key)


def test_nonce_unique():
    key = crypto.generate_key()
    assert crypto.encrypt("x", key) != crypto.encrypt("x", key)
