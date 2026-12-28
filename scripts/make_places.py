#!/usr/bin/env python3
"""Make library/basemap/places.json: where the places an article names are.

  python3 scripts/make_places.py FOLDER

FOLDER holds these Natural Earth files (public domain), as GeoJSON from
github.com/nvkelso/natural-earth-vector: ne_10m_populated_places_simple,
ne_50m_admin_0_countries, ne_10m_geography_marine_polys,
ne_10m_geography_regions_points, ne_10m_geography_regions_polys and
ne_10m_admin_1_label_points.

Each place is [name, country, longitude, latitude, kind, other names]. When two
share a name, the larger comes first.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Waterways that Natural Earth does not name as points.
EXTRA = [["Suez Canal", "Egypt", 32.35, 30.6, "canal", []], ["Panama Canal", "Panama", -79.68, 9.12, "canal", []],
         ["Strait of Malacca", "", 100.4, 3.4, "water", ["Malacca Strait"]], ["Taiwan Strait", "", 119.5, 24.5, "water", []],
         ["Washington, D.C.", "United States of America", -77.04, 38.9, "capital", ["Washington", "Washington DC"]]]


def middle(geometry):
    """The centre of the largest ring."""
    rings = [geometry["coordinates"][0]] if geometry["type"] == "Polygon" else [p[0] for p in geometry["coordinates"]]

    def area(ring):
        return sum(x1 * y2 - x2 * y1 for (x1, y1, *_), (x2, y2, *_) in zip(ring, ring[1:])) / 2

    ring = max(rings, key=lambda r: abs(area(r)))
    a = area(ring)
    if not a:
        return ring[0][:2]
    cx = sum((p[0] + q[0]) * (p[0] * q[1] - q[0] * p[1]) for p, q in zip(ring, ring[1:])) / (6 * a)
    cy = sum((p[1] + q[1]) * (p[0] * q[1] - q[0] * p[1]) for p, q in zip(ring, ring[1:])) / (6 * a)
    return cx, cy


def title(name):
    return name.title().replace(" Of ", " of ").replace("'S", "'s") if name.isupper() else name


def main(folder):
    def features(name):
        return [(f["properties"], f["geometry"]) for f in json.loads((Path(folder) / f"{name}.json").read_text(encoding="utf-8"))["features"]]

    places = [(9e9, p) for p in EXTRA]
    for p, _ in features("ne_50m_admin_0_countries"):
        others = {p["NAME_LONG"], p["ADMIN"], p["FORMAL_EN"]} - {None, p["NAME"]}
        places.append((8e9, [p["NAME"], "", p["LABEL_X"], p["LABEL_Y"], "country", sorted(others)]))
    for p, _ in features("ne_10m_populated_places_simple"):
        others = {p["nameascii"], *(p["namealt"] or "").split("|")} - {p["name"], None, ""}
        places.append((p["pop_max"], [p["name"], p["adm0name"], p["longitude"], p["latitude"], "city", sorted(others)]))
    for p, g in features("ne_10m_geography_marine_polys"):
        if p["name"]:
            others = {p["name_en"], p["namealt"]} - {p["name"], None, ""}
            places.append((2e6, [title(p["name"]), "", *middle(g), "water", sorted(map(title, others))]))
    for p, g in features("ne_10m_geography_regions_points"):
        if p["name"]:
            places.append((1e5, [title(p["name"]), "", *g["coordinates"][:2], p["featurecla"].lower(), sorted({p["name_en"]} - {p["name"], None, ""})]))
    for p, g in features("ne_10m_geography_regions_polys"):
        if p["NAME"]:
            others = {p["NAME_EN"], p["NAMEALT"]} - {p["NAME"], None, ""}
            places.append((3e6 if p["FEATURECLA"] == "Continent" else 1e5, [title(p["NAME"]), "", *middle(g), p["FEATURECLA"].lower(), sorted(map(title, others))]))
    states = set()
    for p, g in features("ne_10m_admin_1_label_points"):
        if p["scalerank"] == 2 and p["name"] and (p["name"], p["admin"]) not in states:  # The first label of a large state is on its main part.
            states.add((p["name"], p["admin"]))
            places.append((1.5e6, [p["name"], p["admin"], *g["coordinates"][:2], "state", []]))
    places.sort(key=lambda p: (-p[0], p[1][0]))
    rows = [[name, country, round(x, 2), round(y, 2), kind, others] for _, (name, country, x, y, kind, others) in places]
    out = ROOT / "library/basemap/places.json"
    out.write_text(json.dumps({"source": "Natural Earth (public domain), made by scripts/make_places.py", "places": rows}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(rows)} places, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1])
