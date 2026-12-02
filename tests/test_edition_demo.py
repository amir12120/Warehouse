"""نسخهٔ دمو: مهلت هفت‌روزه، قفل بعد از آن و ریست‌نشدن با نصب دوباره."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from amirhesab.core import edition  # noqa: E402


class DemoEditionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="amirhesab-demo-"))
        self._saved = {key: os.environ.get(key) for key in
                       (edition.ENV_EDITION, edition.ENV_STATE_DIR,
                        edition.ENV_NO_REGISTRY, "AMIRHESAB_TRIAL_DAYS")}
        os.environ[edition.ENV_EDITION] = edition.DEMO
        os.environ[edition.ENV_STATE_DIR] = str(self.tmp / "machine")
        os.environ[edition.ENV_NO_REGISTRY] = "1"   # آزمون به رجیستری واقعی دست نزند
        os.environ.pop("AMIRHESAB_TRIAL_DAYS", None)

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_edition_is_demo(self):
        self.assertTrue(edition.is_demo())
        self.assertEqual(edition.trial_days(), 7)

    def test_first_run_is_recorded_once(self):
        before = edition.trial_state(date(2026, 3, 1))
        self.assertTrue(before["demo"])
        self.assertFalse(before["started"])
        first = edition.ensure_started(date(2026, 3, 1))
        self.assertTrue(first["started"])
        self.assertEqual(first["first_seen"], "2026-03-01")
        self.assertEqual(first["days_left"], 7)
        # اجرای دوباره (مثلاً فردا) تاریخ شروع را جابه‌جا نمی‌کند
        again = edition.ensure_started(date(2026, 3, 2))
        self.assertEqual(again["first_seen"], "2026-03-01")
        self.assertEqual(again["days_left"], 6)
        anchor = edition.anchor_path()
        self.assertTrue(anchor.is_file())
        data = json.loads(anchor.read_text(encoding="utf-8"))
        self.assertEqual(data["edition"], "demo")
        self.assertEqual(data["trial_start"], "2026-03-01")

    def test_seven_day_window_then_lock(self):
        start = date(2026, 4, 10)
        edition.ensure_started(start)
        last = start + timedelta(days=6)
        state = edition.trial_state(last)
        self.assertFalse(state["locked"])
        self.assertEqual(state["days_left"], 1)
        locked = edition.trial_state(last + timedelta(days=1))
        self.assertTrue(locked["locked"])
        self.assertEqual(locked["days_left"], 0)
        self.assertEqual(locked["last_day"], last.isoformat())
        message = edition.lock_message(locked)
        self.assertIn("پایان رسیده", message)
        self.assertIn(last.isoformat(), message)

    def test_reinstall_keeps_the_earliest_start(self):
        edition.set_install(edition.DEMO, trial_start="2026-01-05", keep_trial=True)
        # نصب دوبارهٔ دمو امروز می‌نویسد؛ ولی قدیمی‌ترین تاریخ می‌ماند
        edition.set_install(edition.DEMO, trial_start="2026-01-09", keep_trial=True)
        self.assertEqual(edition.trial_start(), date(2026, 1, 5))
        state = edition.trial_state(date(2026, 1, 12))
        self.assertTrue(state["locked"])
        # نصب دوبارهٔ امروز هم مهلت را عقب نمی‌برد
        edition.set_install(edition.DEMO, trial_start="2026-01-12", keep_trial=True)
        self.assertEqual(edition.trial_start(), date(2026, 1, 5))

    def test_full_edition_never_has_trial(self):
        os.environ[edition.ENV_EDITION] = edition.FULL
        self.assertFalse(edition.is_demo())
        state = edition.trial_state(date(2030, 1, 1))
        self.assertFalse(state["demo"])
        self.assertFalse(state["locked"])
        self.assertEqual(edition.days_left_text(), "")

    def test_clear_install_keeps_trial_history(self):
        edition.set_install(edition.DEMO, trial_start="2026-02-01")
        edition.clear_install(keep_trial=True)
        state = edition.machine_state()
        self.assertEqual(state["edition"], "")
        self.assertEqual(edition.trial_start(), date(2026, 2, 1))
        edition.set_install(edition.DEMO, trial_start="2026-02-20", keep_trial=True)
        self.assertEqual(edition.trial_start(), date(2026, 2, 1))


if __name__ == "__main__":
    unittest.main()
