"""Canadian city averages (NRCan). Fixtures are trimmed copies of the real
Toronto and St. John's pages from 2026-12-13."""
from datetime import datetime, timezone
from pathlib import Path

import pytest

from collector import build, nrcan

FIX = Path(__file__).parent / "fixtures"
html = lambda name: (FIX / name).read_text(encoding="utf-8")
NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)


def test_reads_toronto():
    week, grades = nrcan.parse_city(html("nrcan_toronto.html"))
    assert week == "2026-12-15"
    assert grades == {"regular": 149.5, "mid": 170.5, "premium": 181.0, "diesel": 201.5}


def test_reads_st_johns():
    week, grades = nrcan.parse_city(html("nrcan_stjohns.html"))
    assert week == "2026-12-15"
    assert grades == {"regular": 156.2, "mid": 159.2, "premium": 162.2, "diesel": 204.2}


def test_zero_means_not_published():
    page = html("nrcan_toronto.html").replace(
        '<td headers="Mid-Grade-Gasoline todayDate centLitre">170.5</td>',
        '<td headers="Mid-Grade-Gasoline todayDate centLitre">0.0</td>',
    )
    _, grades = nrcan.parse_city(page)
    assert "mid" not in grades and grades["regular"] == 149.5


def test_rejects_mismatched_week_and_bad_values():
    with pytest.raises(nrcan.NRCanError):  # current column is for another week
        nrcan.parse_city(html("nrcan_toronto.html").replace(">15-Dec<", ">8-Dec<"))
    with pytest.raises(nrcan.NRCanError):
        nrcan.parse_city(html("nrcan_toronto.html").replace(">149.5</td>", ">1495</td>"))
    with pytest.raises(nrcan.NRCanError):
        nrcan.parse_city("<html><body>Service unavailable</body></html>")


def test_area_has_what_the_app_needs():
    a = nrcan.area_for("Toronto", "2026-12-15", {"regular": 149.5})
    assert a["id"] == "CA-NRCAN-17" and a["province"] == "ON" and a["kind"] == "average"
    assert a["unit"] == "cpl" and a["point"] == [43.653, -79.383] and a["radiusKm"] == 45
    assert a["period"] == "weekEnding" and "Toronto" in a["about"]


def test_city_list_is_sane():
    ids = [c[0] for c in nrcan.CITIES.values()]
    assert len(ids) == len(set(ids)) == 69
    for name, (_, provinces, lat, lng, radius) in nrcan.CITIES.items():
        assert 41 < lat < 70 and -141 < lng < -52, name
        assert 20 <= radius <= 80 and provinces, name


def pages(bad=()):
    def fetch(url):
        loc = int(url.rsplit("=", 1)[1])
        if loc in bad:
            raise OSError("timeout")
        return html("nrcan_stjohns.html" if loc == 44 else "nrcan_toronto.html")
    return fetch


def test_collect_reads_all_cities():
    areas, errors = build.collect(lambda u: (_ for _ in ()).throw(OSError()), [], NOW, nrcan_fetch=pages(), pause=0)
    cities = [a for a in areas if a["id"].startswith("CA-NRCAN-")]
    assert len(cities) == 69 and not any(a["stale"] for a in cities)
    assert not [e for e in errors if e["province"] == "NRCan"]


def test_failed_city_keeps_last_values():
    previous = [dict(nrcan.area_for("Toronto", "2026-12-08", {"regular": 150.0}), stale=False)]
    areas, errors = build.collect(
        lambda u: (_ for _ in ()).throw(OSError()), previous, NOW, nrcan_fetch=pages(bad={17, 18}), pause=0
    )
    by_id = {a["id"]: a for a in areas}
    assert by_id["CA-NRCAN-17"]["stale"] and by_id["CA-NRCAN-17"]["grades"]["regular"] == {"avg": 150.0}
    assert "CA-NRCAN-18" not in by_id  # Ottawa failed and had nothing before
    [err] = [e for e in errors if e["province"] == "NRCan"]
    assert err["error"].startswith("2 of 69 cities failed")
