"""Runs every reader and writes one small prices.json for the app.

    python -m collector.build --out site

If a regulator's site is down or has changed, that source is skipped and the
last good values are kept (taken from the currently published file, marked
"stale"), so one broken site never wipes out the others.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import nrcan, us
from .places import towns_for
from .sources import SOURCES, ParseError

USER_AGENT = "GasPriceFinder-collector/0.1 (+https://github.com/)"
LOW, HIGH = 50.0, 400.0  # sane cents/litre range; anything outside is a parsing mistake


def check_area(area):
    """Raises ParseError if prices look wrong, so bad data is never published."""
    grades = area.get("grades") or {}
    if "regular" not in grades:
        raise ParseError(f"{area['id']}: no regular price")
    for grade, p in grades.items():
        for bound, value in p.items():
            if not (LOW <= value <= HIGH):
                raise ParseError(f"{area['id']} {grade} {bound}={value} is outside {LOW}–{HIGH}")
        if "min" in p and "max" in p and p["min"] > p["max"]:
            raise ParseError(f"{area['id']} {grade}: min {p['min']} > max {p['max']}")
    return area


def collect(fetch, previous_areas=None, now=None, eia_fetch=None, eia_key=None, nrcan_fetch=None, pause=None):
    """fetch(url) -> html; eia_fetch(params) -> EIA JSON; nrcan_fetch(url) -> html.
    Returns (areas, errors).

    US averages are read only when an EIA key is set; Canadian city averages
    only when nrcan_fetch is given."""
    now = now or datetime.now(timezone.utc)
    previous = {a["id"]: a for a in (previous_areas or [])}
    areas, errors = [], []
    for province, url, parse in SOURCES:
        try:
            found = [check_area(a) for a in parse(fetch(url))]
            for a in found:
                a["checkedAt"] = now.isoformat(timespec="seconds")
                a["towns"] = towns_for(a["id"])
                a["stale"] = False
            areas.extend(found)
        except Exception as e:  # network error, site changed, bad values
            errors.append({"province": province, "error": f"{type(e).__name__}: {e}"})
            kept = [dict(a, stale=True) for a in previous.values() if a.get("province") == province]
            areas.extend(kept)

    if eia_key and eia_fetch:
        try:
            found = us.parse_eia(eia_fetch(us.request_params(eia_key, now.date())))
            for a in found:
                a["checkedAt"] = now.isoformat(timespec="seconds")
                a["stale"] = False
            areas.extend(found)
        except Exception as e:
            # Never print the key: requests puts it in error messages that include the URL.
            errors.append({"province": "US", "error": f"{type(e).__name__}: {e}".replace(eia_key, "***")})
            areas.extend(dict(a, stale=True) for a in previous.values() if a.get("province") == "US")

    if nrcan_fetch:
        found, failed = nrcan.collect_cities(nrcan_fetch, previous, pause=pause)
        for a in found:
            if not a["stale"]:
                a["checkedAt"] = now.isoformat(timespec="seconds")
        areas.extend(found)
        if failed:
            errors.append({
                "province": "NRCan",
                "error": f"{len(failed)} of {len(nrcan.CITIES)} cities failed: " + "; ".join(failed[:5]),
            })
    return areas, errors


def http_fetch(url):
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
    r.raise_for_status()
    return r.text


def eia_http_fetch(params):
    r = requests.get(us.API_URL, params=params, headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    return r.json()


def load_previous(url):
    if not url:
        return []
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        return r.json().get("areas", [])
    except Exception:
        return []


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="site")
    ap.add_argument("--previous-url", default=os.environ.get("PUBLISHED_URL"))
    args = ap.parse_args(argv)

    eia_key = os.environ.get("EIA_API_KEY", "").strip()
    if not eia_key:
        print("  (no EIA_API_KEY set: skipping US averages)")
    areas, errors = collect(
        http_fetch,
        load_previous(args.previous_url),
        eia_fetch=eia_http_fetch,
        eia_key=eia_key or None,
        nrcan_fetch=http_fetch,
    )
    fresh = [a for a in areas if not a["stale"]]

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    doc = {
        "version": 2,
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "units": "Each area's 'unit': cpl = cents per litre (CAD), gal = US$ per gallon. Taxes included.",
        "areas": areas,
        "errors": errors,
    }
    (out / "prices.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Gas price data</title>"
        "<p>Price data for the Gas Price Finder app: <a href=prices.json>prices.json</a></p>"
    )

    print(f"{len(fresh)} areas fresh, {len(areas) - len(fresh)} kept from last run, {len(errors)} errors")
    for e in errors:
        print(f"  ! {e['province']}: {e['error']}")
    # Fail (and so don't publish) only if nothing at all could be read.
    return 0 if areas else 1


if __name__ == "__main__":
    sys.exit(main())
