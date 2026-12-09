# School & Hospital Coverage Analysis - New York City

[![QGIS](https://img.shields.io/badge/QGIS-3.28%2B-93b023?logo=qgis&logoColor=white)](https://qgis.org)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)](https://python.org)
[![Data](https://img.shields.io/badge/Data-OSM%20%2B%20US%20Census-1f6feb)](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html)
[![Method](https://img.shields.io/badge/Method-1.2%20km%20walking%20network-8e44ad)](#method)

> **Research question.** How well do schools and hospitals cover the population of
> New York City when "covered" means *reachable on foot along the real street
> network*, not simply inside a straight-line circle?

This repository contains a complete QGIS / PyQGIS study of **2,324 census tracts**,
**3,391 schools**, **116 hospitals** and **94,739 walkable street segments**. The
analysis builds a 1,200 m walking service area around every facility, measures the
population served and unserved, finds the underserved tracts, and proposes one new
facility location. The same pipeline is also implemented as a lightweight
straight-line version for quick comparison.

---

## Table of contents

1. [At a glance](#at-a-glance)
2. [Repository structure](#repository-structure)
3. [Data](#data)
4. [Method](#method)
5. [Results](#results)
6. [Screenshots](#screenshots)
7. [Validation and expected values](#validation-and-expected-values)
8. [How to reproduce](#how-to-reproduce)
9. [Known limitations](#known-limitations)
10. [Data sources and citation](#data-sources-and-citation)

---

## At a glance

| Item | Value |
|---|---|
| Study area | New York City, five boroughs |
| Population | 8,804,190 (2020 census) |
| Census tracts | 2,324 |
| Schools | 3,391 raw, 2,403 kept inside the city after cleaning |
| Hospitals | 116 raw, 88 kept after cleaning |
| Street segments | 94,739 walkable edges |
| Walking threshold | 1,200 m (about 15 minutes on foot) |
| Access buffer | 100 m around reachable streets |
| Main result | Street-network coverage, not straight-line distance |
| Proposed site | Best of 40 street-based candidate locations |

The key idea is simple: a straight-line circle cuts through blocks, rivers and
fences. Walking follows the street graph, so the street-network result is the one
used for the study. The straight-line version is kept only as a fast sanity check
and for interactive exploration.

---

## Repository structure

```text
.
├── README.md
├── screenshots/
│   ├── quick_version/          # maps from the straight-line version
│   └── qgis/                   # final network maps and QGIS canvas captures
├── results/
│   ├── summary.json            # headline numbers from the QGIS run
│   ├── quick_summary.json      # numbers from the straight-line version
│   └── coverage_by_tract.csv   # per-tract coverage flags
└── src/
    ├── qgis_analysis.py        # MAIN analysis: run inside QGIS
    ├── make_report.py          # builds the PDF report from QGIS outputs
    ├── analysis.py             # quick straight-line version
    ├── fetch_real_data.py      # optional data re-download
    └── osm.py                  # helper for fetch_real_data.py
```

Raw inputs are **not committed** because the road network alone is about 16 MB.
They are expected in `data/` and can be re-created with
`python src/fetch_real_data.py`.

---

## Data

| File | Content | Source |
|---|---|---|
| `schools.csv` | 3,391 schools: name, latitude, longitude | OpenStreetMap, `amenity=school` |
| `hospitals.csv` | 116 hospitals: name, latitude, longitude | OpenStreetMap, `amenity=hospital` |
| `tracts.geojson` | 2,324 census tracts with a `pop` field | US Census TIGER 2022 + 2020 Census population (NYC Dept. of City Planning) |
| `roads.gpkg` | 94,739 walkable street segments | US Census TIGER/Line edges 2022; highways and ramps excluded |

All inputs are stored locally, so the analysis does not depend on live web services.
Only the optional OpenStreetMap basemap in the QGIS project needs internet.

---

## Method

The main script is `src/qgis_analysis.py`. It runs inside QGIS 3.28+ and follows the
six steps below.

### 1. Load

The four inputs above are opened as QGIS vector layers. Schools and hospitals are
read from CSV as points in EPSG:4326; tracts and roads are read from GeoJSON and
GeoPackage.

### 2. Clean

Everything is reprojected to **EPSG:32618 (UTM 18N)** so every distance is in
metres. Geometries are validated and fixed, empty geometries are removed, duplicate
points are deleted, and only facilities inside the city boundary are kept. The city
boundary is the dissolved census-tract layer.

### 3. Build walking access areas

For every facility, QGIS `native:serviceareafromlayer` runs a shortest-path search
on the street graph:

- **Cost:** 1,200 m of walking (about 15 minutes).
- **Direction:** both directions, because pedestrians can walk either way.
- **Tolerance:** 1 m, to join street ends that almost touch.
- **Speed:** 5 km/h default, used only for time-based variants.

The reachable street lines are dissolved and buffered by **100 m**, so a tract counts
as reachable when its centroid lies within 100 m of a reachable street. Facilities
are processed in batches of 120 by the reference run to keep memory low; a single
batch produces the same union of reachable streets and therefore the same result.

### 4. Compare with population

Each tract is classified by its centroid:

| School reachable | Hospital reachable | Status |
|---|---|---|
| yes | yes | `both` |
| yes | no | `school` |
| no | yes | `hospital` |
| no | no | `under` |

Coverage percentage is the covered population divided by the total population:

```text
coverage % = sum(pop where covered) / sum(pop) * 100
```

### 5. Find gaps and propose a site

Tracts with neither service are **underserved**. The 40 largest underserved tracts
by population become candidate sites. For each candidate, the same street-network
service area is computed and scored by the number of additional underserved people
it reaches. The best-scoring candidate is proposed as one new facility.

### 6. Present the results

The script writes a GeoPackage with all result layers, a styled `.qgz` QGIS project,
`summary.json`, and five PNG layout maps. `src/make_report.py` then builds the PDF
report from those outputs.

### Straight-line control

The same 1,200 m buffer is also applied as simple circles. This is not the study
result; it is a control check. If the control is far from its known expected value,
the inputs or cleaning step are wrong. If only the network numbers differ, the road
layer is the place to investigate.

---

## Results

_Final network figures are filled in from `results/summary.json` when the QGIS run
finishes._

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
`results/quick_summary.json`) reports:

| Measure | Straight-line version |
|---|---:|
| Schools coverage | 99.89 % |
| Hospitals coverage | 45.47 % |
| Either service | 99.89 % |
| Both services | 45.47 % |
| Underserved tracts | 20 |
| Underserved population | 9,627 |
| Proposed site | 40.560615, -73.913584 |
| Additional people reached | 4,456 |

Its maps are in `screenshots/quick_version/`. The street-network result is
deliberately lower because walking cannot cross blocks or water.

---

## Screenshots

### QGIS canvas captures

_PENDING: screenshots of the loaded `coverage_analysis.qgz` project, including the
layer tree, coverage categories, underserved areas and the proposed site._

### Exported layout maps

_PENDING: the five analysis maps from the QGIS run (`01_facilities.png` through
`05_proposed_site.png`)._

### Quick straight-line version

These maps come from the older circle-based implementation and are included only for
comparison.

| Facilities | School coverage |
|---|---|
| ![Schools and hospitals](screenshots/quick_version/01_facilities.png) | ![School coverage](screenshots/quick_version/02_school_coverage.png) |

| Hospital coverage | Underserved tracts |
|---|---|
| ![Hospital coverage](screenshots/quick_version/03_hospital_coverage.png) | ![Underserved areas](screenshots/quick_version/04_underserved.png) |

| Proposed site | Coverage summary |
|---|---|
| ![Proposed site](screenshots/quick_version/05_proposed_site.png) | ![Coverage chart](screenshots/quick_version/chart_coverage.png) |

---

## Validation and expected values

The numbers below are the reference values for an independent implementation of the
same method. QGIS should land close to them; small differences of one or two
percentage points are normal because of geometry boundaries, batching and the
street layer.

| Check | Expected value |
|---|---|
| Straight-line hospitals | about 45.4 % |
| Straight-line schools | about 99.9 % |
| Straight-line underserved tracts | about 20 |
| Network schools | about 86 % |
| Network hospitals | about 31 % |
| Network underserved tracts | about 390 |
| Network underserved population | about 1.2 million |
| Proposed site | Staten Island, about 40.56, -74.14 |
| Additional people reached | about 6,300 |

If the straight-line control is far from these values, the problem is in loading or
cleaning. If only the network values differ, check the road layer and the service
area parameters.

---

## How to reproduce

### QGIS analysis (main result)

1. Install QGIS 3.28 or newer and copy the full project folder, including `data/`.
2. Open **QGIS > Plugins > Python Console > Show Editor > Open Script**.
3. Choose `src/qgis_analysis.py` and click **Run Script**.
4. Wait 5-20 minutes. QGIS may look frozen while service areas are computed; progress
   is printed in the Python Console.
5. Results appear in `outputs/qgis/`:
   - `coverage_analysis.qgz`
   - `coverage_analysis.gpkg`
   - `01_facilities.png` ... `05_proposed_site.png`
   - `summary.json`

### Written report

```sh
pip install geopandas matplotlib
python src/make_report.py
```

This writes `outputs/qgis/report.pdf` and needs Microsoft Edge or Google Chrome.

### Quick straight-line version and interactive map

```sh
pip install geopandas matplotlib shapely pyproj pandas
python src/analysis.py      # results in outputs/
python server.py            # interactive map at http://localhost:8000
```

### Re-download the raw data

```sh
pip install requests openpyxl
python src/fetch_real_data.py
```

---

## Known limitations

- **OpenStreetMap is volunteer-maintained.** Some facilities may be missing or
  tagged differently, and `amenity=school` also includes private schools and
  nurseries.
- **Facilities are counted equally.** Capacity, number of beds, number of classrooms
  and opening hours are not considered.
- **Tracts are judged by their centroid.** Large or irregular tracts are therefore
  approximated.
- **Walking follows streets only.** Slopes, crossings, stairs and traffic conditions
  are ignored.
- **Boundaries and population are from 2020**, while facilities are current OSM data.
- **The optional basemap needs internet.** All analysis layers are local.

---

## Data sources and citation

- OpenStreetMap contributors. OpenStreetMap data, available under the Open Database
  License (ODbL). https://www.openstreetmap.org
- US Census Bureau. TIGER/Line Shapefiles 2022. https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html
- NYC Department of City Planning. 2020 Census population by census tract.
  https://www.nyc.gov/content/planning/pages/planning-level/nyc-population/census-2020
- QGIS. A Free and Open Source Geographic Information System. https://qgis.org

If you use this repository, please credit the data sources above and link back to
this project.
