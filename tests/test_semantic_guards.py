from pathlib import Path
from types import ModuleType
import sys

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import mcda
from backend.api import app
from backend.gates import PROFILES
from backend.schema import Claim
from backend.replay import make_bundle

client = TestClient(app)
PREFERENCES = [{"name":"w","lower":["0.6","0.2"],"upper":["0.8","0.4"]}]


@pytest.mark.parametrize("status", ["interim_hold", "confirmed_veto", "unreviewed"])
def test_noncompensatory_safeguard(status):
    held = mcda.Candidate("harm","t","identified",(999999,),harm=status)
    good = mcda.Candidate("good","t","identified",(0,))
    space = mcda.WeightSpace(("a",),(1,),(1,))
    assert mcda.compare([held,good],space)["edges"] == []


def test_gate_disabled_mutation_is_detected(monkeypatch):
    path = Path(mcda.__file__)
    module = ModuleType("mcda_mutant")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    source = path.read_text(encoding="utf-8")
    needle = "if c.harm!='cleared':"
    assert source.count(needle) == 1
    exec(compile(source.replace(needle,"if False:"),str(path),"exec"),module.__dict__)
    x = module.Candidate("harm","t","identified",(999999,),harm="confirmed_veto")
    y = module.Candidate("good","t","identified",(0,))
    assert module.compare([x,y],module.WeightSpace(("a",),(1,),(1,)))["edges"] == [["harm","good"]]


def test_same_unit_different_scope_abstains():
    result = make_bundle("compare",{"ids":["PR-HR","PR-UP"],"stakeholders":PREFERENCES})["result"]
    trace = result["gate_trace"][0]["checks"]
    assert any(r["gate"].endswith(".unit") and r["pass"] for r in trace)
    assert any(r["gate"].endswith(".comparator_id") and not r["pass"] for r in trace)
    assert result["edges"] == [] and result["status"] == "ABSTAINED"


def test_finance_and_unknowns_separate():
    assert not PROFILES["INFY-CSR"].I.outcomes
    assert "558.04" in PROFILES["INFY-CSR"].F.reported_spend
    with pytest.raises(ValidationError):
        Claim(kind="OBSERVED_LEVEL", state="UNKNOWN", metric="gain", unit="points", value="0")


def test_api_validated_routes_and_cors():
    assert client.get("/health").json()["status"] == "ok"
    assert len(client.get("/records?offset=1&limit=2").json()["items"]) == 2
    result = client.post("/compare",json={"ids":["PR-HR","PR-UP"],"stakeholders":PREFERENCES})
    assert result.status_code == 200 and result.json()["result"]["status"] == "ABSTAINED"
    poisoned = client.post("/scenario/evaluate",json={"ids":["B","C"],"stakeholders":PREFERENCES,
                                                        "hypothetical_clearance":"true"})
    assert poisoned.status_code == 422
    assert client.post("/compare",json={"ids":["B","C"],"stakeholders":PREFERENCES,"attested":True}).status_code == 422
    response = client.options("/compare",headers={"Origin":"null","Access-Control-Request-Method":"POST",
                                                  "Access-Control-Request-Headers":"Content-Type"})
    assert response.headers["access-control-allow-origin"] == "null"
    assert client.post("/compare",content=b"x"*262145).status_code == 413


def test_public_and_simulated_qualifiers_cannot_be_override():
    supplied = {"ids":["B","C"],"stakeholders":PREFERENCES,"mode":"simultaneous_bounds"}
    assert client.post("/compare",json=supplied).json()["result"]["status"] == "ABSTAINED"
    assert client.post("/scenario/evaluate",json={"ids":["PR-HR","C"],
                                                  "stakeholders":PREFERENCES}).status_code == 422
