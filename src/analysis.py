"""
School & Hospital Coverage Analysis
-----------------------------------
Inputs (put them in data/ ):
  schools.csv     columns: name, lat, lon
  hospitals.csv   columns: name, lat, lon
  tracts.geojson  polygons with a population field (default 'pop')

Outputs (written to outputs/):
  maps/*.png, chart_coverage.png, coverage_by_tract.csv, summary.json,
  coverage_analysis.gpkg   (open it in QGIS: tracts, schools, hospitals, proposed site)
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "outputs"
MAPS = OUT / "maps"

# ---- settings -------------------------------------------------------------
CRS_METRIC = "EPSG:32618"      # UTM 18N (New York). Change for other cities.
WALK_RADIUS_M = 1200           # ~15 min walk, straight-line approximation
POP_FIELD = "pop"              # population column in tracts file
# ---------------------------------------------------------------------------


def load_points(path, crs_metric):
    df = pd.read_csv(path)
    gdf = gpd.GeoDataFrame(
        df, geometry=gpd.points_from_xy(df["lon"], df["lat"]), crs="EPSG:4326"
    )
    return gdf.to_crs(crs_metric)


def compute(schools, hospitals, tracts, radius_m=WALK_RADIUS_M):
    """Run the coverage analysis. Inputs are GeoDataFrames in CRS_METRIC.
    Returns (tracts, summary, proposed, school_area, hosp_area)."""
    global WALK_RADIUS_M
    WALK_RADIUS_M = radius_m
    tracts = tracts.reset_index(drop=True)
    tracts["centroid"] = tracts.geometry.centroid

    school_area = unary_union(schools.buffer(radius_m).values)
    hosp_area = unary_union(hospitals.buffer(radius_m).values)

    tracts["school_cov"] = tracts["centroid"].within(school_area)
    tracts["hosp_cov"] = tracts["centroid"].within(hosp_area)
    tracts["any_cov"] = tracts["school_cov"] | tracts["hosp_cov"]
    tracts["both_cov"] = tracts["school_cov"] & tracts["hosp_cov"]
    tracts["underserved"] = ~tracts["any_cov"]
    tracts["status"] = "under"
    tracts.loc[tracts["school_cov"], "status"] = "school"
    tracts.loc[tracts["hosp_cov"], "status"] = "hospital"
    tracts.loc[tracts["both_cov"], "status"] = "both"

    pop = tracts[POP_FIELD].fillna(0)
    total_pop = pop.sum()

    def pct(mask):
        return float(pop[mask].sum() / total_pop * 100) if total_pop else 0.0

    summary = {
        "total_population": int(total_pop),
        "schools": int(len(schools)),
        "hospitals": int(len(hospitals)),
        "walk_radius_m": radius_m,
        "coverage_pct_schools": round(pct(tracts["school_cov"]), 2),
        "coverage_pct_hospitals": round(pct(tracts["hosp_cov"]), 2),
        "coverage_pct_any": round(pct(tracts["any_cov"]), 2),
        "coverage_pct_both": round(pct(tracts["both_cov"]), 2),
        "underserved_population": int(pop[tracts["underserved"]].sum()),
        "underserved_tracts": int(tracts["underserved"].sum()),
        "tracts": int(len(tracts)),
    }

    unserved = tracts[tracts["underserved"]]
    proposed = None
    summary["proposed_site_new_covered_pop"] = 0
    if len(unserved):
        best, best_score = None, -1
        # candidates: populated tracts only, so the site is never in water or a park
        for _, cand in tracts[tracts[POP_FIELD] > 0].iterrows():
            circle = cand["centroid"].buffer(radius_m)
            score = unserved[unserved["centroid"].within(circle)][POP_FIELD].sum()
            if score > best_score:
                best_score, best = score, cand["centroid"]
        proposed = gpd.GeoSeries([best], crs=tracts.crs)
        ll = proposed.to_crs("EPSG:4326").iloc[0]
        summary["proposed_site_new_covered_pop"] = int(best_score)
        summary["proposed_site_lat_lon"] = [round(ll.y, 6), round(ll.x, 6)]
    return tracts, summary, proposed, school_area, hosp_area


def main():
    OUT.mkdir(exist_ok=True)
    MAPS.mkdir(exist_ok=True, parents=True)

    schools = load_points(DATA / "schools.csv", CRS_METRIC)
    hospitals = load_points(DATA / "hospitals.csv", CRS_METRIC)
    tracts = gpd.read_file(DATA / "tracts.geojson").to_crs(CRS_METRIC)

    tracts, summary, proposed, school_area, hosp_area = compute(
        schools, hospitals, tracts)

    # 4. Save tables
    keep = [c for c in tracts.columns if c not in ("centroid",)]
    tracts.drop(columns="centroid")[keep].to_csv(OUT / "coverage_by_tract.csv", index=False)
    with open(OUT / "summary.json", "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    # GeoPackage for QGIS (one file, several layers, in lat/lon)
    gpkg = OUT / "coverage_analysis.gpkg"
    gpkg.unlink(missing_ok=True)
    tracts.drop(columns="centroid").to_crs("EPSG:4326").to_file(gpkg, layer="tracts", driver="GPKG")
    schools.to_crs("EPSG:4326").to_file(gpkg, layer="schools", driver="GPKG")
    hospitals.to_crs("EPSG:4326").to_file(gpkg, layer="hospitals", driver="GPKG")
    if proposed is not None:
        proposed.to_crs("EPSG:4326").to_frame("geometry").set_geometry("geometry").to_file(
            gpkg, layer="proposed_site", driver="GPKG")

    # 5. Maps
    def base(ax, title):
        tracts.plot(ax=ax, color="#f4f4f4", edgecolor="#bbbbbb", linewidth=0.4)
        ax.set_title(title, fontsize=13)
        ax.set_axis_off()

    # a) facilities
    fig, ax = plt.subplots(figsize=(8, 8))
    base(ax, "Schools and hospitals")
    schools.plot(ax=ax, color="#1f77b4", markersize=12, label="Schools")
    hospitals.plot(ax=ax, color="#d62728", markersize=28, marker="P", label="Hospitals")
    ax.legend(loc="lower left")
    fig.savefig(MAPS / "01_facilities.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    # b) coverage per service
    for name, col, color, fname in [
        ("Schools: coverage", "school_cov", "#1f77b4", "02_school_coverage.png"),
        ("Hospitals: coverage", "hosp_cov", "#d62728", "03_hospital_coverage.png"),
    ]:
        fig, ax = plt.subplots(figsize=(8, 8))
        base(ax, name)
        tracts[tracts[col]].plot(ax=ax, color=color, alpha=0.45)
        gpd.GeoSeries([school_area if "School" in name else hosp_area],
                      crs=CRS_METRIC).boundary.plot(ax=ax, color=color, linewidth=0.5)
        fig.savefig(MAPS / fname, dpi=150, bbox_inches="tight")
        plt.close(fig)

    # c) underserved areas
    fig, ax = plt.subplots(figsize=(8, 8))
    base(ax, "Underserved areas (no school or hospital within walking radius)")
    tracts[tracts["underserved"]].plot(ax=ax, color="#ff7f0e", alpha=0.7)
    schools.plot(ax=ax, color="#1f77b4", markersize=8)
    hospitals.plot(ax=ax, color="#d62728", markersize=20, marker="P")
    fig.savefig(MAPS / "04_underserved.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    # d) proposed site
    if proposed is not None:
        fig, ax = plt.subplots(figsize=(8, 8))
        base(ax, "Proposed new facility location")
        tracts[tracts["underserved"]].plot(ax=ax, color="#ff7f0e", alpha=0.5)
        proposed.buffer(WALK_RADIUS_M).boundary.plot(ax=ax, color="green", linewidth=1.5)
        proposed.plot(ax=ax, color="green", marker="*", markersize=300)
        schools.plot(ax=ax, color="#1f77b4", markersize=8)
        hospitals.plot(ax=ax, color="#d62728", markersize=20, marker="P")
        fig.savefig(MAPS / "05_proposed_site.png", dpi=150, bbox_inches="tight")
        plt.close(fig)

    # e) bar chart of coverage
    labels = ["Schools", "Hospitals", "Any service", "Both services"]
    vals = [summary["coverage_pct_schools"], summary["coverage_pct_hospitals"],
            summary["coverage_pct_any"], summary["coverage_pct_both"]]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, vals, color=["#1f77b4", "#d62728", "#2ca02c", "#9467bd"])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1, f"{v:.1f}%", ha="center")
    ax.set_ylim(0, 105)
    ax.set_ylabel("% of population covered")
    ax.set_title("Population coverage by service")
    fig.savefig(OUT / "chart_coverage.png", dpi=150, bbox_inches="tight")
    plt.close(fig)

    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
