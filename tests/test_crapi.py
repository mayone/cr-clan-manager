import json

import pytest
import requests

from crapi.crapi import CRAPI
from utils.singleton import Singleton

CR_TOKEN = ("cr-clan-manager", "cr-token")


@pytest.fixture
def cr(keychain, monkeypatch):
    keychain[CR_TOKEN] = "abc.def.ghi"
    monkeypatch.setattr("crapi.crapi.load_dotenv", lambda **_: None)
    monkeypatch.setenv("CR_CLAN_TAG", "#CLAN")
    monkeypatch.setenv("CRAPI_TOKEN", "stale")
    monkeypatch.setattr(Singleton, "_instances", {})
    return CRAPI()


@pytest.fixture
def answer(monkeypatch):
    sent = []

    def configure(status, payload):
        def send(_session, request, **_):
            sent.append(request)
            response = requests.Response()
            response.status_code = status
            response._content = json.dumps(payload).encode()
            return response

        monkeypatch.setattr(requests.Session, "send", send)
        return sent

    return configure


def test_requests_go_to_the_proxy_with_the_keychain_token(cr, answer):
    sent = answer(200, {"items": [{"tag": "#P"}]})
    assert cr.get_members() == [{"tag": "#P"}]
    (request,) = sent
    assert request.url == "https://proxy.royaleapi.dev/v1/clans/%23CLAN/members"
    assert request.headers["Authorization"] == "Bearer abc.def.ghi"


def test_a_token_left_in_the_environment_is_not_used(keychain, cr, answer):
    keychain.clear()
    Singleton._instances.clear()
    sent = answer(403, {"reason": "accessDenied"})
    CRAPI().get_members()
    assert "stale" not in sent[0].headers["Authorization"]


def test_403_is_not_retried_and_says_what_to_check(cr, answer, capsys):
    sent = answer(403, {"reason": "accessDenied.invalidIp"})
    assert cr.get_members() is None
    assert len(sent) == 1
    out = capsys.readouterr().out
    assert "python main.py secret status" in out
    assert "45.79.218.79" in out
    assert "Restart" in out
    assert "abc.def.ghi" not in out


def test_other_errors_do_not_blame_the_token(cr, answer, capsys):
    answer(503, {"reason": "inMaintenance"})
    assert cr.get_members() is None
    out = capsys.readouterr().out
    assert "503" in out
    assert "secret status" not in out
