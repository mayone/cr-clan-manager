import os
import sys

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def keychain(monkeypatch):
    items = {}
    monkeypatch.setattr("keyring.get_password", lambda service, name: items.get((service, name)))
    monkeypatch.setattr(
        "keyring.set_password",
        lambda service, name, value: items.__setitem__((service, name), value),
    )
    return items


@pytest.fixture(scope="session")
def google_key():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return {
        "type": "service_account",
        "project_id": "proj",
        "private_key_id": "abcdef123456",
        "private_key": pem.decode(),
        "client_email": "bot@proj.iam.gserviceaccount.com",
        "client_id": "1",
        "token_uri": "https://oauth2.googleapis.com/token",
    }
