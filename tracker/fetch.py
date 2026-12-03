"""Read event sources that the web tools can't see.

Usage (from the repo root):

    python -m tracker.fetch seated <api-url>
    python -m tracker.fetch tribe <api-url>
    python -m tracker.fetch rendered <page-url>

seated    Seated's public tour feed (the JSON the artist's own widget loads).
          Prints one candidate per line as JSON, minus county.
tribe     WordPress "The Events Calendar" REST feed (/wp-json/tribe/events/v1/events).
          Prints one upcoming event per line as JSON, minus county.
rendered  Loads the page in headless Chromium so JavaScript-built tour lists
          appear, then prints the visible text, followed by a DATES IN PAGE
          MARKUP section pairing each machine-readable date with its nearby
          text, because widgets often show "May 14" with no year.
          Needs: pip install playwright && python -m playwright install chromium
"""

from __future__ import annotations

import json
import sys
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
        page.goto(url, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(2000)
        text = page.evaluate(TAG_DATES_JS)
        browser.close()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    print("\n".join(lines))


def main(argv=None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) < 2 or args[0] not in ("seated", "tribe", "rendered"):
        print(__doc__)
        return 2
    kind, url = args[0], args[1]
    sys.stdout.reconfigure(encoding="utf-8")
    if kind == "seated":
        fetch_seated(url)
    elif kind == "tribe":
        fetch_tribe(url)
    else:
        fetch_rendered(url, channel=args[2] if len(args) > 2 else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
