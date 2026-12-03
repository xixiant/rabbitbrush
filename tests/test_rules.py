"""Run from the repo root: python -m unittest discover tests"""

import datetime as dt
import json
import unittest
from pathlib import Path

from tracker import rules

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "authors.json")
                    .read_text(encoding="utf-8"))
AUTHORS = {a["slug"]: a for a in CONFIG["authors"]}
TODAY = dt.date(2026, 12, 2)


def ev(**kw):
    base = {"slug": "camille-dungy", "start": "2027-03-24", "venue": "Somewhere",
            "city": "Denver", "county": "Denver", "state": "CO", "country": "US",
            "virtual": False, "public": True, "source": "calendar"}
    base.update(kw)
    return base


def tag(e):
    e = dict(e)
    rules.annotate(e, AUTHORS, CONFIG["regions"])
    return e


def run(*candidates, existing=(), sent=()):
    return rules.merge(list(candidates), CONFIG, list(existing), set(sent), TODAY)


class NearTests(unittest.TestCase):
    """near = the default region ("close to us")."""

    def test_front_range_county(self):
        self.assertTrue(tag(ev(city="Fort Collins", county="Larimer County"))["near"])

    def test_unlisted_colorado_county(self):
        self.assertFalse(tag(ev(city="Paonia", county="Delta"))["near"])

    def test_taos(self):
        self.assertTrue(tag(ev(city="Taos", county="Taos", state="NM"))["near"])

    def test_elizabethtown_not_near(self):
        self.assertFalse(tag(ev(city="Elizabethtown", county="Lancaster", state="PA"))["near"])

    def test_philadelphia(self):
        self.assertTrue(tag(ev(city="Philadelphia", county="Philadelphia", state="PA"))["near"])

    def test_massachusetts_any_county(self):
        self.assertTrue(tag(ev(city="Pittsfield", county=None, state="MA"))["near"])

    def test_socal_near_norcal_not(self):
        self.assertTrue(tag(ev(city="San Diego", county="San Diego", state="CA"))["near"])
        self.assertFalse(tag(ev(city="Oakland", county="Alameda", state="CA"))["near"])

    def test_missing_county_flagged(self):
        e = ev(county=None)
        self.assertFalse(tag(e)["near"])
        self.assertTrue(rules.county_missing(e, CONFIG["regions"]))

    def test_virtual_is_near(self):
        e = tag(ev(slug="lauren-groff", virtual=True, city=None, county=None,
                   state=None, country=None))
        self.assertTrue(e["near"])
        self.assertTrue(e["match"])


class MatchTests(unittest.TestCase):
    """match = the author's own rule, which decides what is announced."""

    def test_bacigalupi_anywhere(self):
        e = tag(ev(slug="paolo-bacigalupi", city="Boise", county="Ada", state="ID"))
        self.assertFalse(e["near"])
        self.assertTrue(e["match"])

    def test_murakami_tokyo(self):
        e = tag(ev(slug="haruki-murakami", city="Tokyo", county=None, state=None, country="JP"))
        self.assertFalse(e["match"])


class DateAndPublicTests(unittest.TestCase):
    def test_no_year_drops(self):
        _, new, rejected = run(ev(start="March 24"))
        self.assertEqual(new, [])
        self.assertIn("no full date", rejected[0][1])

    def test_past_drops(self):
        _, _, rejected = run(ev(start="2026-11-15"))
        self.assertIn("already past", rejected[0][1])

    def test_multiday_event_still_running_kept(self):
        events, _, _ = run(ev(start="2026-11-30", end="2026-12-03"))
        self.assertEqual(len(events), 1)

    def test_private_drops_unknown_kept(self):
        _, _, rejected = run(ev(public=False))
        self.assertIn("public", rejected[0][1])
        events, _, _ = run(ev(public=None))
        self.assertEqual(len(events), 1)

    def test_resolve_year(self):
        self.assertEqual(rules.resolve_year("Saturday, December 5", TODAY), dt.date(2026, 12, 5))
        self.assertEqual(rules.resolve_year("MAY 14 FRI", TODAY), dt.date(2027, 5, 14))
        self.assertEqual(rules.resolve_year("Tuesday, January 12", TODAY), dt.date(2027, 1, 12))
        self.assertIsNone(rules.resolve_year("Friday, December 5", TODAY))
        self.assertIsNone(rules.resolve_year("December 5", TODAY))


class MergeTests(unittest.TestCase):
    def test_new_event_gets_id_and_first_seen(self):
        _, new, _ = run(ev())
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["first_seen"], "2026-12-02")
        self.assertEqual(new[0]["name"], "Camille T. Dungy")
        self.assertEqual(len(new[0]["id"]), 40)

    def test_far_event_is_published_but_not_announced(self):
        events, new, _ = run(ev(city="Bronx", county="Bronx", state="NY"))
        self.assertEqual(len(events), 1)
        self.assertFalse(events[0]["near"])
        self.assertEqual(new, [])

    def test_anywhere_author_far_event_is_announced(self):
        events, new, _ = run(ev(slug="agnes-obel", city="Paris", county=None,
                                state=None, country="FR"))
        self.assertEqual(len(new), 1)
        self.assertFalse(events[0]["near"])

    def test_same_event_different_venue_spelling_is_one_event(self):
        events, _, _ = run(ev(venue="Tattered Cover, Colfax", source="search"),
                           ev(venue="Tattered Cover Book Store", source="calendar"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["source"], "calendar")

    def test_person_at_tracked_venue_listed_once(self):
        person = ev(city="Boulder", county="Boulder", venue="Boulder Bookstore")
        venue = ev(slug="boulder-bookstore", name="Camille T. Dungy", title="Reading",
                   city="Boulder", county="Boulder", venue="Boulder Bookstore")
        events, _, _ = run(person, venue)
        self.assertEqual([e["slug"] for e in events], ["camille-dungy"])

    def test_venue_event_is_near_and_new(self):
        events, new, _ = run(ev(slug="boulder-bookstore", name="Somebody", title="A book",
                                city="Boulder", county="Boulder", venue="Boulder Bookstore"))
        self.assertTrue(events[0]["near"])
        self.assertEqual(len(new), 1)

    def test_venue_event_without_author_is_rejected(self):
        events, _, rejected = run(ev(slug="boulder-bookstore", title="Carl S. Hofmann",
                                     city="Boulder", county="Boulder"))
        self.assertEqual(events, [])
        self.assertIn("featured author", rejected[0][1])

    def test_venue_event_without_title_is_rejected(self):
        events, _, rejected = run(ev(slug="boulder-bookstore", name="Darci Meyers", title=None,
                                     city="Boulder", county="Boulder"))
        self.assertEqual(events, [])
        self.assertIn("book or event title", rejected[0][1])

    def test_repeat_sighting_refreshes_details(self):
        first, _, _ = run(ev(title=None))
        events, _, _ = run(ev(title="An Evening with Camille T. Dungy"), existing=first)
        self.assertEqual(events[0]["title"], "An Evening with Camille T. Dungy")
        self.assertEqual(events[0]["id"], first[0]["id"])

    def test_less_authoritative_source_does_not_overwrite(self):
        first, _, _ = run(ev(title="From her calendar", source="calendar"))
        events, _, _ = run(ev(title="From a search", source="search"), existing=first)
        self.assertEqual(events[0]["title"], "From her calendar")

    def test_repeat_sighting_keeps_known_county(self):
        first, _, _ = run(ev(city="Philadelphia", county="Philadelphia", state="PA"))
        events, _, _ = run(ev(city="Philadelphia", county=None, state="PA"), existing=first)
        self.assertEqual(events[0]["county"], "Philadelphia")
        self.assertTrue(events[0]["near"])

    def test_non_us_state_does_not_split_an_event(self):
        nz = dict(slug="gillian-welch", city="Auckland", county=None, country="NZ")
        first, _, _ = run(ev(**nz, state=None))
        events, _, _ = run(ev(**nz, state="New Zealand"), existing=first)
        self.assertEqual(len(events), 1)
        self.assertIsNone(events[0]["state"])

    def test_already_sent_is_not_new(self):
        first, _, _ = run(ev())
        events, new, _ = run(ev(), existing=first, sent={first[0]["id"]})
        self.assertEqual(len(events), 1)
        self.assertEqual(new, [])
        self.assertEqual(events[0]["first_seen"], "2026-12-02")

    def test_past_existing_events_are_pruned(self):
        old = dict(ev(start="2026-11-01"), id="x", first_seen="2026-10-01",
                   name="Camille T. Dungy")
        events, _, _ = run(existing=[old])
        self.assertEqual(events, [])

    def test_existing_events_are_reannotated(self):
        old = dict(ev(), id="x", first_seen="2026-10-01", name="Camille T. Dungy", near=False)
        events, _, _ = run(existing=[old])
        self.assertTrue(events[0]["near"])

    def test_config_is_valid(self):
        self.assertEqual(rules.cmd_check(CONFIG), 0)

    def test_annual_bad_date_is_a_problem(self):
        bad = {"events": [{"slug": "x", "name": "X", "city": "Boulder", "usually": "April",
                           "url": "https://example.org", "next_start": "April 4"}]}
        self.assertEqual(rules.cmd_check(CONFIG, bad), 1)


if __name__ == "__main__":
    unittest.main()
