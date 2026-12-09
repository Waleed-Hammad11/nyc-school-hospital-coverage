# School & Hospital Coverage Analysis - New York City

[![QGIS](https://img.shields.io/badge/QGIS-3.44.16-93b023?logo=qgis&logoColor=white)](https://qgis.org)
[![Python](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)](https://python.org)
[![Data](https://img.shields.io/badge/Data-OSM%20%2B%20US%20Census-1f6feb)](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html)
[![Method](https://img.shields.io/badge/Method-1.2%20km%20walking%20network-8e44ad)](#method)

> **Research question.** How well do schools and hospitals cover the population of
> New York City when "covered" means *reachable on foot along the real street
> network*, not simply inside a straight-line circle?

This QGIS study estimates walking access to schools and hospitals across New York
City's five boroughs. It uses **2,324 census tracts**, **2,403 school points**,
**88 hospital points**, and **94,739 street segments**. It maps where residents can
reach either service, identifies tracts that reach neither, and scores potential
locations for one additional facility.

**Key finding:** The walking-network model classifies **94.01%** of residents as
having access to a school and **35.03%** as having access to a hospital. An estimated
**524,401 residents** live in tracts with access to neither service. The
highest-scoring [candidate site](#proposed-site) is on Staten Island.

**[GIS Documentation — revised edition, 43 pages (PDF)](docs/qgis-project-documentation.pdf)**
explains the source datasets and feature fields, spatial operations, network
connectivity, and the straight-line control. It includes QGIS screenshots,
PyQGIS examples, and the scored comparison of all 40 candidate sites.
The [15-page research report](docs/qgis-research-report.pdf) gives a shorter overview.

---

## Table of contents

1. [At a glance](#at-a-glance)
2. [Repository structure](#repository-structure)
3. [Data](#data)
4. [Method](#method)
5. [Results](#results)
6. [Screenshots](#screenshots)
7. [Validation](#validation)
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
| Street segments | 94,739 edges selected by TIGER road class |
| Walking threshold | 1,200 m (about 15 minutes on foot) |
| Access buffer | 100 m around reachable streets |
| Unit of analysis | Census tract, classified using its geometric centroid |
| Site selection | Highest-scoring centroid among up to 40 candidate tracts |

Two facilities at the same straight-line distance can have very different walking
routes. The road graph captures those detours where they are represented in TIGER.
The straight-line comparison shows how much the distance model affects the
coverage estimates.

---

## Repository structure

```text
.
├── README.md
├── data/                       # exact input files used for the published run
├── docs/                       # complete QGIS documentation and research report
├── outputs/qgis/               # QGIS project, GeoPackage, maps, and network results
├── screenshots/
│   ├── qgis/                   # captures from the loaded QGIS project
│   └── quick_version/          # maps from the separate straight-line version
├── results/                    # summary and tract table from the quick version
├── src/
│   ├── qgis_analysis.py        # main analysis, run inside QGIS
│   ├── make_report.py          # builds a PDF from QGIS outputs
│   ├── analysis.py             # quick straight-line analysis
│   ├── fetch_real_data.py      # optional data re-download
│   └── osm.py                  # Overpass API helper
├── server.py                  # local server for the straight-line version
└── web/index.html              # interactive Leaflet map
```

Clone or download the full repository, then open
[`outputs/qgis/coverage_analysis.qgz`](outputs/qgis/coverage_analysis.qgz) in QGIS.
Keep the directory structure intact so QGIS can find the accompanying GeoPackage
and the street network in `data/`. The project includes five editable print layouts.

---

## Data

| File | Content | Source |
|---|---|---|
| [`schools.csv`](data/schools.csv) | 3,391 source records; 2,403 points after cleaning | OpenStreetMap, `amenity=school` |
| [`hospitals.csv`](data/hospitals.csv) | 116 source records; 88 points after cleaning | OpenStreetMap, `amenity=hospital` |
| [`tracts.geojson`](data/tracts.geojson) | 2,324 tract polygons with `tract_id` and `pop` | 2022 U.S. Census cartographic boundaries, joined to NYC's 2020 Census population by tract GEOID |
| [`roads.gpkg`](data/roads.gpkg) | 94,739 street segments across the five boroughs | 2022 TIGER/Line Edges, filtered by road class; primary highways and ramps are excluded |

The published inputs are a fixed snapshot. The analysis reads local files; the
optional OpenStreetMap basemap starts hidden and requires an internet connection.

---

## Method

The main script is [`src/qgis_analysis.py`](src/qgis_analysis.py). The published
analysis was run in QGIS 3.44.16 LTR.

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

- **Cost:** 1,200 m of route distance in UTM 18N, measured with no ellipsoid
  (about 15 minutes at 4.8 km/h).
- **Direction:** both directions, because pedestrians can walk either way.
- **Topology tolerance:** 1 m when building the street graph.

Facility points are snapped to the network for routing. The reachable portions of
the streets are buffered by **100 m** and the overlapping buffers are dissolved by
facility type. That buffer is a spatial allowance when matching a tract centroid to
the network. The routing cutoff itself is still 1,200 m. For the published run, six
school batches were computed in parallel and their areas combined; the 88 hospitals
were processed as one batch.

### 4. Compare with population

Each tract is classified by its centroid:

| School reachable | Hospital reachable | Status |
|---|---|---|
| yes | yes | `both` |
| yes | no | `school` |
| no | yes | `hospital` |
| no | no | `under` |

Each classified tract contributes its entire population to its category. The
coverage percentages are population-weighted:

```text
coverage % = sum(pop where covered) / sum(pop) * 100
```

The school and hospital totals overlap when a tract has access to both. The
**either service** figure counts each qualifying tract once. The **underserved**
figure counts only tracts with neither service.

### 5. Find gaps and propose a site

Rank underserved tracts with a positive population and take the centroids of the
40 most populous as candidates. Apply the same network and buffer settings to each
candidate and sum the population of underserved tracts whose centroids fall in its
service area. The candidate with the highest score is the proposed site. The score
estimates the number of residents who could gain access to one service under the
model; the analysis does not choose a facility type or assess a parcel.

### 6. Present the results

The script saves the analysis layers to a GeoPackage and writes a styled QGIS
project, a machine-readable summary and five layout maps. The project can be
opened to inspect the actual geometries and each tract's classification fields.

### Straight-line control

In the QGIS control, 1,200 m circles around the same **cleaned** facility points
are compared with the same tract centroids. This holds the input points and
population constant. The separate Python quick version uses its own input
handling and is included for interactive exploration.

---

## Results

Citywide rates use all **8,804,190** residents as the denominator. The comparison
uses the same cleaned inputs in both QGIS distance models.

| Measure | Street network | QGIS straight-line control |
|---|---:|---:|
| Population with school access | **94.01%** | 99.89% |
| Population with hospital access | **35.03%** | 45.48% |
| Population with access to either service | **94.04%** | 99.89% |
| Underserved tracts (neither service) | **189** | 20 |
| Residents in underserved tracts | **524,401** | 9,627 |

In the network model, **34.99%** of residents are classified as having access to
both services, and **5.96%** as having access to neither. The straight-line control
estimates school coverage **5.88 percentage points** higher and hospital coverage
**10.45 points** higher. The 189 tracts counted as underserved have access to
neither service. Many more lack hospital access while still having school access.

![Bar chart comparing network and straight-line population coverage for schools, hospitals, and either service](outputs/qgis/chart_coverage.png)

### Coverage by borough

| Borough | School access | Hospital access | Underserved tracts | Underserved residents |
|---|---:|---:|---:|---:|
| Bronx | 96.34% | 43.14% | 29 | 53,888 |
| Brooklyn | 99.04% | 32.51% | 29 | 23,298 |
| Manhattan | 82.74% | 54.93% | 52 | 292,374 |
| Queens | 96.40% | 24.40% | 55 | 86,482 |
| Staten Island | 86.21% | 8.36% | 24 | 68,359 |

Staten Island has the lowest modeled hospital access. Manhattan has the largest
population classified as underserved under the **neither-service** rule. In
Manhattan, 51 of the 52 tracts in that category have a centroid more than 101 m
from the nearest retained street, which highlights the sensitivity to the 100 m
buffer and to where the centroids fall.

### Proposed site

The highest-scoring candidate was in **Staten Island**, census tract
**`36085015100`**, at **40.619525° N, 74.127597° W**. Its service area covers the
centroids of two previously underserved tracts: `36085015100` (5,449 residents)
and `36085019700` (1,958). That is **7,407 residents**, about **1.41%** of the
city's population classified as underserved. This is the best result among the 40
candidates tested, and the coordinates mark a tract centroid for further review.

[Read the results summary PDF](outputs/qgis/report.pdf) ·
[Download the results JSON](outputs/qgis/summary.json) ·
[View the network tract table](outputs/qgis/coverage_by_tract.csv) ·
[Open the GeoPackage](outputs/qgis/coverage_analysis.gpkg)

---

## Screenshots

### QGIS canvas captures

**Citywide coverage in QGIS.** The Layers panel shows the four tract categories.

![QGIS desktop showing the NYC tract coverage map and layer legend](screenshots/qgis/01_coverage_in_qgis.png)

**Staten Island detail.** The green star marks the proposed site, the green polygon
shows its modeled service area, and orange marks underserved tracts.

![QGIS canvas detail of the proposed Staten Island site and its service area](screenshots/qgis/02_proposed_site_detail.png)

### Exported layout maps

**Walking access by census tract.** Purple shows access to both services, blue
shows school access only, red shows hospital access only, and orange shows neither.

![QGIS layout showing the four walking-access categories across New York City](outputs/qgis/03_coverage.png)

| Facilities | Walking service areas |
|---|---|
| ![School and hospital locations across New York City](outputs/qgis/01_facilities.png) | ![School and hospital service areas along the street network](outputs/qgis/02_access_areas.png) |

| Underserved tracts | Proposed facility |
|---|---|
| ![Census tracts with walking access to neither service](outputs/qgis/04_underserved.png) | ![Citywide map of the proposed Staten Island facility and its service area](outputs/qgis/05_proposed_site.png) |

### Quick straight-line version

<details>
<summary>View the separate straight-line maps</summary>

This Python version uses its own input handling and reports **99.89%** school
coverage and **45.47%** hospital coverage. See its
[summary](results/quick_summary.json) and [tract table](results/coverage_by_tract.csv).

| Facilities | School coverage |
|---|---|
| ![Schools and hospitals](screenshots/quick_version/01_facilities.png) | ![School coverage](screenshots/quick_version/02_school_coverage.png) |

| Hospital coverage | Underserved tracts |
|---|---|
| ![Hospital coverage](screenshots/quick_version/03_hospital_coverage.png) | ![Underserved areas](screenshots/quick_version/04_underserved.png) |

| Proposed site | Coverage summary |
|---|---|
| ![Proposed site](screenshots/quick_version/05_proposed_site.png) | ![Coverage chart](screenshots/quick_version/chart_coverage.png) |

</details>

---

## Validation

The `tracts_coverage` layer has one row per tract. Use `school_cov`, `hosp_cov`,
`any_cov`, `both_cov`, and `underserved` as binary indicators and sum `pop` for
each indicator. Divide by the total population and round to two decimal places
to check the reported coverage rates. The underserved count and population should
also match the rows where `status = 'under'`.

For this publication, the headline figures were recomputed from all 2,324 tract
records. Each coverage flag was also checked by testing the tract centroid against
the saved QGIS access polygons. The two tracts contributing to the proposed site's
score were identified with the same spatial check. The results differ from the
earlier approximate project benchmarks; the tables here report the measured
QGIS run and can be checked against the published files.

---

## How to reproduce

### QGIS analysis (main result)

1. Install [QGIS](https://qgis.org/) (tested with **3.44.16 LTR**) and use a
   separate copy of this repository for a fresh run. The script replaces its
   generated QGIS outputs.
2. Start a blank QGIS project and open **Plugins → Python Console**.
3. Run the following, using the absolute path to your copy:

   ```python
   import runpy
   from qgis.core import QgsProject

   QgsProject.instance().setEllipsoid("NONE")
   runpy.run_path(r"C:\path\to\nyc-school-hospital-coverage\src\qgis_analysis.py")
   ```

4. Watch the Python Console for progress. The script processes the same six school
   groups sequentially. Graph searches and buffer dissolves can take a long time.
5. Find the `.qgz`, `.gpkg`, `summary.json`, and five PNG layouts in `outputs/qgis/`.

### Written report

```sh
python -m pip install matplotlib
python src/make_report.py
```

If Microsoft Edge or Google Chrome is available, this writes
`outputs/qgis/report.pdf`. It also writes a standalone `report.html`.

### Quick straight-line version and interactive map

```sh
python -m pip install geopandas matplotlib
python src/analysis.py      # results in outputs/
python server.py            # interactive map at http://localhost:8000
```

### Refresh the input data

Only run this in a separate working copy if you want a fresh OpenStreetMap
download. New facility records can change the results.

```sh
python -m pip install geopandas requests openpyxl
python src/fetch_real_data.py
```

---

## Known limitations

- **Facility data:** OpenStreetMap tags can miss or misclassify facilities. The
  model does not use school enrollment rules, hospital capacity or opening hours.
- **Population geography:** One centroid stands in for every resident in a tract.
  It can fall outside an irregular tract or be far from where people live.
  Across the city, at least 145 underserved tracts (404,954 residents) have
  centroids more than 100 m from the nearest retained input street.
- **Network quality:** TIGER road classes are a proxy for walking access; the
  model does not validate entrances, crossings, private access, slope or traffic.
  The facility-to-street snap is separate from the modeled route distance.
  Facilities outside the city boundary are excluded, even near the city limits.
- **Different source dates:** The study combines 2020 population, 2022 tract
  boundaries and streets, and the archived OpenStreetMap facility points.
- **Site feasibility:** The selected centroid is a planning candidate. Land use,
  availability, construction cost and local demand were not assessed.

---

## Data sources and citation

- © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
  The OpenStreetMap facility data are available under the Open Database License (ODbL).
- U.S. Census Bureau: [Cartographic Boundary Files](https://www.census.gov/geographies/mapping-files/time-series/geo/cartographic-boundary.html)
  and [TIGER/Line Shapefiles](https://www.census.gov/geographies/mapping-files/time-series/geo/tiger-line-file.html), 2022.
- NYC Department of City Planning: [2020 Census population](https://www.nyc.gov/content/planning/pages/planning-level/nyc-population/census-2020).
- [QGIS](https://qgis.org/): [Service area (from layer)](https://docs.qgis.org/3.44/en/docs/user_manual/processing_algs/qgis/networkanalysis.html#service-area-from-layer).

If you use this repository, please credit the data sources above and link back to
this project.
