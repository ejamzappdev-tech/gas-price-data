"""US area averages from the U.S. Energy Information Administration (EIA).

The EIA surveys about 1,000 stations every Monday and publishes average pump
prices (taxes included, US dollars per gallon) for 10 cities, 9 states, the
regions (PADDs) and the whole country. They are averages for an area, not the
price at any one station, so the app labels them "Area average".

Needs a free key from https://www.eia.gov/opendata/register.php, given to the
collector as the EIA_API_KEY environment variable (a GitHub secret).
"""
from datetime import date, timedelta

API_URL = "https://api.eia.gov/v2/petroleum/pri/gnd/data/"
SOURCE_NAME = "U.S. Energy Information Administration (EIA), weekly survey"
SOURCE_URL = "https://www.eia.gov/petroleum/gasdiesel/"

# EIA product code -> app fuel
PRODUCTS = {"EPMR": "regular", "EPMM": "mid", "EPMP": "premium", "EPD2D": "diesel"}
LOW, HIGH = 1.0, 12.0  # sane US$/gallon range; anything outside is a mistake

NEW_ENGLAND = ["CT", "ME", "MA", "NH", "RI", "VT"]
CENTRAL_ATLANTIC = ["DE", "DC", "MD", "NJ", "NY", "PA"]
LOWER_ATLANTIC = ["FL", "GA", "NC", "SC", "VA", "WV"]
MIDWEST = ["IL", "IN", "IA", "KS", "KY", "MI", "MN", "MO", "NE", "ND", "SD", "OH", "OK", "TN", "WI"]
GULF_COAST = ["AL", "AR", "LA", "MS", "NM", "TX"]
ROCKY_MOUNTAIN = ["CO", "ID", "MT", "UT", "WY"]
WEST_COAST = ["AK", "AZ", "CA", "HI", "NV", "OR", "WA"]

# The app uses the most specific area that covers a station, fuel by fuel:
# city (within radiusKm of its centre) -> state -> sub-region -> region -> U.S.
# level: 1 city, 2 state, 3 sub-region, 4 region, 5 national
AREAS = {
    # Cities (EIA city areas cover several counties around the city)
    "YBOS": dict(name="Boston area", level=1, states=["MA", "NH"], point=(42.360, -71.059), radiusKm=45),
    "YORD": dict(name="Chicago area", level=1, states=["IL", "IN", "WI"], point=(41.878, -87.630), radiusKm=55),
    "YCLE": dict(name="Cleveland area", level=1, states=["OH"], point=(41.499, -81.694), radiusKm=45),
    "YDEN": dict(name="Denver area", level=1, states=["CO"], point=(39.739, -104.990), radiusKm=45),
    "Y44HO": dict(name="Houston area", level=1, states=["TX"], point=(29.760, -95.370), radiusKm=60),
    "Y05LA": dict(name="Los Angeles area", level=1, states=["CA"], point=(34.052, -118.244), radiusKm=60),
    "YMIA": dict(name="Miami area", level=1, states=["FL"], point=(26.100, -80.250), radiusKm=95),
    "Y35NY": dict(name="New York City area", level=1, states=["NY", "NJ", "CT"], point=(40.713, -74.006), radiusKm=50),
    "Y05SF": dict(name="San Francisco area", level=1, states=["CA"], point=(37.775, -122.419), radiusKm=50),
    "Y48SE": dict(name="Seattle area", level=1, states=["WA"], point=(47.606, -122.332), radiusKm=50),
    # States
    "SCA": dict(name="California", level=2, states=["CA"]),
    "SCO": dict(name="Colorado", level=2, states=["CO"]),
    "SFL": dict(name="Florida", level=2, states=["FL"]),
    "SMA": dict(name="Massachusetts", level=2, states=["MA"]),
    "SMN": dict(name="Minnesota", level=2, states=["MN"]),
    "SNY": dict(name="New York State", level=2, states=["NY"]),
    "SOH": dict(name="Ohio", level=2, states=["OH"]),
    "STX": dict(name="Texas", level=2, states=["TX"]),
    "SWA": dict(name="Washington State", level=2, states=["WA"]),
    # Sub-regions
    "R1X": dict(name="New England", level=3, states=NEW_ENGLAND),
    "R1Y": dict(name="Central Atlantic", level=3, states=CENTRAL_ATLANTIC),
    "R1Z": dict(name="Lower Atlantic", level=3, states=LOWER_ATLANTIC),
    "R5XCA": dict(name="West Coast (except California)", level=3, states=[s for s in WEST_COAST if s != "CA"]),
    # Regions (PADDs)
    "R10": dict(name="East Coast", level=4, states=NEW_ENGLAND + CENTRAL_ATLANTIC + LOWER_ATLANTIC),
    "R20": dict(name="Midwest", level=4, states=MIDWEST),
    "R30": dict(name="Gulf Coast", level=4, states=GULF_COAST),
    "R40": dict(name="Rocky Mountain", level=4, states=ROCKY_MOUNTAIN),
    "R50": dict(name="West Coast", level=4, states=WEST_COAST),
    # Whole country
    "NUS": dict(name="United States", level=5, states=["*"]),
}


class EIAError(Exception):
    pass


def request_params(api_key, today=None):
    """Query for the last 5 weeks of retail prices, newest first."""
    today = today or date.today()
    params = [
        ("api_key", api_key),
        ("frequency", "weekly"),
        ("data[0]", "value"),
        ("start", (today - timedelta(days=35)).isoformat()),
        ("sort[0][column]", "period"),
        ("sort[0][direction]", "desc"),
        ("length", "2000"),
    ]
    params += [("facets[product][]", code) for code in PRODUCTS]
    return params


def _codes(row):
    """(duoarea, product) for a row, from its own fields or from its series ID
    (e.g. EMM_EPMR_PTE_NUS_DPG)."""
    series = str(row.get("series") or "")
    parts = series.split("_")
    duoarea = row.get("duoarea") or (parts[3] if len(parts) > 3 else None)
    product = row.get("product") or (parts[1] if len(parts) > 1 else None)
    process = row.get("process") or (parts[2] if len(parts) > 2 else None)
    return duoarea, product, process


def parse_eia(payload):
    """EIA API JSON -> list of app areas (latest week for each area and fuel)."""
    rows = (payload or {}).get("response", {}).get("data")
    if not isinstance(rows, list) or not rows:
        raise EIAError(f"no data in EIA response: {str(payload)[:200]}")

    latest = {}  # (duoarea, fuel) -> (period, value)
    for row in rows:
        duoarea, product, process = _codes(row)
        fuel = PRODUCTS.get(product)
        if duoarea not in AREAS or not fuel:
            continue
        if process and process != "PTE":  # PTE = all formulations, the headline price
            continue
        try:
            value = float(row.get("value"))
        except (TypeError, ValueError):
            continue
        if not (LOW <= value <= HIGH):
            raise EIAError(f"{duoarea} {fuel} = {value} is outside {LOW}–{HIGH} $/gal")
        period = str(row.get("period") or "")
        key = (duoarea, fuel)
        if key not in latest or period > latest[key][0]:
            latest[key] = (period, value)

    areas = []
    for code, info in AREAS.items():
        grades, periods = {}, []
        for fuel in PRODUCTS.values():
            if (code, fuel) in latest:
                period, value = latest[(code, fuel)]
                grades[fuel] = {"avg": round(value, 3)}
                periods.append(period)
        if not grades:
            continue
        area = {
            "id": f"US-{code}",
            "country": "US",
            "province": "US",  # groups all US areas for the "keep last good values" rule
            "name": info["name"],
            "kind": "average",
            "period": "survey",
            "level": info["level"],
            "states": info["states"],
            "unit": "gal",
            "currency": "USD",
            "source": SOURCE_NAME,
            "sourceUrl": SOURCE_URL,
            "effective": max(periods),
            "about": (
                f"This is the average pump price in {info['name']} from the U.S. government's survey of "
                "about 1,000 stations, taken every Monday morning and published the same day "
                "(Tuesday after a holiday)."
            ),
            "grades": grades,
        }
        if "point" in info:
            area["point"] = list(info["point"])
            area["radiusKm"] = info["radiusKm"]
        areas.append(area)

    if not any(a["id"] == "US-NUS" for a in areas):
        raise EIAError("EIA response has no U.S. average; the format may have changed")
    return areas
