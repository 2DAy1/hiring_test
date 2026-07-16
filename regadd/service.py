from __future__ import annotations

import sqlite3
from collections.abc import Callable

from . import db
from .codes import (
    CW_INPROG,
    CW_WDRAW,
    RG_ADDCLOSE,
    RG_ALRENR,
    RG_DONE,
    RG_DROPCLOSE,
    RG_GRADED,
    RG_HOLD,
    RG_MAXCRD,
    RG_NOPRE,
    RG_NOTENR,
    RG_WAITED,
    is_success,
)


def do_drop(conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str) -> int:
    return _in_transaction(conn, lambda: _drop_without_commit(conn, student_id, sec, yr, sess))


def do_add(conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str) -> int:
    return _in_transaction(conn, lambda: _add_without_commit(conn, student_id, sec, yr, sess))


def do_swap(
    conn: sqlite3.Connection,
    student_id: int,
    dropsec: str,
    addsec: str,
    yr: int,
    sess: str,
) -> int:
    return _in_transaction(
        conn,
        lambda: _swap_without_commit(conn, student_id, dropsec, addsec, yr, sess),
    )


def _in_transaction(conn: sqlite3.Connection, work: Callable[[], int]) -> int:
    try:
        conn.execute("BEGIN")
        result_code = work()
        if is_success(result_code):
            conn.commit()
        else:
            conn.rollback()
        return result_code
    except sqlite3.Error:
        conn.rollback()
        raise


def _swap_without_commit(
    conn: sqlite3.Connection,
    student_id: int,
    dropsec: str,
    addsec: str,
    yr: int,
    sess: str,
) -> int:
    result_code = _drop_without_commit(conn, student_id, dropsec, yr, sess)
    if result_code != RG_DONE:
        return result_code

    return _add_without_commit(conn, student_id, addsec, yr, sess)


def _drop_without_commit(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> int:
    if _has_hold(conn, student_id):
        return RG_HOLD

    if not _drop_open(conn, yr, sess):
        return RG_DROPCLOSE

    grade = db.find_enrollment_grade(conn, student_id, sec, yr, sess)
    if grade is None:
        return RG_NOTENR

    if grade != CW_INPROG and grade != CW_WDRAW:
        return RG_GRADED

    active_count = db.count_enrollments(conn, student_id, yr, sess)

    db.delete_enrollment(conn, student_id, sec, yr, sess)
    db.delete_waitlist(conn, student_id, sec, yr, sess)
    db.decrement_seats_taken(conn, sec, yr, sess)

    taken, cap = _required_seats(conn, sec, yr, sess)
    if taken < cap:
        _promote_wait(conn, sec, yr, sess)

    if active_count == 1:
        db.set_student_enrolled(conn, student_id, "N")

    db.insert_drop_log(conn, student_id, sec, yr, sess)
    return RG_DONE


def _add_without_commit(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> int:
    if _has_hold(conn, student_id):
        return RG_HOLD

    if not _add_open(conn, yr, sess):
        return RG_ADDCLOSE

    course = db.get_section_course(conn, sec, yr, sess)
    if course is None:
        return RG_NOTENR

    if db.find_enrollment_grade(conn, student_id, sec, yr, sess) is not None:
        return RG_ALRENR

    if not _prereq_met(conn, student_id, course):
        return RG_NOPRE

    if _would_exceed_credit_limit(conn, student_id, sec, yr, sess):
        return RG_MAXCRD

    taken, cap = _required_seats(conn, sec, yr, sess)
    if taken >= cap:
        position = db.get_next_wait_position(conn, sec, yr, sess)
        db.insert_waitlist(conn, student_id, sec, yr, sess, position)
        return RG_WAITED

    db.insert_enrollment(conn, student_id, sec, yr, sess, CW_INPROG)
    db.increment_seats_taken(conn, sec, yr, sess)
    db.set_student_enrolled(conn, student_id, "Y")
    return RG_DONE


def _has_hold(conn: sqlite3.Connection, student_id: int) -> bool:
    return db.count_active_holds(conn, student_id) > 0


def _drop_open(conn: sqlite3.Connection, yr: int, sess: str) -> bool:
    return db.get_drop_open_flag(conn, yr, sess) == "Y"


def _add_open(conn: sqlite3.Connection, yr: int, sess: str) -> bool:
    return db.get_add_open_flag(conn, yr, sess) == "Y"


def _would_exceed_credit_limit(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> bool:
    current_credits = db.get_term_credits(conn, student_id, yr, sess)
    section_credits = _required_int(db.get_section_credits(conn, sec, yr, sess), "section credits")
    max_credits = _required_int(db.get_max_credits(conn, yr, sess), "max credits")
    return current_credits + section_credits > max_credits


def _prereq_met(conn: sqlite3.Connection, student_id: int, course: str) -> bool:
    for required_course in db.get_prerequisites(conn, course):
        if not _passed_course(conn, student_id, required_course):
            return False
    return True


def _passed_course(conn: sqlite3.Connection, student_id: int, course: str) -> bool:
    return (
        db.count_course_records_excluding_grades(
            conn, student_id, course, CW_INPROG, CW_WDRAW
        )
        > 0
    )


def _promote_wait(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> int:
    first = db.select_first_waitlist(conn, sec, yr, sess)
    if first is None:
        return 0

    student_id, _position = first
    db.delete_waitlist(conn, student_id, sec, yr, sess)
    db.insert_enrollment(conn, student_id, sec, yr, sess, CW_INPROG)
    db.increment_seats_taken(conn, sec, yr, sess)
    return student_id


def _required_seats(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> tuple[int, int]:
    seats = db.get_seats(conn, sec, yr, sess)
    if seats is None:
        raise sqlite3.DatabaseError("section seats not found")
    return seats


def _required_int(value: int | None, label: str) -> int:
    if value is None:
        raise sqlite3.DatabaseError(f"{label} not found")
    return value
