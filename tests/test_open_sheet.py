from unittest.mock import MagicMock

import keyring.errors
import pytest

import cli
from exceptions import SheetError
from spreadsheet import spreadsheet
from spreadsheet.spreadsheet import Sheet

GOOGLE_KEY = ("cr-clan-manager", "google-key")


@pytest.fixture(autouse=True)
def authorize(monkeypatch):
    authorize = MagicMock()
    authorize.return_value.open.side_effect = RuntimeError("offline")
    monkeypatch.setattr(spreadsheet.pygsheets, "authorize", authorize)
    monkeypatch.setattr(spreadsheet.crapi, "CRAPI", MagicMock())
    monkeypatch.setattr(cli, "CRAPI", MagicMock())
    return authorize


def test_sheet_opens_with_the_key_from_the_keychain(keychain, authorize):
    keychain[GOOGLE_KEY] = '{"k": 1}'
    Sheet()
    authorize.assert_called_once_with(service_account_json='{"k": 1}')


def test_without_a_key_google_is_not_contacted(authorize):
    sheet = Sheet()
    authorize.assert_not_called()
    with pytest.raises(SheetError, match="python main.py secret set google-key"):
        sheet.update_members()


def test_update_without_a_key_is_a_one_line_error(capsys):
    assert cli.main(["update", "members"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: No Google key")
    assert "python main.py secret set google-key" in err
    assert err.count("\n") == 1


def test_sheet_that_does_not_open_with_a_saved_key_does_not_ask_for_a_new_key(keychain, capsys):
    keychain[GOOGLE_KEY] = "{}"
    assert cli.main(["update", "members"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Cannot open the sheet")
    assert "secret status" in err
    assert "secret set" not in err


def test_update_with_denied_keychain_access_does_not_ask_for_a_new_key(monkeypatch, capsys):
    def deny(*_):
        raise keyring.errors.KeyringLocked("denied")

    monkeypatch.setattr("keyring.get_password", deny)
    assert cli.main(["update", "members"]) == 1
    assert capsys.readouterr().err.startswith("Error: Cannot access the Keychain")


def test_show_works_without_a_google_key(capsys):
    cli.CRAPI.return_value.get_members.return_value = []
    assert cli.main(["show", "members"]) == 0
    assert "沒有可顯示的成員" in capsys.readouterr().out
