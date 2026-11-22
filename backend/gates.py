"""Server-controlled public registry and fail-closed pair gates."""
from itertools import combinations
import json
from pathlib import Path
from .schema import Profile, Scope

DATA = Path(__file__).resolve().parent
DEMO = json.loads((DATA / "demo-data.json").read_text(encoding="utf-8"))
PUBLIC = json.loads((DATA / "public-records.json").read_text(encoding="utf-8"))
SCOPE_FIELDS = tuple(Scope.model_fields)
UNKNOWN = "Unknown in this release"

def public_profile(row):
    kind = row["kind"]
    scope = None
    denominator = None
    uncertainty = UNKNOWN
    time_basis = "Study or reporting period shown above"
    if kind == "Trial estimate":
        scope = {"construct_id": row["metric"], "unit": row["unit"], "polarity": "higher",
                 "comparator_id": "trial-specific-" + row["id"],
                 "target_population": row["geography"] + " study cohort",
                 "horizon": row["period"], "estimand_type": "UNSPECIFIED"}
        if row["id"] == "EG-RJ":
            time_basis = "Final cumulative endline; earlier endlines cannot be summed"
        if row["id"] == "GD-KE":
            time_basis = "Monthly expenditure at approximately nine-month endline"
            uncertainty = "Published standard error 5.85; no simultaneous bound certificate"
    if kind == "Reported spend":
        outcomes = []
    else:
        outcomes = [{"kind": "IDENTIFIED_ESTIMATE" if scope else "REPORTED_REACH_SPEND",
                     "state": "OBSERVED", "metric": row["metric"], "value": row["value"],
                     "unit": row["unit"], "denominator": denominator, "scope": scope}]
    if row["id"] == "EG-RJ":
        outcomes.append({"kind": "TARGET_ATTAINMENT", "state": "OBSERVED",
                         "metric": "Published learning target attainment", "value": "160", "unit": "%"})
    return Profile.model_validate({
        "id": row["id"], "organisation": row["org"], "sector": row["sector"],
        "I": {"programme": row["programme"], "geography": row["geography"], "period": row["period"],
              "reach": f'{row["value"]} {row["unit"]}' if kind == "Reported output" else UNKNOWN,
              "outcomes": outcomes, "distribution": UNKNOWN, "time_basis": time_basis,
              "harms": "No safeguard release review recorded"},
        "E": {"source": row["source"], "locator": row["locator"], "url": row["url"],
              "design": row["design"], "missingness": "Only selected published fields captured",
              "limitations": row["limit"], "uncertainty": uncertainty, "source_version": row["period"]},
        "G": {"controls": UNKNOWN, "compliance": UNKNOWN},
        "F": {"reported_spend": row.get("finance", UNKNOWN), "unrestricted_liquidity": UNKNOWN,
              "incremental_economic_cost": UNKNOWN},
        "D": {"safeguard": "UNREVIEWED", "release": "PUBLIC_EVIDENCE",
              "abstention": "No approved comparison contract for this public record."},
    })

def demo_profile(row):
    return Profile.model_validate({
        "id": row["id"], "organisation": row["name"], "sector": "Education",
        "I": {"programme": "Fictional school portfolio", "geography": "Synthetic shared trial setting",
              "period": "Three annual intervals", "reach": f'{row["population"]:,} simulated participants',
              "outcomes": [{"kind": "CONTRIBUTION_SCENARIO", "state": "PROJECTED", "metric": outcome["label"],
                            "value": effect, "unit": outcome["unit"], "denominator": DEMO["denominator"],
                            "scope": {"construct_id": outcome["id"], "unit": outcome["unit"], "polarity": "higher",
                                      "comparator_id": "synthetic-status-quo", "target_population": "synthetic education cohort",
                                      "horizon": "3 years", "estimand_type": "SCENARIO"}}
                           for outcome, effect in zip(DEMO["outcomes"], row["effects"])],
              "distribution": "No subgroup adjustments in this fixture", "time_basis": "Initial assumed annual gain; later intervals projected",
              "harms": "Fictional interim safeguard hold" if row["status"] == "HOLD" else "Fictional clearance assumption"},
        "E": {"source": "CS-NIAM synthetic portfolio", "locator": "backend/demo-data.json", "url": None,
              "design": "Illustrative values for a shared outcome contract", "missingness": "No participant data",
              "limitations": "Synthetic figures and clearance involve no real organisations",
              "uncertainty": "No simultaneous score-bound certificate", "source_version": "synthetic-education-v1"},
        "G": {"controls": "Not evaluated in scenario", "compliance": "Not applicable"},
        "F": {"reported_spend": "Not entered", "unrestricted_liquidity": "Not entered",
              "incremental_economic_cost": "Not entered"},
        "D": {"safeguard": row["status"], "release": "SYNTHETIC_DEMO", "abstention": None},
    })

PROFILES = {profile.id: profile for profile in (
    *(public_profile(row) for row in PUBLIC), *(demo_profile(row) for row in DEMO["programmes"]),
)}

def trace(a, b, statuses, mode, contract):
    left = {c.scope.construct_id: c.scope for c in a.I.outcomes if c.scope}
    right = {c.scope.construct_id: c.scope for c in b.I.outcomes if c.scope}
    rows = [{"gate": "release", "p": a.D.release, "q": b.D.release, "pass": a.D.release == b.D.release}]
    for key in sorted(left.keys() | right.keys()):
        for field in SCOPE_FIELDS:
            p, q = getattr(left.get(key), field, None), getattr(right.get(key), field, None)
            rows.append({"gate": f"{key}.{field}", "p": p, "q": q,
                         "pass": p is not None and p != "UNSPECIFIED" and p == q})
    rows.append({"gate": "compatible contract", "p": contract, "q": contract, "pass": contract is not None})
    rows.append({"gate": "safeguard", "p": statuses[a.id], "q": statuses[b.id], "pass": statuses[a.id] == statuses[b.id] == "CLEARED"})
    rows.append({"gate": "uncertainty certificate", "p": mode, "q": mode, "pass": mode == "point_estimates"})
    return {"p": a.id, "q": b.id, "eligible": all(row["pass"] for row in rows), "checks": rows}
