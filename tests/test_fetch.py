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


if __name__ == "__main__":
    unittest.main()
