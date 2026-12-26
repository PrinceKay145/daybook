"""The cases fixtures/README.md plants, each asserted where week 1 can reach it.

The firing side of the daemon is week 4 and is not reimplemented here (CLAUDE.md rule 2),
so the scheduling cases are asserted against the *schedule reader* — which is what the
brief's "Next up" line and the config validator read — not against a ported daemon.
"""

from __future__ import annotations

import calendar
import datetime as dt
import math
import os
import re
import time
import unittest
from dataclasses import replace

from support import FolderCase

from daybook import dial
from daybook.folder import open_folder
from daybook.render import render


class Case4_AtMostTheCapNeverManufacture(FolderCase):
    def test_exactly_two_with_a_stated_reason(self):
        _, data = self.build_brief()
        self.assertEqual(2, len(data.today_list))
        self.assertIn("no third", data.today_list_reason.lower())

    def test_the_system_did_work_is_not_counted_as_a_task(self):
        # "Anything the system did for the user goes in a separate note underneath,
        # explicitly marked as not on their list." Mixing them inflates the count.
        _, data = self.build_brief()
        html = render(data)
        self.assertIn("not on your list", data.done_for_you.lower())
        self.assertIn("not on your list", html)
        self.assertNotIn("invoice drafts", " ".join(a.title for a in data.today_list).lower())


class Case6_TwoDatesThenAQuestion(FolderCase):
    def test_the_portfolio_rewrite_became_a_question(self):
        _, data = self.build_brief()
        joined = " ".join(data.questions).lower()
        self.assertIn("portfolio", joined)
        self.assertNotIn("portfolio", " ".join(a.title for a in data.today_list).lower())

    def test_marcus_has_a_second_and_final_prompt_not_a_third(self):
        folder = open_folder(str(self.folder))
        prompts = [
            r for r in folder.schedule.reminders if "marcus" in r.id.lower()
        ]
        self.assertEqual(1, len(prompts))
        self.assertIn("final", prompts[0].message.lower())


class Case9_AMuteNeedsADatedUnmute(FolderCase):
    def test_the_invalid_mute_is_flagged_and_the_valid_one_is_not(self):
        folder = open_folder(str(self.folder))
        invalid = [r.id for r in folder.schedule.invalid_mutes()]
        self.assertIn("deep-work-block", invalid)
        self.assertNotIn("gym-evening", invalid)

    def test_the_valid_mute_has_a_companion_that_actually_exists(self):
        folder = open_folder(str(self.folder))
        gym = next(r for r in folder.schedule.reminders if r.id == "gym-evening")
        companion = gym.unmute["reminder_id"]
        ids = {r.id for r in folder.schedule.reminders}
        self.assertIn(companion, ids)
        self.assertTrue(
            next(r for r in folder.schedule.reminders if r.id == companion).enabled
        )


class Case10_MonthlyLastDay(FolderCase):
    def test_day_minus_one_lands_on_the_real_last_day(self):
        folder = open_folder(str(self.folder))
        invoice = next(r for r in folder.schedule.reminders if r.id == "invoice-clients")
        for year, month, expected in ((2026, 2, 28), (2028, 2, 29), (2026, 3, 31), (2026, 4, 30)):
            days = calendar.monthrange(year, month)[1]
            fires = [d for d in range(1, days + 1) if invoice.due_on(dt.date(year, month, d))]
            self.assertEqual([expected], fires, f"{year}-{month:02d}")

    def test_a_fixed_day_monthly_is_unaffected(self):
        folder = open_folder(str(self.folder))
        pension = next(r for r in folder.schedule.reminders if r.id == "pension-check")
        fires = [d for d in range(1, 32) if pension.due_on(dt.date(2026, 3, d))]
        self.assertEqual([15], fires)


class Case11_NextUpAndTheCatchupBoundary(FolderCase):
    def test_next_up_is_the_08_12_item_not_the_08_20_one(self):
        _, data = self.build_brief()
        self.assertIn("standup", data.next_up.title.lower())
        self.assertEqual("08:12", data.next_up.at)
        self.assertEqual(12, data.next_up.in_minutes)

    def test_the_catchup_window_is_read_from_the_file_not_hardcoded(self):
        self.edit_json("reminders.json", lambda r: r["config"].update(catchup_window_minutes=13))
        folder = open_folder(str(self.folder))
        self.assertEqual(dt.timedelta(minutes=13), folder.schedule.catchup_window)


class Case12_ContiguousDayBlocks(FolderCase):
    def test_the_fixture_covers_the_whole_day(self):
        _, data = self.build_brief()
        self.assertTrue(data.dial.coverage.is_contiguous)
        self.assertEqual(1440, sum(b.length for b in data.dial.blocks))

    def test_the_wrapping_sleep_block_is_handled(self):
        _, data = self.build_brief()
        sleep = next(b for b in data.dial.blocks if b.label == "Sleep")
        self.assertTrue(sleep.wraps)
        self.assertIs(sleep, dial.current_block(data.dial.blocks, 30))
        self.assertIs(sleep, dial.current_block(data.dial.blocks, 1400))


class Case14_DailyShiftingSchedule(FolderCase):
    def test_todays_times_come_from_the_named_rank_one_source(self):
        _, data = self.build_brief()
        self.assertIn("first light 06:14", data.light_schedule_line)
        self.assertIn("sunset 18:02", data.light_schedule_line)
        self.assertIn("rank 1", data.light_schedule_source)

    def test_never_yesterdays_times(self):
        # Remove today's row. The module must go quiet and say so, not reach for the
        # nearest row — a wrong time is worse than no time.
        self.edit_json(
            "almanac-2026-03.json",
            lambda a: a.__setitem__(
                "days", [d for d in a["days"] if d["date"] != "2026-03-10"]
            ),
        )
        folder, data = self.build_brief()
        self.assertEqual("", data.light_schedule_line)
        self.assertTrue(any("no row for 2026-03-10" in w for w in data.warnings))


class Case15_UnicodeAndAwkwardStrings(FolderCase):
    def test_umlauts_survive_into_the_rendered_brief(self):
        _, data = self.build_brief()
        html = render(data)
        self.assertTrue(any("Bäcker & Söhne" in a.title for a in data.today_list))
        self.assertIn("Bäcker &amp; Söhne", html)
        self.assertNotIn("Bäcker & Söhne</span>", html)

    def test_an_em_dash_in_a_reminder_title_survives(self):
        folder = open_folder(str(self.folder))
        titles = [r.title for r in folder.schedule.reminders]
        self.assertTrue(any("—" in t for t in titles))


class TheClockIsNamed(FolderCase):
    """Law 5 — verify before asserting, and say which source. The brief names its clock
    only where it could mislead: a frozen clock, or a zone that is not this Mac's own now.
    Settings names it always."""

    def setUp(self) -> None:
        super().setUp()
        # This Mac's zone for the comparison: Moscow keeps UTC+3 all year.
        before = os.environ.get("TZ")

        def restore() -> None:
            if before is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = before
            time.tzset()

        os.environ["TZ"] = "Europe/Moscow"
        time.tzset()
        self.addCleanup(restore)

    def live(self, zone: str) -> str:
        _, data = self.build_brief()
        return render(replace(data, clock_frozen=False, timezone=zone))

    def test_the_frozen_clock_is_declared_in_the_brief(self):
        _, data = self.build_brief()
        html = render(data)
        self.assertTrue(data.clock_frozen)
        self.assertIn("fixture_now in config.json", data.clock_description)
        self.assertIn('<p class="clock">Times by a frozen clock: ', html)
        self.assertNotIn(f"For {data.owner_name}", html)

    def test_a_zone_other_than_this_macs_is_named(self):
        self.assertIn('<p class="clock">Times in America/New York, not this Mac\'s zone</p>',
                      self.live("America/New_York"))

    def test_this_macs_own_zone_needs_no_line(self):
        # Istanbul is another name for the same offset; an unknown zone falls back to
        # this Mac's clock; no zone at all is this Mac's own.
        for zone in ("Europe/Moscow", "Europe/Istanbul", "Mars/Olympus_Mons", ""):
            self.assertNotIn('<p class="clock">', self.live(zone), zone)

    def test_the_hand_does_not_drift_when_the_clock_is_frozen(self):
        html = self.render_brief()
        self.assertIn("var FROZEN = true;", html)
        self.assertRegex(html, r"if \(!FROZEN\)\s*\{\s*window\.setInterval\(tick, 30000\);")

    def test_live_dial_uses_the_configured_timezone(self):
        html = self.live("America/New_York")
        self.assertIn('var TIME_ZONE = "America/New_York";', html)
        self.assertIn("timeZone: TIME_ZONE || undefined", html)


class SelfContained(FolderCase):
    """No external requests at render time, and no browser storage."""

    def test_no_external_references(self):
        html = self.render_brief()
        for forbidden in ("http://", "https://", "//cdn", "<link", "@import", "src="):
            self.assertNotIn(forbidden, html, f"brief reaches outside itself: {forbidden}")

    def test_no_browser_storage(self):
        html = self.render_brief()
        for forbidden in ("localStorage", "sessionStorage", "indexedDB", "document.cookie"):
            self.assertNotIn(forbidden, html)

    def test_renders_in_both_themes(self):
        html = self.render_brief()
        self.assertIn("prefers-color-scheme: dark", html)
        self.assertIn("color-scheme: light dark", html)

    def test_is_readable_at_phone_width(self):
        html = self.render_brief()
        self.assertIn('name="viewport"', html)
        self.assertIn("@media (max-width: 520px)", html)



class TheDial(FolderCase):
    """What is fixed in time is ticked outside the ring and named in the legend, never cut
    short beside the dial, and the page's script keeps the words around the dial true while
    it stays open."""

    def test_fixed_times_and_the_light_schedule_are_ticked_and_named_in_the_legend(self):
        html = self.render_brief()
        self.assertIn('class="dial-mark fixed"', html)
        self.assertIn('class="dial-mark light"', html)
        self.assertIn('<li class="mark mark-fixed"><i></i><span>School run</span><time>08:20</time></li>', html)
        self.assertRegex(html, r'<li class="mark mark-light"><i></i><span>Sunset</span><time>\d\d:\d\d</time></li>')
        self.assertIn("<title>School run · 08:20 · non-negotiable</title>", html)
        self.assertNotIn("dial-mark-label", html)
        self.assertNotIn("…</text>", html)

    def test_two_marks_at_one_time_are_both_named(self):
        self.edit_json("config.json", lambda c: c["non_negotiables"].append(
            {"label": "Call the bank", "time": "08:20", "days": ["all"]}))
        html = self.render_brief()
        self.assertIn("<span>School run</span><time>08:20</time>", html)
        self.assertIn("<span>Call the bank</span><time>08:20</time>", html)

    def test_the_centre_names_the_block_you_are_in(self):
        html = self.render_brief()
        self.assertIn('class="dial-block" x="160.0" y="181.0">Morning / school run</text>', html)
        self.assertIn(">until 09:00</text>", html)

    def test_the_hand_runs_from_the_centre_and_its_dot_stays_inside_the_disc(self):
        html = self.render_brief()
        x2, y2 = (float(v) for v in re.search(
            r'id="hand" class="dial-hand" x1="160.0" y1="160.0" x2="([\d.]+)" y2="([\d.]+)"', html).groups())
        tip = float(re.search(r'id="hand-tip"[^>]* r="([\d.]+)"', html).group(1))
        disc = float(re.search(r'class="dial-disc" cx="160.0" cy="160.0" r="([\d.]+)"', html).group(1))
        self.assertLess(math.hypot(x2 - 160, y2 - 160) + tip, disc)

    def test_no_block_name_can_close_the_script(self):
        self.edit_json("config.json", lambda c: c["day_shape"][2].__setitem__("block", "Deep </script> work"))
        _, _, html, results = self.produce()
        self.assertEqual(1, html.count("</script>"))
        self.assertIn("Deep \\u003c/script> work", html)
        self.assertTrue(all(r.ok for r in results), [r.line() for r in results if not r.ok])

    def test_the_reminders_ahead_travel_with_the_page_for_next_up(self):
        _, data = self.build_brief()
        html = render(data)
        self.assertTrue(data.ahead)
        self.assertEqual(data.next_up.title, data.ahead[0][0])
        self.assertEqual(sorted(m for _, m in data.ahead), [m for _, m in data.ahead])
        self.assertIn("var AHEAD = [", html)
        self.assertIn('id="next-line"', html)

    def test_the_morning_moment_plays_only_when_the_framing_app_asks(self):
        html = self.render_brief()
        self.assertIn('window.addEventListener("message"', html)
        self.assertIn('data.type !== "daybook:morning"', html)
        self.assertIn("event.source !== window.parent", html)
        self.assertIn('matchMedia("(prefers-reduced-motion: reduce)")', html)


if __name__ == "__main__":
    unittest.main()
