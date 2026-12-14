"""City averages for Canada from Natural Resources Canada (NRCan).

NRCan publishes average pump prices (regular, mid-grade, premium, diesel; cents
per litre, taxes included) for about 70 Canadian cities. Each city has its own
page; the latest week is dated by the Tuesday it ends on and is filled in as
the week goes. They are city averages, not the price at any one station, so
the app labels them "City average".

The app uses them only where nothing better exists (not in Quebec, where the
Régie publishes every station, nor where PEI, NB or NS set prices by law).
"""
import re
import time

from bs4 import BeautifulSoup

PAGE_URL = "https://www2.nrcan.gc.ca/eneene/sources/pripri/prices_byfuel_e.cfm?locationID={id}"
SOURCE_NAME = "Natural Resources Canada, average retail fuel prices"
ABOUT = (
    "This is the average pump price in {name} published by Natural Resources Canada, "
    "for the week ending {week}. NRCan updates it during the week."
)

# NRCan row id -> app fuel. A price of 0.0 means "not published".
ROWS = {
    "Regular-Gasoline": "regular",
    "Mid-Grade-Gasoline": "mid",
    "Premium-Gasoline": "premium",
    "Diesel": "diesel",
}
LOW, HIGH = 50.0, 400.0
PAUSE = 0.3  # seconds between city pages, to be gentle with NRCan's server

# name: (NRCan locationID, provinces, lat, lng, radius km)
# Stations within the radius of a city centre get that city's average.
# "Grand Falls" and "Woodstock" are left out: NRCan doesn't say which province
# they're in (both names exist in two provinces).
CITIES = {
    "Abbotsford": (90, ["BC"], 49.050, -122.304, 30),
    "Barrie": (91, ["ON"], 44.389, -79.690, 35),
    "Bathurst": (36, ["NB"], 47.619, -65.651, 40),
    "Brandon": (16, ["MB"], 49.848, -99.950, 50),
    "Brantford": (92, ["ON"], 43.139, -80.264, 25),
    "Calgary": (8, ["AB"], 51.045, -114.072, 45),
    "Campbellton": (82, ["NB"], 48.006, -66.673, 40),
    "Charlottetown": (43, ["PE"], 46.238, -63.131, 40),
    "Chicoutimi": (32, ["QC"], 48.428, -71.068, 40),
    "Corner Brook": (46, ["NL"], 48.951, -57.952, 60),
    "Drummondville": (69, ["QC"], 45.884, -72.484, 30),
    "Edmonton": (10, ["AB"], 53.546, -113.494, 45),
    "Edmundston": (37, ["NB"], 47.373, -68.325, 40),
    "Fort St. John": (70, ["BC"], 56.252, -120.847, 60),
    "Fredericton": (34, ["NB"], 45.964, -66.643, 40),
    "Gander": (45, ["NL"], 48.954, -54.610, 80),
    "Gaspé": (31, ["QC"], 48.831, -64.488, 60),
    "Gatineau": (98, ["QC"], 45.477, -75.701, 35),
    "Grande Prairie": (100, ["AB"], 55.171, -118.795, 60),
    "Guelph": (93, ["ON"], 43.545, -80.248, 25),
    "Halifax": (39, ["NS"], 44.649, -63.575, 45),
    "Hamilton": (26, ["ON"], 43.256, -79.869, 30),
    "Kamloops": (5, ["BC"], 50.674, -120.327, 50),
    "Kelowna": (6, ["BC"], 49.888, -119.496, 45),
    "Kentville": (71, ["NS"], 45.077, -64.495, 35),
    "Kingston": (72, ["ON"], 44.231, -76.486, 40),
    "Kitchener": (94, ["ON"], 43.452, -80.493, 25),
    "Labrador City": (73, ["NL"], 52.944, -66.914, 60),
    "Lethbridge": (11, ["AB"], 49.694, -112.833, 50),
    "Lloydminster": (74, ["AB", "SK"], 53.278, -110.006, 50),
    "London": (20, ["ON"], 42.984, -81.246, 40),
    "Miramichi": (38, ["NB"], 47.029, -65.502, 40),
    "Moncton": (35, ["NB"], 46.088, -64.778, 40),
    "Montreal": (28, ["QC"], 45.502, -73.567, 45),
    "Moose Jaw": (97, ["SK"], 50.393, -105.551, 40),
    "New Glasgow": (75, ["NS"], 45.587, -62.645, 40),
    "North Bay": (24, ["ON"], 46.309, -79.461, 50),
    "Oshawa": (95, ["ON"], 43.897, -78.866, 25),
    "Ottawa": (18, ["ON"], 45.421, -75.697, 45),
    "Peterborough": (76, ["ON"], 44.305, -78.320, 40),
    "Prince Albert": (14, ["SK"], 53.203, -105.753, 50),
    "Prince George": (4, ["BC"], 53.917, -122.749, 60),
    "Quebec": (29, ["QC"], 46.813, -71.208, 40),
    "Red Deer": (9, ["AB"], 52.268, -113.811, 45),
    "Regina": (12, ["SK"], 50.445, -104.619, 50),
    "Rimouski": (77, ["QC"], 48.449, -68.524, 50),
    "Saint John": (33, ["NB"], 45.273, -66.063, 40),
    "Sarnia": (58, ["ON"], 42.975, -82.406, 35),
    "Saskatoon": (13, ["SK"], 52.133, -106.670, 50),
    "Sault Ste Marie": (22, ["ON"], 46.522, -84.346, 50),
    "Sherbrooke": (30, ["QC"], 45.404, -71.893, 40),
    "St. Catharines": (27, ["ON"], 43.159, -79.247, 40),
    "St. John's": (44, ["NL"], 47.562, -52.713, 50),
    "Sudbury": (21, ["ON"], 46.492, -80.993, 50),
    "Sussex": (78, ["NB"], 45.723, -65.507, 30),
    "Sydney": (40, ["NS"], 46.136, -60.194, 45),
    "Thunder Bay": (23, ["ON"], 48.381, -89.247, 60),
    "Timmins": (25, ["ON"], 48.477, -81.330, 50),
    "Toronto": (17, ["ON"], 43.653, -79.383, 45),
    "Trois-Rivières": (79, ["QC"], 46.343, -72.543, 40),
    "Truro": (42, ["NS"], 45.366, -63.286, 35),
    "Val d'Or": (80, ["QC"], 48.097, -77.797, 50),
    "Vancouver": (2, ["BC"], 49.283, -123.121, 40),
    "Victoria": (3, ["BC"], 48.428, -123.366, 40),
    "Whitehorse": (1, ["YT"], 60.721, -135.057, 80),
    "Windsor": (19, ["ON"], 42.317, -83.036, 35),
    "Winnipeg": (15, ["MB"], 49.895, -97.138, 50),
    "Yarmouth": (41, ["NS"], 43.837, -66.118, 40),
    "Yellowknife": (7, ["NT"], 62.454, -114.372, 80),
}


class NRCanError(Exception):
    pass


def parse_city(html):
    """One city page -> (week_ending 'YYYY-MM-DD', {fuel: cents})."""
    soup = BeautifulSoup(html, "html.parser")

    # The latest week's date: last row of the weekly table.
    table = soup.find("table", id="pricesTable")
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", table.get_text(" ") if table else "")
    if not dates:
        raise NRCanError("no weekly table / dates on page")
    week = max(dates)

    # The comparison table's date column ("15-Dec") must be the same week.
    head = soup.find("th", id="todayDate")
    if head is None:
        raise NRCanError("no current-price table on page")
    day_month = head.get_text(strip=True)
    expected = f"{int(week[8:10])}-{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(week[5:7]) - 1]}"
    if day_month.lstrip("0") != expected:
        raise NRCanError(f"current price is for {day_month}, weekly table ends {week}")

    grades = {}
    for row_id, fuel in ROWS.items():
        th = soup.find("th", id=row_id)
        td = th.find_next_sibling("td") if th else None
        if td is None:
            continue
        try:
            value = float(td.get_text(strip=True))
        except ValueError:
            continue
        if value == 0:
            continue  # not published for this city
        if not (LOW <= value <= HIGH):
            raise NRCanError(f"{fuel} = {value} is outside {LOW}–{HIGH} ¢/L")
        grades[fuel] = value
    if "regular" not in grades:
        raise NRCanError("no regular price")
    return week, grades


def area_for(name, week, grades):
    loc, provinces, lat, lng, radius = CITIES[name]
    return {
        "id": f"CA-NRCAN-{loc}",
        "country": "CA",
        "province": provinces[0],
        "provinces": provinces,
        "name": name,
        "kind": "average",
        "period": "weekEnding",
        "level": 1,
        "point": [lat, lng],
        "radiusKm": radius,
        "unit": "cpl",
        "currency": "CAD",
        "source": SOURCE_NAME,
        "sourceUrl": PAGE_URL.format(id=loc),
        "effective": week,
        "about": ABOUT.format(name=name, week=week),
        "grades": {fuel: {"avg": v} for fuel, v in grades.items()},
    }


def collect_cities(fetch, previous=None, pause=None, sleep=time.sleep):
    """Reads every city. A city that fails keeps its last good values (stale).
    Returns (areas, failed_names)."""
    previous = previous or {}
    pause = PAUSE if pause is None else pause
    areas, failed = [], []
    for i, name in enumerate(CITIES):
        if i and pause:
            sleep(pause)  # be gentle with NRCan's server
        loc = CITIES[name][0]
        try:
            week, grades = parse_city(fetch(PAGE_URL.format(id=loc)))
            area = area_for(name, week, grades)
            area["stale"] = False
            areas.append(area)
        except Exception as e:
            failed.append(f"{name} ({type(e).__name__}: {e})")
            old = previous.get(f"CA-NRCAN-{loc}")
            if old:
                areas.append(dict(old, stale=True))
    return areas, failed
