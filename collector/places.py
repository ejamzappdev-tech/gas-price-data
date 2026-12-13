"""Towns in each price area, so the app can pick the right area for a location.

The app takes the area whose town is nearest to you (within the same province
when it knows the province). Nova Scotia zones follow the counties listed in
the Petroleum Products Pricing Regulations, s. 13(1):
  1 Halifax, Hants, southern Colchester    4 Cumberland
  2 Kings, Lunenburg, eastern Annapolis    5 Pictou, Antigonish, Guysborough,
  3 Queens, Shelburne, Yarmouth, Digby,      northern Colchester, Port Hawkesbury
    western Annapolis                       6 Cape Breton, Victoria, Richmond,
                                              Inverness
Coordinates are town centres, rounded.
"""

TOWNS = {
    "PE": {
        "Charlottetown": (46.238, -63.131), "Summerside": (46.393, -63.790),
        "Montague": (46.165, -62.648), "Souris": (46.355, -62.252),
        "Tignish": (46.950, -64.032), "Cornwall": (46.226, -63.218),
    },
    "NB": {
        "Moncton": (46.088, -64.778), "Saint John": (45.273, -66.063),
        "Fredericton": (45.964, -66.643), "Bathurst": (47.618, -65.651),
        "Miramichi": (47.029, -65.502), "Edmundston": (47.373, -68.325),
        "Campbellton": (48.006, -66.673), "Sussex": (45.723, -65.507),
        "Woodstock": (46.152, -67.598), "Sackville": (45.896, -64.369),
        "Shediac": (46.219, -64.541), "Caraquet": (47.794, -64.938),
    },
    "NS-1": {
        "Halifax": (44.649, -63.575), "Dartmouth": (44.671, -63.577),
        "Bedford": (44.732, -63.656), "Windsor": (44.990, -64.135),
        "Enfield": (44.935, -63.536), "Stewiacke": (45.140, -63.348),
        "Sheet Harbour": (44.921, -62.531), "Tantallon": (44.693, -63.873),
    },
    "NS-2": {
        "Kentville": (45.077, -64.495), "Wolfville": (45.091, -64.364),
        "Bridgewater": (44.378, -64.519), "Lunenburg": (44.377, -64.309),
        "Chester": (44.542, -64.239), "Middleton": (44.943, -65.068),
        "Berwick": (45.046, -64.736),
    },
    "NS-3": {
        "Yarmouth": (43.837, -66.117), "Digby": (44.620, -65.760),
        "Shelburne": (43.763, -65.324), "Liverpool": (44.038, -64.718),
        "Annapolis Royal": (44.742, -65.517), "Barrington": (43.563, -65.565),
    },
    "NS-4": {
        "Amherst": (45.834, -64.212), "Springhill": (45.651, -64.057),
        "Pugwash": (45.851, -63.661), "Parrsboro": (45.406, -64.326),
        "Oxford": (45.729, -63.867),
    },
    "NS-5": {
        "Truro": (45.365, -63.280), "New Glasgow": (45.587, -62.645),
        "Pictou": (45.677, -62.709), "Antigonish": (45.622, -61.993),
        "Guysborough": (45.390, -61.498), "Port Hawkesbury": (45.616, -61.348),
        "Tatamagouche": (45.711, -63.299),
    },
    "NS-6": {
        "Sydney": (46.136, -60.194), "Glace Bay": (46.197, -59.957),
        "Baddeck": (46.100, -60.753), "Inverness": (46.230, -61.307),
        "St. Peter's": (45.656, -60.872), "Chéticamp": (46.637, -61.010),
        "North Sydney": (46.207, -60.252),
    },
}


def towns_for(area_id):
    """[[lat, lng, name], ...] for an area, or [] if unknown."""
    return [[lat, lng, name] for name, (lat, lng) in TOWNS.get(area_id, {}).items()]
