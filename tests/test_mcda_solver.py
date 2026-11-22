from fractions import Fraction as F

import pytest

from backend.mcda import Candidate, InvalidAssessment, WeightSpace, compare
from backend.replay import make_bundle


def scenario(lo, hi, clear=True, margin="0"):
    return {"ids":["B","C"], "margin":margin, "mode":"point_estimates", "retention":"0.9",
            "hypothetical_clearance":clear, "stakeholders":[{"name":"test","lower":[lo,str(1-F(hi))],
                                                             "upper":[hi,str(1-F(lo))],"inequalities":[]}]}


def test_fictional_crossing_and_exact_scores():
    result = make_bundle("scenario",scenario("0.2","0.8"))["result"]
    assert result["retention_factor"]["exact"] == "271/100"
    assert result["crossings"][0]["reading_weight"]["exact"] == "5/11"
    expected = [[0.6142666666666667,0.4697333333333333],[0.8310666666666667,0.2890666666666667]]
    for actual, wanted in zip(result["outcomes"].values(), expected):
        assert all(abs(float(F(score["exact"])) - v) < 1e-12 for score,v in zip(actual["normalized"],wanted))
    assert result["stakeholders"][0]["pairs"][0]["relation"] == "incomparable"
    narrow = make_bundle("scenario",scenario("0.6","0.8"))["result"]
    assert narrow["edges"] == [["C","B"]]
    locked = make_bundle("scenario",scenario("0.6","0.8",False))["result"]
    assert locked["edges"] == [] and locked["safeguards"]["C"] == "HOLD"


def test_equality_at_margin_is_incomparable():
    w = WeightSpace(("one",),(1,),(1,))
    a, b = Candidate("a","t","identified",(1,)), Candidate("b","t","identified",(0,))
    assert compare([a,b],w,margin=1)["pairs"][0]["relation"] == "incomparable"
    assert compare([a,b],w,margin="0.999")["edges"] == [["a","b"]]


def test_empty_and_degenerate_weight_spaces():
    with pytest.raises(InvalidAssessment,match="Empty feasible"):
        WeightSpace(("a","b"),("0.6","0.6"),(1,1)).vertices()
    assert WeightSpace(("a","b","c"),("1/3",0,0),(1,1,1),
        (((1,0,0),"1/3"),((0,1,0),"1/3"),((0,0,1),"1/3"))).vertices() == ((F(1,3),)*3,)


def test_exact_computed_fractions_survive_input_limits():
    space = WeightSpace(("a","b"),("0.5","0.5"),("0.5","0.5"))
    x = Candidate("x","t","identified",(F(1,2**300),F(1,3**180)))
    y = Candidate("y","t","identified",(0,0))
    result = compare([x,y],space)
    assert result["edges"] == [["x","y"]]
    assert F(result["pairs"][0]["p_worst_case_advantage"]) == (F(1,2**300)+F(1,3**180))/2


@pytest.mark.parametrize("false_attestation", ["false", 1, {}, False, None])
def test_simultaneous_requires_exact_true(false_attestation):
    space = WeightSpace(("a",),(1,),(1,))
    x = Candidate("x","t","identified",(2,),lower_scores=("1.8",),upper_scores=("2.2",))
    y = Candidate("y","t","identified",(1,),lower_scores=("0.9",),upper_scores=("1.1",))
    with pytest.raises(InvalidAssessment,match="simultaneous"):
        compare([x,y],space,mode="simultaneous_bounds",simultaneous_bounds_attested=false_attestation)
    assert compare([x,y],space,mode="simultaneous_bounds",
                   simultaneous_bounds_attested=True)["edges"] == [["x","y"]]


def test_stakeholder_consensus_preserves_disagreement():
    p = scenario("0.6","0.8")
    p["stakeholders"].append({"name":"Attendance priority","lower":["0.1","0.7"],"upper":["0.3","0.9"]})
    out = make_bundle("scenario",p)["result"]
    assert out["edges"] == []
    assert [s["edges"] for s in out["stakeholders"]] == [[["C","B"]],[["B","C"]]]
