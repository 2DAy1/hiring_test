from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(path: str | Path) -> sqlite3.Connection:
    db_path = Path(path)
    if str(path) != ":memory:" and not db_path.exists():
        raise sqlite3.OperationalError(f"database does not exist: {path}")
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def find_enrollment_grade(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> str | None:
    row = conn.execute(
        """
        SELECT grade
        FROM cw_rec
        WHERE id = ? AND sec = ? AND yr = ? AND sess = ?
        """,
        (student_id, sec, yr, sess),
    ).fetchone()
    return None if row is None else row[0]


def count_enrollments(
    conn: sqlite3.Connection, student_id: int, yr: int, sess: str
) -> int:
    row = conn.execute(
        """
        SELECT count(*)
        FROM cw_rec
        WHERE id = ? AND yr = ? AND sess = ?
        """,
        (student_id, yr, sess),
    ).fetchone()
    return int(row[0])


def get_seats(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> tuple[int, int] | None:
    row = conn.execute(
        """
        SELECT seats_taken, seats_cap
        FROM sec_rec
        WHERE sec_no = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    ).fetchone()
    return None if row is None else (int(row[0]), int(row[1]))


def count_active_holds(conn: sqlite3.Connection, student_id: int) -> int:
    row = conn.execute(
        """
        SELECT count(*)
        FROM reg_hold_rec
        WHERE id = ? AND active = 'Y'
        """,
        (student_id,),
    ).fetchone()
    return int(row[0])


def get_drop_open_flag(conn: sqlite3.Connection, yr: int, sess: str) -> str | None:
    row = conn.execute(
        """
        SELECT drop_open
        FROM acad_cal_rec
        WHERE yr = ? AND sess = ?
        """,
        (yr, sess),
    ).fetchone()
    return None if row is None else row[0]


def get_add_open_flag(conn: sqlite3.Connection, yr: int, sess: str) -> str | None:
    row = conn.execute(
        """
        SELECT add_open
        FROM acad_cal_rec
        WHERE yr = ? AND sess = ?
        """,
        (yr, sess),
    ).fetchone()
    return None if row is None else row[0]


def delete_enrollment(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> None:
    conn.execute(
        """
        DELETE FROM cw_rec
        WHERE id = ? AND sec = ? AND yr = ? AND sess = ?
        """,
        (student_id, sec, yr, sess),
    )


def delete_waitlist(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str
) -> None:
    conn.execute(
        """
        DELETE FROM rgwait_rec
        WHERE id = ? AND sec = ? AND yr = ? AND sess = ?
        """,
        (student_id, sec, yr, sess),
    )


def decrement_seats_taken(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> None:
    conn.execute(
        """
        UPDATE sec_rec
        SET seats_taken = seats_taken - 1
        WHERE sec_no = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    )


def increment_seats_taken(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> None:
    conn.execute(
        """
        UPDATE sec_rec
        SET seats_taken = seats_taken + 1
        WHERE sec_no = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    )


def select_first_waitlist(
    conn: sqlite3.Connection, sec: str, yr: int, sess: str
) -> tuple[int, int] | None:
    row = conn.execute(
        """
        SELECT id, position
        FROM rgwait_rec
        WHERE sec = ? AND yr = ? AND sess = ?
        ORDER BY position
        LIMIT 1
        """,
        (sec, yr, sess),
    ).fetchone()
    return None if row is None else (int(row[0]), int(row[1]))


def set_student_enrolled(conn: sqlite3.Connection, student_id: int, enrolled: str) -> None:
    conn.execute(
        """
        UPDATE stu_rec
        SET enrolled = ?
        WHERE id = ?
        """,
        (enrolled, student_id),
    )


def insert_drop_log(conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str) -> None:
    conn.execute(
        """
        INSERT INTO drop_log_rec (id, sec, yr, sess)
        VALUES (?, ?, ?, ?)
        """,
        (student_id, sec, yr, sess),
    )


def get_max_credits(conn: sqlite3.Connection, yr: int, sess: str) -> int | None:
    row = conn.execute(
        """
        SELECT max_credits
        FROM acad_cal_rec
        WHERE yr = ? AND sess = ?
        """,
        (yr, sess),
    ).fetchone()
    return None if row is None else int(row[0])


def get_term_credits(conn: sqlite3.Connection, student_id: int, yr: int, sess: str) -> int:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(sec_rec.credits), 0)
        FROM cw_rec, sec_rec
        WHERE cw_rec.id = ?
          AND cw_rec.yr = ?
          AND cw_rec.sess = ?
          AND sec_rec.sec_no = cw_rec.sec
          AND sec_rec.yr = cw_rec.yr
          AND sec_rec.sess = cw_rec.sess
        """,
        (student_id, yr, sess),
    ).fetchone()
    return int(row[0])


def get_section_course(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> str | None:
    row = conn.execute(
        """
        SELECT crs_no
        FROM sec_rec
        WHERE sec_no = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    ).fetchone()
    return None if row is None else row[0]


def get_section_credits(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> int | None:
    row = conn.execute(
        """
        SELECT credits
        FROM sec_rec
        WHERE sec_no = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    ).fetchone()
    return None if row is None else int(row[0])


def count_course_records_excluding_grades(
    conn: sqlite3.Connection,
    student_id: int,
    course: str,
    excluded_grade_1: str,
    excluded_grade_2: str,
) -> int:
    row = conn.execute(
        """
        SELECT count(*)
        FROM cw_rec, sec_rec
        WHERE cw_rec.id = ?
          AND sec_rec.sec_no = cw_rec.sec
          AND sec_rec.yr = cw_rec.yr
          AND sec_rec.sess = cw_rec.sess
          AND sec_rec.crs_no = ?
          AND cw_rec.grade != ?
          AND cw_rec.grade != ?
        """,
        (student_id, course, excluded_grade_1, excluded_grade_2),
    ).fetchone()
    return int(row[0])


def get_prerequisites(conn: sqlite3.Connection, course: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT req_crs_no
        FROM prereq_rec
        WHERE crs_no = ?
        """,
        (course,),
    ).fetchall()
    return [row[0] for row in rows]


def get_next_wait_position(conn: sqlite3.Connection, sec: str, yr: int, sess: str) -> int:
    row = conn.execute(
        """
        SELECT COALESCE(MAX(position), 0) + 1
        FROM rgwait_rec
        WHERE sec = ? AND yr = ? AND sess = ?
        """,
        (sec, yr, sess),
    ).fetchone()
    return int(row[0])


def insert_waitlist(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str, position: int
) -> None:
    conn.execute(
        """
        INSERT INTO rgwait_rec (id, sec, yr, sess, position)
        VALUES (?, ?, ?, ?, ?)
        """,
        (student_id, sec, yr, sess, position),
    )


def insert_enrollment(
    conn: sqlite3.Connection, student_id: int, sec: str, yr: int, sess: str, grade: str
) -> None:
    conn.execute(
        """
        INSERT INTO cw_rec (id, sec, yr, sess, grade)
        VALUES (?, ?, ?, ?, ?)
        """,
        (student_id, sec, yr, sess, grade),
    )
