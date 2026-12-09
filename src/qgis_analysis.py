"""
School & Hospital Coverage Analysis in QGIS (PyQGIS)
====================================================
Run it INSIDE QGIS:
    Plugins > Python Console > "Show Editor" > "Open Script..." > this file > Run
The school service areas can take a long time; progress is printed in the console.

Steps (they follow the project brief):
  1. Load      schools, hospitals, tracts (with population) and the road network
  2. Clean     reproject, fix/remove bad geometries, drop duplicates, keep the study area only
  3. Access    walking access area around every facility ON THE STREET NETWORK
  4. Compare   access areas vs. population per census tract
  5. Gaps      underserved tracts + best location for ONE new facility
  6. Present   GeoPackage, QGIS project (.qgz), 5 maps (PNG), summary.json

Outputs go to outputs/qgis/ . Afterwards run `python src/make_report.py` for the PDF report.
"""
import json
import time
from pathlib import Path

import processing
from qgis.core import (
    QgsBasicNumericFormat, QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
    QgsFeature, QgsField, QgsGeometry, QgsLayoutExporter, QgsLayoutItemLabel,
    QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutItemScaleBar, QgsLayoutPoint,
    QgsLegendStyle, QgsMarkerSymbol, QgsPointXY, QgsPrintLayout, QgsProject,
    QgsRasterLayer, QgsReferencedRectangle, QgsRendererCategory, QgsSingleSymbolRenderer,
    QgsSymbol, QgsUnitTypes, QgsVectorLayer, QgsWkbTypes,
)
from qgis.PyQt.QtCore import QRectF, QVariant
from qgis.PyQt.QtGui import QColor, QFont

# ---- settings ------------------------------------------------------------------------
CRS_METRIC = "EPSG:32618"   # UTM 18N (New York). Everything is analysed in metres.
WALK_RADIUS_M = 1200        # ~15 minutes on foot: distance ALONG THE STREETS
ACCESS_BUFFER_M = 100       # a tract counts as reachable if its centroid is within 100 m of a reachable street
N_CANDIDATES = 40           # new-facility candidates: centroids of the N biggest underserved tracts
SCHOOL_BATCHES = 6          # same interleaved groups as the published run
POP_FIELD = "pop"
try:                        # when run from a file
    ROOT = Path(__file__).resolve().parent.parent
except NameError:           # when pasted in the QGIS console: set the project folder here
    ROOT = Path(r"C:\Users\UP_2_Store\Desktop\project")
# ----------------------------------------------------------------------------------------

DATA = ROOT / "data"
if not (DATA / "schools.csv").exists():
    raise RuntimeError(
        "Project folder not found: " + str(ROOT) + ". Edit the line  ROOT = Path(r'...')  near the top "
        "of this script and put the folder that contains data/ and src/.")
OUT = ROOT / "outputs" / "qgis"
OUT.mkdir(parents=True, exist_ok=True)
CRS = QgsCoordinateReferenceSystem(CRS_METRIC)
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.0f}s] {msg}")


def run(alg, **params):
    """Run a QGIS processing algorithm; returns the OUTPUT layer (or the result dict)."""
    res = processing.run(alg, params)
    return res["OUTPUT"] if "OUTPUT" in res else res


def need(layer, what):
    if not layer.isValid():
        raise RuntimeError(f"could not load {what}")
    return layer


# =========================================================================== 1. LOAD
log("1. loading data")
csv_url = lambda f: f"{(DATA / f).as_uri()}?delimiter=,&xField=lon&yField=lat&crs=EPSG:4326"
schools_raw = need(QgsVectorLayer(csv_url("schools.csv"), "schools_raw", "delimitedtext"), "schools.csv")
hospitals_raw = need(QgsVectorLayer(csv_url("hospitals.csv"), "hospitals_raw", "delimitedtext"), "hospitals.csv")
tracts_raw = need(QgsVectorLayer(str(DATA / "tracts.geojson"), "tracts_raw", "ogr"), "tracts.geojson")
roads_raw = need(QgsVectorLayer(f"{DATA / 'roads.gpkg'}|layername=roads", "roads_raw", "ogr"), "roads.gpkg")
loaded = {"schools": schools_raw.featureCount(), "hospitals": hospitals_raw.featureCount(),
          "tracts": tracts_raw.featureCount(), "road_segments": roads_raw.featureCount()}
log(f"   loaded {loaded}")

# =========================================================================== 2. CLEAN
log("2. cleaning data")


def reproject(layer):
    return run("native:reprojectlayer", INPUT=layer, TARGET_CRS=CRS, OUTPUT="memory:")


def clean_polys(layer):
    fixed = run("native:fixgeometries", INPUT=layer, OUTPUT="memory:")
    return run("native:removenullgeometries", INPUT=fixed, REMOVE_EMPTY=True, OUTPUT="memory:")


tracts = clean_polys(reproject(tracts_raw))
roads = clean_polys(reproject(roads_raw))
city = run("native:dissolve", INPUT=tracts, OUTPUT="memory:")          # study-area boundary


def clean_points(layer):
    """reproject, drop empty and duplicate points, keep only points inside the study area"""
    p = run("native:removenullgeometries", INPUT=reproject(layer), REMOVE_EMPTY=True, OUTPUT="memory:")
    p = run("native:deleteduplicategeometries", INPUT=p, OUTPUT="memory:")
    # PREDICATE 0 = intersects (a point intersects the city only if it lies inside it)
    return run("native:extractbylocation", INPUT=p, PREDICATE=[0], INTERSECT=city, OUTPUT="memory:")


schools = clean_points(schools_raw)
hospitals = clean_points(hospitals_raw)
cleaning = {"schools_before": schools_raw.featureCount(), "schools_after": schools.featureCount(),
            "hospitals_before": hospitals_raw.featureCount(), "hospitals_after": hospitals.featureCount(),
            "tracts": tracts.featureCount(), "road_segments": roads.featureCount()}
log(f"   after cleaning: {cleaning}")


# =========================================================================== 3. ACCESS AREAS
def mem_points(feats, name="pts"):
    lyr = QgsVectorLayer(f"Point?crs={CRS_METRIC}", name, "memory")
    lyr.dataProvider().addFeatures(feats)
    return lyr


def to_multi(geom):
    if not geom.isMultipart():
        geom.convertToMultiType()
    return geom


def network_area(start_points):
    """Union of everything reachable within WALK_RADIUS_M along the streets from the
    given start points (QGIS 'Service area (from layer)'), widened by ACCESS_BUFFER_M."""
    lines = processing.run("native:serviceareafromlayer", {
        "INPUT": roads,
        "STRATEGY": 0,                      # 0 = shortest path (distance)
        "DEFAULT_DIRECTION": 2,             # 2 = both directions (walking)
        "DEFAULT_SPEED": 5,
        "TOLERANCE": 1,                     # metres: joins street ends that nearly touch
        "START_POINTS": start_points,
        "TRAVEL_COST": WALK_RADIUS_M,       # same value under both names: the parameter
        "TRAVEL_COST2": WALK_RADIUS_M,      # was renamed between QGIS versions
        "INCLUDE_BOUNDS": False,
        "OUTPUT_LINES": "memory:",
    })["OUTPUT_LINES"]
    if lines.featureCount() == 0:
        return None
    buf = run("native:buffer", INPUT=lines, DISTANCE=ACCESS_BUFFER_M, SEGMENTS=4, END_CAP_STYLE=0,
              JOIN_STYLE=0, MITER_LIMIT=2, DISSOLVE=True, OUTPUT="memory:")
    return QgsGeometry.unaryUnion([f.geometry() for f in buf.getFeatures()])


def access_area(points, label, batches=1):
    feats = list(points.getFeatures())
    batches = min(batches, len(feats))
    pieces = []
    for index in range(batches):
        g = network_area(mem_points(feats[index::batches], label))
        if g is not None:
            pieces.append(g)
        log(f"   {label}: batch {index + 1}/{batches} done")
    return to_multi(QgsGeometry.unaryUnion(pieces))


def mem_poly_layer(name, geom, **attrs):
    lyr = QgsVectorLayer(f"MultiPolygon?crs={CRS_METRIC}", name, "memory")
    pr = lyr.dataProvider()
    pr.addAttributes([QgsField(k, QVariant.String) for k in attrs])
    lyr.updateFields()
    f = QgsFeature(lyr.fields())
    f.setGeometry(geom)
    f.setAttributes([str(v) for v in attrs.values()])
    pr.addFeatures([f])
    return lyr


log("3. access areas on the street network (the slow step)")
school_area = access_area(schools, "schools", SCHOOL_BATCHES)
hosp_area = access_area(hospitals, "hospitals")

# sanity check: the same analysis with straight-line circles
circle = lambda pts: QgsGeometry.unaryUnion(
    [f.geometry() for f in run("native:buffer", INPUT=pts, DISTANCE=WALK_RADIUS_M, SEGMENTS=24, END_CAP_STYLE=0,
                               JOIN_STYLE=0, MITER_LIMIT=2, DISSOLVE=True, OUTPUT="memory:").getFeatures()])
school_circle, hosp_circle = circle(schools), circle(hospitals)


# =========================================================================== 4. POPULATION vs ACCESS
log("4. comparing access areas with population")


def engine(geom):
    e = QgsGeometry.createGeometryEngine(geom.constGet())
    e.prepareGeometry()
    return e


e_s, e_h, e_sc, e_hc = engine(school_area), engine(hosp_area), engine(school_circle), engine(hosp_circle)
STATUS = {(1, 1): "both", (1, 0): "school", (0, 1): "hospital", (0, 0): "under"}

cov = QgsVectorLayer(f"MultiPolygon?crs={CRS_METRIC}", "tracts_coverage", "memory")
pr = cov.dataProvider()
extra = [("school_cov", QVariant.Int), ("hosp_cov", QVariant.Int), ("any_cov", QVariant.Int),
         ("both_cov", QVariant.Int), ("underserved", QVariant.Int), ("status", QVariant.String)]
pr.addAttributes(tracts.fields().toList() + [QgsField(n, t) for n, t in extra])
cov.updateFields()

rows, new_feats = [], []
for f in tracts.getFeatures():
    cg = f.geometry().centroid()          # keep a reference: constGet() points inside it
    c = cg.constGet()
    s, h = int(e_s.contains(c)), int(e_h.contains(c))
    sl, hl = int(e_sc.contains(c)), int(e_hc.contains(c))
    nf = QgsFeature(cov.fields())
    nf.setGeometry(to_multi(f.geometry()))
    nf.setAttributes(f.attributes() + [s, h, s | h, s & h, int(not (s | h)), STATUS[(s, h)]])
    new_feats.append(nf)
    rows.append({"id": f["tract_id"], "pop": float(f[POP_FIELD] or 0), "s": s, "h": h, "sl": sl, "hl": hl,
                 "pt": QgsPointXY(c.x(), c.y()), "g": cg})
pr.addFeatures(new_feats)

total = sum(r["pop"] for r in rows)
pct = lambda key: round(sum(r["pop"] for r in rows if key(r)) / total * 100, 2) if total else 0.0
under = [r for r in rows if not (r["s"] or r["h"])]
under_line = [r for r in rows if not (r["sl"] or r["hl"])]
summary = {
    "method": f"walking distance along streets <= {WALK_RADIUS_M} m (+{ACCESS_BUFFER_M} m)",
    "walk_radius_m": WALK_RADIUS_M, "access_buffer_m": ACCESS_BUFFER_M,
    "total_population": int(total), "tracts": len(rows),
    "schools": cleaning["schools_after"], "hospitals": cleaning["hospitals_after"],
    "coverage_pct_schools": pct(lambda r: r["s"]), "coverage_pct_hospitals": pct(lambda r: r["h"]),
    "coverage_pct_any": pct(lambda r: r["s"] or r["h"]), "coverage_pct_both": pct(lambda r: r["s"] and r["h"]),
    "underserved_tracts": len(under), "underserved_population": int(sum(r["pop"] for r in under)),
    "straight_line_check": {
        "coverage_pct_schools": pct(lambda r: r["sl"]), "coverage_pct_hospitals": pct(lambda r: r["hl"]),
        "coverage_pct_any": pct(lambda r: r["sl"] or r["hl"]),
        "underserved_tracts": len(under_line), "underserved_population": int(sum(r["pop"] for r in under_line)),
    },
    "cleaning": cleaning, "loaded": loaded,
}
log(f"   network: schools {summary['coverage_pct_schools']}%  hospitals {summary['coverage_pct_hospitals']}%  "
    f"any {summary['coverage_pct_any']}%  underserved tracts {len(under)}")
log(f"   circles check: {summary['straight_line_check']}")

# =========================================================================== 5. GAPS + NEW LOCATION
log("5. looking for the best location of a new facility")
candidates = sorted([r for r in under if r["pop"] > 0], key=lambda r: -r["pop"])[:N_CANDIDATES]
best = None
for k, cand in enumerate(candidates, 1):
    pt = QgsFeature()
    pt.setGeometry(QgsGeometry.fromPointXY(cand["pt"]))
    g = network_area(mem_points([pt], "candidate"))
    if g is None:
        continue
    e = engine(g)
    score = int(sum(r["pop"] for r in under if e.contains(r["g"].constGet())))
    if best is None or score > best["score"]:
        best = {"score": score, "tract": cand["id"], "pt": cand["pt"], "area": g}
    log(f"   candidate {k}/{len(candidates)}: new people covered {score:,}")

proposed_layer = QgsVectorLayer(f"Point?crs={CRS_METRIC}", "proposed_site", "memory")
proposed_area_layer = None
if best:
    ll = QgsCoordinateTransform(CRS, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()).transform(best["pt"])
    summary["proposed_site_tract"] = best["tract"]
    summary["proposed_site_new_covered_pop"] = best["score"]
    summary["proposed_site_lat_lon"] = [round(ll.y(), 6), round(ll.x(), 6)]
    pp = proposed_layer.dataProvider()
    pp.addAttributes([QgsField("tract_id", QVariant.String), QgsField("new_covered_pop", QVariant.Int)])
    proposed_layer.updateFields()
    pf = QgsFeature(proposed_layer.fields())
    pf.setGeometry(QgsGeometry.fromPointXY(best["pt"]))
    pf.setAttributes([best["tract"], best["score"]])
    pp.addFeatures([pf])
    proposed_area_layer = mem_poly_layer("proposed_access", to_multi(best["area"]), service="new facility")
    log(f"   best site: tract {best['tract']} at {summary['proposed_site_lat_lon']} -> +{best['score']:,} people")
else:
    summary["proposed_site_new_covered_pop"] = 0
    log("   no underserved tracts: no new site needed")

# =========================================================================== 6. SAVE + PRESENT
log("6. saving the GeoPackage")
schools.setName("schools")
hospitals.setName("hospitals")
city.setName("city_boundary")
access_s = mem_poly_layer("access_schools", school_area, service="schools")
access_h = mem_poly_layer("access_hospitals", hosp_area, service="hospitals")
layers_to_save = [schools, hospitals, cov, access_s, access_h, city, proposed_layer]
if proposed_area_layer is not None:
    layers_to_save.append(proposed_area_layer)
gpkg = OUT / "coverage_analysis.gpkg"
run("native:package", LAYERS=layers_to_save, OUTPUT=str(gpkg), OVERWRITE=True, SAVE_STYLES=False)
(OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")


def from_gpkg(layer_name, title):
    return need(QgsVectorLayer(f"{gpkg}|layername={layer_name}", title, "ogr"), layer_name)


# ---- styles --------------------------------------------------------------------------
def fill(color, alpha=255, outline="#999999", width=0.1):
    sym = QgsSymbol.defaultSymbol(QgsWkbTypes.PolygonGeometry)
    c = QColor(color)
    c.setAlpha(alpha)
    sym.setColor(c)
    sym.symbolLayer(0).setStrokeColor(QColor(outline))
    sym.symbolLayer(0).setStrokeWidth(width)
    return sym


def dots(color, size):
    return QgsMarkerSymbol.createSimple({"name": "circle", "color": color, "size": str(size), "outline_color": "#333333",
                                         "outline_width": "0.1"})


def single(layer, symbol):
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    return layer


def categorized(layer, colors):
    cats = [QgsRendererCategory(v, fill(c), lbl) for v, (c, lbl) in colors.items()]
    layer.setRenderer(QgsCategorizedSymbolRenderer("status", cats))
    return layer


project = QgsProject.instance()
project.clear()
project.setCrs(CRS)
project.setTitle("School & Hospital Coverage (NYC)")

L = {}
L["base"] = single(from_gpkg("tracts_coverage", "Census tracts"), fill("#f1f1f1"))
L["cov"] = categorized(from_gpkg("tracts_coverage", "Coverage status (street network)"), {
    "both": ("#8e44ad", "Covered by both"), "school": ("#2e86c1", "Schools only"),
    "hospital": ("#e74c3c", "Hospitals only"), "under": ("#f39c12", "Not covered")})
L["gaps"] = categorized(from_gpkg("tracts_coverage", "Underserved tracts"), {
    "under": ("#e67e22", "Neither service")})
L["acc_s"] = single(from_gpkg("access_schools", "Access area: schools"), fill("#2e86c1", 110, "#1f4e79", 0.2))
L["acc_h"] = single(from_gpkg("access_hospitals", "Access area: hospitals"), fill("#e74c3c", 110, "#7b241c", 0.2))
L["schools"] = single(from_gpkg("schools", "Schools"), dots("#2e86c1", 1.2))
L["hospitals"] = single(from_gpkg("hospitals", "Hospitals"), dots("#e74c3c", 2.2))
L["prop_area"] = single(from_gpkg("proposed_access", "Access area of the new facility"), fill("#27ae60", 90, "#1e8449", 0.3)) \
    if best else None
L["prop"] = None
if best:
    star = QgsMarkerSymbol.createSimple({"name": "star", "color": "#27ae60", "size": "6", "outline_color": "#145a32"})
    L["prop"] = single(from_gpkg("proposed_site", "Proposed new facility"), star)
L["roads"] = single(QgsVectorLayer(f"{DATA / 'roads.gpkg'}|layername=roads", "Walkable streets", "ogr"),
                    QgsSymbol.defaultSymbol(QgsWkbTypes.LineGeometry))
L["roads"].renderer().symbol().setColor(QColor("#9aa5b1"))
L["roads"].renderer().symbol().setWidth(0.1)
osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
                     "OpenStreetMap (basemap, needs internet)", "wms")

order = [L["prop"], L["prop_area"], L["hospitals"], L["schools"], L["acc_h"], L["acc_s"], L["roads"],
         L["gaps"], L["cov"], L["base"], osm]
for lyr in reversed(order):                  # each added layer goes on top, so add bottom-first
    if lyr is not None:
        project.addMapLayer(lyr)
root = project.layerTreeRoot()
for key in ("base", "gaps", "acc_s", "acc_h", "roads"):                 # start hidden, maps switch them on
    root.findLayer(L[key].id()).setItemVisibilityChecked(False)
root.findLayer(osm.id()).setItemVisibilityChecked(False)

# ---- maps ----------------------------------------------------------------------------
extent = L["base"].extent()
extent.scale(1.04)
project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(extent, CRS))


def export_map(filename, title, layers, legend_layers):
    layout = QgsPrintLayout(project)
    layout.initializeDefaults()                                          # A4 landscape
    layout.setName(title)
    m = QgsLayoutItemMap(layout)
    m.attemptSetSceneRect(QRectF(8, 22, 200, 175))
    m.setFrameEnabled(True)
    m.setCrs(CRS)
    m.setLayers([layer for layer in layers if layer is not None])
    m.setKeepLayerSet(True)
    m.zoomToExtent(extent)
    layout.addLayoutItem(m)

    heading = QgsLayoutItemLabel(layout)
    heading.setText(title)
    heading.setFont(QFont("Arial", 18, QFont.Bold))
    heading.adjustSizeToText()
    heading.attemptMove(QgsLayoutPoint(8, 7))
    layout.addLayoutItem(heading)

    lg = QgsLayoutItemLegend(layout)
    lg.setLinkedMap(m)
    lg.setTitle("Map key")
    lg.setAutoUpdateModel(False)
    for style in (QgsLegendStyle.Group, QgsLegendStyle.Subgroup, QgsLegendStyle.SymbolLabel):
        lg.setStyleFont(style, QFont("Arial", 10))
    lg.model().rootGroup().clear()
    for lyr in legend_layers:
        if lyr is not None:
            lg.model().rootGroup().addLayer(lyr)
    lg.attemptMove(QgsLayoutPoint(212, 22))
    layout.addLayoutItem(lg)

    scale = QgsLayoutItemScaleBar(layout)
    scale.setStyle("Single Box")
    scale.setLinkedMap(m)
    scale.setUnits(QgsUnitTypes.DistanceKilometers)
    scale.setUnitsPerSegment(2)
    scale.setNumberOfSegments(2)
    scale.setNumberOfSegmentsLeft(0)
    scale.setUnitLabel("km")
    scale_labels = QgsBasicNumericFormat()
    scale_labels.setNumberDecimalPlaces(0)
    scale_labels.setShowTrailingZeros(False)
    scale.setNumericFormat(scale_labels)
    scale.attemptMove(QgsLayoutPoint(212, 180))
    layout.addLayoutItem(scale)

    sources = QgsLayoutItemLabel(layout)
    sources.setText("New York City  |  OpenStreetMap contributors (ODbL)  |  NYC Planning / 2020 Census  |  "
                    "2022 U.S. Census boundaries and TIGER/Line")
    sources.setFont(QFont("Arial", 8))
    sources.adjustSizeToText()
    sources.attemptMove(QgsLayoutPoint(8, 199))
    layout.addLayoutItem(sources)

    settings = QgsLayoutExporter.ImageExportSettings()
    settings.dpi = 150
    settings.exportMetadata = False
    if QgsLayoutExporter(layout).exportToImage(str(OUT / filename), settings) != QgsLayoutExporter.Success:
        raise RuntimeError(f"Could not export {filename}")
    project.layoutManager().addLayout(layout)
    log(f"   map saved: {filename}")


log("6. exporting the maps")
export_map("01_facilities.png", "Schools and hospitals", [L["schools"], L["hospitals"], L["base"]],
           [L["schools"], L["hospitals"]])
export_map("02_access_areas.png", f"Access areas: {WALK_RADIUS_M} m along the streets",
           [L["hospitals"], L["schools"], L["acc_h"], L["acc_s"], L["base"]],
           [L["acc_s"], L["acc_h"], L["schools"], L["hospitals"]])
export_map("03_coverage.png", "Walking access by census tract", [L["cov"]], [L["cov"]])
export_map("04_underserved.png", "Tracts without walking access to either service", [L["gaps"], L["base"]],
           [L["gaps"]])
export_map("05_proposed_site.png", "Proposed location for a new facility",
           [L["prop"], L["prop_area"], L["gaps"], L["base"]],
           [L["prop"], L["prop_area"], L["gaps"]])

qgz = OUT / "coverage_analysis.qgz"
if not project.write(str(qgz)):
    raise RuntimeError(f"Could not save {qgz}")
log(f"DONE. Project: {qgz}")
log("Next, in a normal terminal:  python src/make_report.py")
print(json.dumps(summary, indent=2, ensure_ascii=False))
