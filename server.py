"""Local server: serves the web UI and runs src/analysis.py on request.

Run:   python server.py        then open http://localhost:8000
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
import analysis  # the real project code  # noqa: E402

PORT = 8000
CRS = analysis.CRS_METRIC


def points_gdf(rows):
    df = pd.DataFrame(rows)
    if df.empty or not {"lat", "lon"} <= set(df.columns):
        raise ValueError("points need lat and lon columns")
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df = df.dropna(subset=["lat", "lon"])
    if "name" not in df.columns:
        df["name"] = ""
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["lon"], df["lat"]),
                         crs="EPSG:4326")
    return g.to_crs(CRS)


def run(payload):
    radius = float(payload.get("radius_m", analysis.WALK_RADIUS_M))
    schools = points_gdf(payload["schools"])
    hospitals = points_gdf(payload["hospitals"])
    tracts = gpd.GeoDataFrame.from_features(
        payload["tracts"]["features"], crs="EPSG:4326").to_crs(CRS)
    if analysis.POP_FIELD not in tracts.columns:
        raise ValueError("tracts file needs a 'pop' property")
    tracts[analysis.POP_FIELD] = pd.to_numeric(
        tracts[analysis.POP_FIELD], errors="coerce").fillna(0)

    tr, summary, proposed, _, _ = analysis.compute(schools, hospitals, tracts, radius)
    out = tr.drop(columns="centroid").to_crs("EPSG:4326")
    result = {"summary": summary, "tracts": json.loads(out.to_json())}
    if proposed is not None:
        p = proposed.to_crs("EPSG:4326").iloc[0]
        result["proposed"] = {"lat": p.y, "lon": p.x,
                              "new_covered_pop": summary["proposed_site_new_covered_pop"]}
    return result


def project_data():
    d = ROOT / "data"
    return {
        "schools": pd.read_csv(d / "schools.csv").to_dict("records"),
        "hospitals": pd.read_csv(d / "hospitals.csv").to_dict("records"),
        "tracts": json.loads((d / "tracts.geojson").read_text(encoding="utf-8")),
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, (ROOT / "web" / "index.html").read_bytes(), "text/html")
        elif self.path == "/api/data":
            self._send(200, project_data())
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/analyze":
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            self._send(200, run(json.loads(self.rfile.read(n))))
        except Exception as e:  # report any problem to the UI
            self._send(400, {"error": str(e)})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Open http://localhost:{PORT}   (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
