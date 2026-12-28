# rabbitbrush

Personal website (rubber rabbitbrush) plus an author event tracker.

The site is hand-written HTML, with no build step. GitHub Pages serves the repo root, so every push publishes. The tracker is a weekly Claude scheduled task that writes `events.json` to the root, where the home page reads it.

## Site

- `index.html` is the home page. Its event list reads `events.json` and `authors.json` in the browser, so the weekly run updates it with no render.
- `list.html` is 'who's on the list': `authors.json` grouped by kind with upcoming-event counts, plus `annual.json` as 'Every year'.
- `about.html` says what the site does, the areas it covers, the languages and the font. Update its area list by hand when the `default` region in `authors.json` changes.
- `site.css` styles all three pages. The font is Atkinson Hyperlegible Next (SIL Open Font License), self-hosted in `fonts/` with its license. `fonts/fonts.css` declares it for all pages, the quiz included.
- `events.html` only redirects old links to the home page, keeping any `#everywhere+places` filter.
- `quiz/` is the shrub quiz. Rebuild its questions and photos from the deck with `python quiz/build_quiz.py "<path>/Plants of Roxborough.pptx"`. The answer key lives in that script.
- `.nojekyll` tells Pages to serve files as-is.
- `CNAME` holds the domain, `rabbitbrush.net`.
- `REPLICATE.md` explains how to rebuild the site and the weekly check from scratch, and holds the scheduled task's stored prompt. The About page links to it.

## Tracker

```
                 GitHub Actions (v2, full internet)
authors.json ──► fetcher: fetch → strip → hash → diff ──► changes.json
                 + structured parsers (tribe / JSON-LD)       │
                                                              ▼
                 Claude scheduled task (weekly, tracker/TASK.md)
                 1. read changes.json (v1: fetch pages itself)
                 2. extract events → candidates.json
                 3. monthly: web search for events not on known pages
                 4. tracker/rules.py: date, region, dedupe ──► events.json
                 5. write state/last-run.md, commit ──► notify.yml opens an issue ──► email
                                                              │
home page (index.html) ◄── fetches /events.json at view time
```

**Why the split:** the scheduled task reads most pages through its web tools, which return summaries rather than raw HTML. Its shell has full network access, which the feed readers need. The planned fetcher would hash and compare raw pages in GitHub Actions, so the task could skip those that haven't changed.

**Rule of thumb:** code decides whether an event is upcoming, in a region, or a duplicate. Claude reads messy pages and judges fuzzy questions, such as whether a school seminar is open to the public.

### Files

| File | Written by | Purpose |
|---|---|---|
| `index.html`, `list.html` | Claude | Home page with the event list, and who's on the list. Both load the JSON files in the browser |
| `authors.json` | you | Who to track, region rules, known event pages |
| `annual.json` | you, scheduled task (dates) | Annual festivals and conferences for the "Every year" section. The task refreshes next dates monthly |
| `tracker/rules.py` | Claude (v1), you (extend) | Date, region, public, and dedupe checks. Merges into `events.json` |
| `tracker/TASK.md` | you and Claude | The scheduled task's prompt |
| `tracker/fetch.py` | Claude | Reads `seated`, `tribe`, `localist`, `livewhale` and `communico` feeds, and JavaScript-built (`rendered`) pages the web tools can't see |
| `requirements.txt` | Claude | `playwright`, for `rendered` sources |
| `tests/test_rules.py` | Claude | `python -m unittest discover tests` |
| `events.json` | scheduled task | Published list of matching upcoming events |
| `state/sent.json` | scheduled task | IDs of events already announced |
| `state/last-run.md` | scheduled task | This week's run summary |
| `.github/workflows/notify.yml` | Claude | Posts `state/last-run.md` as a `weekly-run` issue and closes last week's. GitHub emails the owner |
| `candidates.json` | scheduled task | Raw extracted events for one run. Gitignored |
| `state/pages/<slug>-<n>.txt`, `.sha256` | fetcher (v2) | Last stripped text and hash of each source page |
| `changes.json` | fetcher (v2) | What changed since the last run |
| `.github/workflows/fetch.yml` | you (v2) | Weekly fetcher run |

### Commands

```
python -m tracker.rules check                       # validate authors.json and annual.json
python -m tracker.fetch seated <url>                # print a Seated tour feed as events
python -m tracker.fetch tribe <url>                 # print a WordPress Events Calendar feed
python -m tracker.fetch localist <url>              # print a campus calendar (Localist) feed
python -m tracker.fetch livewhale <url>             # print a campus calendar (LiveWhale) feed
python -m tracker.fetch communico <url>             # print a library calendar (Communico) feed
python -m tracker.fetch rendered <url>              # render a JS page, print text plus markup dates
python -m tracker.rules merge candidates.json       # apply rules, update events.json and state/sent.json
python -m tracker.rules merge candidates.json --dry-run --today 2027-01-04
python -m tracker.rules date "Saturday, December 5"     # resolve a yearless listing from its weekday
python -m unittest discover tests
```

### People, places, and regions

`authors.json` lists people (`kind` author, musician, comedian or speaker) and places (`kind` venue). Places are bookstores, reading series and campus calendars: Boulder Bookstore, Tattered Cover (via its Eventbrite page), Colorado College Visiting Writers, CU Boulder talks, Old Firehouse Books, Innisfree Poetry Bookstore (search only, since its website is broken), and the Newman Center for the Performing Arts at the University of Denver (DU), which hosts the 'Denver Post' Pen & Podium author series. Place entries capture every public one-off event there, within any limits in their `notes`, with the featured author as `name` and the book or talk as `title`. The merge drops a place event missing either.

The home page's event list has two sets of buttons. People / Places / Both picks whose events show, defaulting to Both. Close to us / Everything everywhere is described below. The choice is kept in the URL, e.g. `#everywhere+places`.

Nothing is dropped for location. Every upcoming public event is published, with two flags:

- **`near`**: inside the `default` region below. The home page's "Close to us" view shows these. "Everything everywhere" shows all.
- **`match`**: passes the entry's own region rule. Only these are announced in the weekly summary and phone alert. Venue events are counted, not listed.

A person appearing at a tracked venue is listed once, under the person.

Region rules are defined under `regions`. Each entry uses one.

- **`anywhere`**: everything, worldwide. Used for Agnes Obel, Jeanette Winterson, and Paolo Bacigalupi.
- **`default`**: in-person events in the listed counties, or anywhere in a state whose `counties` is `"all"`.
  - CO: Larimer, Weld, Boulder, Broomfield, Adams, Denver, Arapahoe, Jefferson, Douglas, El Paso, Summit, Clear Creek, Lake, Park, Chaffee, Routt, Gunnison
  - NM: Taos
  - NC: the counties touched by the Capital Area MPO (CAMPO) and Triangle West TPO (formerly DCHC MPO). Partly covered counties match whole.
  - PA: the Pennsylvania counties of the Delaware Valley Regional Planning Commission (DVRPC)
  - CA: the six Southern California Association of Governments (SCAG) counties plus San Diego
  - MA: the whole state
- **Both rules:** virtual events always match.

Matching is by county, so every in-person US candidate needs `state` and `county`. A candidate with no county in a county-listed state is still published, but not as `near`, and the report lists it.

### Adding someone

1. Add an entry to `authors` in `authors.json`. Required: `slug` (lowercase-hyphenated), `name`, `kind` (author, musician, comedian, speaker, or venue), `region` (`default` or `anywhere`), `discover` (true for people), `sources` (can be empty), `notes`. Optional: `aliases`, `homepage` (linked from 'who's on the list').
2. Find their events page, if any, and pick its `type` by how the page is built:
   - Dates visible in the page source: `html`.
   - A Seated widget (`data-artist-id` in the source): `seated`, with `https://cdn.seated.com/api/tour/<artist-id>?include=tour-events`.
   - WordPress with The Events Calendar (`tribe-events` in the source): `tribe`, with `<site>/wp-json/tribe/events/v1/events`.
   - A Localist campus calendar (`calendar.<school>.edu`): `localist`, with `<calendar>/api/2/events?days=180&pp=100&type=<filter id>`. Filter ids are listed at `<calendar>/api/2/events/filters`.
   - A LiveWhale campus calendar (`/live/` in its links): `livewhale`, with `<calendar>/live/json/events/group/<group name>/`. Also accepts `/tag/<tag>/` or `/search/<words>/` in place of `/group/...`.
   - A Communico library calendar (`libnet.info` or `communico.co` in the source): `communico`, with `https://<library>.libnet.info/eeventcaldata`. The fetcher asks for the next 180 days.
   - A LibCal library calendar (`libcal.com`): no reader yet. Its JSON answers one day at a time. Prefer the library's own series page (`html`).
   - Dates only appear after JavaScript runs (Wix, Squarespace widgets, Elfsight): `rendered`.
   - No page: leave `sources` empty. The weekly search still covers them.
3. Run `python -m tracker.rules check`. The next weekly run picks them up.

To add an annual festival, add an entry to `annual.json` with `slug`, `name`, `host`, `city`, `state`, `usually` (e.g. "Two days in September"), `url` (the official page), `about`, and `next_label`, `next_start`, `next_end` (null if not yet announced). The first run of each month refreshes the dates from `url`.

Sites that block automated readers (a Cloudflare check, a 403) are left alone. Don't work around them.

### Contracts

#### `candidates.json` (scheduled task → rules)

`{"events": [...]}`, using the `events.json` item fields below minus `id`, `name`, and `first_seen`, which the rules fill in. Field rules are in `tracker/TASK.md`.

#### `events.json` (published)

```json
{
  "updated_at": "2026-12-07T14:20:00Z",
  "events": [
    {
      "id": "sha1(slug|start|normalized venue)",
      "slug": "camille-dungy",
      "name": "Camille T. Dungy",
      "title": "An Evening with Camille T. Dungy",
      "start": "2027-03-24",
      "end": null,
      "time_local": null,
      "venue": "Tattered Cover Book Store",
      "city": "Denver",
      "county": "Denver",
      "state": "CO",
      "country": "US",
      "virtual": false,
      "public": true,
      "url": "https://example.org/event",
      "source": "calendar",
      "first_seen": "2026-12-07"
    }
  ]
}
```

- `start` is an ISO date. Events with no year are dropped.
- Past events are pruned on every run. An event stays while `end` (or `start`) is today or later, Mountain time.
- `source` is `calendar` (author's own page), `aggregator`, or `search`. When the same event comes from two sources, the more authoritative one's details win, and `id` and `first_seen` are kept.
- Duplicates are matched on author, date, city, and state, so venue spelling differences don't create two entries.
- `public: false` is dropped. `public: null` means unknown, and the page shows it with a "check" flag.
- `near` and `match` are booleans set by the rules on every run (see People, places, and regions).

#### `changes.json` (fetcher → scheduled task, v2)

```json
{
  "generated_at": "2026-12-07T12:00:00Z",
  "pages": [
    {
      "slug": "camille-dungy",
      "url": "https://camilledungy.com/calendar/",
      "type": "html",
      "changed": true,
      "added_lines": ["March 24, 2027", "Bowers Writers House, Elizabethtown, PA"],
      "structured_events": [],
      "error": null
    }
  ]
}
```

- The task skips pages with `changed: false`.
- `structured_events` uses the candidate item shape. Fill it when a parser (tribe API, JSON-LD `@type: Event`) handled the page.
- `added_lines` holds only lines new since the last run.

### Schedule

- Fetcher (v2): Mondays 05:00 Mountain. Cron is written in UTC, so it shifts an hour with daylight saving.
- Scheduled task: Mondays 14:10 UTC (07:10 Mountain in winter, 08:10 in summer). It reads `tracker/TASK.md` each run.
- Discovery search: every run, up to 2 searches per person. Unofficial listings (festivals, campuses, bookstores) count.

## Who builds what

**Claude (v1):** this skeleton, `tracker/rules.py`, the site pages, the scheduled task, and a first test run. In v1 the task fetches every source page itself each week.

**You:**
1. Check the `unverified` and `inferred` sources in `authors.json`. Add event pages for Bacigalupi, Winterson, Mandel, and Groff if they have them.
2. Build the v2 fetcher in GitHub Actions: fetch, strip, hash, diff, and emit `changes.json`, with parsers for `tribe` and JSON-LD `Event` blocks.
3. Optional: a distance-based region rule.
