"""Planning handoffs using real lock files and a deterministic clock."""

import json
from unittest.mock import Mock, patch

from support import FolderCase
from daybook import plan, planlock
from daybook.tick import plan_for_app, record_plan


class PlanningHandoff(FolderCase):
    def test_a_failed_tick_leaves_the_app_one_chance_to_plan(self):
        def tick_fails(delay):
            self.assertLessEqual(delay, 0.02)
            record_plan(str(self.tmp), "2026-03-10", plan.PlanOutcome("failed", "offline"), self.folder)
            (self.tmp / planlock.NAME).unlink()

        planner = Mock(return_value=plan.PlanOutcome("planned", "one task"))
        with planlock.holding(self.tmp, "tick"), patch.object(planlock.time, "sleep", side_effect=tick_fails) as wait:
            outcome = plan_for_app(str(self.folder), str(self.tmp), wait=10, planner=planner)
        wait.assert_called_once()
        self.assertEqual("planned", outcome.status)
        planner.assert_called_once()

    def test_a_long_wait_backs_off_up_to_poll_and_stops_at_the_deadline(self):
        sleeps = []
        with planlock.holding(self.tmp, "tick"), \
                patch.object(planlock.time, "monotonic", lambda: sum(sleeps)), \
                patch.object(planlock.time, "sleep", sleeps.append):
            with self.assertRaises(planlock.Busy):
                with planlock.holding(self.tmp, "Daybook", wait=0.18, poll=0.05):
                    self.fail("The tick still owns the lock")
        self.assertAlmostEqual(0.18, sum(sleeps))
        self.assertGreater(sleeps[1], sleeps[0])
        self.assertEqual(0.05, max(sleeps))
        self.assertLess(len(sleeps), 10)

    def test_another_run_cannot_take_the_lock_while_its_owner_is_being_written(self):
        dump = json.dump

        def write_owner(info, stream):
            with patch.object(planlock.json, "dump", dump), self.assertRaises(planlock.Busy):
                with planlock.holding(self.tmp, "contender"):
                    self.fail("Two plans could run together")
            dump(info, stream)

        with patch.object(planlock.json, "dump", write_owner):
            with planlock.holding(self.tmp, "tick"):
                self.assertEqual("tick", planlock.holder(self.tmp)["by"])
