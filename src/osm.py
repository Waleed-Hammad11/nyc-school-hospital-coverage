"""Fetch schools / hospitals from OpenStreetMap (Overpass API) for a bounding box."""
import time

import pandas as pd
import requests

MIRRORS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
HEADERS = {"User-Agent": "coverage-analysis-student-project"}


def fetch_points(amenity, south, west, north, east, tries=3):
    """Return a DataFrame(name, lat, lon) of OSM objects tagged amenity=<amenity>."""
    q = (f'[out:json][timeout:120];'
         f'nwr["amenity"="{amenity}"]({south},{west},{north},{east});out center tags;')
    r = None
    for _ in range(tries):
        for url in MIRRORS:
            try:
                r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=180)
                r.raise_for_status()
                elements = r.json()["elements"]     # busy servers may answer with HTML
                break
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  {url} failed: {e}")
                r = None
        if r is not None:
            break
        time.sleep(8)
    if r is None:
        raise RuntimeError("All Overpass servers failed, try again later")

    rows = []
    for el in elements:
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if lat is None or lon is None:
            continue
        name = el.get("tags", {}).get("name", f"{amenity} {el['id']}")
        rows.append({"name": name.replace(",", " "), "lat": round(lat, 6), "lon": round(lon, 6)})
    df = pd.DataFrame(rows, columns=["name", "lat", "lon"])
    if df.empty:
        return df
    # same place can appear as a node and a building outline: drop near-duplicates
    key = df["name"] + df["lat"].round(3).astype(str) + df["lon"].round(3).astype(str)
    return df[~key.duplicated()].reset_index(drop=True)
