# Gas price data

Collects government-set gas prices and publishes them as one small file for the Gas Price Finder app:

**`https://YOUR_GITHUB_USERNAME.github.io/gas-price-data/prices.json`**

| Province | What's published | Source | Changes |
|---|---|---|---|
| Prince Edward Island | Self-serve min–max range | Island Regulatory and Appeals Commission | Tuesdays and Fridays |
| New Brunswick | Self-serve maximum | New Brunswick Energy and Utilities Board | Weekly |
| Nova Scotia | Self-serve min–max range, 6 zones | Nova Scotia Energy Board | Fridays (sometimes mid-week) |
| Rest of Canada | City averages for 69 cities (Toronto, Ottawa, Calgary, Vancouver, St. John's…) | Natural Resources Canada (NRCan) | Weekly, filled in during the week |
| United States | Area averages: 10 cities, 9 states, regions, U.S. | U.S. Energy Information Administration (EIA) | Mondays |

Canada: cents per litre, self-serve, taxes included. US: US dollars per gallon, taxes included (`"unit": "gal"`).

US averages need a free EIA key (https://www.eia.gov/opendata/register.php) saved as the repository secret **`EIA_API_KEY`** (Settings → Secrets and variables → Actions). Without it, US prices are skipped and Canada still works.

## How it runs

GitHub Actions (`.github/workflows/collect.yml`) runs every 3 hours, and whenever files change:

1. **Tests** run on saved copies of the real regulator pages (`tests/fixtures`). If they fail, nothing is published.
2. **Collect**: reads each regulator's page and checks the numbers make sense (50–400 ¢/L, min ≤ max).
3. **Publish** `prices.json` to GitHub Pages.

If one regulator's site is down or has changed, its last good prices are kept and marked `"stale": true`, and the problem is listed under `"errors"` in `prices.json`. Other provinces are unaffected.

To run it now: **Actions → Collect gas prices → Run workflow**.

## If a province stops updating

1. Open the latest run under **Actions** and read the "Collect prices" step. It names the province and the problem.
2. Usually the regulator changed its page. Save a fresh copy of the page into `tests/fixtures`, update the reader in `collector/sources.py`, and run the tests.

## Files

| File | What it does |
|---|---|
| `collector/sources.py` | One reader per regulator |
| `collector/nrcan.py` | Canadian city averages from NRCan, with each city's location and radius |
| `collector/us.py` | US averages from the EIA, and which states each area covers |
| `collector/places.py` | Towns in each price area, so the app can match a location to its zone |
| `collector/build.py` | Runs the readers, checks values, writes `prices.json` |
| `tests/` | PyTest tests and saved regulator pages |

Note: GitHub pauses scheduled runs in a repository with no activity for 60 days. If that happens, open **Actions** and turn the workflow back on.
