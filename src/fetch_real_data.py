"""Downloads the real NYC data into data/ (optional: the files are already saved there).

  schools.csv / hospitals.csv : OpenStreetMap via Overpass API
  tracts.geojson              : US Census cartographic tracts (NYC's 5 counties)
                                + 2020 Census population per tract (NYC Dept. of City Planning)
  roads.gpkg                  : walkable street network, US Census TIGER/Line edges (5 counties)

Usage:  python src/fetch_real_data.py            (everything)
        python src/fetch_real_data.py roads      (only some parts: schools hospitals tracts roads)
"""
import io
import sys
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

import osm

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)

BBOX = "40.477,-74.260,40.920,-73.700"          # south,west,north,east (NYC)
NYC_COUNTIES = {"005": "Bronx", "047": "Kings", "061": "New York",
                "081": "Queens", "085": "Richmond"}
POP_XLSX = ("https://s-media.nyc.gov/agencies/dcp/assets/files/excel/data-tools/census/"
           "census2020/nyc_decennialcensusdata_2010_2020_change-core-geographies.xlsx")
HEADERS = {"User-Agent": "coverage-analysis-student-project"}


def osm_points(tag_value, out_csv):
    south, west, north, east = BBOX.split(",")
    df = osm.fetch_points(tag_value, south, west, north, east)
    df.to_csv(out_csv, index=False)
    print(f"{tag_value}: {len(df)} saved -> {out_csv.name}")


def tracts():
    url = "https://www2.census.gov/geo/tiger/GENZ2022/shp/cb_2022_36_tract_500k.zip"
    z = requests.get(url, headers=HEADERS, timeout=180)
    z.raise_for_status()
    tmp = DATA / "_tracts_tmp"
    tmp.mkdir(exist_ok=True)
    zipfile.ZipFile(io.BytesIO(z.content)).extractall(tmp)
    gdf = gpd.read_file(next(tmp.glob("*.shp")))
    gdf = gdf[gdf["COUNTYFP"].isin(NYC_COUNTIES)].copy()

    x = requests.get(POP_XLSX, headers={"User-Agent": "Mozilla/5.0"}, timeout=180)
    x.raise_for_status()
    d = pd.read_excel(io.BytesIO(x.content), sheet_name="2020")
    d = d[d["GeoType"] == "CT2020"]
    pops = pd.DataFrame({"GEOID": d["GeoID"].astype(str), "pop": pd.to_numeric(d["Pop1"], errors="coerce")})

    gdf = gdf.merge(pops, on="GEOID", how="left")
    gdf["pop"] = gdf["pop"].fillna(0).clip(lower=0).astype(int)
    gdf["tract_id"] = gdf["GEOID"]
    gdf = gdf[["tract_id", "pop", "geometry"]].to_crs("EPSG:4326")
    gdf.to_file(DATA / "tracts.geojson", driver="GeoJSON")
    for f in tmp.iterdir():
        f.unlink()
    tmp.rmdir()
    print(f"tracts: {len(gdf)} saved, total pop {gdf['pop'].sum():,}")


# TIGER road types a person can walk on (primary highways S1100, ramps S1630 and
# census-internal S1750 are excluded)
WALKABLE = {"S1200": "secondary road", "S1400": "local street", "S1500": "4WD trail",
            "S1640": "service drive", "S1710": "walkway", "S1720": "stairway",
            "S1730": "alley", "S1740": "private road", "S1780": "parking lot road",
            "S1820": "bike path"}


def roads():
    parts = []
    for county in NYC_COUNTIES:
        url = f"https://www2.census.gov/geo/tiger/TIGER2022/EDGES/tl_2022_36{county}_edges.zip"
        z = requests.get(url, headers=HEADERS, timeout=300)
        z.raise_for_status()
        g = gpd.read_file(io.BytesIO(z.content))
        g = g[g["MTFCC"].isin(WALKABLE) & g.geometry.notna()]
        parts.append(g[["MTFCC", "FULLNAME", "geometry"]])
        print(f"  roads {NYC_COUNTIES[county]}: {len(g):,} segments")
    allr = pd.concat(parts, ignore_index=True).to_crs("EPSG:4326")
    out = DATA / "roads.gpkg"
    out.unlink(missing_ok=True)
    allr.to_file(out, layer="roads", driver="GPKG")
    print(f"roads: {len(allr):,} segments saved -> {out.name}")


if __name__ == "__main__":
    todo = set(sys.argv[1:]) or {"schools", "hospitals", "tracts", "roads"}
    if "schools" in todo:
        osm_points("school", DATA / "schools.csv")
    if "hospitals" in todo:
        osm_points("hospital", DATA / "hospitals.csv")
    if "tracts" in todo:
        tracts()
    if "roads" in todo:
        roads()
