"""Exact, bounded reference MCDA; no production API, auth or causal estimator.

All numeric inputs are decimal/rational strings or integers. Uses exact rational
vertex enumeration for small approved weight polytopes. Production: independent
HiGHS implementation with residual checking and parity against this oracle.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from itertools import combinations
from math import comb
import re


class InvalidAssessment(ValueError):
    pass


def rational(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, F)):
        raise InvalidAssessment('Use exact decimal/rational strings, not floats')
    if isinstance(value,(int,F)):
        num=value if isinstance(value,int) else value.numerator
        den=1 if isinstance(value,int) else value.denominator
        if num.bit_length()>512 or den.bit_length()>512:
            raise InvalidAssessment('Expanded numeric size exceeds limit')
    if len(str(value)) > 120:
        raise InvalidAssessment('Numeric representation exceeds limit')
    if isinstance(value,str):
        if '/' in value:
            if not re.fullmatch(r'[+-]?\d{1,80}/[+-]?\d{1,80}',value):
                raise InvalidAssessment('Invalid bounded rational string')
        else:
            if not re.fullmatch(r'[+-]?(?:\d{1,80}(?:\.\d{0,80})?|\.\d{1,80})(?:[eE][+-]?\d{1,3})?',value):
                raise InvalidAssessment('Invalid bounded decimal string')
            exponent=re.search(r'[eE]([+-]?\d+)$',value)
            if exponent and abs(int(exponent.group(1)))>100:
                raise InvalidAssessment('Decimal exponent exceeds limit')
    try:
        result=F(value)
        if result.numerator.bit_length()>512 or result.denominator.bit_length()>512:
            raise InvalidAssessment('Expanded numeric size exceeds limit')
        return result
    except (ValueError, ZeroDivisionError) as exc:
        raise InvalidAssessment('Invalid finite rational') from exc


def internal(value):
    if isinstance(value, F):
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > 16384:
            raise InvalidAssessment('Exact computation size limit')
        return value
    return rational(value)


def dot(a, b):
    return sum((x*y for x,y in zip(a,b)), F(0))


def solve_square(rows, rhs):
    """Exact Gaussian elimination; None means singular active constraints."""
    n=len(rows)
    a=[list(row)+[rhs[i]] for i,row in enumerate(rows)]
    for col in range(n):
        pivot=next((i for i in range(col,n) if a[i][col]),None)
        if pivot is None:
            return None
        a[col],a[pivot]=a[pivot],a[col]
        scale=a[col][col];a[col]=[v/scale for v in a[col]]
        for i in range(n):
            if i!=col:
                scale=a[i][col]
                a[i]=[v-scale*w for v,w in zip(a[i],a[col])]
    return tuple(row[-1] for row in a)


@dataclass(frozen=True)
class WeightSpace:
    outcome_ids: tuple
    lower: tuple
    upper: tuple
    # Each extra inequality is (coefficient tuple, rhs) for a.w <= rhs.
    inequalities: tuple=()

    def vertices(self):
        n=len(self.outcome_ids)
        if not 1<=n<=8 or any(not isinstance(x,str) or not x or len(x)>100 for x in self.outcome_ids) or len(set(self.outcome_ids))!=n:
            raise InvalidAssessment('Require 1..8 unique outcomes')
        if len(self.lower)!=n or len(self.upper)!=n:
            raise InvalidAssessment('Weight dimension mismatch')
        lo=tuple(map(rational,self.lower));hi=tuple(map(rational,self.upper))
        if any(not 0<=l<=u<=1 for l,u in zip(lo,hi)):
            raise InvalidAssessment('Invalid weight bounds')
        constraints=[]
        for j in range(n):
            e=tuple(F(int(i==j)) for i in range(n))
            constraints.extend([(e,hi[j]),(tuple(-x for x in e),-lo[j])])
        for raw_a,raw_b in self.inequalities:
            if len(raw_a)!=n:
                raise InvalidAssessment('Inequality dimension mismatch')
            constraints.append((tuple(map(rational,raw_a)),rational(raw_b)))
        if comb(len(constraints),n-1)>12000:
            raise InvalidAssessment('Reference solver complexity limit')
        vertices=set()
        for active in combinations(constraints,n-1):
            v=solve_square([(F(1),)*n]+[a for a,b in active],
                           [F(1)]+[b for a,b in active])
            if v is not None and all(dot(a,v)<=b for a,b in constraints):
                vertices.add(v)
        if not vertices:
            raise InvalidAssessment('Empty feasible weight space')
        return tuple(sorted(vertices))


@dataclass(frozen=True)
class Candidate:
    id: str
    contract_id: str
    basis: str  # identified or scenario; never silently mixed
    scores: tuple
    harm: str='cleared'
    lower_scores: tuple|None=None
    upper_scores: tuple|None=None


def compare(candidates, space, margin='0', mode='point_estimates',
            simultaneous_bounds_attested=False):
    """Return pairwise partial order, witnesses and undominated candidates.

    contract_id refers to a server-verified, sealed comparison contract covering
    outcome definitions, benchmark versions, horizon, target population, causal
    comparator/exposure and permitted compensation. It is not a client assertion.
    Costs, compliance, governance and evidence ratings are forbidden score fields.
    """
    if mode not in {'point_estimates','simultaneous_bounds'}:
        raise InvalidAssessment('Unknown uncertainty mode')
    eps=rational(margin)
    if eps<0:
        raise InvalidAssessment('Negative preference margin')
    if len(candidates)>100:
        raise InvalidAssessment('Reference comparison limit is 100 candidates')
    ids=[c.id for c in candidates]
    if len(set(ids))!=len(ids) or any(not i for i in ids):
        raise InvalidAssessment('Duplicate/empty candidate ID')
    if len({c.contract_id for c in candidates})>1 or any(not c.contract_id for c in candidates):
        raise InvalidAssessment('Incompatible comparison contracts')
    if len({c.basis for c in candidates})>1 or any(c.basis not in {'identified','scenario'} for c in candidates):
        raise InvalidAssessment('Incompatible identification pathways')
    vs=space.vertices();n=len(space.outcome_ids)
    if len(vs)*len(candidates)*max(0,len(candidates)-1)//2>1000000:
        raise InvalidAssessment('Reference pairwise evaluation limit')
    values={};bounds={};blocked={}
    for c in candidates:
        if c.harm not in {'cleared','interim_hold','confirmed_veto','unreviewed'}:
            raise InvalidAssessment('Unknown harm disposition')
        if len(c.scores)!=n:
            raise InvalidAssessment('Missing or extra outcome')
        values[c.id]=tuple(map(internal,c.scores))
        if c.harm!='cleared':
            blocked[c.id]=c.harm
        if mode=='simultaneous_bounds':
            if simultaneous_bounds_attested is not True:
                raise InvalidAssessment('Marginal CIs are not simultaneous bounds')
            if c.lower_scores is None or c.upper_scores is None:
                raise InvalidAssessment('Missing simultaneous bounds')
            if len(c.lower_scores)!=n or len(c.upper_scores)!=n:
                raise InvalidAssessment('Bound dimension mismatch')
            lo=tuple(map(internal,c.lower_scores));hi=tuple(map(internal,c.upper_scores))
            if any(not l<=s<=u for l,s,u in zip(lo,values[c.id],hi)):
                raise InvalidAssessment('Invalid score bounds')
            bounds[c.id]=(lo,hi)
    active=[c for c in candidates if c.id not in blocked]
    edges=[];pairs=[]
    def certificate(diff):
        samples=[(dot(v,diff),v) for v in vs]
        low,wl=min(samples);high,wh=max(samples)
        return low,high,dict(minimum=str(internal(low)),maximum=str(internal(high)),
                            minimizing_weights=[str(internal(x)) for x in wl],
                            maximizing_weights=[str(internal(x)) for x in wh])
    for p,q in combinations(active,2):
        low,high,point=certificate(tuple(a-b for a,b in zip(values[p.id],values[q.id])))
        p_bound=q_bound=None
        if mode=='point_estimates':
            p_min=low;q_min=-high
        else:
            p_min,_,p_bound=certificate(tuple(a-b for a,b in zip(bounds[p.id][0],bounds[q.id][1])))
            q_min,_,q_bound=certificate(tuple(a-b for a,b in zip(bounds[q.id][0],bounds[p.id][1])))
        if p_min>eps:
            relation='p_robustly_preferred';edges.append([p.id,q.id])
        elif q_min>eps:
            relation='q_robustly_preferred';edges.append([q.id,p.id])
        elif mode=='point_estimates' and low==0==high:
            relation='equivalent_on_selected_outcomes'
        else:
            relation='incomparable'
        pairs.append(dict(p=p.id,q=q.id,relation=relation,point_certificate=point,
                          p_worst_case_advantage=str(p_min),q_worst_case_advantage=str(q_min),
                          p_bound_certificate=p_bound,q_bound_certificate=q_bound))
    incoming={loser for winner,loser in edges}
    return dict(mode=mode,pathway=(candidates[0].basis if candidates else None),
                contract_id=(candidates[0].contract_id if candidates else None),
                blocked=blocked,pairs=pairs,edges=edges,
                undominated=[c.id for c in active if c.id not in incoming],
                vertices=[[str(internal(x)) for x in v] for v in vs],
                interpretation='Preference robustness only' if mode=='point_estimates' else
                'Conservative robustness conditional on attested simultaneous score bounds')


def additional_quantity(effect, population, interval_years, *, unit_kind,
                        estimand_population, multiplier_population,
                        already_period_count=False):
    """Compatible flow/state integration only; does not identify the effect."""
    if estimand_population!=multiplier_population:
        raise InvalidAssessment('Estimand/population mismatch')
    n=rational(population);t=rational(interval_years)
    if n<0 or n.denominator!=1 or t<=0:
        raise InvalidAssessment('Invalid population or interval')
    if unit_kind=='terminal_stock':
        raise InvalidAssessment('Terminal stock cannot be integrated')
    if unit_kind not in {'annual_state','flow'}:
        raise InvalidAssessment('Unknown outcome temporal kind')
    if already_period_count and unit_kind!='flow':
        raise InvalidAssessment('Only a flow can already count the whole period')
    return rational(effect)*n*(1 if already_period_count else t)


def contribution_scenario(observed_change,population,deadweight,displacement,
                          contribution,retention,periods):
    """Explicitly non-identified scenario; not an adjustment to causal effects."""
    if not isinstance(periods,int) or isinstance(periods,bool) or not 1<=periods<=100:
        raise InvalidAssessment('Invalid scenario horizon')
    dw,ds,c,r=map(rational,(deadweight,displacement,contribution,retention))
    n=rational(population);delta=rational(observed_change)
    if any(not 0<=x<=1 for x in (dw,ds,c,r)) or n<0 or n.denominator!=1:
        raise InvalidAssessment('Invalid contribution assumptions')
    if delta<0:
        raise InvalidAssessment('Use an additive signed scenario for negative change')
    return n*delta*(1-dw)*(1-ds)*c*sum((r**t for t in range(periods)),F(0))
