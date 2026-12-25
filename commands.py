from __future__ import annotations

import argparse
import getpass
import os
import sys
from enum import IntEnum, auto
from pathlib import Path

import credentials
import display
from crapi.crapi import CRAPI
from credentials import GoogleKeyInfo, Secret
from exceptions import SecretError
from spreadsheet.spreadsheet import Sheet


class Status(IntEnum):
    OK = auto()
    FAIL = auto()
    QUIT = auto()


def cmd_init(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    sheet.init()
    return Status.OK


def cmd_quit(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    return Status.QUIT


def show_members(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    display.show_members(cr.get_members())
    return Status.OK


def show_race(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    display.show_race(cr.get_race(), cr.get_clan_tag())
    return Status.OK


def show_racelog(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    if args.count is not None:
        display.show_racelog(cr.get_racelog(args.count), cr.get_clan_tag())
    else:
        display.show_racelog(cr.get_racelog(), cr.get_clan_tag())
    return Status.OK


def update_members(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    sheet.update_members()
    return Status.OK


def update_trophy(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    sheet.update_trophies()
    return Status.OK


def update_racelog(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    sheet.update_racelog()
    return Status.OK


def update_donation(args: argparse.Namespace, cr: CRAPI, sheet: Sheet) -> Status:
    if args.date is not None:
        sheet.update_donations(date=args.date)
    else:
        sheet.update_donations()
    return Status.OK


def secret_set_google_key(
    args: argparse.Namespace, cr: CRAPI | None, sheet: Sheet | None
) -> Status:
    path = Path(os.path.expanduser(args.file))
    try:
        raw = path.read_bytes()
    except OSError as err:
        raise SecretError(f"Cannot read the key file: {err.strerror}") from None
    info = credentials.save_google_key(raw)
    print(f"Saved google-key: {_format_google_key(info)}")
    print(f"Delete {path} once the sheet opens")
    _ask_for_restart(cr)
    return Status.OK


def secret_set_cr_token(args: argparse.Namespace, cr: CRAPI | None, sheet: Sheet | None) -> Status:
    if args.extra:
        raise SecretError(
            "Do not put the token on the command line. Paste it at the prompt or pipe it in"
        )
    credentials.save_cr_token(_read_token())
    print("Saved cr-token")
    _ask_for_restart(cr)
    return Status.OK


def secret_status(args: argparse.Namespace, cr: CRAPI | None, sheet: Sheet | None) -> Status:
    info = credentials.google_key_info()
    if info:
        print(f"google-key: {_format_google_key(info)}")
    else:
        print("google-key: missing. Run: python main.py secret set google-key <json file>")
    if credentials.load(Secret.CR_TOKEN):
        print("cr-token: saved")
    else:
        print("cr-token: missing. Run: python main.py secret set cr-token")
    return Status.OK


def _read_token() -> str:
    try:
        return getpass.getpass("CR API token: ") if sys.stdin.isatty() else sys.stdin.read()
    except (EOFError, KeyboardInterrupt):
        raise SecretError("Cancelled. Nothing was saved") from None


def _format_google_key(info: GoogleKeyInfo) -> str:
    return f"{info.client_email} (key {info.key_id_prefix}…)"


def _ask_for_restart(cr: CRAPI | None) -> None:
    if cr is not None:
        print("Restart to use it")
