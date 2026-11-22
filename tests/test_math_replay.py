from fractions import Fraction as F

import pytest

from backend.causal_math import (
    Cell, cer, cumulative_endline, equity_weights, icer, normalize, projected_quantity,
    propagated_variance, quantity, retention_factor,
)
from backend.gates import DEMO
from backend.mcda import InvalidAssessment
from backend.replay import public_replay


def test_public_evidence_arithmetic_and_context():
    girls, cash, pratham = public_replay(DEMO["replays"])
    assert (girls["rounded"], girls["status"]) == (160, "MATCH")
    assert (cash["rounded"], cash["status"]) == (23, "MATCH")
    assert "spillover group mean" in cash["note"] and "Footnote 14" in cash["note"]
    assert pratham["value"]["exact"] == "14/25"
    assert pratham["status"] == "NON_COMPARATIVE"


@pytest.mark.parametrize("denominator", ["0", "-1", "Infinity"])
def test_invalid_replay_denominator(denominator):
    row = {**DEMO["replays"][1], "denominator": denominator}
    with pytest.raises(InvalidAssessment):
        public_replay([row])


def test_cumulative_endline_remains_endpoint():
    assert cumulative_endline([1461, 2895, 8940]) == 8940
    with pytest.raises(InvalidAssessment):
        normalize("8940", 500, 3, 10, temporal_kind="cumulative")
    with pytest.raises(InvalidAssessment):
        quantity([Cell("all", "y3", "8940", 500, "1", "eligible", "terminal_stock")],
                 estimand_population="eligible")


def test_flow_duration_population_and_duplicate_cells():
    cells = [Cell("a", "y1", "2", 500, "1/2", "eligible"),
             Cell("b", "y1", "-1", 200, "1/2", "eligible")]
    assert quantity(cells, estimand_population="eligible") == 400
    with pytest.raises(InvalidAssessment, match="Estimand"):
        quantity(cells, estimand_population="participant")
    with pytest.raises(InvalidAssessment, match="distinct"):
        quantity([cells[0], cells[0]], estimand_population="eligible")
    assert quantity([Cell("a", "y1", "2", 500, "1/2", "eligible", "flow", True)],
                    estimand_population="eligible") == 1000


def test_retention_and_equity():
    assert [retention_factor(r, 3) for r in ("0", "0.9", "1")] == [1, F(271,100), 3]
    assert projected_quantity(500, "6.8", "0.9", 3) == 9214
    assert projected_quantity(500, "0.052", "0.9", 3) == F("70.46")
    assert equity_weights([1,2], 1, 1, ["1/2","1/2"]) == (F(4,3), F(2,3))
    assert equity_weights([1,2], 1, 0, ["1/2","1/2"]) == (1,1)


def test_correlated_variance_and_invalid_covariance():
    assert propagated_variance([2,3], [[4,1],[1,9]]) == 109
    assert propagated_variance([1,1], [[1,1],[1,1]]) == 4
    with pytest.raises(InvalidAssessment, match="positive semidefinite"):
        propagated_variance([1,1], [[1,2],[2,1]])
    with pytest.raises(InvalidAssessment, match="symmetric"):
        propagated_variance([1,1], [[1,2],[3,1]])


@pytest.mark.parametrize("c,q,label", [(1,0,"higher cost / equal outcome"),
                                        (1,-1,"higher cost / worse outcome"),
                                        (0,1,"equal cost / better outcome"),
                                        (-1,1,"lower cost / better outcome")])
def test_cost_ratio_quadrants(c,q,label):
    assert cer(c,q) == {"quadrant":label,"ratio":None}
    assert icer(120, 100, 6, 3)["ratio"] == "20/3"
