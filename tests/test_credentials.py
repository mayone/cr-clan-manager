import json

import keyring.errors
import pytest

import credentials
from credentials import Secret
from exceptions import SecretError

GOOGLE_KEY = ("cr-clan-manager", "google-key")
CR_TOKEN = ("cr-clan-manager", "cr-token")


def test_google_key_round_trips_through_the_keychain(keychain, google_key):
    info = credentials.save_google_key(json.dumps(google_key, indent=2).encode())
    assert info == ("bot@proj.iam.gserviceaccount.com", "abcdef")
    assert json.loads(credentials.load(Secret.GOOGLE_KEY)) == google_key
    assert list(keychain) == [GOOGLE_KEY]


def test_google_key_info_describes_the_saved_key(google_key):
    assert credentials.google_key_info() is None
    credentials.save_google_key(json.dumps(google_key).encode())
    assert credentials.google_key_info() == ("bot@proj.iam.gserviceaccount.com", "abcdef")


def test_cr_token_is_saved_without_surrounding_whitespace(keychain):
    credentials.save_cr_token("  abc.def.ghi\n")
    assert keychain == {CR_TOKEN: "abc.def.ghi"}


def test_missing_secret_loads_as_none():
    assert credentials.load(Secret.CR_TOKEN) is None


@pytest.mark.parametrize(
    "raw",
    [b"", b"not json", b"[]", b"5", b"\xff\xfe\x00", b'{"installed": {"client_id": "x"}}'],
)
def test_file_that_is_not_a_service_account_key_keeps_the_old_key(keychain, raw):
    keychain[GOOGLE_KEY] = "old"
    with pytest.raises(SecretError, match="Not a service account key"):
        credentials.save_google_key(raw)
    assert keychain[GOOGLE_KEY] == "old"


def test_blank_template_is_rejected(keychain, google_key):
    with pytest.raises(SecretError, match="Not a service account key"):
        credentials.save_google_key(json.dumps({**google_key, "private_key": ""}).encode())
    assert keychain == {}


@pytest.mark.parametrize("raw", ["", " \n", "abc\ndef", "abc def"])
def test_empty_or_broken_token_keeps_the_old_token(keychain, raw):
    keychain[CR_TOKEN] = "old"
    with pytest.raises(SecretError, match="empty or contains spaces"):
        credentials.save_cr_token(raw)
    assert keychain[CR_TOKEN] == "old"


def test_denied_keychain_access_becomes_a_secret_error(monkeypatch):
    def deny(*_):
        raise keyring.errors.KeyringLocked("denied")

    monkeypatch.setattr("keyring.get_password", deny)
    monkeypatch.setattr("keyring.set_password", deny)
    with pytest.raises(SecretError, match="Keychain"):
        credentials.load(Secret.CR_TOKEN)
    with pytest.raises(SecretError, match="Keychain"):
        credentials.save_cr_token("abc")
