# Rebuild this site and its weekly event check

This guide is written for a large language model (LLM) with a shell, web tools and access to a GitHub account. A person can follow it too. It describes the site as of December 28, 2026.

The result is a static website whose home page lists upcoming events by chosen authors, performers and venues. Once a week an LLM reads the event pages, a Python script applies the rules, and the site updates itself. There is no server and no database.

If you are an LLM starting from this file, ask the owner for the four things under 'What only the owner can do' first. Then work through the steps in order. Each step ends with a check. Don't go on until it passes.

## The idea

Split the work by what each side is good at.

- **The LLM reads and judges.** It turns messy web pages into structured candidates. It decides fuzzy questions, such as whether a campus talk is open to the public.
- **Code decides.** A script settles dates, regions, duplicates and what counts as new. The same input always gives the same answer, and tests cover it.
- **Git is the database.** Every run is a commit, so any week can be inspected or undone.

```
authors.json ──► LLM, weekly, following tracker/TASK.md
                   reads pages and feeds (tracker/fetch.py helps)
                   searches the web for unlisted events
                        │
                        ▼
                 candidates.json ──► tracker/rules.py merge ──► events.json
                                                             └► state/sent.json
                 state/last-run.md ──► commit and push to main
                        │                        │
                        ▼                        ▼
        GitHub Action opens an issue     GitHub Pages republishes
        and GitHub emails the owner      and index.html reads events.json
```

## The files that matter

The real scripts are in this repository. Read them rather than working from the summaries here. If this guide and a file disagree, the file wins.

| File | Role |
|---|---|
| [`tracker/TASK.md`](tracker/TASK.md) | The full instructions the LLM follows each week. This is the heart of the process |
| [`tracker/rules.py`](tracker/rules.py) | Dates, regions, duplicates, what is new. Python standard library only |
| [`tracker/fetch.py`](tracker/fetch.py) | Readers for five kinds of calendar feed, plus a headless browser for pages built by JavaScript |
| [`authors.json`](authors.json) | Who and what to track, where to look, and the regions |
| [`annual.json`](annual.json) | Yearly festivals, rechecked in the first week of each month |
| [`tests/`](tests) | Tests for the rules and the feed readers |
| [`.github/workflows/notify.yml`](.github/workflows/notify.yml) | Turns each week's summary into a GitHub issue |
| [`index.html`](index.html), [`list.html`](list.html), [`site.css`](site.css) | The pages. They load the JSON files in the browser |
| [`README.md`](README.md) | File formats, how to add someone, and how to recognize each feed type |

## What only the owner can do

1. Create or choose the GitHub repository and connect it to Claude. Pages is free for public repositories.
2. Turn on GitHub Pages and, if wanted, point a domain at it.
3. Create the weekly scheduled task. This site uses Claude Code scheduled tasks, which need a paid Claude plan. Any scheduler works if its LLM has a shell, web fetch, web search and permission to push.
4. Say who to track, which places count as close to home, and what to change on the pages.

## Path A: bring this same site back

Use this when the site or the scheduled task is lost and the repository, or a copy of it, survives.

1. Clone the repository. Keep `events.json` and `state/sent.json`. Without `sent.json`, every known event is announced as new again.
2. Run the checks in step 2 below.
3. Redo steps 5 to 8 for whichever of Pages, the domain, the issue workflow and the scheduled task is missing.

To return to a particular week, use the commit named `Weekly events update YYYY-MM-DD`.

## Path B: make a new site like it

### Step 1. Copy the repository

```
git clone https://github.com/xixiant/rabbitbrush mysite
cd mysite
rm -rf .git CNAME
git init -b main
```

Delete `CNAME` as shown. It claims the domain rabbitbrush.net, which isn't yours.

**Check:** `ls` shows `tracker`, `tests`, `authors.json` and `index.html`.

### Step 2. Prove the code works before changing anything

Use Python 3.10 or later.

```
python -m unittest discover tests
python -m tracker.rules check
```

**Check:** the tests end in `OK`, and the second command reports `0 problems`.

Do this before editing `authors.json`. The tests use real entries and regions from it, so a new list will break some of them. Rewrite those tests around your own entries in step 4.

### Step 3. Clear the old results

```
echo '{"updated_at": null, "events": []}' > events.json
echo '{"sent": []}' > state/sent.json
echo 'No runs yet.' > state/last-run.md
```

**Check:** `python -m http.server` serves a home page that says nothing is close by.

### Step 4. Make it yours

- **`authors.json`:** replace the entries in `authors`. 'Adding someone' in `README.md` lists the fields and shows how to choose a source `type`. Set `regions.default` to your own counties. Keep the region names `default` and `anywhere`.
- **`annual.json`:** replace the festivals, or set `events` to an empty list.
- **`tracker/TASK.md`:** change the repository name in the first paragraph and the examples that name people or places.
- **`tracker/fetch.py`:** change `UA`, the name the reader gives to websites, to your own site.
- **Time zone:** the code uses `America/Denver` in `tracker/rules.py`, `tracker/TASK.md` and `notify.yml`. Change all three together.
- **Pages:** in `index.html`, change the title, the name, the LinkedIn link, the photo and the sidebar. Change the title in `list.html`, `about.html` and `events.html`. Rewrite `about.html`, including its area list and its links to this guide. Delete `quiz/` and its button unless you want a shrub quiz.
- **Tests:** replace the slugs and counties in `tests/test_rules.py` with yours. Keep one test per rule.

**Check:** both commands from step 2 pass again.

Then try the rules without a real run. Save one invented event for someone on your list as `candidates.json`, with every field from the table in `TASK.md`. Run `python -m tracker.rules merge candidates.json --dry-run`. The report should list it. Change the date to last year and it should be dropped as `already past`.

### Step 5. Publish

Commit and push to `main` on GitHub. In the repository, open Settings, then Pages. Choose 'Deploy from a branch', then `main` and `/ (root)`. The empty `.nojekyll` file tells Pages to serve the files as they are.

**Check:** the address that Pages shows loads the home page.

### Step 6. Add a domain (optional)

1. In Settings, then Pages, enter the domain under 'Custom domain'. GitHub commits a `CNAME` file.
2. At the domain registrar, delete the parked default records. Add four `A` records for the bare domain: `185.199.108.153`, `185.199.109.153`, `185.199.110.153` and `185.199.111.153`. Add a `CNAME` record for `www` that points to `<user>.github.io`.
3. Turn on 'Enforce HTTPS' when GitHub offers it.

DNS changes and the HTTPS option can each take up to 24 hours. Compare the addresses with [GitHub's current instructions](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site) before using them.

**Check:** the domain loads the site over `https`.

### Step 7. Turn on the weekly email

`notify.yml` runs whenever a push to `main` changes `state/last-run.md`. It closes last week's issue and opens a new one. Issues and Actions must be on in the repository settings. The owner must be watching the repository to get the email.

**Check:** run 'Weekly events notice' by hand from the Actions tab. An issue should open.

### Step 8. Schedule the weekly run

Create a Claude Code scheduled task at [claude.ai/code/routines](https://claude.ai/code/routines). These are this site's settings:

| Setting | Value |
|---|---|
| Schedule | `10 14 * * 1`, Mondays at 14:10 UTC. That is 7:10 AM in Denver in winter and 8:10 AM in summer |
| Repository | the site's repository |
| Network access | 'Full'. The default level allows only common developer hosts, so the feed readers and the headless browser would be blocked |
| Model | Claude Sonnet 5.5 |
| Session | a new one each run, so nothing carries over except what is in the repository |

This is the whole stored prompt. Change the repository name.

```
You are running the weekly author event check for the xixiant/rabbitbrush repo.

Read tracker/TASK.md in this repo and follow it exactly. It is the full set of instructions and may have changed since last week.

Key points, in case anything is unclear:
- Use your web tools (WebFetch, WebSearch) to read event pages. The shell may not be able to reach arbitrary websites.
- The rules script decides region, dates and duplicates: python -m tracker.rules merge candidates.json
- Write state/last-run.md, then commit the files TASK.md lists (events.json, state/sent.json, state/last-run.md, and annual.json when you changed it) and push directly to main, not to a claude/ branch.
- If a web tool is unavailable or blocked, still write state/last-run.md saying which tool failed, commit and push it, and say so at the top of your final message.
```

The prompt is short on purpose. The real instructions live in `TASK.md`, so they are versioned and an edit takes effect on the next run.

**Check:** start a run by hand. It should push one commit named `Weekly events update YYYY-MM-DD`, an issue should open, and the home page should show events. The first run announces everything as new.

## What happens in a run

The run on December 28, 2026 took about three minutes. It produced 141 candidates, found 2 new events and left 153 upcoming events, 64 of them close to home. One source failed and was reported.

1. **Read the feeds.** `tracker/fetch.py` prints one event per line for sites with a machine-readable calendar. It prints the visible text for pages that need JavaScript.
2. **Read the other pages.** The LLM fetches each one and asks for every upcoming event with its full date, title, venue, city and state.
3. **Search.** It searches the web for each person, because festivals and campuses often announce an event before the author does.
4. **Write `candidates.json`.** It includes everything, even events that look past or far away. The script does the filtering.
5. **Merge.** `python -m tracker.rules merge candidates.json` updates the published list and prints a report.
6. **Report.** The LLM writes `state/last-run.md` from that report, including every source that failed.
7. **Commit and push to `main`.** This publishes the site and triggers the email.
8. **Alert.** It sends a phone notification only for a new event by a tracked person, a failed source or a failed push.

## If the code is gone: what the rules must do

This is enough to rewrite `tracker/rules.py`. For each candidate, in order:

1. Reject a venue event whose `name` is missing or is the venue itself, or whose `title` is missing or repeats the name. For a person's event, fill in a missing `name` from `authors.json`.
2. Set `state` to null when the country isn't the US or the value isn't a two-letter code.
3. Reject an unknown `slug`, a `start` or `end` that isn't a full `YYYY-MM-DD` date (a null `end` is fine), an event whose `end` (or `start`, if there is no end) is before today, and an event with `public` false. Keep `public` null and flag it in the report.
4. Give it an `id`: the SHA-1 hash of `slug|start|venue`, with the venue in lowercase and without punctuation.
5. Match it to a stored event by slug, start date, city and state, or by slug, date and 'virtual' for online events. Leave the venue out, since its spelling varies.
6. On a match, keep the old `id` and `first_seen`. Take the new details unless their source ranks lower. The ranking is the author's own calendar, then an aggregator, then search. Never let a blank replace a known value, except for `end`.

Then, for the whole list:

7. Remove stored events that are past or whose slug is no longer in `authors.json`.
8. Mark each event `near` if it passes the `default` region and `match` if it passes its own entry's region. Region never removes an event. A US event passes if its county is listed for its state, or if the state's `counties` is `"all"`. Online events pass both.
9. If a tracked person appears at a tracked venue, keep only the person's entry.
10. New events are those with `match` true whose `id` isn't in `state/sent.json`. Add them to it.

A separate `date` command finds the year for a listing such as "Saturday, December 5". It tries this year and the next two and answers only if exactly one fits the weekday.

## Lessons already paid for

- **Never let the LLM guess a year.** Many listings leave it out. Use the weekday or drop the event.
- **Read long output in full.** Author events are often far down a calendar, and `head` hides them.
- **Hidden dates are common.** Tour widgets show "MAY 14" and keep the full date in the page markup. The `rendered` reader prints both.
- **Pages drop details from week to week.** An early version let a blank county erase a known one, and events vanished from 'close to us'.
- **Venue listings name the venue, not the author.** Requiring a featured name and a title fixed that.
- **A fetched page can be an old copy.** Compare its dates with today's before trusting it.
- **Sources fail quietly.** Report every failure, every week. Write the summary even when nothing changed, so silence always means that the run didn't happen.
- **Respect a refusal.** If a site blocks automated readers, leave it alone and use search results or another public listing.

## Limits of this guide

- The `quiz/` questions and photos were built from a slide deck that isn't in the repository. The finished quiz is.
- `README.md` also describes a second version, with a fetcher that runs in GitHub Actions and writes `changes.json`. It hasn't been built, and nothing here depends on it.
- Settings that live outside the repository, such as the scheduled task, can change without this file changing.
- Two runs won't find exactly the same events. The rules are repeatable. The reading and searching are not.
