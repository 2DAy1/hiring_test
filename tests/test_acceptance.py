from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "data" / "schema.sqlite.sql"
SEED = ROOT / "data" / "seed.sqlite.sql"
DB_ERROR = "A database error occurred. No changes were made."


class AcceptanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "regadd.sqlite"
        conn = sqlite3.connect(self.db_path)
        conn.executescript(SCHEMA.read_text(encoding="utf-8"))
        conn.executescript(SEED.read_text(encoding="utf-8"))
        conn.commit()
        conn.close()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_regadd(self, *args: object) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "regadd", "--db", str(self.db_path), *map(str, args)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

    def run_module(
        self, args: list[object], env: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "regadd", *map(str, args)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
            env=env,
        )

    def assert_outcome(self, args: tuple[object, ...], message: str, status: int) -> None:
        result = self.run_regadd(*args)
        self.assertEqual(result.stdout, message + "\n", result.stderr)
        self.assertEqual(result.returncode, status, result.stderr)

    def scalar(self, sql: str, params: tuple[object, ...] = ()) -> object:
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql, params).fetchone()[0]
        finally:
            conn.close()

    def rows(self, sql: str, params: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
        conn = sqlite3.connect(self.db_path)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def enrollment_grade(self, student_id: int, sec: str, yr: int = 2024, sess: str = "S") -> str | None:
        rows = self.rows(
            "SELECT grade FROM cw_rec WHERE id = ? AND sec = ? AND yr = ? AND sess = ?",
            (student_id, sec, yr, sess),
        )
        return None if not rows else rows[0][0]

    def enrollment_count(self, student_id: int, sec: str, yr: int = 2024, sess: str = "S") -> int:
        return int(
            self.scalar(
                "SELECT count(*) FROM cw_rec WHERE id = ? AND sec = ? AND yr = ? AND sess = ?",
                (student_id, sec, yr, sess),
            )
        )

    def waitlist(self, sec: str, yr: int = 2024, sess: str = "S") -> list[tuple[int, int]]:
        return [
            (int(student_id), int(position))
            for student_id, position in self.rows(
                """
                SELECT id, position
                FROM rgwait_rec
                WHERE sec = ? AND yr = ? AND sess = ?
                ORDER BY position
                """,
                (sec, yr, sess),
            )
        ]

    def seats_taken(self, sec: str, yr: int = 2024, sess: str = "S") -> int:
        return int(
            self.scalar(
                "SELECT seats_taken FROM sec_rec WHERE sec_no = ? AND yr = ? AND sess = ?",
                (sec, yr, sess),
            )
        )

    def student_enrolled(self, student_id: int) -> str:
        return str(self.scalar("SELECT enrolled FROM stu_rec WHERE id = ?", (student_id,)))

    def drop_logs(self) -> list[tuple[int, str, int, str]]:
        return [
            (int(student_id), str(sec), int(yr), str(sess))
            for student_id, sec, yr, sess in self.rows(
                "SELECT id, sec, yr, sess FROM drop_log_rec ORDER BY rowid"
            )
        ]

    def execute_sql(self, sql: str, params: tuple[object, ...] = ()) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def test_s1_drop_promotes_first_waitlisted_student(self) -> None:
        self.assert_outcome(("drop", 1001, "CS101-01", 2024, "S"), "Done.", 0)
        self.assertIsNone(self.enrollment_grade(1001, "CS101-01"))
        self.assertEqual(self.enrollment_grade(1005, "CS101-01"), "  ")
        self.assertEqual(self.waitlist("CS101-01"), [(1006, 2)])
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.student_enrolled(1001), "Y")
        self.assertEqual(self.drop_logs(), [(1001, "CS101-01", 2024, "S")])

    def test_s2_drop_last_course_sets_student_inactive(self) -> None:
        self.assert_outcome(("drop", 1002, "CS101-02", 2024, "S"), "Done.", 0)
        self.assertIsNone(self.enrollment_grade(1002, "CS101-02"))
        self.assertEqual(self.seats_taken("CS101-02"), 4)
        self.assertEqual(self.student_enrolled(1002), "N")
        self.assertEqual(self.drop_logs(), [(1002, "CS101-02", 2024, "S")])

    def test_s3_drop_rejects_active_hold_before_enrollment_lookup(self) -> None:
        self.assert_outcome(
            ("drop", 1003, "CS101-01", 2024, "S"),
            "Cannot proceed: student has a registration hold.",
            1,
        )
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2)])
        self.assertEqual(self.student_enrolled(1003), "Y")
        self.assertEqual(self.drop_logs(), [])

    def test_s4_drop_rejects_posted_grade(self) -> None:
        self.assert_outcome(
            ("drop", 1004, "CS101-01", 2024, "S"),
            "Cannot drop: a grade has already been posted.",
            1,
        )
        self.assertEqual(self.enrollment_grade(1004, "CS101-01"), "A ")
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2)])
        self.assertEqual(self.drop_logs(), [])

    def test_s5_drop_rejects_closed_drop_window_before_enrollment_mutation(self) -> None:
        self.assert_outcome(
            ("drop", 1001, "HX999-01", 2023, "F"),
            "Cannot drop: the drop deadline has passed.",
            1,
        )
        self.assertEqual(self.enrollment_grade(1001, "HX999-01", 2023, "F"), "  ")
        self.assertEqual(self.seats_taken("HX999-01", 2023, "F"), 3)
        self.assertEqual(self.drop_logs(), [])

    def test_s6_drop_rejects_missing_enrollment(self) -> None:
        self.assert_outcome(
            ("drop", 1007, "CS101-02", 2024, "S"),
            "Student is not enrolled in that section.",
            1,
        )
        self.assertEqual(self.enrollment_count(1007, "CS101-02"), 0)
        self.assertEqual(self.seats_taken("CS101-02"), 5)
        self.assertEqual(self.drop_logs(), [])

    def test_s7_add_inserts_enrollment_and_increments_seats(self) -> None:
        self.assert_outcome(("add", 1007, "CS101-02", 2024, "S"), "Done.", 0)
        self.assertEqual(self.enrollment_grade(1007, "CS101-02"), "  ")
        self.assertEqual(self.seats_taken("CS101-02"), 6)
        self.assertEqual(self.student_enrolled(1007), "Y")
        self.assertEqual(self.waitlist("CS101-02"), [])
        self.assertEqual(self.drop_logs(), [])

    def test_s8_add_rejects_missing_cs_prerequisite(self) -> None:
        self.assert_outcome(
            ("add", 1007, "CS201-01", 2024, "S"),
            "Cannot add: prerequisites are not satisfied.",
            1,
        )
        self.assertEqual(self.enrollment_count(1007, "CS201-01"), 0)
        self.assertEqual(self.seats_taken("CS201-01"), 10)
        self.assertEqual(self.waitlist("CS201-01"), [])

    def test_s9_add_checks_prerequisite_before_full_section(self) -> None:
        self.assert_outcome(
            ("add", 1007, "PHIL300-1", 2024, "S"),
            "Cannot add: prerequisites are not satisfied.",
            1,
        )
        self.assertEqual(self.enrollment_count(1007, "PHIL300-1"), 0)
        self.assertEqual(self.seats_taken("PHIL300-1"), 1)
        self.assertEqual(self.waitlist("PHIL300-1"), [])

    def test_s10_add_places_qualified_student_on_empty_waitlist(self) -> None:
        self.assert_outcome(
            ("add", 1008, "PHIL300-1", 2024, "S"),
            "Section full -- student placed on the waitlist.",
            0,
        )
        self.assertEqual(self.enrollment_count(1008, "PHIL300-1"), 0)
        self.assertEqual(self.seats_taken("PHIL300-1"), 1)
        self.assertEqual(self.waitlist("PHIL300-1"), [(1008, 1)])
        self.assertEqual(self.student_enrolled(1008), "Y")

    def test_s11_add_rejects_existing_enrollment(self) -> None:
        self.assert_outcome(
            ("add", 1001, "MA200-01", 2024, "S"),
            "Student is already enrolled in that section.",
            1,
        )
        self.assertEqual(self.enrollment_count(1001, "MA200-01"), 1)
        self.assertEqual(self.enrollment_grade(1001, "MA200-01"), "  ")
        self.assertEqual(self.seats_taken("MA200-01"), 10)
        self.assertEqual(self.drop_logs(), [])

    def test_s12_add_rejects_closed_add_window(self) -> None:
        self.assert_outcome(
            ("add", 1007, "HX999-01", 2023, "F"),
            "Cannot add: registration for this term is closed.",
            1,
        )
        self.assertEqual(self.enrollment_count(1007, "HX999-01", 2023, "F"), 0)
        self.assertEqual(self.seats_taken("HX999-01", 2023, "F"), 3)
        self.assertEqual(self.drop_logs(), [])

    def test_s13_add_places_student_after_existing_waitlist_entries(self) -> None:
        self.assert_outcome(
            ("add", 1007, "CS101-01", 2024, "S"),
            "Section full -- student placed on the waitlist.",
            0,
        )
        self.assertEqual(self.enrollment_count(1007, "CS101-01"), 0)
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2), (1007, 3)])

    def test_s14_swap_commits_drop_promotion_and_add_together(self) -> None:
        self.assert_outcome(("swap", 1001, "CS101-01", "CS201-01", 2024, "S"), "Done.", 0)
        self.assertIsNone(self.enrollment_grade(1001, "CS101-01"))
        self.assertEqual(self.enrollment_grade(1001, "CS201-01"), "  ")
        self.assertEqual(self.enrollment_grade(1001, "MA200-01"), "  ")
        self.assertEqual(self.enrollment_grade(1005, "CS101-01"), "  ")
        self.assertEqual(self.waitlist("CS101-01"), [(1006, 2)])
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.seats_taken("CS201-01"), 11)
        self.assertEqual(self.student_enrolled(1001), "Y")
        self.assertEqual(self.drop_logs(), [(1001, "CS101-01", 2024, "S")])

    def test_s15_failed_swap_rolls_back_drop_side_effects(self) -> None:
        self.assert_outcome(
            ("swap", 1001, "MA200-01", "CS999-01", 2024, "S"),
            "Student is not enrolled in that section.",
            1,
        )
        self.assertEqual(self.enrollment_grade(1001, "MA200-01"), "  ")
        self.assertEqual(self.enrollment_grade(1001, "CS101-01"), "  ")
        self.assertEqual(self.enrollment_count(1001, "CS999-01"), 0)
        self.assertEqual(self.seats_taken("MA200-01"), 10)
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2)])
        self.assertEqual(self.drop_logs(), [])

    def test_swap_to_waitlist_commits_because_rg_waited_is_success(self) -> None:
        self.assert_outcome(
            ("swap", 1002, "CS101-02", "CS101-01", 2024, "S"),
            "Section full -- student placed on the waitlist.",
            0,
        )
        self.assertIsNone(self.enrollment_grade(1002, "CS101-02"))
        self.assertEqual(self.enrollment_count(1002, "CS101-01"), 0)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2), (1002, 3)])
        self.assertEqual(self.seats_taken("CS101-02"), 4)
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.student_enrolled(1002), "N")
        self.assertEqual(self.drop_logs(), [(1002, "CS101-02", 2024, "S")])

    def test_all_prerequisites_must_be_satisfied(self) -> None:
        self.execute_sql(
            "INSERT INTO prereq_rec (crs_no, req_crs_no) VALUES (?, ?)",
            ("CS201", "MA200"),
        )
        self.assert_outcome(
            ("add", 1001, "CS201-01", 2024, "S"),
            "Cannot add: prerequisites are not satisfied.",
            1,
        )
        self.assertEqual(self.enrollment_count(1001, "CS201-01"), 0)
        self.assertEqual(self.seats_taken("CS201-01"), 10)

    def test_credit_limit_rejection_uses_strict_greater_than(self) -> None:
        self.execute_sql(
            """
            INSERT INTO sec_rec
            (sec_no, yr, sess, crs_no, seats_cap, seats_taken, credits)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("BIG999-01", 2024, "S", "BIG999", 30, 0, 9),
        )
        self.assert_outcome(
            ("add", 1008, "BIG999-01", 2024, "S"),
            "Cannot add: would exceed the term credit limit.",
            1,
        )
        self.assertEqual(self.enrollment_count(1008, "BIG999-01"), 0)
        self.assertEqual(self.seats_taken("BIG999-01"), 0)

    def test_database_error_during_drop_rolls_back_all_mutations(self) -> None:
        self.execute_sql(
            """
            CREATE TRIGGER fail_drop_log
            BEFORE INSERT ON drop_log_rec
            BEGIN
                SELECT RAISE(FAIL, 'drop log failed');
            END
            """
        )
        result = self.run_regadd("drop", 1001, "CS101-01", 2024, "S")
        self.assertEqual(result.stdout, DB_ERROR + "\n")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.enrollment_grade(1001, "CS101-01"), "  ")
        self.assertEqual(self.enrollment_count(1005, "CS101-01"), 0)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2)])
        self.assertEqual(self.seats_taken("CS101-01"), 2)
        self.assertEqual(self.student_enrolled(1001), "Y")
        self.assertEqual(self.drop_logs(), [])

    def test_duplicate_waitlist_insert_is_database_error_and_rolls_back(self) -> None:
        result = self.run_regadd("add", 1005, "CS101-01", 2024, "S")
        self.assertEqual(result.stdout, DB_ERROR + "\n")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(self.enrollment_count(1005, "CS101-01"), 0)
        self.assertEqual(self.waitlist("CS101-01"), [(1005, 1), (1006, 2)])
        self.assertEqual(self.seats_taken("CS101-01"), 2)

    def test_invalid_numeric_argument_prints_usage_without_traceback(self) -> None:
        result = self.run_regadd("add", "not-a-number", "CS101-02", 2024, "S")
        self.assertEqual(result.stdout, "")
        self.assertIn("Usage:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 2)

    def test_missing_database_selection_prints_usage_without_traceback(self) -> None:
        env = os.environ.copy()
        env.pop("REGADD_DB", None)
        result = self.run_module(["drop", 1001, "CS101-01", 2024, "S"], env=env)
        self.assertEqual(result.stdout, "")
        self.assertIn("Usage:", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, 2)

    def test_missing_database_path_is_open_error_without_creating_file(self) -> None:
        missing = Path(self.tmp.name) / "missing.sqlite"
        result = self.run_module(["--db", missing, "drop", 1001, "CS101-01", 2024, "S"])
        self.assertEqual(result.stdout, DB_ERROR + "\n")
        self.assertEqual(result.stderr, "")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
