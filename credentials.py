from __future__ import annotations

import json
from enum import Enum
from typing import NamedTuple

import keyring
from google.oauth2 import service_account
from keyring.errors import KeyringError

from exceptions import SecretError

SERVICE = "cr-clan-manager"


class Secret(Enum):
    GOOGLE_KEY = "google-key"
    CR_TOKEN = "cr-token"


class GoogleKeyInfo(NamedTuple):
    client_email: str
    key_id_prefix: str


def load(secret: Secret) -> str | None:
    try:
        return keyring.get_password(SERVICE, secret.value)
    except KeyringError as err:
        raise SecretError(f"Cannot access the Keychain: {err}") from None


def save_google_key(raw: bytes) -> GoogleKeyInfo:
    try:
        key = json.loads(raw)
        service_account.Credentials.from_service_account_info(key)
    except (ValueError, TypeError, AttributeError):
        raise SecretError("Not a service account key") from None
    _save(Secret.GOOGLE_KEY, json.dumps(key))
    return _describe(key)


def save_cr_token(raw: str) -> None:
    token = raw.strip()
    if not token or any(ch.isspace() for ch in token):
        raise SecretError("The CR API token is empty or contains spaces")
    _save(Secret.CR_TOKEN, token)


def google_key_info() -> GoogleKeyInfo | None:
    raw = load(Secret.GOOGLE_KEY)
    return _describe(json.loads(raw)) if raw else None


def _save(secret: Secret, value: str) -> None:
    try:
        keyring.set_password(SERVICE, secret.value, value)
    except KeyringError as err:
        raise SecretError(f"Cannot access the Keychain: {err}") from None


def _describe(key: dict[str, str]) -> GoogleKeyInfo:
    return GoogleKeyInfo(key["client_email"], key.get("private_key_id", "")[:6])
