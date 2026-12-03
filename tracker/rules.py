"""Deterministic checks for the author event tracker.

Code decides whether an event is upcoming, in an author's region, or a
duplicate. Claude only extracts candidates from pages and judges fuzzy
questions such as whether an event is open to the public.

Usage (from the repo root):

    python -m tracker.rules check
    python -m tracker.rules merge candidates.json [--today YYYY-MM-DD] [--dry-run]

`merge` reads candidate events, keeps the ones that pass every rule, merges
them into events.json, drops past events, and records newly announced event
IDs in state/sent.json. It prints a plain-text report for the run summary.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUTHORS = ROOT / "authors.json"
EVENTS = ROOT / "events.json"
ANNUAL = ROOT / "annual.json"
SENT = ROOT / "state" / "sent.json"

SOURCE_RANK = {"calendar": 0, "aggregator": 1, "search": 2}
EVENT_FIELDS = [
    "id", "slug", "name", "title", "start", "end", "time_local", "venue",
    "city", "county", "state", "country", "virtual", "public", "url",
    "source", "first_seen",
]
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# A repeat sighting never blanks these. A page that omits the county this
# week doesn't mean the event moved. (`end` is left out: null there is a fact.)
KEEP_IF_MISSING = ["title", "time_local", "venue", "city", "county", "state",
                   "country", "public", "url"]


# ---------------------------------------------------------------- helpers

def today_mountain() -> dt.date:
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/Denver")).date()
    except Exception:  # no tz database (bare Windows Python)
        return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=7)).date()


def norm(text: str | None) -> str:
    """Lowercase, drop punctuation, collapse spaces."""
    if not text:
        return ""
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(text.split())


def norm_county(county: str | None) -> str:
    c = norm(county)
    c = re.sub(r"\s+(county|parish|borough)$", "", c)
    return c


def parse_date(value) -> dt.date | None:
    """Full ISO dates only. Anything without a year is rejected."""
    if not isinstance(value, str) or not ISO_DATE.match(value):
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
WEEKDAYS = {d: i for i, d in enumerate(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])}


def resolve_year(text: str, today: dt.date) -> dt.date | None:
    """Pin the year of a listing like "Saturday, December 5" or "MAY 14 FRI".

    The weekday decides it. Only this year and the next two are considered,
    and the answer must be unique. This is not a guess: if no year (or more
    than one) fits, it returns None.
    """
    words = re.findall(r"[a-z]+|\d+", text.lower())
    month = next((MONTHS[w[:3]] for w in words if w[:3] in MONTHS and len(w) >= 3), None)
    weekday = next((WEEKDAYS[w[:3]] for w in words if w[:3] in WEEKDAYS and len(w) >= 3), None)
    day = next((int(w) for w in words if w.isdigit() and 1 <= int(w) <= 31), None)
    if None in (month, weekday, day):
        return None
    fits = []
    for year in (today.year, today.year + 1, today.year + 2):
        try:
            d = dt.date(year, month, day)
        except ValueError:
            continue
        if d.weekday() == weekday and d >= today - dt.timedelta(days=1):
            fits.append(d)
    return fits[0] if len(fits) == 1 else None


def event_id(ev: dict) -> str:
    key = f"{ev['slug']}|{ev['start']}|{norm(ev.get('venue'))}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()


def place_key(ev: dict) -> str:
    """Catches the same event listed with different venue spellings."""
    if ev.get("virtual"):
        return f"{ev['slug']}|{ev['start']}|virtual"
    return f"{ev['slug']}|{ev['start']}|{norm(ev.get('city'))}|{norm(ev.get('state'))}"


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ rules

def check_date(ev: dict, today: dt.date) -> str | None:
    start = parse_date(ev.get("start"))
    if start is None:
        return "no full date (needs YYYY-MM-DD)"
    end = parse_date(ev.get("end")) if ev.get("end") else None
    if ev.get("end") and end is None:
        return "end date is not YYYY-MM-DD"
    if (end or start) < today:
        return "already past"
    return None


def check_region(ev: dict, region: dict) -> str | None:
    if ev.get("virtual"):
        return None if region.get("virtual") else "virtual not allowed for this region"
    if region.get("anywhere"):
        return None
    country = (ev.get("country") or "").upper()
    if country != region.get("country", "US"):
        return f"outside region (country {country or 'missing'})"
    state = (ev.get("state") or "").upper()
    areas = [a for a in region.get("areas", []) if a["state"].upper() == state]
    if not areas:
        return f"outside region (state {state or 'missing'})"
    for area in areas:
        if area["counties"] == "all":
            return None
    county = norm_county(ev.get("county"))
    if not county:
        return f"county missing for {state} event"
    for area in areas:
        if county in {norm_county(c) for c in area["counties"]}:
            return None
    return f"outside region ({ev.get('county')} County, {state})"


def check_public(ev: dict) -> str | None:
    if ev.get("public") is False:
        return "not open to the public"
    return None


def evaluate(ev: dict, authors: dict, today: dt.date) -> str | None:
    """Return the reason to drop an event, or None to keep it.

    Region never drops an event. Every upcoming public event is published,
    and `annotate` records whether it is near and whether it is announced.
    """
    if ev.get("slug") not in authors:
        return f"unknown slug {ev.get('slug')!r}"
    return check_date(ev, today) or check_public(ev)


def annotate(ev: dict, authors: dict, regions: dict) -> None:
    """near: in the default region ("close to us"). match: passes the
    author's own region rule, so it is announced in the summary and alert."""
    ev["near"] = check_region(ev, regions["default"]) is None
    ev["match"] = check_region(ev, regions[authors[ev["slug"]]["region"]]) is None


def county_missing(ev: dict, regions: dict) -> bool:
    """True when a missing county is the only thing that could keep an
    event out of "close to us"."""
    reason = check_region(ev, regions["default"])
    return bool(reason) and reason.startswith("county missing")


def drop_venue_duplicates(events: list[dict], authors: dict) -> list[dict]:
    """A tracked person appearing at a tracked venue shows up twice. Keep
    the person's entry."""
    people = {}
    for e in events:
        if authors[e["slug"]].get("kind") != "venue" and not e.get("virtual"):
            people.setdefault((e["start"], norm(e.get("city")), norm(e.get("state"))), []).append(e)
    out = []
    for e in events:
        if authors[e["slug"]].get("kind") == "venue":
            same_day = people.get((e["start"], norm(e.get("city")), norm(e.get("state"))), [])
            text = norm(f"{e.get('name')} {e.get('title')}")
            if any(norm(p["name"]) in text for p in same_day):
                continue
        out.append(e)
    return out


# ------------------------------------------------------------------ merge

def merge(candidates: list[dict], config: dict, existing: list[dict],
          sent: set[str], today: dt.date):
    authors = {a["slug"]: a for a in config["authors"]}
    regions = config["regions"]

    kept: dict[str, dict] = {}
    for ev in existing:
        if ev.get("slug") in authors and check_date(ev, today) is None:
            if ev.get("country") not in (None, "US"):
                ev["state"] = None
            key = place_key(ev)
            if key not in kept or ev["first_seen"] < kept[key]["first_seen"]:
                kept[key] = ev

    rejected = []
    for raw in candidates:
        ev = {k: raw.get(k) for k in EVENT_FIELDS}
        entry = authors.get(ev["slug"], {})
        if entry.get("kind") == "venue":
            if not ev.get("name") or norm(ev["name"]) == norm(entry["name"]):
                rejected.append((ev, "venue event needs the featured author as name"))
                continue
            if not ev.get("title") or norm(ev["title"]) == norm(ev["name"]):
                rejected.append((ev, "venue event needs the book or event title as title"))
                continue
        elif entry and not ev.get("name"):
            ev["name"] = entry["name"]
        ev["virtual"] = bool(ev.get("virtual"))
        # state is a two-letter US code. Anything else ("New Zealand", a
        # province) would split one event into two in place_key.
        if ev.get("country") not in (None, "US") or (
                ev.get("state") and not re.fullmatch(r"[A-Z]{2}", ev["state"])):
            ev["state"] = None
        reason = evaluate(ev, authors, today)
        if reason:
            rejected.append((ev, reason))
            continue
        ev["id"] = event_id(ev)
        key = place_key(ev)
        old = kept.get(key)
        if old is None:
            ev["first_seen"] = today.isoformat()
            kept[key] = ev
        elif SOURCE_RANK.get(ev.get("source"), 9) <= SOURCE_RANK.get(old.get("source"), 9):
            # Same event seen again. Keep its id and first_seen, and take the
            # fresh details unless they come from a less authoritative source.
            ev["id"], ev["first_seen"] = old["id"], old["first_seen"]
            for f in KEEP_IF_MISSING:
                if ev.get(f) is None and old.get(f) is not None:
                    ev[f] = old[f]
            kept[key] = ev

    # Re-annotate everything, so edits to regions apply to stored events too.
    for ev in kept.values():
        annotate(ev, authors, regions)
    events = drop_venue_duplicates(list(kept.values()), authors)
    events.sort(key=lambda e: (e["start"], e["name"] or ""))
    new = [e for e in events if e["match"] and e["id"] not in sent]
    return events, new, rejected


def describe(ev: dict) -> str:
    when = ev["start"] + (f" to {ev['end']}" if ev.get("end") else "")
    where = "Virtual" if ev.get("virtual") else ", ".join(
        p for p in [ev.get("venue"), ev.get("city"), ev.get("state") or ev.get("country")] if p)
    flag = " [check: public status unclear]" if ev.get("public") is None else ""
    title = f" - {ev['title']}" if ev.get("title") else ""
    return f"{when}  {ev['name']}{title}. {where}.{flag}\n    {ev.get('url') or ''}"


# -------------------------------------------------------------------- CLI

def cmd_check(config: dict, annual: dict | None = None) -> int:
    problems = []
    regions = config.get("regions", {})
    for name, region in regions.items():
        for area in region.get("areas", []):
            if not re.fullmatch(r"[A-Z]{2}", area.get("state", "")):
                problems.append(f"region {name}: bad state {area.get('state')!r}")
            if area.get("counties") != "all" and not area.get("counties"):
                problems.append(f"region {name}: {area.get('state')} has no counties")
    slugs = set()
    for a in config.get("authors", []):
        if a["slug"] in slugs:
            problems.append(f"duplicate slug {a['slug']}")
        slugs.add(a["slug"])
        if a.get("region") not in regions:
            problems.append(f"{a['slug']}: unknown region {a.get('region')!r}")
        for src in a.get("sources", []):
            if src.get("type") not in config.get("source_types", {}):
                problems.append(f"{a['slug']}: unknown source type {src.get('type')!r}")
    annual = load_json(ANNUAL, {"events": []}) if annual is None else annual
    for e in annual.get("events", []):
        for field in ("slug", "name", "city", "usually", "url"):
            if not e.get(field):
                problems.append(f"annual {e.get('slug')}: missing {field}")
        for field in ("next_start", "next_end"):
            if e.get(field) is not None and not ISO_DATE.match(e[field]):
                problems.append(f"annual {e.get('slug')}: {field} is not YYYY-MM-DD")
        if e.get("next_end") and not e.get("next_start"):
            problems.append(f"annual {e.get('slug')}: next_end without next_start")
    for p in problems:
        print("PROBLEM:", p)
    print(f"{len(slugs)} authors, {len(regions)} regions, "
          f"{len(annual.get('events', []))} annual events, {len(problems)} problems")
    return 1 if problems else 0


def cmd_merge(path: str, today: dt.date, dry_run: bool) -> int:
    config = load_json(AUTHORS, None)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    candidates = payload["events"] if isinstance(payload, dict) else payload
    existing = load_json(EVENTS, {"events": []})["events"]
    sent = set(load_json(SENT, {"sent": []})["sent"])

    events, new, rejected = merge(candidates, config, existing, sent, today)
    authors = {a["slug"]: a for a in config["authors"]}
    people = [e for e in new if authors[e["slug"]].get("kind") != "venue"]
    venues: dict[str, int] = {}
    for e in new:
        if authors[e["slug"]].get("kind") == "venue":
            venues[authors[e["slug"]]["name"]] = venues.get(authors[e["slug"]]["name"], 0) + 1

    print(f"Run date {today.isoformat()}. {len(candidates)} candidates, "
          f"{len(new)} new, {len(events)} upcoming in total "
          f"({sum(e['near'] for e in events)} close to us).\n")
    print("NEW EVENTS" if people else "No new events this week.")
    for ev in people:
        print("  " + describe(ev))
    if venues:
        print("\nNEW AT VENUES")
        for name, n in sorted(venues.items()):
            print(f"  {name}: {n} new event{'s' if n != 1 else ''}")
    missing = [e for e in events if county_missing(e, config["regions"])]
    if missing:
        print("\nCounty missing (could be close to us):")
        for ev in missing:
            print(f"  {ev['slug']} {ev['start']} {ev.get('venue') or ''}, {ev.get('city') or ''} {ev.get('state') or ''}")
    if rejected:
        print("\nDropped by rules:")
        for ev, reason in rejected:
            print(f"  {ev.get('slug')} {ev.get('start')} {ev.get('city') or ''}: {reason}")

    if not dry_run:
        write_json(EVENTS, {
            "updated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
                            .isoformat().replace("+00:00", "Z"),
            "events": events,
        })
        write_json(SENT, {"sent": sorted(sent | {e["id"] for e in new})})
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m tracker.rules")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="validate authors.json")
    m = sub.add_parser("merge", help="filter candidates and update events.json")
    m.add_argument("candidates")
    m.add_argument("--today", type=dt.date.fromisoformat, default=None)
    m.add_argument("--dry-run", action="store_true")
    d = sub.add_parser("date", help='resolve a yearless listing, e.g. "Saturday, December 5"')
    d.add_argument("text", nargs="+")
    d.add_argument("--today", type=dt.date.fromisoformat, default=None)
    args = p.parse_args(argv)

    if args.cmd == "check":
        return cmd_check(load_json(AUTHORS, {}))
    if args.cmd == "date":
        found = resolve_year(" ".join(args.text), args.today or today_mountain())
        print(found.isoformat() if found else "UNRESOLVED")
        return 0 if found else 1
    return cmd_merge(args.candidates, args.today or today_mountain(), args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
