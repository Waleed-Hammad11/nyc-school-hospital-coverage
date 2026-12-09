"""
Builds the PDF report from the QGIS results.

Run AFTER src/qgis_analysis.py (in a normal terminal, not inside QGIS):
    python src/make_report.py

Reads  outputs/qgis/summary.json and outputs/qgis/*.png
Writes outputs/qgis/report.html and outputs/qgis/report.pdf
(the PDF is made with Microsoft Edge or Google Chrome in headless mode; if neither
is found, open report.html in a browser and print it to PDF).
"""
import base64
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent.parent / "outputs" / "qgis"
MAPS = [("01_facilities.png", "Figure 2. Schools and hospitals in the study area."),
        ("02_access_areas.png", "Figure 3. Walking access areas around schools (blue) and hospitals (red), measured along the streets."),
        ("03_coverage.png", "Figure 4. Census tracts coloured by the services they can reach."),
        ("04_underserved.png", "Figure 5. Underserved tracts: no school and no hospital within walking reach."),
        ("05_proposed_site.png", "Figure 6. Proposed location of one new facility (star) and the area it would serve.")]
BROWSERS = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]


def b64(path):
    return base64.b64encode(path.read_bytes()).decode()


def main():
    sj = OUT / "summary.json"
    if not sj.exists():
        sys.exit("outputs/qgis/summary.json not found: run src/qgis_analysis.py inside QGIS first.")
    S = json.loads(sj.read_text(encoding="utf-8"))
    L = S["straight_line_check"]
    C = S["cleaning"]
    pop = S["total_population"]

    # ---- chart: street network vs straight-line circles
    fig, ax = plt.subplots(figsize=(8, 4.2))
    labels = ["Schools", "Hospitals", "Any service"]
    net = [S["coverage_pct_schools"], S["coverage_pct_hospitals"], S["coverage_pct_any"]]
    lin = [L["coverage_pct_schools"], L["coverage_pct_hospitals"], L["coverage_pct_any"]]
    x = range(len(labels))
    b1 = ax.bar([i - 0.2 for i in x], net, 0.4, label="Along the streets (this study)", color="#2e86c1")
    b2 = ax.bar([i + 0.2 for i in x], lin, 0.4, label="Straight-line circles (simplification)", color="#b8c7d9")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, f"{b.get_height():.2f}%", ha="center", fontsize=9)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 112)
    ax.set_ylabel("% of population covered")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=2, fontsize=8, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    chart = OUT / "chart_coverage.png"
    fig.savefig(chart, dpi=150, bbox_inches="tight")
    plt.close(fig)

    def fig_html(name, cap):
        p = OUT / name
        if not p.exists():
            return ""
        return f'<figure><img src="data:image/png;base64,{b64(p)}"><figcaption>{html.escape(cap)}</figcaption></figure>'

    lat, lon = S.get("proposed_site_lat_lon", (None, None))
    if lat is not None:
        site = (f"<p>The best single location is in census tract <b>{S['proposed_site_tract']}</b> "
                f"(latitude {lat}, longitude {lon}). The model estimates that a facility there would serve "
                f"<b>{S['proposed_site_new_covered_pop']:,}</b> residents of tracts currently classified "
                f"as underserved (Figure 6).</p>")
    else:
        site = "<p>Every tract can reach at least one service, so no new location is proposed.</p>"
    under_pct = S["underserved_population"] / pop * 100 if pop else 0

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>School and Hospital Coverage Analysis, New York City</title><style>
@page {{ size: A4; margin: 18mm 16mm; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.55; color: #1f2933; }}
h1 {{ font-size: 22pt; color: #1f4e79; margin: 0 0 2mm; }} .sub {{ color: #5f6b7a; margin-bottom: 8mm; }}
h2 {{ font-size: 14pt; color: #1f4e79; border-bottom: 2px solid #dbe8f4; padding-bottom: 1mm; margin-top: 8mm; break-after: avoid; }}
table {{ border-collapse: collapse; width: 100%; margin: 3mm 0; font-size: 9.5pt; break-inside: avoid; }}
th {{ background: #1f4e79; color: #fff; text-align: left; padding: 2mm 3mm; }} td {{ border: 1px solid #d5dde7; padding: 2mm 3mm; }}
tr:nth-child(even) td {{ background: #f5f8fb; }} figure {{ margin: 4mm 0; text-align: center; break-inside: avoid; }}
figure img {{ max-width: 100%; max-height: 135mm; border: 1px solid #d5dde7; }} figcaption {{ font-size: 9pt; color: #5f6b7a; }}
.key {{ background: #eaf3fc; border-left: 4px solid #2e86c1; padding: 3mm 4mm; margin: 4mm 0; }}
</style></head><body>
<h1>School and Hospital Coverage Analysis</h1>
<div class="sub">New York City &middot; spatial analysis in QGIS</div>

<h2>1. Problem and objectives</h2>
<p>A city can have many schools and hospitals and still serve its residents unevenly: some people live far from
them. This study measures how well schools and hospitals cover the population of New York City. It maps the
facilities, measures which areas can reach each service on foot, estimates the served and unserved population,
identifies the underserved areas and proposes a location for one new facility.</p>

<h2>2. Study area and data</h2>
<p>The study area is New York City (five boroughs, {S['tracts']:,} census tracts, {pop:,} residents). It was chosen
because complete official data are available.</p>
<table><tr><th>Data</th><th>Source</th><th>Records used</th></tr>
<tr><td>Schools</td><td>OpenStreetMap (amenity=school)</td><td>{C['schools_after']:,} (of {C['schools_before']:,} downloaded)</td></tr>
<tr><td>Hospitals</td><td>OpenStreetMap (amenity=hospital)</td><td>{C['hospitals_after']:,} (of {C['hospitals_before']:,} downloaded)</td></tr>
<tr><td>Boundaries</td><td>US Census Bureau, TIGER/Line cartographic tracts 2022</td><td>{C['tracts']:,} tracts</td></tr>
<tr><td>Population</td><td>2020 Census, NYC Department of City Planning</td><td>{pop:,} residents</td></tr>
<tr><td>Roads</td><td>US Census Bureau, TIGER/Line edges 2022, filtered by road class</td><td>{C['road_segments']:,} street segments</td></tr></table>
<p>The population total equals the official 2020 census figure for New York City.</p>

<h2>3. Method</h2>
<ol>
<li><b>Collect</b> facility locations, boundaries, roads and population (table above).</li>
<li><b>Prepare in QGIS:</b> all layers were reprojected to UTM 18N (metres), geometries were fixed, empty and
duplicate features removed, and facilities outside the city were discarded (they have no street data).</li>
<li><b>Access analysis:</b> around every facility, QGIS's <i>Service area (from layer)</i> algorithm finds all streets
reachable within <b>{S['walk_radius_m']} m of walking</b> (about 15 minutes); the reachable streets are widened by
{S['access_buffer_m']} m to form the access area.</li>
<li><b>Population analysis:</b> a census tract counts as covered when its centroid lies inside an access area.
Coverage % is the population of covered tracts divided by the city population.</li>
<li><b>Gaps:</b> underserved tracts are those reached by neither a school nor a hospital.</li>
<li><b>New location:</b> the centroids of the largest underserved tracts are tried as candidate sites; the one
whose street-based access area contains the most underserved residents is proposed.</li>
<li><b>Presentation:</b> maps and this report.</li></ol>

<h2>4. Results</h2>
<table><tr><th>Indicator</th><th>Value</th></tr>
<tr><td>Schools: population covered</td><td>{S['coverage_pct_schools']}%</td></tr>
<tr><td>Hospitals: population covered</td><td>{S['coverage_pct_hospitals']}%</td></tr>
<tr><td>Any service (school or hospital)</td><td>{S['coverage_pct_any']}%</td></tr>
<tr><td>Both services</td><td>{S['coverage_pct_both']}%</td></tr>
<tr><td>Underserved tracts</td><td>{S['underserved_tracts']:,} of {S['tracts']:,}</td></tr>
<tr><td>Underserved population</td><td>{S['underserved_population']:,} ({under_pct:.1f}% of residents)</td></tr></table>
<div class="key">An estimated <b>{S['coverage_pct_hospitals']}%</b> of residents live in tracts classified as having
walking access to a hospital, compared with <b>{S['coverage_pct_schools']}%</b> for a school.</div>
{fig_html(*MAPS[0])}{fig_html(*MAPS[1])}{fig_html(*MAPS[2])}{fig_html(*MAPS[3])}

<h2>5. Proposed location for a new facility</h2>
{site}
{fig_html(*MAPS[4])}

<h2>6. Why the street network matters</h2>
<p>The same analysis with straight-line circles of {S['walk_radius_m']} m gives
{L['coverage_pct_hospitals']}% hospital coverage and {L['underserved_tracts']} underserved tracts, against
{S['coverage_pct_hospitals']}% and {S['underserved_tracts']} along the streets. Circles ignore rivers, highways and
the real street layout, so they overstate coverage.</p>
<figure><img src="data:image/png;base64,{b64(chart)}"><figcaption>Figure 1. Coverage with and without the street network.</figcaption></figure>

<h2>7. Limitations</h2>
<ul>
<li>OpenStreetMap is volunteer-maintained: some facilities may be missing or tagged differently.</li>
<li>Facilities are counted equally; capacity (beds, students) is not considered.</li>
<li>A tract is judged by its centroid; large tracts are approximated.</li>
<li>Walking distance is measured along the streets without considering slopes, crossings or barriers other than
the street layout; highways and ramps are excluded from the network.</li>
<li>The analysis combines 2022 boundaries and streets, 2020 population, and an archived OpenStreetMap facility snapshot.</li>
<li>One new facility is proposed; land price and availability are not considered.</li></ul>

<h2>8. Conclusion</h2>
<p>Under the street-network model, {S['underserved_population']:,} people live in the
{S['underserved_tracts']:,} tracts classified as having walking access to neither service.
The highest-scoring site could improve access for about {S.get('proposed_site_new_covered_pop', 0):,} of them.</p>
<p>Facility data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a> (ODbL).</p>
</body></html>"""

    html_path = OUT / "report.html"
    html_path.write_text(doc, encoding="utf-8")
    browser = next((b for b in BROWSERS if Path(b).exists()), None) or shutil.which("chrome") or shutil.which("msedge")
    if not browser:
        print(f"Saved {html_path}. No Edge/Chrome found: open it in a browser and print to PDF.")
        return
    pdf = OUT / "report.pdf"
    pdf.unlink(missing_ok=True)
    with TemporaryDirectory(prefix="coverage-report-", ignore_cleanup_errors=True) as profile:
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={pdf}", html_path.as_uri()],
                       check=False, timeout=180)
    print(f"Saved {pdf}" if pdf.exists() else f"PDF failed; open {html_path} and print to PDF.")


if __name__ == "__main__":
    main()
