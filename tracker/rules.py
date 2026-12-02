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
SENT = ROOT / "state" / "sent.json"

SOURCE_RANK = {"calendar": 0, "aggregator": 1, "search": 2}
EVENT_FIELDS = [
    "id", "slug", "name", "title", "start", "end", "time_local", "venue",
    "city", "county", "state", "country", "virtual", "public", "url",
    "source", "first_seen",
]
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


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


def evaluate(ev: dict, authors: dict, regions: dict, today: dt.date) -> str | None:
    """Return None if the event passes, else the reason it was dropped."""
    author = authors.get(ev.get("slug"))
    if author is None:
        return f"unknown slug {ev.get('slug')!r}"
    return (
        check_date(ev, today)
        or check_public(ev)
        or check_region(ev, regions[author["region"]])
    )


# ------------------------------------------------------------------ merge

def merge(candidates: list[dict], config: dict, existing: list[dict],
          sent: set[str], today: dt.date):
    authors = {a["slug"]: a for a in config["authors"]}
    regions = config["regions"]

    kept: dict[str, dict] = {}
    for ev in existing:
        if check_date(ev, today) is None:
            kept[place_key(ev)] = ev

    added, rejected = [], []
    for raw in candidates:
        ev = {k: raw.get(k) for k in EVENT_FIELDS}
        if ev["slug"] in authors and not ev.get("name"):
            ev["name"] = authors[ev["slug"]]["name"]
        ev["virtual"] = bool(ev.get("virtual"))
        reason = evaluate(ev, authors, regions, today)
        if reason:
            rejected.append((ev, reason))
            continue
        ev["id"] = event_id(ev)
        key = place_key(ev)
        old = kept.get(key)
        if old is None:
            ev["first_seen"] = today.isoformat()
            kept[key] = ev
            added.append(ev)
        else:
            # Same event seen again. Keep its id and first_seen, but prefer
            # details from the more authoritative source.
            if SOURCE_RANK.get(ev.get("source"), 9) < SOURCE_RANK.get(old.get("source"), 9):
                ev["id"], ev["first_seen"] = old["id"], old["first_seen"]
                kept[key] = ev

    events = sorted(kept.values(), key=lambda e: (e["start"], e["name"] or ""))
    new = [e for e in events if e["id"] not in sent]
    return events, new, rejected


def describe(ev: dict) -> str:
    when = ev["start"] + (f" to {ev['end']}" if ev.get("end") else "")
    where = "Virtual" if ev.get("virtual") else ", ".join(
        p for p in [ev.get("venue"), ev.get("city"), ev.get("state") or ev.get("country")] if p)
    flag = " [check: public status unclear]" if ev.get("public") is None else ""
    title = f" - {ev['title']}" if ev.get("title") else ""
    return f"{when}  {ev['name']}{title}. {where}.{flag}\n    {ev.get('url') or ''}"


# -------------------------------------------------------------------- CLI

def cmd_check(config: dict) -> int:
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
    for p in problems:
        print("PROBLEM:", p)
    print(f"{len(slugs)} authors, {len(regions)} regions, {len(problems)} problems")
    return 1 if problems else 0


def cmd_merge(path: str, today: dt.date, dry_run: bool) -> int:
    config = load_json(AUTHORS, None)
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    candidates = payload["events"] if isinstance(payload, dict) else payload
    existing = load_json(EVENTS, {"events": []})["events"]
    sent = set(load_json(SENT, {"sent": []})["sent"])

    events, new, rejected = merge(candidates, config, existing, sent, today)

    print(f"Run date {today.isoformat()}. {len(candidates)} candidates, "
          f"{len(new)} new, {len(events)} upcoming in total.\n")
    print("NEW EVENTS" if new else "No new events this week.")
    for ev in new:
        print("  " + describe(ev))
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
    args = p.parse_args(argv)

    if args.cmd == "check":
        return cmd_check(load_json(AUTHORS, {}))
    return cmd_merge(args.candidates, args.today or today_mountain(), args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
