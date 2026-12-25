import io
import json

import keyring.errors
import pytest

import cli

GOOGLE_KEY = ("cr-clan-manager", "google-key")
CR_TOKEN = ("cr-clan-manager", "cr-token")
TOKEN = "eyJh.eyJi.sig"


@pytest.fixture(autouse=True)
def clients_must_not_be_built(monkeypatch):
    def refuse():
        raise AssertionError("client built")

    monkeypatch.setattr(cli, "Sheet", refuse)
    monkeypatch.setattr(cli, "CRAPI", refuse)


@pytest.fixture
def key_file(tmp_path, google_key):
    path = tmp_path / "key.json"
    path.write_text(json.dumps(google_key))
    return path


def pipe(monkeypatch, text, tty=False):
    stdin = io.StringIO(text)
    stdin.isatty = lambda: tty
    monkeypatch.setattr("sys.stdin", stdin)


def run_repl(monkeypatch, *lines):
    inputs = iter([*lines, "quit"])
    monkeypatch.setattr("builtins.input", lambda *_: next(inputs))
    cli.repl(cli.build_parser(), object(), object())


@pytest.mark.parametrize("argv", [["--help"], ["secret", "set", "--help"]])
def test_help_builds_no_clients(capsys, argv):
    assert cli.main(argv) == 0
    assert "secret" in capsys.readouterr().out


def test_set_google_key_describes_the_key_without_printing_it(
    keychain, google_key, key_file, capsys
):
    assert cli.main(["secret", "set", "google-key", str(key_file)]) == 0
    out = capsys.readouterr().out
    assert "bot@proj.iam.gserviceaccount.com" in out
    assert "abcdef" in out
    assert google_key["private_key_id"] not in out
    assert google_key["private_key"].splitlines()[1] not in out
    assert json.loads(keychain[GOOGLE_KEY]) == google_key


def test_set_google_key_asks_the_user_to_delete_the_file_but_keeps_it(key_file, capsys):
    cli.main(["secret", "set", "google-key", str(key_file)])
    assert f"Delete {key_file}" in capsys.readouterr().out
    assert key_file.exists()


def test_set_cr_token_reads_a_pipe_without_echoing_it(keychain, monkeypatch, capsys):
    pipe(monkeypatch, f"{TOKEN}\n")
    assert cli.main(["secret", "set", "cr-token"]) == 0
    assert keychain == {CR_TOKEN: TOKEN}
    assert TOKEN not in "".join(capsys.readouterr())


def test_set_cr_token_uses_a_hidden_prompt_on_a_terminal(keychain, monkeypatch):
    pipe(monkeypatch, "visible", tty=True)
    monkeypatch.setattr("getpass.getpass", lambda *_: TOKEN)
    assert cli.main(["secret", "set", "cr-token"]) == 0
    assert keychain == {CR_TOKEN: TOKEN}


def test_cr_token_on_the_command_line_is_refused_without_echoing_it(keychain, capsys):
    assert cli.main(["secret", "set", "cr-token", TOKEN]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: Do not put the token on the command line")
    assert TOKEN not in captured.out + captured.err
    assert keychain == {}


MISTYPED = [
    ["set", "google-key", '"private_key":', "FAKE"],
    ["set", "cr-token=FAKE"],
    ["set", "cr-token", "--token=FAKE"],
    ["set", "FAKE"],
]


@pytest.mark.parametrize("argv", MISTYPED)
def test_mistyped_command_does_not_print_its_arguments(keychain, capsys, argv):
    assert cli.main(["secret", *argv]) == 1
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: Use one of: secret status")
    assert captured.err.count("\n") == 1
    assert "FAKE" not in captured.out + captured.err
    assert keychain == {}


@pytest.mark.parametrize("argv", MISTYPED)
def test_mistyped_command_in_the_repl_does_not_print_its_arguments(monkeypatch, capsys, argv):
    run_repl(monkeypatch, " ".join(["secret", *argv]))
    captured = capsys.readouterr()
    assert captured.err.startswith("Error: Use one of: secret status")
    assert "FAKE" not in captured.out + captured.err


@pytest.mark.parametrize("cancel", [KeyboardInterrupt, EOFError])
def test_cancelling_the_hidden_prompt_keeps_the_old_token(keychain, monkeypatch, capsys, cancel):
    def interrupted(*_):
        raise cancel

    keychain[CR_TOKEN] = "old"
    pipe(monkeypatch, "", tty=True)
    monkeypatch.setattr("getpass.getpass", interrupted)
    assert cli.main(["secret", "set", "cr-token"]) == 1
    assert capsys.readouterr().err == "Error: Cancelled. Nothing was saved\n"
    assert keychain == {CR_TOKEN: "old"}


def test_status_names_the_command_for_each_missing_secret(capsys):
    assert cli.main(["secret", "status"]) == 0
    out = capsys.readouterr().out
    assert "python main.py secret set google-key" in out
    assert "python main.py secret set cr-token" in out


def test_status_does_not_mix_up_the_two_secrets(keychain, capsys):
    keychain[CR_TOKEN] = TOKEN
    assert cli.main(["secret", "status"]) == 0
    google_key_line, cr_token_line = capsys.readouterr().out.splitlines()
    assert google_key_line.startswith("google-key: missing")
    assert cr_token_line == "cr-token: saved"


def test_status_describes_saved_secrets_without_printing_them(
    keychain, google_key, key_file, capsys
):
    cli.main(["secret", "set", "google-key", str(key_file)])
    keychain[CR_TOKEN] = TOKEN
    capsys.readouterr()
    cli.main(["secret", "status"])
    out = capsys.readouterr().out
    assert "bot@proj.iam.gserviceaccount.com" in out
    assert "missing" not in out
    assert TOKEN not in out
    assert google_key["private_key"].splitlines()[1] not in out


def test_damaged_key_is_rejected_without_printing_it(keychain, google_key, key_file, capsys):
    damaged = google_key["private_key"].replace("-----\n", "-----\nDAMAGED", 1)
    key_file.write_text(json.dumps({**google_key, "private_key": damaged}))
    assert cli.main(["secret", "set", "google-key", str(key_file)]) == 1
    captured = capsys.readouterr()
    assert captured.err == "Error: Not a service account key\n"
    assert "DAMAGED" not in captured.out
    assert keychain == {}


def test_unreadable_path_is_a_one_line_error_without_the_argument(tmp_path, capsys):
    for argument in (
        str(tmp_path / "nope.json"),
        str(tmp_path),
        "~no-such-user/key.json",
        '{"private_key": "FAKE"}',
    ):
        assert cli.main(["secret", "set", "google-key", argument]) == 1
        err = capsys.readouterr().err
        assert err.startswith("Error: Cannot read the key file")
        assert err.count("\n") == 1
        assert argument not in err


def test_denied_keychain_access_is_a_one_line_error(monkeypatch, capsys):
    def deny(*_):
        raise keyring.errors.KeyringLocked("denied")

    monkeypatch.setattr("keyring.get_password", deny)
    assert cli.main(["secret", "status"]) == 1
    err = capsys.readouterr().err
    assert err.startswith("Error: Cannot access the Keychain")
    assert err.count("\n") == 1


def test_repl_expands_the_home_directory_and_asks_for_a_restart(
    keychain, key_file, monkeypatch, capsys
):
    monkeypatch.setenv("HOME", str(key_file.parent))
    run_repl(monkeypatch, "secret set google-key ~/key.json")
    assert GOOGLE_KEY in keychain
    assert "Restart" in capsys.readouterr().out


def test_repl_asks_for_a_restart_after_a_new_token(keychain, monkeypatch, capsys):
    pipe(monkeypatch, TOKEN)
    run_repl(monkeypatch, "secret set cr-token")
    assert keychain == {CR_TOKEN: TOKEN}
    assert "Restart to use it" in capsys.readouterr().out


def test_repl_survives_a_bad_key_file(monkeypatch, capsys):
    run_repl(monkeypatch, "secret set google-key /nope.json", "secret status")
    captured = capsys.readouterr()
    assert "Error: Cannot read the key file" in captured.err
    assert "google-key" in captured.out
