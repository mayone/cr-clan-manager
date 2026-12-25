from __future__ import annotations

import argparse
import contextlib
import io
import sys
from collections.abc import Sequence

import commands
from commands import Status
from crapi.crapi import CRAPI
from exceptions import SecretError, SheetError
from spreadsheet.spreadsheet import Sheet


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cr-clan-manager",
        description="CR Clan Statistics Managing System",
    )
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    p_init = subparsers.add_parser("init", help="Initialize (setup) the sheet")
    p_init.set_defaults(func=commands.cmd_init)

    p_quit = subparsers.add_parser("quit", help="Quit the REPL")
    p_quit.set_defaults(func=commands.cmd_quit)

    p_show = subparsers.add_parser("show", help="Show information of clan")
    show_subs = p_show.add_subparsers(dest="show_cmd", required=True)

    show_subs.add_parser("members", help="Show all clan members").set_defaults(
        func=commands.show_members
    )
    show_subs.add_parser("race", help="Show current river race").set_defaults(
        func=commands.show_race
    )
    p_show_racelog = show_subs.add_parser("racelog", help="Show racelog (specified number)")
    p_show_racelog.add_argument(
        "count", type=int, nargs="?", default=None, help="Number of records to show"
    )
    p_show_racelog.set_defaults(func=commands.show_racelog)

    p_update = subparsers.add_parser("update", help="Update content of sheet")
    update_subs = p_update.add_subparsers(dest="update_cmd", required=True)

    update_subs.add_parser("members", help="Update members of clan").set_defaults(
        func=commands.update_members
    )
    update_subs.add_parser("trophy", help="Update trophies of members").set_defaults(
        func=commands.update_trophy
    )
    update_subs.add_parser("racelog", help="Update racelog").set_defaults(
        func=commands.update_racelog
    )
    p_update_donation = update_subs.add_parser(
        "donation", help="Update donations of members (specified date)"
    )
    p_update_donation.add_argument("date", nargs="?", default=None, help="Date in YYYYMMDD format")
    p_update_donation.set_defaults(func=commands.update_donation)

    p_secret = subparsers.add_parser("secret", help="Manage secrets in the macOS Keychain")
    secret_subs = p_secret.add_subparsers(dest="secret_cmd", required=True)

    secret_subs.add_parser("status", help="Show which secrets are saved").set_defaults(
        func=commands.secret_status
    )
    p_secret_set = secret_subs.add_parser("set", help="Save a secret")
    secret_set_subs = p_secret_set.add_subparsers(dest="secret_name", required=True)

    p_google_key = secret_set_subs.add_parser(
        "google-key", help="Save the key of the Google service account"
    )
    p_google_key.add_argument("file", help="JSON key file from the Google Cloud console")
    p_google_key.set_defaults(func=commands.secret_set_google_key)

    p_cr_token = secret_set_subs.add_parser(
        "cr-token", help="Save the CR API token (from a hidden prompt or a pipe)"
    )
    p_cr_token.add_argument("extra", nargs="*", help=argparse.SUPPRESS)
    p_cr_token.set_defaults(func=commands.secret_set_cr_token)

    return parser


def run_once(
    parser: argparse.ArgumentParser,
    argv: Sequence[str],
    cr: CRAPI,
    sheet: Sheet,
) -> Status:
    ns = _parse_args(parser, argv)
    return ns.func(ns, cr, sheet)


def repl(parser: argparse.ArgumentParser, cr: CRAPI, sheet: Sheet) -> None:
    while True:
        print("❯ ", end="")
        tokens = input().split()
        try:
            status = run_once(parser, tokens, cr, sheet)
        except SystemExit:
            continue
        except (SecretError, SheetError) as err:
            _print_error(err)
            continue
        if status == Status.QUIT:
            break


def main(argv: Sequence[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    parser = build_parser()

    try:
        if not argv:
            print("CR Clan Statistics Managing System")
            repl(parser, CRAPI(), Sheet())
            return 0

        ns = _parse_args(parser, argv)
        cr, sheet = (None, None) if ns.cmd == "secret" else (CRAPI(), Sheet())
        status = ns.func(ns, cr, sheet)
    except SystemExit as exc:
        code = exc.code
        return code if isinstance(code, int) else 1
    except (SecretError, SheetError) as err:
        _print_error(err)
        return 1
    return 0 if status == Status.OK else 1


def _parse_args(parser: argparse.ArgumentParser, argv: Sequence[str]) -> argparse.Namespace:
    if not argv or argv[0] != "secret":
        return parser.parse_args(argv)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            return parser.parse_args(argv)
    except SystemExit as exc:
        if exc.code == 0:
            raise
        raise SecretError(
            "Use one of: secret status, secret set google-key <json file>, secret set cr-token"
        ) from None


def _print_error(err: Exception) -> None:
    print(f"Error: {err}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
