"""Tests run on saved copies of the real regulator pages (tests/fixtures),
so they never depend on the network."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from collector import build
from collector.places import TOWNS
from collector.sources import NB_URL, NS_URL, PEI_URL, ParseError, parse_nb, parse_ns, parse_pei

FIX = Path(__file__).parent / "fixtures"
html = lambda name: (FIX / name).read_text(encoding="utf-8")


# ── PEI ──
def test_pei_reads_self_serve_ranges():
    [a] = parse_pei(html("pei.html"))
    assert a["id"] == "PE" and a["kind"] == "range"
    assert a["effective"] == "2026-12-11"
    assert a["grades"] == {
        "regular": {"min": 150.5, "max": 151.7},
        "mid": {"min": 156.9, "max": 158.0},
        "premium": {"min": 163.2, "max": 164.3},
        "diesel": {"min": 197.5, "max": 198.6},
    }


def test_pei_ignores_full_serve_row():
    [a] = parse_pei(html("pei.html"))
    assert a["grades"]["regular"]["max"] == 151.7  # full-serve max is 154.6


# ── New Brunswick ──
def test_nb_reads_self_serve_maximums():
    [a] = parse_nb(html("nb.html"))
    assert a["id"] == "NB" and a["kind"] == "max"
    assert a["grades"] == {
        "regular": {"max": 155.6},
        "mid": {"max": 168.0},
        "premium": {"max": 180.3},
        "diesel": {"max": 216.5},
    }


# ── Nova Scotia ──
def test_ns_reads_all_six_zones():
    areas = parse_ns(html("ns.html"))
    assert [a["id"] for a in areas] == [f"NS-{z}" for z in range(1, 7)]
    assert all(a["effective"] == "2026-12-11" and a["kind"] == "range" for a in areas)
    assert areas[0]["grades"] == {"regular": {"min": 151.7, "max": 154.7}, "diesel": {"min": 202.7, "max": 205.7}}
    assert areas[5]["grades"]["regular"] == {"min": 153.6, "max": 156.6}


# ── Changed or broken pages fail loudly instead of publishing nonsense ──
@pytest.mark.parametrize("parse", [parse_pei, parse_nb, parse_ns])
def test_unexpected_page_raises(parse):
    with pytest.raises(ParseError):
        parse("<html><body><h1>Site under maintenance</h1></body></html>")


@pytest.mark.parametrize("bad", [
    {"regular": {"min": 15.1, "max": 15.2}},     # decimal slipped
    {"regular": {"min": 160.0, "max": 150.0}},   # min above max
    {"diesel": {"max": 200.0}},                  # no regular
])
def test_sanity_checks(bad):
    with pytest.raises(ParseError):
        build.check_area({"id": "X", "grades": bad})


# ── Building prices.json ──
PAGES = {PEI_URL: "pei.html", NB_URL: "nb.html", NS_URL: "ns.html"}
NOW = datetime(2026, 12, 12, 23, 0, tzinfo=timezone.utc)


def test_collect_all_sources():
    areas, errors = build.collect(lambda url: html(PAGES[url]), now=NOW)
    assert errors == []
    assert [a["id"] for a in areas] == ["PE", "NB"] + [f"NS-{z}" for z in range(1, 7)]
    assert all(not a["stale"] and a["checkedAt"] == "2026-12-12T23:00:00+00:00" for a in areas)
    assert all(len(a["towns"]) >= 5 for a in areas), "every area has towns for location matching"


def test_one_site_down_keeps_last_good_values():
    good, _ = build.collect(lambda url: html(PAGES[url]), now=NOW)

    def fetch(url):
        if url == NB_URL:
            raise ConnectionError("nbeub.ca timed out")
        return html(PAGES[url])

    areas, errors = build.collect(fetch, previous_areas=good, now=NOW)
    assert [e["province"] for e in errors] == ["NB"]
    nb = next(a for a in areas if a["id"] == "NB")
    assert nb["stale"] is True and nb["grades"]["regular"]["max"] == 155.6
    assert all(not a["stale"] for a in areas if a["province"] != "NB")


def test_site_down_with_no_history_just_skips_it():
    def fetch(url):
        if url == PEI_URL:
            raise ConnectionError("down")
        return html(PAGES[url])

    areas, errors = build.collect(fetch, now=NOW)
    assert "PE" not in {a["province"] for a in areas}
    assert len(areas) == 7 and errors[0]["province"] == "PE"


def test_main_writes_prices_json(tmp_path, monkeypatch):
    nrcan_page = (Path(__file__).parent / "fixtures" / "nrcan_toronto.html").read_text(encoding="utf-8")
    monkeypatch.setattr(build, "http_fetch", lambda url: html(PAGES[url]) if url in PAGES else nrcan_page)
    monkeypatch.setattr(build.nrcan, "PAUSE", 0)
    monkeypatch.delenv("EIA_API_KEY", raising=False)
    assert build.main(["--out", str(tmp_path), "--previous-url", ""]) == 0
    doc = json.loads((tmp_path / "prices.json").read_text())
    assert doc["version"] == 2 and len(doc["areas"]) == 8 + 69 and doc["errors"] == []
    assert (tmp_path / "prices.json").stat().st_size < 150_000, "small enough for phones"


def test_main_fails_when_nothing_could_be_read(tmp_path, monkeypatch):
    def down(url):
        raise ConnectionError("no network")
    monkeypatch.setattr(build, "http_fetch", down)
    monkeypatch.setattr(build.nrcan, "PAUSE", 0)
    assert build.main(["--out", str(tmp_path), "--previous-url", ""]) == 1


# ── Zone towns are where they should be ──
def test_ns_zone_towns_are_in_nova_scotia():
    for zone in range(1, 7):
        for name, (lat, lng) in TOWNS[f"NS-{zone}"].items():
            assert 43.3 < lat < 47.1 and -66.5 < lng < -59.6, name
