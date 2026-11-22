"""Pure quantity and uncertainty calculations; these do not identify effects."""
from dataclasses import dataclass
from fractions import Fraction
from .mcda import InvalidAssessment, additional_quantity, internal, rational

@dataclass(frozen=True)
class Cell:
    group: str
    period: str
    effect: str
    population: int
    years: str
    denominator: str
    unit_kind: str = "annual_state"
    whole_period: bool = False

def population_size(n):
    n = internal(n)
    if n < 0 or n.denominator != 1:
        raise InvalidAssessment("Expected a nonnegative integer population")
    return n

def quantity(cells, *, estimand_population):
    if estimand_population not in {"participant", "eligible"}:
        raise InvalidAssessment("Choose an eligible or participant denominator")
    seen = set()
    total = Fraction(0)
    for cell in cells:
        key = (cell.group, cell.period)
        if not all(key) or key in seen:
            raise InvalidAssessment("Group and period cells must be distinct and nonempty")
        seen.add(key)
        total += additional_quantity(
            cell.effect, cell.population, cell.years, unit_kind=cell.unit_kind,
            estimand_population=estimand_population, multiplier_population=cell.denominator,
            already_period_count=cell.whole_period,
        )
    if not seen:
        raise InvalidAssessment("Missing population-period cells")
    return internal(total)

def retention_factor(retention, periods):
    r = rational(retention)
    if not 0 <= r <= 1 or type(periods) is not int or not 1 <= periods <= 100:
        raise InvalidAssessment("Require retention in [0,1] and 1–100 periods")
    if r == 1:
        return Fraction(periods)
    return internal((1 - r**periods) / (1 - r))

def projected_quantity(n, effect, retention, periods):
    return internal(population_size(n) * rational(effect) * retention_factor(retention, periods))

def normalize(q, n, horizon, increment, *, temporal_kind="annual_state"):
    if temporal_kind not in {"annual_state", "flow"}:
        raise InvalidAssessment("Cumulative and endpoint quantities cannot be flow-normalized")
    h, b = rational(horizon), rational(increment)
    n = population_size(n)
    if min(n, h, b) <= 0:
        raise InvalidAssessment("Normalization denominators must be positive")
    return internal(internal(q) / (n * h * b))

def cumulative_endline(values):
    if not values:
        raise InvalidAssessment("Missing cumulative observations")
    return tuple(map(rational, values))[-1]

def equity_weights(welfare, reference, eta, shares):
    """Integer eta yields exact normative weights on a fixed ratio scale."""
    x, pi = tuple(map(rational, welfare)), tuple(map(rational, shares))
    xref = rational(reference)
    if (not x or len(x) != len(pi) or min(*x, xref) <= 0
            or min(pi) < 0 or sum(pi) != 1 or type(eta) is not int or not 0 <= eta <= 10):
        raise InvalidAssessment("Invalid ratio-scale reference, shares or integer eta")
    r = tuple((xref / xg)**eta for xg in x)
    mean = sum(p * w for p, w in zip(pi, r))
    return tuple(internal(w / mean) for w in r)

def propagated_variance(coefficients, covariance):
    a = tuple(map(rational, coefficients))
    rows = [list(map(rational, row)) for row in covariance]
    n = len(a)
    if not 1 <= n <= 40 or n != len(rows) or any(len(row) != n for row in rows):
        raise InvalidAssessment("Covariance dimension mismatch")
    if any(rows[i][j] != rows[j][i] for i in range(n) for j in range(i)):
        raise InvalidAssessment("Covariance must be symmetric")
    reduced = [row.copy() for row in rows]
    for k in range(n):
        pivot = reduced[k][k]
        if pivot < 0 or (pivot == 0 and any(reduced[k][j] for j in range(k + 1, n))):
            raise InvalidAssessment("Covariance must be positive semidefinite")
        if pivot:
            for i in range(k + 1, n):
                for j in range(k + 1, n):
                    reduced[i][j] -= reduced[i][k] * reduced[k][j] / pivot
    return internal(sum(a[i] * rows[i][j] * a[j] for i in range(n) for j in range(n)))

def cost_ratio(delta_cost, delta_quantity):
    c, q = internal(delta_cost), internal(delta_quantity)
    cost = "higher cost" if c > 0 else "lower cost" if c < 0 else "equal cost"
    outcome = "better outcome" if q > 0 else "worse outcome" if q < 0 else "equal outcome"
    return {"quadrant": f"{cost} / {outcome}", "ratio": str(internal(c / q)) if c > 0 and q > 0 else None}

def icer(cost_p, cost_q, quantity_p, quantity_q):
    return cost_ratio(rational(cost_p) - rational(cost_q), rational(quantity_p) - rational(quantity_q))

cer = cost_ratio
