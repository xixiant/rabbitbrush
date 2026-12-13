"""Run from the repo root: python -m unittest discover tests"""

import unittest

from tracker import fetch


def show(title, iso, **kw):
    e = {"title": title, "date_iso": iso, "url": "https://example.edu/e",
         "location": "Gates Concert Hall, Newman Center, Denver, CO",
         "tags": ["Newman Center Presents"], "description": "<p>About &amp; more</p>"}
    e.update(kw)
    return e


class LiveWhaleTests(unittest.TestCase):
    def events(self, *shows):
        return fetch.livewhale_events([{"data": list(shows)}])

    def test_consecutive_nights_become_one_run(self):
        out = self.events(show("Kodo", "2027-02-13T19:30:00-07:00"),
                          show("Kodo", "2027-02-12T19:30:00-07:00"))
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["start"], out[0]["end"], out[0]["shows"]),
                         ("2027-02-12", "2027-02-13", 2))
        self.assertEqual(out[0]["time_local"], "7:30 PM")
        self.assertEqual(out[0]["venue"], "Gates Concert Hall")
        self.assertEqual(out[0]["about"], "About & more")

    def test_separate_dates_stay_separate(self):
        out = self.events(show("Messiah", "2026-12-19T19:30:00-07:00"),
                          show("Messiah", "2027-03-26T19:30:00-07:00"))
        self.assertEqual([e["start"] for e in out], ["2026-12-19", "2027-03-26"])

    def test_small_hours_entry_is_not_listed_as_the_time(self):
        out = self.events(show("Lightwire", "2027-04-04T02:00:00-06:00"),
                          show("Lightwire", "2027-04-04T11:00:00-06:00"))
        self.assertEqual(out[0]["time_local"], "11:00 AM")

    def test_canceled_and_hidden_location(self):
        out = self.events(show("Gone", "2027-01-01T19:00:00-07:00", is_canceled=1),
                          show("Hidden", "2027-01-02T19:00:00-07:00",
                               location="Sign in to download the location"))
        self.assertEqual([e["title"] for e in out], ["Hidden"])
        self.assertIsNone(out[0]["venue"])


def item(title, start, **kw):
    e = {"id": "1", "recurring_id": "9", "title": title, "raw_start_time": start,
         "ages": "Ages 18+", "venues": "Canyon Theater", "location": "Main Library, Theater",
         "tags": "Reading", "changed": None, "private_event": "0", "registration_cost": "0",
         "url": "https://calendar.example.org/event/1", "description": "Talk &amp; signing "}
    e.update(kw)
    return e


class CommunicoTests(unittest.TestCase):
    def test_repeats_group_by_title(self):
        out = fetch.communico_events([item("Storytime", "2027-01-14 10:00:00", ages="All ages"),
                                      item("Storytime", "2027-01-07 10:00:00", ages="All ages"),
                                      item("Author Talk: Ann Patchett", "2027-02-03 18:30:00")])
        self.assertEqual([(e["title"], e["start"], e["occurrences"], e["recurring"]) for e in out],
                         [("Storytime", "2027-01-07", 2, True),
                          ("Author Talk: Ann Patchett", "2027-02-03", 1, False)])
        self.assertEqual(out[1]["time_local"], "6:30 PM")
        self.assertEqual(out[1]["about"], "Talk & signing")
        self.assertIsNone(out[1]["cost"])

    def test_canceled_moved_and_child_only_are_left_out(self):
        out = fetch.communico_events([item("Canceled", "2027-01-01 18:00:00", changed="1"),
                                      item("Moved", "2027-01-02 18:00:00", changed="3"),
                                      item("Baby Time", "2027-01-03 10:00:00", ages="Birth to age 5"),
                                      item("Kept", "2027-01-04 18:00:00", changed="0")])
        self.assertEqual([e["title"] for e in out], ["Kept"])


if __name__ == "__main__":
    unittest.main()
