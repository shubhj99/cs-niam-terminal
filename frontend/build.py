"""Build offline single-page HTML files and the deterministic demo sample."""
from pathlib import Path
import base64
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.gates import DEMO, PROFILES
from backend.replay import make_bundle

SRC = ROOT / "frontend" / "src"
DIST = ROOT / "frontend" / "dist"

def digest(raw):
    return "'sha256-" + base64.b64encode(hashlib.sha256(raw.encode()).digest()).decode() + "'"

def main():
    DIST.mkdir(exist_ok=True)
    catalog = json.dumps({"profiles": [p.model_dump(mode="json") for p in PROFILES.values()], "demo": DEMO}, ensure_ascii=False)
    style = (SRC / "styles.css").read_text(encoding="utf-8")
    for name, source in (("index", "terminal"), ("scenario-lab", "app")):
        html = (SRC / (name + ".html")).read_text(encoding="utf-8")
        scripts = [(SRC / item).read_text(encoding="utf-8") for item in ("terminal-data.js", "interface.js", source + ".js")]
        script = "'use strict';\nconst CATALOG = " + catalog + ";\n" + "\n".join(scripts)
        script = re.sub(r"</script", r"<\\/script", script, flags=re.IGNORECASE)
        csp = (f"default-src 'none'; script-src {digest(script)}; style-src {digest(style)}; "
               "connect-src 'self' http://127.0.0.1:8000; base-uri 'none'; object-src 'none'; form-action 'none'")
        html = html.replace("<!-- POLICY -->", f'<meta http-equiv="Content-Security-Policy" content="{csp}">')
        html = html.replace("/* STYLE */", style).replace("/* SCRIPT */", script)
        (DIST / (name + ".html")).write_text(html, encoding="utf-8", newline="\n")
    parameters = {"ids": ["B", "C"], "margin": "0", "mode": "point_estimates", "retention": "0.9",
                  "hypothetical_clearance": True, "stakeholders": [
                      {"name": "Reading priority", "lower": ["0.6", "0.2"], "upper": ["0.8", "0.4"], "inequalities": []}]}
    sample = ROOT / "demo-package" / "sample-exports" / "clean_room_replay_sample.json"
    sample.parent.mkdir(parents=True, exist_ok=True)
    sample.write_text(json.dumps(make_bundle("scenario", parameters), ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8", newline="\n")
    print("Built two offline HTML files and the clean-room replay sample.")

if __name__ == "__main__":
    main()
