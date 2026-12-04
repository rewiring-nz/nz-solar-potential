"""The watchdog's rules (tools/schedule_watchdog.py), replayed on 4 Dec 2026."""
import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import schedule_watchdog as W  # noqa: E402

UTC = dt.timezone.utc
T = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=UTC)   # noqa: E731


class CronTest(unittest.TestCase):
    def test_previous_fire(self):
        self.assertEqual(W.previous_fire("0 20 3 * *", T("2026-12-04 08:38")), T("2026-12-03 20:00"))
        self.assertEqual(W.previous_fire("0 20 3 * *", T("2026-12-03 19:59")), T("2026-11-03 20:00"))
        self.assertEqual(W.previous_fire("*/10 * * * *", T("2026-12-04 08:38")), T("2026-12-04 08:30"))
        self.assertEqual(W.previous_fire("37 19 * * *", T("2026-12-04 19:36")), T("2026-12-03 19:37"))
        self.assertEqual(W.previous_fire("0 9 * * 1", T("2026-12-04 08:00")), T("2026-11-30 09:00"))  # a Monday
        self.assertEqual(W.previous_fire("15 6 1,15 * *", T("2026-12-10 00:00")), T("2026-12-01 06:15"))

    def test_grace(self):
        self.assertEqual(W.grace_for("*/10 * * * *"), W.GRACE_FREQUENT)
        self.assertEqual(W.grace_for("0 20 3 * *"), W.GRACE_PERIODIC)


class OverdueTest(unittest.TestCase):
    def test_the_wholesale_refresh_that_never_ran(self):
        # added 7 Nov, due 3 Dec 20:00 UTC, no run at all by 4 Dec 08:38
        self.assertEqual(W.overdue("0 20 3 * *", T("2026-12-04 08:38"), T("2026-11-06 23:02"), []),
                         T("2026-12-03 20:00"))

    def test_the_reports_job_that_never_fired(self):
        # added 05:35, every 10 minutes, only manual runs before 05:50
        runs = [T("2026-12-04 05:35"), T("2026-12-04 05:44"), T("2026-12-04 05:49")]
        self.assertIsNotNone(W.overdue("*/10 * * * *", T("2026-12-04 08:38"), T("2026-12-04 05:35"), runs))

    def test_a_late_run_is_not_overdue_once_it_has_run(self):
        # regional prices: due 10 Nov 20:00, ran 11 Nov 00:24
        self.assertIsNone(W.overdue("0 20 10 * *", T("2026-11-12 00:00"), T("2026-10-01 00:00"),
                                    [T("2026-11-11 00:24")]))

    def test_within_grace_is_not_overdue(self):
        self.assertIsNone(W.overdue("0 20 3 * *", T("2026-12-04 03:00"), T("2026-11-06 23:02"), []))

    def test_a_manual_run_counts(self):
        self.assertIsNone(W.overdue("0 20 3 * *", T("2026-12-04 12:00"), T("2026-11-06 23:02"),
                                    [T("2026-12-04 09:13")]))

    def test_a_new_workflow_is_not_overdue_for_times_before_it_existed(self):
        self.assertIsNone(W.overdue("0 20 3 * *", T("2026-12-04 12:00"), T("2026-12-04 10:00"), []))


class FilesTest(unittest.TestCase):
    def test_every_scheduled_workflow_is_watched(self):
        found = {s["file"] for s in W.schedules()}
        for path in (ROOT / ".github" / "workflows").glob("*.yml"):
            if "cron:" in path.read_text():
                self.assertIn(path.name, found)

    def test_newest_day(self):
        data = {"nodes": {"A": [["1996-10-01", 1], ["2026-12-02", 2]], "B": [["2026-11-30", 3]]}}
        self.assertEqual(W.newest_day(data), "2026-12-02")
        self.assertIsNone(W.newest_day({"nodes": {}}))


if __name__ == "__main__":
    unittest.main()
