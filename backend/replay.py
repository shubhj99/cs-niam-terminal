"""Deterministic evidence, comparison and scenario replay bundles."""
from decimal import Decimal, localcontext
from itertools import combinations
import json

from .causal_math import cumulative_endline, normalize, projected_quantity, retention_factor
from .gates import DEMO, PROFILES, trace
from .mcda import Candidate, InvalidAssessment, WeightSpace, compare, rational
from .schema import CompareInput, Profile, ScenarioInput

VERSION = "cs-niam-replay-1"
OUTCOMES = tuple(item["id"] for item in DEMO["outcomes"])
HARM = {"CLEARED": "cleared", "HOLD": "interim_hold", "VETO": "confirmed_veto",
        "UNREVIEWED": "unreviewed", "SEVERE_HARM_UNRESOLVED": "interim_hold"}

def number(value):
    """Exact value plus a rounded 12-place presentation value."""
    with localcontext() as ctx:
        ctx.prec = 100
        decimal = Decimal(value.numerator) / Decimal(value.denominator)
        return {"exact": str(value), "decimal": format(decimal, ".12f")}

def public_replay(rows):
    results = []
    for row in rows:
        entry = {"id": row["id"], "kind": row["kind"], "note": row["note"]}
        if row["kind"] == "context":
            left, right = map(rational, (row["left"], row["right"]))
            entry.update(formula=f"|{row['left']} − {row['right']}|", value=number(abs(left - right)),
                         status="NON_COMPARATIVE", unit="SD")
        else:
            raw = row["series"][-1] if row["kind"] == "target" and row["series"] else row.get("effect")
            result = cumulative_endline(row["series"]) if row["kind"] == "target" else rational(raw)
            denominator = rational(row["denominator"])
            if denominator <= 0:
                raise InvalidAssessment("Replay denominator must be positive")
            result = 100 * result / denominator
            rounded = (1 if result >= 0 else -1) * int(abs(result) + rational("1/2"))
            entry.update(formula=f"{raw} ÷ {row['denominator']} × 100", value=number(result),
                         rounded=rounded, expected=row["expected"], unit="%",
                         status="MATCH" if rounded == row["expected"] else "MISMATCH")
        results.append(entry)
    return results

def weights(request):
    if len({s.name for s in request.stakeholders}) != len(request.stakeholders):
        raise InvalidAssessment("Duplicate stakeholder name")
    if rational(request.margin) < 0:
        raise InvalidAssessment("Negative preference margin")
    return [(s.name, WeightSpace(OUTCOMES, s.lower, s.upper,
                tuple((i.coefficients, i.rhs) for i in s.inequalities))) for s in request.stakeholders]

def consensus(candidates, spaces, margin):
    """An edge survives only if every stakeholder polytope certifies it."""
    certificates = []
    edge_sets = []
    for name, space in spaces:
        result = compare(candidates, space, margin)
        edge_sets.append({tuple(edge) for edge in result["edges"]})
        certificates.append({
            "name": name, "vertices": result["vertices"],
            "pairs": [{"p": p["p"], "q": p["q"], "relation": p["relation"],
                       **p["point_certificate"]} for p in result["pairs"]],
            "edges": result["edges"],
        })
    edges = sorted(set.intersection(*edge_sets))
    incoming = {q for _, q in edges}
    return {"edges": [list(edge) for edge in edges], "stakeholders": certificates,
            "undominated": [c.id for c in candidates if c.harm == "cleared" and c.id not in incoming]}

def decision(request, profiles, demo, *, retention=None, clearance=False):
    selections = {item["id"]: item for item in demo["programmes"]}
    if len(set(request.ids)) != len(request.ids):
        raise InvalidAssessment("Select distinct records")
    by_id = {p.id: p for p in profiles}
    statuses = {p.id: p.D.safeguard for p in profiles}
    if clearance:
        if retention is None or not set(request.ids) <= selections.keys():
            raise InvalidAssessment("Hypothetical clearance belongs to synthetic scenarios")
        if "C" in statuses:
            statuses["C"] = "CLEARED"
    spaces = weights(request)
    factor = retention_factor(retention, demo["periods"]) if retention is not None else None
    contract = demo["contract"] if set(request.ids) <= selections.keys() else None
    traces = [trace(by_id[p], by_id[q], statuses, request.mode, contract)
              for p, q in combinations(request.ids, 2)]
    rows = {}
    candidates = []
    readings = {}
    if contract:
        assumed_retention = retention if retention is not None else "0.9"
        factor = retention_factor(assumed_retention, demo["periods"])
        for identity in request.ids:
            fixture = selections[identity]
            n = fixture["population"]
            quantities = [projected_quantity(n, x, assumed_retention, demo["periods"]) for x in fixture["effects"]]
            scores = tuple(normalize(q, n, demo["periods"], o["increment"])
                           for q, o in zip(quantities, demo["outcomes"]))
            readings[identity] = scores
            rows[identity] = {"population": n, "eligible": fixture["eligible"], "denominator": demo["denominator"],
                              "initial_effects": fixture["effects"], "quantities": list(map(number, quantities)),
                              "normalized": list(map(number, scores))}
            if request.mode == "point_estimates" and all(
                row["pass"] for pairing in traces if identity in (pairing["p"], pairing["q"])
                for row in pairing["checks"] if row["gate"] != "safeguard"
            ):
                candidates.append(Candidate(identity, contract, "scenario", scores, HARM[statuses[identity]]))
    ordering = consensus(candidates, spaces, request.margin)
    crossings = []
    for p, q in combinations((c.id for c in candidates if c.harm == "cleared"), 2):
        a = readings[p][0] - readings[q][0]
        b = readings[p][1] - readings[q][1]
        if a != b and 0 <= -b / (a - b) <= 1:
            crossings.append({"p": p, "q": q, "reading_weight": number(-b / (a - b))})
    return {"status": "EVALUATED" if any(t["eligible"] for t in traces) else "ABSTAINED",
            "scope": contract, "mode": request.mode, "gate_trace": traces, "safeguards": statuses,
            "retention_factor": number(factor) if factor is not None else None,
            "outcomes": rows, "crossings": crossings, **ordering}

def snapshot(kind, parameters):
    if kind == "validation":
        if parameters != {}:
            raise InvalidAssessment("Validation takes no parameters")
        ids = list(dict.fromkeys(pid for row in DEMO["replays"] for pid in row["source_users"]))
    else:
        model = ScenarioInput if kind == "scenario" else CompareInput
        ids = model.model_validate(parameters).ids
    if any(pid not in PROFILES for pid in ids):
        raise InvalidAssessment("Unknown record ID")
    return {"profiles": [PROFILES[pid].model_dump(mode="json") for pid in ids], "demo": DEMO}

def calculate(kind, parameters, data):
    if kind == "validation":
        return public_replay(data["demo"]["replays"])
    profiles = [Profile.model_validate(item) for item in data["profiles"]]
    if kind == "scenario":
        request = ScenarioInput.model_validate(parameters)
        if any(p.D.release != "SYNTHETIC_DEMO" for p in profiles):
            raise InvalidAssessment("Scenario evaluation requires synthetic records")
        return decision(request, profiles, data["demo"], retention=request.retention,
                        clearance=request.hypothetical_clearance)
    return decision(CompareInput.model_validate(parameters), profiles, data["demo"])

def make_bundle(kind, parameters):
    if kind not in {"validation", "scenario", "compare"}:
        raise InvalidAssessment("Unknown replay kind")
    data = snapshot(kind, parameters)
    return {"version": VERSION, "kind": kind, "parameters": parameters, "snapshot": data,
            "result": calculate(kind, parameters, data)}

def verify_replay(bundle):
    if not isinstance(bundle, dict) or set(bundle) != {"version", "kind", "parameters", "snapshot", "result"}:
        raise InvalidAssessment("Malformed replay envelope")
    if bundle["version"] != VERSION or bundle["kind"] not in ("validation", "compare", "scenario"):
        raise InvalidAssessment("Unsupported replay version or kind")
    data = snapshot(bundle["kind"], bundle["parameters"])
    def canonical(value):
        try:
            return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
        except (ValueError, TypeError, RecursionError) as exc:
            raise InvalidAssessment("Replay must contain finite JSON values") from exc
    if canonical(data) != canonical(bundle["snapshot"]):
        return {"verified": False, "reason": "SNAPSHOT_MISMATCH"}
    result = calculate(bundle["kind"], bundle["parameters"], bundle["snapshot"])
    matches = canonical(result) == canonical(bundle["result"])
    return {"verified": matches, "reason": "EXACT_PARITY" if matches else "RESULT_MISMATCH"}
