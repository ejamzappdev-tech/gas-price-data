"""Readers for each regulator's published prices.

Every reader takes the page HTML and returns a list of "areas":

    {
      "id": "NS-1",
      "province": "NS",
      "name": "Nova Scotia · Zone 1",
      "kind": "range" | "max",          # regulated min–max range, or maximum only
      "effective": "2026-12-11" | None,  # date the prices took effect, if published
      "grades": {"regular": {"min": 151.7, "max": 154.7}, "diesel": {...}},
      "source": "Nova Scotia Energy Board",
      "sourceUrl": "https://…",
    }

Prices are cents per litre, self-serve, including all taxes.
"""
import re
from datetime import datetime

from bs4 import BeautifulSoup

PEI_URL = "https://irac.pe.ca/petrol/current-petroleum-prices/"
NB_URL = "https://nbeub.ca/index.php?page=current-petroleum-prices-2"
NS_URL = "https://nserbt.ca/nseb/mandates/gasoline-diesel-pricing/gasoline-diesel-prices-zone-map"

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


class ParseError(Exception):
    """The page didn't look the way we expect (site changed or error page)."""


def _num(text):
    m = re.search(r"\d+(?:\.\d+)?", text or "")
    if not m:
        raise ParseError(f"no number in {text!r}")
    return float(m.group(0))


def _date(text):
    m = re.search(rf"({MONTHS})\s+(\d{{1,2}}),\s+(\d{{4}})", text or "")
    if not m:
        return None
    return datetime.strptime(" ".join(m.groups()), "%B %d %Y").date().isoformat()


# ── Prince Edward Island ────────────────────────────────────────────────────
def parse_pei(html):
    soup = BeautifulSoup(html, "html.parser")
    row = None
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if cells and cells[0].upper().startswith("PUMP PRICE (SS)"):
            row = cells
            break
    if not row or len(row) < 9:
        raise ParseError("PEI: self-serve pump price row not found")
    r_min, r_max, m_min, m_max, p_min, p_max, d_min, d_max = (_num(c) for c in row[1:9])

    heading = soup.find(string=re.compile(r"Retail Dealer Pump Prices"))
    effective = _date(str(heading)) if heading else None

    return [{
        "id": "PE",
        "province": "PE",
        "name": "Prince Edward Island",
        "kind": "range",
        "effective": effective,
        "grades": {
            "regular": {"min": r_min, "max": r_max},
            "mid": {"min": m_min, "max": m_max},
            "premium": {"min": p_min, "max": p_max},
            "diesel": {"min": d_min, "max": d_max},
        },
        "source": "Island Regulatory and Appeals Commission",
        "sourceUrl": PEI_URL,
    }]


# ── New Brunswick ───────────────────────────────────────────────────────────
NB_ROWS = {
    "regular gasoline self-serve": "regular",
    "mid-grade gasoline self-serve": "mid",
    "premium gasoline self-serve": "premium",
    "ultra-low sulphur diesel self-serve": "diesel",
}


def parse_nb(html):
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="maxprices")
    if not table:
        raise ParseError("NB: maximum price table not found")
    grades = {}
    for tr in table.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if len(cells) != 2:
            continue
        key = NB_ROWS.get(re.sub(r"\s+", " ", cells[0]).lower())
        if key:
            grades[key] = {"max": _num(cells[1])}
    if "regular" not in grades:
        raise ParseError("NB: regular self-serve maximum not found")
    return [{
        "id": "NB",
        "province": "NB",
        "name": "New Brunswick",
        "kind": "max",
        "effective": None,  # not shown on the page
        "grades": grades,
        "source": "New Brunswick Energy and Utilities Board",
        "sourceUrl": NB_URL,
    }]


# ── Nova Scotia ─────────────────────────────────────────────────────────────
NS_FIELD = re.compile(r"field--name-field-zone-(\d+)-(unleaded|diesel)-(min|max)\b")
NS_GRADE = {"unleaded": "regular", "diesel": "diesel"}


def parse_ns(html):
    soup = BeautifulSoup(html, "html.parser")
    zones = {}
    for el in soup.find_all(class_=NS_FIELD):
        m = NS_FIELD.search(" ".join(el.get("class", [])))
        zone, product, bound = m.groups()
        zones.setdefault(int(zone), {}).setdefault(NS_GRADE[product], {})[bound] = _num(el.get_text())
    if len(zones) < 6:
        raise ParseError(f"NS: expected 6 zones, found {len(zones)}")

    date_field = soup.find(class_=re.compile(r"field--name-field-price-effective-date"))
    time_el = date_field.find("time", attrs={"datetime": True}) if date_field else None
    effective = time_el["datetime"][:10] if time_el else None

    return [{
        "id": f"NS-{z}",
        "province": "NS",
        "name": f"Nova Scotia · Zone {z}",
        "kind": "range",
        "effective": effective,
        "grades": grades,
        "source": "Nova Scotia Energy Board",
        "sourceUrl": NS_URL,
    } for z, grades in sorted(zones.items())]


SOURCES = [
    ("PE", PEI_URL, parse_pei),
    ("NB", NB_URL, parse_nb),
    ("NS", NS_URL, parse_ns),
]
