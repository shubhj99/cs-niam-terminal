"""Immutable profile and API contracts. Numeric decisions use exact strings."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

Number = Annotated[StrictStr, Field(max_length=120)] | StrictInt
Short = Annotated[StrictStr, Field(min_length=1, max_length=120)]
State = Literal["OBSERVED", "PROJECTED", "UNKNOWN", "WITHHELD", "ZERO", "NOT_APPLICABLE"]
ClaimType = Literal["IDENTIFIED_ESTIMATE", "OBSERVED_LEVEL", "TARGET_ATTAINMENT", "REPORTED_REACH_SPEND", "CONTRIBUTION_SCENARIO"]
Disposition = Literal["CLEARED", "HOLD", "VETO", "UNREVIEWED", "SEVERE_HARM_UNRESOLVED"]
Denominator = Literal["participant", "eligible"]
Mode = Literal["point_estimates", "simultaneous_bounds"]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

class Scope(StrictModel):
    construct_id: Short
    unit: Short
    polarity: Literal["higher", "lower"]
    comparator_id: Short
    target_population: Short
    horizon: Short
    estimand_type: Literal["ITT", "ATT", "SCENARIO", "UNSPECIFIED"]

class Claim(StrictModel):
    kind: ClaimType
    state: State
    metric: str
    value: str | None = None
    unit: str
    denominator: Denominator | None = None
    scope: Scope | None = None

    @model_validator(mode="after")
    def check_state(self):
        if self.state in {"UNKNOWN", "WITHHELD", "NOT_APPLICABLE"} and self.value is not None:
            raise ValueError("Unavailable states cannot carry values")
        if self.state in {"OBSERVED", "PROJECTED", "ZERO"} and self.value is None:
            raise ValueError("Measured, projected and zero states require a value")
        if self.state == "ZERO" and self.value != "0":
            raise ValueError("ZERO requires the canonical value 0")
        if self.kind == "IDENTIFIED_ESTIMATE" and (self.scope is None or self.scope.estimand_type == "SCENARIO"):
            raise ValueError("An identified estimate requires an identified scope")
        if self.kind == "CONTRIBUTION_SCENARIO" and (self.scope is None or self.scope.estimand_type != "SCENARIO"):
            raise ValueError("A contribution scenario requires a scenario scope")
        if self.scope is not None and self.scope.unit != self.unit:
            raise ValueError("Claim and comparison units differ")
        return self

class Impact(StrictModel):
    programme: str
    geography: str
    period: str
    reach: str
    outcomes: tuple[Claim, ...]
    distribution: str
    time_basis: str
    harms: str

class Evidence(StrictModel):
    source: str
    locator: str
    url: str | None
    design: str
    missingness: str
    limitations: str
    uncertainty: str
    source_version: str

class Governance(StrictModel):
    controls: str
    compliance: str

class Finance(StrictModel):
    reported_spend: str
    unrestricted_liquidity: str
    incremental_economic_cost: str

class Decision(StrictModel):
    safeguard: Disposition
    release: Literal["PUBLIC_EVIDENCE", "SYNTHETIC_DEMO"]
    abstention: str | None

class Profile(StrictModel):
    id: Short
    organisation: Short
    sector: Short
    I: Impact
    E: Evidence
    G: Governance
    F: Finance
    D: Decision

class Inequality(StrictModel):
    coefficients: Annotated[tuple[Number, ...], Field(min_length=1, max_length=8)]
    rhs: Number

class Stakeholder(StrictModel):
    name: Short
    lower: Annotated[tuple[Number, ...], Field(min_length=1, max_length=8)]
    upper: Annotated[tuple[Number, ...], Field(min_length=1, max_length=8)]
    inequalities: Annotated[tuple[Inequality, ...], Field(max_length=10)] = ()

class CompareInput(StrictModel):
    ids: Annotated[tuple[Short, ...], Field(min_length=2, max_length=12)]
    stakeholders: Annotated[tuple[Stakeholder, ...], Field(min_length=1, max_length=5)]
    margin: Number = "0"
    mode: Mode = "point_estimates"

class ScenarioInput(CompareInput):
    retention: Number = "0.9"
    hypothetical_clearance: Literal[True, False] = False

    @model_validator(mode="before")
    @classmethod
    def check_clearance(cls, data):
        if isinstance(data, dict) and "hypothetical_clearance" in data and type(data["hypothetical_clearance"]) is not bool:
            raise ValueError("Hypothetical clearance requires a JSON boolean")
        return data
