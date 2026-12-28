# Weekly author event check (scheduled task prompt)

The weekly Claude scheduled task reads this file at the start of every run, so edits here take effect on the next run.

---

You are running the weekly author event check for the `xixiant/rabbitbrush` repo. Work from the repo root. The owner reads your summary by email, so make it readable.

## 1. Collect candidates

First, set up the page renderer with the same Python that runs the scripts: `python -m pip install -q -r requirements.txt && python -m playwright install --with-deps chromium`. If `--with-deps` fails, retry without it. If the renderer still won't start, treat `rendered` sources as failed and carry on.

Read `authors.json`. For each entry (people and places):

- **Sources.** Read every URL in `sources` according to its `type`, then list each event it shows:
  - `html` and `aggregator`: your web tools.
  - `tribe`: `python -m tracker.fetch tribe <url>`. Same output shape as `seated`.
  - `localist`: `python -m tracker.fetch localist <url> > /tmp/<slug>.txt`, then read the whole file. One campus event per line, with its first upcoming date. Lines with `"recurring": true` are series. Skip them.
  - `livewhale`: `python -m tracker.fetch livewhale <url> > /tmp/<slug>.txt`, then read the whole file. One line per show or run of shows, with `start`, `end` and the hall as `venue`.
  - `communico`: `python -m tracker.fetch communico <url> > /tmp/<slug>.txt`, then read the whole file. One library event per line, grouped by title, with its first upcoming date and how many times it occurs. Lines with `"recurring": true` are series. Skip them.
  - `seated`: `python -m tracker.fetch seated <url>`. Each output line is one event with a full date. `address` is "City, ST" or "City, Region, Country".
  - `rendered`: `python -m tracker.fetch rendered <url> > /tmp/<slug>.txt`, then read the whole file with the Read tool. Never cut it with `head` or `tail`: calendars run long, and the author events are often far down. The visible list may omit years. Take full dates from the `DATES IN PAGE MARKUP` section at the end, or resolve them with the date helper below.
- **Discovery.** Every run, for each person (not venue) with `"discover": true`: run up to 2 web searches for their upcoming public appearances anywhere. Unofficial listings count as much as official ones: festival lineups, campus and library talks, bookstore events, conventions, live podcast tapings, and virtual talks. Use `name` and `aliases`, e.g. `"Martha Wells" 2027 event` and `"Martha Wells" in conversation tickets`. When a result looks promising but its snippet lacks a full date or place, read the page with WebFetch. Use the most specific page as `url`, and set `source` to `search`. Skip ticket resellers. Venues with `"discover": true` get 1 search each, as their notes describe.
- **Venues** (`"kind": "venue"`: bookstores, reading series, campus calendars): list every public one-off event, within any limits the entry's notes set. Set `slug` to the venue's slug, `name` to the featured author or performer, and `title` to the book or event title. Example: `"name": "Carl S. Hofmann", "title": "Finding Our Way Home", "venue": "Boulder Bookstore"`. Both are required. The merge drops a venue event with no title. Bookstore listings usually show the title in the heading, description or link text. Use the main title without its subtitle ("The Power in Your Hands", not "The Power in Your Hands: Liberate Yourself from Attachment to Technology"). Skip recurring series such as story times, book clubs and open mics.
- Follow each entry's `notes`. For example, match "Valerie June" only as the exact phrase.
- **Dates without a year.** If a listing shows the weekday with the month and day ("Saturday, December 5"), run `python -m tracker.rules date "Saturday, December 5"` and use the date it prints. If it prints `UNRESOLVED`, keep `start` as written.

Write every event you find to `candidates.json` (it is gitignored), as `{"events": [...]}`. Each item uses these fields:

| Field | Rule |
|---|---|
| `slug` | The author's slug from `authors.json` |
| `title` | Event title as the page gives it |
| `start`, `end` | `YYYY-MM-DD`. `end` is null for one-day events. If the page gives no year and the date helper can't resolve it, include the event with `start` as written. The rules will drop it. Never guess a year. |
| `time_local` | e.g. `"7:00 PM"`, or null |
| `venue`, `city` | As listed |
| `county` | US in-person events: the county the venue is in, without the word "County". Look it up if you aren't sure. Do not guess. Use null if you can't determine it. |
| `state` | Two-letter code for US events, else null |
| `country` | Two-letter ISO code, e.g. `US`, `GB` |
| `virtual` | true only if the event can be attended online |
| `public` | true if anyone can attend. Ticketed concerts, festivals, and bookstore or library events count as public. false if it's for students, members, or invitees only. null only when a campus or school event doesn't say |
| `url` | The most specific page for the event |
| `source` | `calendar` (the author's own page), `aggregator`, or `search` |

Include events everywhere, and even ones you think are past. The rules decide what is past, what is close to home, and what gets announced.

## 2. Annual events (first week of the month)

Run `TZ=America/Denver date +%F`. If the day is the 1st through the 7th, do this step. Otherwise skip to step 3.

Open each `url` in `annual.json` with your web tools:

- If the official page states dates for the next edition, set `next_label` to the dates exactly as the page words them, and `next_start` and `next_end` to ISO dates (`next_end` null if the page gives only a start or "the week of"). Never take dates from news or third-party listings.
- If the event in `next_*` has ended and no new dates are posted, set all three to null.
- Set `checked` to today's Mountain date, whether or not anything changed.
- Run `python -m tracker.rules check` and fix any problem it reports.

## 3. Apply the rules

```
python -m tracker.rules merge candidates.json
```

This drops past, undated and private events, marks which are close to home, removes duplicates, updates `events.json`, and records new events in `state/sent.json`. Keep its printed report.

## 4. Write the summary

Overwrite `state/last-run.md` with the run summary. A GitHub Actions workflow posts this file as an issue, and GitHub emails the owner. Use this order:

1. A first line: `Run date YYYY-MM-DD.`, using the date from the rules report. It is in Mountain time, which can differ from the UTC date.
2. **New events**, copied from the report's NEW EVENTS list. If there are none, write "No new events this week." on its own line.
3. **New at venues**, copied from the report's NEW AT VENUES counts, if any.
4. **Sources that failed**: any URL that didn't load, returned an error, or couldn't be read, one line each. A page that loaded but lists no upcoming events is not a failure. Neither is a failure the entry's notes say to expect. Leave both out.
5. **County missing**, copied from the report, if any, so the owner can check them.
6. **Annual dates**, only on runs that did step 2: "Checked N annual events", then one line per event whose dates changed, e.g. "Lit Fest: June 11–18, 2027".

Keep it short. No other commentary. Write this file every run, even when nothing changed, so the owner knows the run happened.

## 5. Commit and push

Commit `events.json`, `state/sent.json`, `state/last-run.md`, and `annual.json` if you changed it, with the message `Weekly events update YYYY-MM-DD` (the same Mountain date), and push directly to `main` (not a `claude/` branch). Do not commit `candidates.json` or change any other file. If the push fails, say so at the top of your final message.

## 6. Phone alert

If there are new events from people (not venues), or any source failed, or the push failed, send a push notification with a one-line summary, e.g. "2 new events (Agnes Obel, Valerie June), 6 new at bookstores. 1 source failed." Venue events alone don't trigger an alert. Send nothing in a quiet week.

## 7. Finish

End with the same text you wrote to `state/last-run.md`.
