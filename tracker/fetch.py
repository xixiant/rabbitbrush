"""Read event sources that the web tools can't see.

Usage (from the repo root):

    python -m tracker.fetch seated <api-url>
    python -m tracker.fetch tribe <api-url>
    python -m tracker.fetch localist <api-url>
    python -m tracker.fetch livewhale <api-url>
    python -m tracker.fetch communico <api-url>
    python -m tracker.fetch rendered <page-url>

seated    Seated's public tour feed (the JSON the artist's own widget loads).
          Prints one candidate per line as JSON, minus county.
tribe     WordPress "The Events Calendar" REST feed (/wp-json/tribe/events/v1/events).
          Prints one upcoming event per line as JSON, minus county.
localist  Localist campus calendar API (/api/2/events?...). Prints one event per
          line as JSON with its first upcoming date, how many times it recurs in
          the window, and the first 300 characters of its description.
livewhale LiveWhale campus calendar JSON (/live/json/events/...). Prints one
          line per run of shows on consecutive days, with start, end, the
          hall, the calendar's tags and the first 300 characters of the
          description. Canceled shows are left out.
communico Communico library calendar (<library>.libnet.info/eeventcaldata).
          Asks for the next 180 days. Prints one line per title with its
          first date, how many times it occurs, ages, tags and the first 300
          characters of the description. Leaves out canceled and moved
          events and events with no adult audience.
rendered Loads the page in headless Chromium so JavaScript-built tour lists
          appear, then prints the visible text, followed by a DATES IN PAGE
          MARKUP section pairing each machine-readable date with its nearby
          text, because widgets often show "May 14" with no year.
          Needs: pip install playwright && python -m playwright install chromium
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
import sys
import urllib.parse
import urllib.request

UA = "rabbitbrush-event-tracker (+https://rabbitbrush.net)"


def seated_events(payload: dict) -> list[dict]:
    out = []
    for item in payload.get("included", []):
        if item.get("type") not in (None, "tour-events"):
            continue
        a = item.get("attributes", {})
        start = a.get("starts-at-date-local")
        end = a.get("ends-at-date-local")
        out.append({
            "title": a.get("details") or None,
            "start": start,
            "end": end if end and end != start else None,
            "venue": a.get("venue-name"),
            "address": a.get("formatted-address"),
            "sold_out": a.get("is-sold-out"),
            "url": f"https://link.seated.com/{item.get('id')}" if item.get("id") else None,
        })
    return sorted(out, key=lambda e: e["start"] or "")


def fetch_seated(url: str) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    for ev in seated_events(payload):
        print(json.dumps(ev, ensure_ascii=False))


def tribe_events(payload: dict) -> list[dict]:
    out = []
    for e in payload.get("events", []):
        v = e.get("venue") if isinstance(e.get("venue"), dict) else {}
        start, end = (e.get("start_date") or "")[:10], (e.get("end_date") or "")[:10]
        out.append({
            "title": e.get("title"),
            "start": start or None,
            "end": end if end and end != start else None,
            "time_local": None if e.get("all_day") else (e.get("start_date") or "")[11:16] or None,
            "venue": v.get("venue"),
            "address": ", ".join(x for x in [v.get("city"), v.get("state") or v.get("province"), v.get("country")] if x),
            "url": e.get("url"),
        })
    return out


def fetch_tribe(url: str) -> None:
    sep = "&" if "?" in url else "?"
    req = urllib.request.Request(f"{url}{sep}per_page=100", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    for ev in tribe_events(payload):
        print(json.dumps(ev, ensure_ascii=False))
    if not payload.get("events"):
        print("(no upcoming events in the feed)")


def localist_events(pages: list[dict]) -> list[dict]:
    """The API returns one item per occurrence. Group occurrences by title so
    recurring series (planetarium shows, weekly talks) are easy to spot."""
    by_id: dict = {}
    for payload in pages:
        for item in payload.get("events", []):
            e = item.get("event", {})
            inst = ((e.get("event_instances") or [{}])[0]).get("event_instance", {})
            start = inst.get("start") or ""
            # Some series are entered as separate events with one title.
            key = " ".join((e.get("title") or str(e.get("id"))).lower().split())
            rec = by_id.setdefault(key, {"e": e, "starts": []})
            rec["starts"].append((start, inst.get("all_day")))
    out = []
    for rec in by_id.values():
        e, starts = rec["e"], sorted(set(rec["starts"]))
        first, all_day = starts[0]
        geo = e.get("geo") or {}
        out.append({
            "title": e.get("title"),
            "start": first[:10] or None,
            "time_local": None if all_day or len(first) < 16 else first[11:16],
            "occurrences": len(starts),
            "recurring": bool(e.get("recurring")) or len(starts) > 1,
            "venue": e.get("location_name") or None,
            "address": e.get("address") or ", ".join(x for x in [geo.get("city"), geo.get("state")] if x) or None,
            "experience": e.get("experience"),
            "groups": [g.get("name") for g in (e.get("groups") or [])],
            "url": e.get("localist_url"),
            "about": (e.get("description_text") or "").strip()[:300] or None,
        })
    return sorted(out, key=lambda x: x["start"] or "")


def fetch_localist(url: str) -> None:
    sep = "&" if "?" in url else "?"
    pages, page = [], 1
    while page and page <= 10:
        req = urllib.request.Request(f"{url}{sep}page={page}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.load(r)
        pages.append(payload)
        page = (payload.get("page") or {}).get("next_page")
    events = localist_events(pages)
    for ev in events:
        print(json.dumps(ev, ensure_ascii=False))
    if not events:
        print("(no upcoming events in the feed)")


def _plain(text: str | None) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def _clock(iso: str) -> str | None:
    """'2027-01-11T19:30:00-07:00' -> '7:30 PM' (local time, as listed)."""
    if len(iso) < 16:
        return None
    h, m = int(iso[11:13]), iso[14:16]
    return f"{(h - 1) % 12 + 1}:{m} {'AM' if h < 12 else 'PM'}"


def livewhale_events(pages: list[dict]) -> list[dict]:
    """The feed returns one item per show. Shows with the same title on the
    same or consecutive days (a two-night run, a matinee plus an evening)
    become one event with start and end."""
    shows: dict = {}
    for payload in pages:
        for e in payload.get("data", []):
            if e.get("is_canceled"):
                continue
            iso = e.get("date_iso") or ""
            key = " ".join(_plain(e.get("title")).lower().split())
            shows.setdefault(key, []).append((iso[:10], iso, e))
    out = []
    for items in shows.values():
        items.sort(key=lambda x: x[1])
        runs: list[list] = []
        for day, iso, e in items:
            if runs and (dt.date.fromisoformat(day) - dt.date.fromisoformat(runs[-1][-1][0])).days <= 1:
                runs[-1].append((day, iso, e))
            else:
                runs.append([(day, iso, e)])
        for run in runs:
            first_day, first_iso, e = run[0]
            last_day = run[-1][0]
            # Some shows are entered at 2:00 AM for 2:00 PM. List the first
            # show at a plausible hour.
            first_iso = next((i for d, i, _ in run if d == first_day and i[11:13] >= "06"), first_iso)
            location = _plain(e.get("location"))
            if location.lower().startswith("sign in"):  # hidden from the public feed
                location = ""
            out.append({
                "title": _plain(e.get("title")),
                "start": first_day or None,
                "end": last_day if last_day != first_day else None,
                "time_local": None if e.get("is_all_day") else _clock(first_iso),
                "shows": len(run),
                "venue": location.split(",")[0] or None,
                "address": location or None,
                "tags": e.get("tags") or [],
                "online": bool(e.get("is_online")),
                "url": e.get("url"),
                "about": _plain(e.get("description"))[:300] or None,
            })
    return sorted(out, key=lambda x: x["start"] or "")


ADULT_AGES = ("Ages 18+", "All ages")


def communico_events(items: list[dict]) -> list[dict]:
    """The feed returns one item per occurrence, and its recurring_id is set
    even on one-off events. Group occurrences by title instead, as for
    Localist. Leave out canceled (changed 1) and moved (changed 3) items,
    whose replacements are listed separately, and events with no adult
    audience (story times and teen programs)."""
    by_title: dict = {}
    for e in items:
        if str(e.get("changed")) in ("1", "3") or str(e.get("private_event")) == "1":
            continue
        if not any(a in (e.get("ages") or "") for a in ADULT_AGES):
            continue
        key = " ".join((e.get("title") or str(e.get("id"))).lower().split())
        by_title.setdefault(key, []).append(e)
    out = []
    for group in by_title.values():
        group.sort(key=lambda e: e.get("raw_start_time") or "")
        e = group[0]
        start = e.get("raw_start_time") or ""
        out.append({
            "title": _plain(e.get("title")),
            "sub_title": _plain(e.get("sub_title")) or None,
            "start": start[:10] or None,
            "time_local": _clock(start.replace(" ", "T")) if start[11:16] not in ("", "00:00") else None,
            "occurrences": len(group),
            "recurring": len(group) > 1,
            "venue": e.get("venues") or None,
            "location": e.get("location") or None,
            "ages": e.get("ages") or None,
            "tags": e.get("tags") or None,
            "cost": e.get("registration_cost") if e.get("registration_cost") not in (None, "", "0") else None,
            "url": e.get("url"),
            "about": _plain(e.get("description") or e.get("long_description"))[:300] or None,
        })
    return sorted(out, key=lambda x: x["start"] or "")


def fetch_communico(url: str, days: int = 180) -> None:
    req_json = json.dumps({"private": False, "date": dt.date.today().isoformat(), "days": days,
                           "locations": [], "ages": [], "types": []}, separators=(",", ":"))
    query = urllib.parse.urlencode({"event_type": 0, "req": req_json})
    req = urllib.request.Request(f"{url.split('?')[0]}?{query}", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        items = json.load(r)
    events = communico_events(items)
    for ev in events:
        print(json.dumps(ev, ensure_ascii=False))
    if not events:
        print("(no upcoming events in the feed)")


def fetch_livewhale(url: str) -> None:
    base = url.split("?")[0].rstrip("/")
    if "/response_fields/" not in base:
        base += "/response_fields/location,tags,description"
    pages, page, total = [], 1, 1
    while page <= min(total, 10):
        req = urllib.request.Request(f"{base}/?page={page}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.load(r)
        pages.append(payload)
        total = (payload.get("meta") or {}).get("total_pages") or 1
        page += 1
    events = livewhale_events(pages)
    for ev in events:
        print(json.dumps(ev, ensure_ascii=False))
    if not events:
        print("(no upcoming events in the feed)")


TAG_DATES_JS = """
() => {
  // Widgets often hide the full date in a `datetime` attribute and show only
  // "MAY 14 FRI". Pair each hidden date with the nearest visible text block.
  // Any attribute named like *date* whose value starts with an ISO date counts
  // (datetime, data-tour-datetime, content on itemprop=startDate, ...).
  const iso = /^\\d{4}-\\d{2}-\\d{2}/;
  const dated = [];
  document.querySelectorAll('body *').forEach(el => {
    for (const attr of el.attributes) {
      if (!/date/i.test(attr.name) || !iso.test(attr.value)) continue;
      let box = el;
      while (box && (box.innerText || '').trim().length < 25) box = box.parentElement;
      const label = box ? box.innerText.replace(/\\s+/g, ' ').trim().slice(0, 200) : '';
      dated.push(attr.value + ' | ' + label);
    }
  });
  const unique = [...new Set(dated)];
  return document.body.innerText +
    (unique.length ? '\\n\\nDATES IN PAGE MARKUP (full dates for the list above)\\n' + unique.join('\\n') : '');
}
"""


def fetch_rendered(url: str, channel: str | None = None) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=channel) if channel else p.chromium.launch()
        page = browser.new_page(user_agent=UA)
        page.goto(url, wait_until="load", timeout=60000)
        # Pages with analytics or chat widgets never go network-idle. Give the
        # tour widget up to 15 seconds, then read whatever has rendered.
        try:
            page.wait_for_load_state("networkidle", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(3000)
        text = page.evaluate(TAG_DATES_JS)
        browser.close()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    print("\n".join(lines))


def main(argv=None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) < 2 or args[0] not in ("seated", "tribe", "localist", "livewhale", "communico", "rendered"):
        print(__doc__)
        return 2
    kind, url = args[0], args[1]
    sys.stdout.reconfigure(encoding="utf-8")
    if kind == "seated":
        fetch_seated(url)
    elif kind == "tribe":
        fetch_tribe(url)
    elif kind == "localist":
        fetch_localist(url)
    elif kind == "livewhale":
        fetch_livewhale(url)
    elif kind == "communico":
        fetch_communico(url)
    else:
        fetch_rendered(url, channel=args[2] if len(args) > 2 else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
