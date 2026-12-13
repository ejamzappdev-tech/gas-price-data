"""US averages (EIA). tests/fixtures/eia.json uses EIA's API layout with the real
regular and diesel prices for the week of 2026-12-07 (midgrade/premium values
are made up for the test)."""
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from collector import build, us

FIX = Path(__file__).parent / "fixtures"
payload = lambda: json.loads((FIX / "eia.json").read_text())
by_id = lambda areas: {a["id"]: a for a in areas}


def test_reads_every_eia_area():
    areas = by_id(us.parse_eia(payload()))
    assert len(areas) == 29  # 10 cities, 9 states, 4 sub-regions, 5 regions, U.S.
    assert set(areas) == {f"US-{c}" for c in us.AREAS}


def test_takes_latest_week_and_ignores_other_formulations():
    a = by_id(us.parse_eia(payload()))["US-NUS"]
    assert a["effective"] == "2026-12-07"
    assert a["grades"] == {
        "regular": {"avg": 3.464},  # not last week's 3.514, not the 9.99 reformulated row
        "mid": {"avg": 3.95},
        "premium": {"avg": 4.35},
        "diesel": {"avg": 5.286},
    }
    assert a["unit"] == "gal" and a["currency"] == "USD" and a["kind"] == "average"


def test_cities_have_a_point_and_no_diesel():
    nyc = by_id(us.parse_eia(payload()))["US-Y35NY"]
    assert nyc["grades"] == {"regular": {"avg": 3.573}}
    assert nyc["level"] == 1 and nyc["radiusKm"] == 50 and nyc["point"] == [40.713, -74.006]


def test_every_state_belongs_to_one_region():
    regions = [a for a in us.AREAS.values() if a["level"] == 4]
    states = [s for r in regions for s in r["states"]]
    assert len(states) == len(set(states)) == 51  # 50 states + DC


def test_series_id_is_used_when_fields_are_missing():
    rows = [{"period": "2026-12-07", "series": "EMM_EPMR_PTE_NUS_DPG", "value": "3.464"}]
    [a] = us.parse_eia({"response": {"data": rows}})
    assert a["grades"] == {"regular": {"avg": 3.464}}


def test_rejects_bad_values_and_empty_responses():
    bad = payload()
    bad["response"]["data"][0]["value"] = "346.4"  # cents by mistake
    with pytest.raises(us.EIAError):
        us.parse_eia(bad)
    with pytest.raises(us.EIAError):
        us.parse_eia({"error": "invalid api_key"})


def test_request_asks_for_last_five_weeks():
    params = dict(us.request_params("KEY", date(2026, 12, 13)))
    assert params["start"] == "2026-11-08" and params["frequency"] == "weekly"


NOW = datetime(2026, 12, 13, 12, tzinfo=timezone.utc)
no_canada = lambda url: (_ for _ in ()).throw(OSError("offline"))


def test_collect_adds_us_areas_when_key_is_set():
    areas, errors = build.collect(no_canada, [], NOW, eia_fetch=lambda p: payload(), eia_key="KEY")
    us_areas = [a for a in areas if a.get("country") == "US"]
    assert len(us_areas) == 29 and not any(a["stale"] for a in us_areas)
    assert not [e for e in errors if e["province"] == "US"]


def test_collect_skips_us_without_key():
    areas, errors = build.collect(no_canada, [], NOW, eia_fetch=lambda p: payload(), eia_key=None)
    assert not [a for a in areas if a.get("country") == "US"]
    assert not [e for e in errors if e["province"] == "US"]


def test_eia_failure_keeps_last_values_and_hides_key():
    previous = [dict(a, stale=False) for a in us.parse_eia(payload())]

    def broken(params):
        raise OSError("500 error for url https://api.eia.gov/v2/...?api_key=SECRET123")

    areas, errors = build.collect(no_canada, previous, NOW, eia_fetch=broken, eia_key="SECRET123")
    us_areas = [a for a in areas if a.get("country") == "US"]
    assert len(us_areas) == 29 and all(a["stale"] for a in us_areas)
    [err] = [e for e in errors if e["province"] == "US"]
    assert "SECRET123" not in err["error"] and "***" in err["error"]
