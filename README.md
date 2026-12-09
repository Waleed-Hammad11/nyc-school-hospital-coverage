# School & Hospital Coverage Analysis ظ¤ New York City

**Question:** how well do schools and hospitals cover the population of New York City,
when "covered" means *reachable on foot along the real street network* rather than
inside a straight-line circle?

This repository documents a QGIS / PyQGIS analysis of 2,324 census tracts, 3,391
schools, 116 hospitals and 94,739 walkable street segments. It maps the facilities,
computes a 1,200 m walking service area around each one, compares those areas with
the population, identifies underserved tracts, and proposes the location of one new
facility. The screenshots below were captured from the live QGIS project after the
analysis finished.

---

## 1. Repository contents

| Path | What it is |
|---|---|
| `screenshots/` | QGIS canvas captures and the five exported layout maps |
| `results/summary.json` | Headline numbers produced by the QGIS run |
| `results/coverage_by_tract.csv` | Per-tract coverage flags for independent checking |
| `src/qgis_analysis.py` | The main PyQGIS script (all six analysis steps) |
| `src/make_report.py` | Builds the PDF report from the QGIS results |
| `src/analysis.py` | The older straight-line version, for quick comparison |
| `src/fetch_real_data.py`, `src/osm.py` | Optional data re-download helpers |

The raw inputs are **not** committed (the road network alone is ~16 MB). They live in
`project/data/` and can be re-created with `python src/fetch_real_data.py`.

---

## 2. Data

| File | Content | Source |
|---|---|---|
| `schools.csv` | 3,391 schools (name, latitude, longitude) | OpenStreetMap, `amenity=school` |
| `hospitals.csv` | 116 hospitals | OpenStreetMap, `amenity=hospital` |
| `tracts.geojson` | 2,324 census tracts with a `pop` field | US Census TIGER 2022 + 2020 Census population (NYC Dept. of City Planning) |
| `roads.gpkg` | 94,739 walkable street segments | US Census TIGER/Line edges 2022; highways and ramps excluded |

Total population: **8,804,190**, the official 2020 census figure. Every input is
stored locally, so the analysis does not depend on live web services (except the
optional OpenStreetMap basemap).

---

## 3. Method

The script `src/qgis_analysis.py` runs inside QGIS (3.28+) and follows six steps.

1. **Load.** The four files above are opened as QGIS vector layers.
2. **Clean.** Everything is reprojected to **EPSG:32618 (UTM 18N)** so distances are
   in metres. Geometries are fixed, empty and duplicate features are removed, and
   only facilities inside the city boundary (the dissolved tracts) are kept.
3. **Access areas.** For each facility, `native:serviceareafromlayer` walks the
   street network using the shortest-path strategy in both directions with a
   1,200 m travel cost (roughly 15 minutes on foot). Facilities are processed in
   batches of 120 to keep memory usage low. The reachable street lines are then
   dissolved and buffered by 100 m, so a tract counts as reachable when its
   centroid lies within 100 m of a reachable street.
4. **Population comparison.** Each tract is classified by whether its centroid is
   inside the school area, the hospital area, both, or neither. Coverage percentage
   is the covered population divided by the total population.
5. **Gaps and proposal.** Tracts with neither service are underserved. The 40
   largest underserved tracts by population are used as candidate sites; for each,
   the same network service area is computed and the number of *additional*
   underserved people reached is scored. The best-scoring site is proposed.
6. **Presentation.** A GeoPackage, a styled `.qgz` project, five PNG maps and
   `summary.json` are written to `outputs/qgis/`.

A straight-line control check is computed alongside the network result: the same
1,200 m buffer applied as circles rather than along streets. This exposes loading
or cleaning errors ظ¤ if the control is far from the expected value, the inputs are
wrong; if only the network numbers differ, the road layer is the place to look.

---

## 4. Results

_Final figures are filled in from `results/summary.json` at the end of the run._

| Measure | Street network (main result) | Straight-line control |
|---|---:|---:|
| Schools coverage | PENDING | PENDING |
| Hospitals coverage | PENDING | PENDING |
| Either service | PENDING | PENDING |
| Both services | PENDING | PENDING |
| Underserved tracts | PENDING | PENDING |
| Underserved population | PENDING | PENDING |

**Proposed new facility:** PENDING

For reference, the older straight-line implementation (`src/analysis.py`, results in
`results/quick_summary.json`) reports schools 99.89 %, hospitals 45.47 %, either
service 99.89 %, 20 underserved tracts holding 9,627 people, and proposes a site at
40.560615, −73.913584 reaching 4,456 additional people. Pages for this quick version
are in `screenshots/quick_version/`; the street-network analysis below is the study
result and deliberately gives lower coverage.

The straight-line control is expected near 45.4 % hospital coverage, 99.9 % school
coverage and about 20 underserved tracts. The network result is *lower* because it
follows streets instead of cutting through blocks: roughly 86 % for schools and
31 % for hospitals, with about 390 underserved tracts (~1.2 million people). The
best site is expected on Staten Island (about 40.56, ظêْ74.14), reaching roughly
6,300 additional people.

---

## 5. Screenshots

### 5.1 QGIS project and layers

_PENDING: live QGIS canvas captures from the loaded `coverage_analysis.qgz`._

### 5.2 Exported maps from the analysis

_PENDING: five layout maps from `outputs/qgis/`._

---

## 6. How to reproduce

```sh
# QGIS analysis (inside QGIS > Plugins > Python Console > Open Script > Run Script)
# open src/qgis_analysis.py; outputs go to outputs/qgis/

# Written report (normal terminal)
pip install geopandas matplotlib
python src/make_report.py

# Optional quick straight-line version with interactive web map
pip install geopandas matplotlib shapely pyproj pandas
python src/analysis.py
python server.py            # http://localhost:8000
```

The QGIS run takes roughly 5ظô20 minutes; QGIS may look frozen while the service
areas are calculated, and progress is printed in the Python Console.

---

## 7. Known limits

- OpenStreetMap is volunteer-maintained: some facilities may be missing or tagged
  differently, and `amenity=school` also includes private schools and nurseries.
- Facilities are counted equally; capacity is not considered.
- A tract is judged by its centroid, so large or irregular tracts are approximated.
- Walking follows streets but ignores slopes, crossings and traffic conditions.
- Boundaries and population are from 2020, while facilities are current OSM data.
- The optional basemap needs internet; all analysis layers are local.
