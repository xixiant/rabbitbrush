"""Run from the repo root: python -m unittest discover tests"""

import datetime as dt
import json
import unittest
from pathlib import Path

from tracker import rules

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "authors.json")
                    .read_text(encoding="utf-8"))
TODAY = dt.date(2026, 12, 2)


def ev(**kw):
    base = {"slug": "camille-dungy", "start": "2027-03-24", "venue": "Somewhere",
            "city": "Denver", "county": "Denver", "state": "CO", "country": "US",
            "virtual": False, "public": True, "source": "calendar"}
    base.update(kw)
    return base


def run(*candidates, existing=(), sent=()):
    return rules.merge(list(candidates), CONFIG, list(existing), set(sent), TODAY)


class RegionTests(unittest.TestCase):
    def reason(self, e):
        authors = {a["slug"]: a for a in CONFIG["authors"]}
        return rules.evaluate(e, authors, CONFIG["regions"], TODAY)

    def test_front_range_county_matches(self):
        self.assertIsNone(self.reason(ev(city="Fort Collins", county="Larimer County")))

    def test_unlisted_colorado_county_drops(self):
        self.assertIn("outside region", self.reason(ev(city="Paonia", county="Delta")))

    def test_taos_matches(self):
        self.assertIsNone(self.reason(ev(city="Taos", county="Taos", state="NM")))

    def test_dungy_elizabethtown_now_drops(self):
        # Lancaster County, PA is outside the DVRPC counties.
        self.assertIn("outside region",
                      self.reason(ev(city="Elizabethtown", county="Lancaster", state="PA")))

    def test_philadelphia_matches(self):
        self.assertIsNone(self.reason(ev(city="Philadelphia", county="Philadelphia", state="PA")))

    def test_massachusetts_any_county(self):
        self.assertIsNone(self.reason(ev(city="Pittsfield", county=None, state="MA")))

    def test_socal_matches_norcal_drops(self):
        self.assertIsNone(self.reason(ev(city="San Diego", county="San Diego", state="CA")))
        self.assertIn("outside region",
                      self.reason(ev(city="Oakland", county="Alameda", state="CA")))

    def test_missing_county_is_reported(self):
        self.assertIn("county missing", self.reason(ev(county=None)))

    def test_bacigalupi_anywhere(self):
        self.assertIsNone(self.reason(ev(slug="paolo-bacigalupi", city="Boise",
                                         county="Ada", state="ID")))

    def test_virtual_always_matches(self):
        self.assertIsNone(self.reason(ev(slug="lauren-groff", virtual=True,
                                         city=None, county=None, state=None, country=None)))

    def test_murakami_not_japan(self):
        self.assertIn("outside region",
                      self.reason(ev(slug="haruki-murakami", city="Tokyo", county=None,
                                     state=None, country="JP")))


class DateAndPublicTests(unittest.TestCase):
    def test_no_year_drops(self):
        _, new, rejected = run(ev(start="March 24"))
        self.assertEqual(new, [])
        self.assertIn("no full date", rejected[0][1])

    def test_past_drops(self):
        _, new, rejected = run(ev(start="2026-11-15"))
        self.assertIn("already past", rejected[0][1])

    def test_multiday_event_still_running_kept(self):
        events, _, _ = run(ev(start="2026-11-30", end="2026-12-03"))
        self.assertEqual(len(events), 1)

    def test_private_drops_unknown_kept(self):
        _, _, rejected = run(ev(public=False))
        self.assertIn("public", rejected[0][1])
        events, _, _ = run(ev(public=None))
        self.assertEqual(len(events), 1)


class MergeTests(unittest.TestCase):
    def test_new_event_gets_id_and_first_seen(self):
        events, new, _ = run(ev())
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["first_seen"], "2026-12-02")
        self.assertEqual(new[0]["name"], "Camille T. Dungy")
        self.assertEqual(len(new[0]["id"]), 40)

    def test_same_event_different_venue_spelling_is_one_event(self):
        events, new, _ = run(ev(venue="Tattered Cover, Colfax", source="search"),
                             ev(venue="Tattered Cover Book Store", source="calendar"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source"], "calendar")

    def test_already_sent_is_not_new(self):
        first, new, _ = run(ev())
        events, new, _ = run(ev(), existing=first, sent={first[0]["id"]})
        self.assertEqual(len(events), 1)
        self.assertEqual(new, [])
        self.assertEqual(events[0]["first_seen"], "2026-12-02")

    def test_past_existing_events_are_pruned(self):
        old = dict(ev(start="2026-11-01"), id="x", first_seen="2026-10-01",
                   name="Camille T. Dungy")
        events, _, _ = run(existing=[old])
        self.assertEqual(events, [])

    def test_config_is_valid(self):
        self.assertEqual(rules.cmd_check(CONFIG), 0)


if __name__ == "__main__":
    unittest.main()
