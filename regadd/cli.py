from __future__ import annotations

import os
import sqlite3
import sys
from collections.abc import Sequence

from . import db, service
from .codes import DB_ERROR_MESSAGE, is_success, message_for

USAGE = """Usage:
  python -m regadd [--db PATH] drop <id> <sec> <yr> <sess>
  python -m regadd [--db PATH] add  <id> <sec> <yr> <sess>
  python -m regadd [--db PATH] swap <id> <dropsec> <addsec> <yr> <sess>

Database selection:
  Use --db PATH, or omit --db and set REGADD_DB. If both are present, --db wins.
"""


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    db_path, command_args = _parse_db(args)
    if db_path is None or not _valid_command_shape(command_args):
        return _usage_exit()

    try:
        conn = db.connect(db_path)
    except sqlite3.Error:
        return _database_error_exit()

    try:
        result_code = _run_command(conn, command_args)
    except (ValueError, IndexError):
        return _usage_exit()
    except sqlite3.Error:
        return _database_error_exit()
    finally:
        conn.close()

    print(message_for(result_code))
    return 0 if is_success(result_code) else 1


def _parse_db(args: list[str]) -> tuple[str | None, list[str]]:
    if args[:1] == ["--db"]:
        if len(args) < 2:
            return None, args
        return args[1], args[2:]
    return os.environ.get("REGADD_DB"), args


def _valid_command_shape(args: list[str]) -> bool:
    if len(args) == 5 and args[0] in {"drop", "add"}:
        return True
    if len(args) == 6 and args[0] == "swap":
        return True
    return False


def _run_command(conn: sqlite3.Connection, args: list[str]) -> int:
    if args[0] == "drop":
        student_id, year = _parse_student_and_year(args[1], args[3])
        return service.do_drop(conn, student_id, args[2], year, args[4])

    if args[0] == "add":
        student_id, year = _parse_student_and_year(args[1], args[3])
        return service.do_add(conn, student_id, args[2], year, args[4])

    student_id, year = _parse_student_and_year(args[1], args[4])
    return service.do_swap(conn, student_id, args[2], args[3], year, args[5])


def _parse_student_and_year(student_id: str, year: str) -> tuple[int, int]:
    return int(student_id), int(year)


def _usage_exit() -> int:
    _usage()
    return 2


def _database_error_exit() -> int:
    print(DB_ERROR_MESSAGE)
    return 2


def _usage() -> None:
    print(USAGE, file=sys.stderr, end="")
