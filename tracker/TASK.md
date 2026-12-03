# Weekly author event check (scheduled task prompt)

The weekly Claude scheduled task reads this file at the start of every run, so edits here take effect on the next run.

---

You are running the weekly author event check for the `xixiant/rabbitbrush` repo. Work from the repo root. The owner reads your summary by email, so make it readable.

## 1. Collect candidates

Read `authors.json`. For each author:

- **Sources.** Fetch every URL in `sources` with your web tools. Read the page and list each event it shows.
- **Discovery.** Only if today is the first Monday of the month, and the author has `"discover": true`: run at most 3 web searches for upcoming events by that author (use `name` and `aliases`). Prefer the author's own pages and venue pages over ticket resellers.
- Follow the author's `notes`. For example, match "Valerie June" only as the exact phrase.

Write every event you find to `candidates.json` (it is gitignored), as `{"events": [...]}`. Each item uses these fields:

| Field | Rule |
|---|---|
| `slug` | The author's slug from `authors.json` |
| `title` | Event title as the page gives it |
| `start`, `end` | `YYYY-MM-DD`. `end` is null for one-day events. If the page gives no year, still include the event with `start` as written. The rules will drop it. Never guess a year. |
| `time_local` | e.g. `"7:00 PM"`, or null |
| `venue`, `city` | As listed |
| `county` | US in-person events: the county the venue is in, without the word "County". Look it up if you aren't sure. Do not guess. Use null if you can't determine it. |
| `state` | Two-letter code for US events, else null |
| `country` | Two-letter ISO code, e.g. `US`, `GB` |
| `virtual` | true only if the event can be attended online |
| `public` | true if anyone can attend. Ticketed concerts, festivals, and bookstore or library events count as public. false if it's for students, members, or invitees only. null only when a campus or school event doesn't say |
| `url` | The most specific page for the event |
| `source` | `calendar` (the author's own page), `aggregator`, or `search` |

Include events even if you think they are outside the region or in the past. The rules decide that, not you.

## 2. Apply the rules

```
python -m tracker.rules merge candidates.json
```

This drops past, undated, private, and out-of-region events, removes duplicates, updates `events.json`, and records new events in `state/sent.json`. Keep its printed report.

## 3. Write the summary

Overwrite `state/last-run.md` with the run summary. A GitHub Actions workflow posts this file as an issue, and GitHub emails the owner. Use this order:

1. A first line: `Run date YYYY-MM-DD.`, using the date from the rules report. It is in Mountain time, which can differ from the UTC date.
2. **New events**, copied from the report's NEW EVENTS list. If there are none, write "No new events this week." on its own line.
3. **Sources that failed**: any URL that didn't load or showed no event list, one line each.
4. **Dropped for a missing county**, if any, so the owner can check them.

Keep it short. No other commentary. Write this file every run, even when nothing changed, so the owner knows the run happened.

## 4. Commit and push

Commit `events.json`, `state/sent.json`, and `state/last-run.md` with the message `Weekly events update YYYY-MM-DD` (the same Mountain date), and push directly to `main` (not a `claude/` branch). Do not commit `candidates.json` or change any other file. If the push fails, say so at the top of your final message.

## 5. Finish

End with the same text you wrote to `state/last-run.md`.
