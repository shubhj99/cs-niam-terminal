import copy
import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from backend.api import app
from backend.replay import make_bundle, verify_replay

ROOT = Path(__file__).resolve().parents[1]

def test_round_trip_sample_and_tampering():
    sample = ROOT / "demo-package" / "sample-exports" / "clean_room_replay_sample.json"
    original = json.loads(sample.read_text(encoding="utf-8"))
    assert verify_replay(original) == {"verified":True,"reason":"EXACT_PARITY"}
    changed = copy.deepcopy(original)
    changed["result"]["edges"] = []
    assert verify_replay(changed)["reason"] == "RESULT_MISMATCH"
    changed["snapshot"]["profiles"][1]["D"]["safeguard"] = "CLEARED"
    assert verify_replay(changed)["reason"] == "SNAPSHOT_MISMATCH"

def test_validation_bundle_and_api():
    bundle = make_bundle("validation",{})
    client = TestClient(app)
    assert client.get("/replay/validation").json() == bundle
    assert client.post("/replay/verify",json=bundle).json()["verified"] is True
    assert client.post("/replay/verify",json={"version":"bad"}).status_code == 422

@pytest.mark.skipif(not shutil.which("node"), reason="Node is required for generated JS parity")
@pytest.mark.parametrize("kind,page_name", [("validation","index"),("compare","index"),("scenario","scenario-lab")])
def test_generated_offline_browser_math_parity(kind,page_name):
    html = (ROOT / "frontend" / "dist" / (page_name + ".html")).read_text(encoding="utf-8")
    assert "<script src=" not in html
    raw = re.search(r"<script>(.*?)</script>",html,re.S).group(1)
    # Use the inline data/math from the generated file, excluding DOM boot code.
    core = raw.split("const $ = id =>",1)[0]
    preset = json.loads((ROOT / "demo-package/sample-exports/clean_room_replay_sample.json").read_text(encoding="utf-8"))
    parameters = preset["parameters"] if kind == "scenario" else {} if kind == "validation" else {
        "ids":["PR-HR","PR-UP"],"stakeholders":[{"name":"w","lower":["0.6","0.2"],"upper":["0.8","0.4"]}],
        "mode":"point_estimates","margin":"0"}
    expression = "console.log(JSON.stringify(localBundle(" + json.dumps(kind) + "," + json.dumps(parameters) + ")));"
    run = subprocess.run(["node","-"],input=core + "\n" + expression,capture_output=True,check=True,
                         text=True,encoding="utf-8",timeout=20)
    assert verify_replay(json.loads(run.stdout))["verified"] is True
