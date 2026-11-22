/* The builder prepends the pinned catalogue and replay fixtures. */
const VERSION = "cs-niam-replay-1";
const scopes = ["construct_id", "unit", "polarity", "comparator_id", "target_population", "horizon", "estimand_type"];

function fraction(n, d = 1n) {
  if (!d) throw Error("A denominator cannot be zero.");
  if (d < 0n) return fraction(-n, -d);
  let x = n < 0n ? -n : n, y = d;
  while (y) [x, y] = [y, x % y];
  return [n / x, d / x];
}
function read(value) {
  const s = String(value);
  if (s.length > 120) throw Error("Numeric representation exceeds limit.");
  if (/^[+-]?\d{1,80}\/\d{1,80}$/.test(s)) {
    const [n, d] = s.split("/").map(BigInt);
    return fraction(n, d);
  }
  const m = s.match(/^([+-]?)(\d{0,80})(?:\.(\d{0,80}))?(?:e([+-]?\d{1,3}))?$/i);
  if (!m || !(m[2] || m[3]) || Math.abs(Number(m[4] || 0)) > 100) throw Error("Enter a bounded finite decimal or fraction.");
  const exponent = Number(m[4] || 0) - (m[3] || "").length;
  const n = BigInt((m[1] === "-" ? "-" : "") + (m[2] + (m[3] || "")));
  const valueExact = exponent >= 0 ? fraction(n * 10n ** BigInt(exponent)) : fraction(n, 10n ** BigInt(-exponent));
  if (valueExact.some(part => (part < 0n ? -part : part).toString(2).length > 512)) {
    throw Error("Expanded numeric size exceeds limit.");
  }
  return valueExact;
}
const zero = fraction(0n), one = fraction(1n);
const add = ([a,b], [c,d]) => fraction(a*d + c*b, b*d);
const neg = ([a,b]) => [-a,b];
const sub = (a,b) => add(a,neg(b));
const mul = ([a,b], [c,d]) => fraction(a*c, b*d);
const div = ([a,b], [c,d]) => fraction(a*d, b*c);
const cmp = ([a,b], [c,d]) => a*d < c*b ? -1 : a*d > c*b ? 1 : 0;
const exact = ([a,b]) => b === 1n ? String(a) : String(a) + "/" + String(b);
function shown(value) {
  const [n,d] = value;
  const sign = n < 0n ? "-" : "";
  const scaled = (n < 0n ? -n : n) * 10n ** 12n;
  const q = scaled / d, r = scaled % d;
  const rounded = q + (2n*r > d || (2n*r === d && q % 2n) ? 1n : 0n);
  const digits = String(rounded).padStart(13, "0");
  return {exact: exact(value), decimal: sign + digits.slice(0,-12) + "." + digits.slice(-12)};
}
function retentionFactor(value, periods) {
  const r = read(value);
  if (cmp(r,zero) < 0 || cmp(r,one) > 0) throw Error("Retention must be between 0 and 1.");
  let total = zero, term = one;
  for (let i=0; i<periods; i++) {
    total = add(total,term);
    term = mul(term,r);
  }
  return total;
}
function replayRows(rows) {
  return rows.map(row => {
    const entry = {id:row.id, kind:row.kind, note:row.note};
    if (row.kind === "context") {
      const gap = sub(read(row.left),read(row.right));
      return {...entry, formula:"|" + row.left + " − " + row.right + "|", value:shown(cmp(gap,zero)<0 ? neg(gap) : gap),
              status:"NON_COMPARATIVE", unit:"SD"};
    }
    if (row.kind === "target" && !row.series.length) throw Error("Missing cumulative observations.");
    const raw = row.kind === "target" ? row.series.at(-1) : row.effect;
    const denominator = read(row.denominator);
    if (cmp(denominator,zero) <= 0) throw Error("Replay denominator must be positive.");
    const value = mul(read("100"),div(read(raw),denominator));
    const [n,d] = value;
    const rounded = Number((n < 0n ? -1n : 1n) * ((2n*(n < 0n ? -n : n)+d)/(2n*d)));
    return {...entry, formula:raw + " ÷ " + row.denominator + " × 100", value:shown(value), rounded,
            expected:row.expected, status:rounded === row.expected ? "MATCH" : "MISMATCH", unit:"%"};
  });
}
function endpoints(stakeholder) {
  const lower = stakeholder.lower.map(read), upper = stakeholder.upper.map(read);
  if (lower.length !== 2 || upper.length !== 2 || lower.some((a,i) => cmp(a,zero)<0 || cmp(a,upper[i])>0 || cmp(upper[i],one)>0)) {
    throw Error("Each weight interval must be valid and between 0 and 1.");
  }
  let lo = lower[0], hi = upper[0];
  function bound(a,b) {
    if (!cmp(a,zero)) {
      if (cmp(b,zero)<0) throw Error("The weight set is empty.");
      return;
    }
    const edge = div(b,a);
    if (cmp(a,zero)>0 && cmp(edge,hi)<0) hi = edge;
    if (cmp(a,zero)<0 && cmp(edge,lo)>0) lo = edge;
  }
  bound(one,sub(one,lower[1]));
  bound(neg(one),sub(upper[1],one));
  for (const row of stakeholder.inequalities || []) {
    if (row.coefficients.length !== 2) throw Error("Inequality dimension mismatch.");
    const [a,b] = row.coefficients.map(read);
    bound(sub(a,b),sub(read(row.rhs),b));
  }
  if (cmp(lo,hi)>0) throw Error("The weight set is empty.");
  return cmp(lo,hi) ? [lo,hi] : [lo];
}
function pairs(items) {
  return items.flatMap((p,i) => items.slice(i+1).map(q => [p,q]));
}
function gateTrace(p,q,statuses,mode,contract) {
  const result = [];
  const put = (gate,a,b,passed) => result.push({gate,p:a,q:b,pass:passed});
  put("release",p.D.release,q.D.release,p.D.release === q.D.release);
  const scopesByConstruct = profile => Object.fromEntries(profile.I.outcomes.filter(c=>c.scope).map(c=>[c.scope.construct_id,c.scope]));
  const left = scopesByConstruct(p), right = scopesByConstruct(q);
  for (const key of [...new Set([...Object.keys(left),...Object.keys(right)])].sort()) {
    for (const field of scopes) {
      const a = left[key]?.[field] ?? null, b = right[key]?.[field] ?? null;
      put(key + "." + field,a,b,a !== null && a !== "UNSPECIFIED" && a === b);
    }
  }
  put("compatible contract",contract,contract,contract !== null);
  const a = statuses[p.id], b = statuses[q.id];
  put("safeguard",a,b,a === "CLEARED" && b === "CLEARED");
  put("uncertainty certificate",mode,mode,mode === "point_estimates");
  return {p:p.id,q:q.id,eligible:result.every(row=>row.pass),checks:result};
}
function evaluate(parameters, profiles, demo, scenario) {
  const {ids, stakeholders} = parameters;
  const mode = parameters.mode || "point_estimates";
  if (new Set(ids).size !== ids.length || ids.length < 2) throw Error("Select distinct records.");
  const fixture = Object.fromEntries(demo.programmes.map(row=>[row.id,row]));
  const isDemo = ids.every(id=>Object.hasOwn(fixture,id));
  if (scenario && !isDemo) throw Error("Scenario evaluation requires synthetic records.");
  const statuses = Object.fromEntries(profiles.map(row=>[row.id,row.D.safeguard]));
  if (scenario && parameters.hypothetical_clearance && Object.hasOwn(statuses,"C")) statuses.C = "CLEARED";
  const contract = isDemo ? demo.contract : null;
  const trace = pairs(profiles).map(([p,q])=>gateTrace(p,q,statuses,mode,contract));
  const factor = contract ? retentionFactor(scenario ? parameters.retention : "0.9",demo.periods) : null;
  const scores = {}, outcomes = {};
  if (contract) {
    for (const id of ids) {
      const row = fixture[id], n = read(row.population), h = read(demo.periods);
      const quantities = row.effects.map(x=>mul(mul(n,read(x)),factor));
      scores[id] = quantities.map((v,i)=>div(v,mul(mul(n,h),read(demo.outcomes[i].increment))));
      outcomes[id] = {population:row.population, eligible:row.eligible, denominator:demo.denominator,
                      initial_effects:row.effects, quantities:quantities.map(shown), normalized:scores[id].map(shown)};
    }
  }
  const active = contract && mode === "point_estimates" ? ids.filter(id=>statuses[id]==="CLEARED") : [];
  const margin = read(parameters.margin ?? "0");
  if (cmp(margin,zero)<0) throw Error("Margin cannot be negative.");
  const weights = w => [exact(w),exact(sub(one,w))];
  const certificates = stakeholders.map(s=>{
    const vertices = endpoints(s), edges = [];
    const comparisons = pairs(active).map(([p,q])=>{
      const [a,b] = scores[p].map((v,i)=>sub(v,scores[q][i]));
      const score = w=>add(b,mul(w,sub(a,b)));
      let low = vertices[0], high = vertices.at(-1);
      if (cmp(score(low),score(high))>0) [low,high] = [high,low];
      const m = score(low), M = score(high);
      let relation = "incomparable";
      if (cmp(m,margin)>0) {
        relation = "p_robustly_preferred";
        edges.push([p,q]);
      } else if (cmp(M,neg(margin))<0) {
        relation = "q_robustly_preferred";
        edges.push([q,p]);
      } else if (!cmp(m,zero) && !cmp(M,zero)) {
        relation = "equivalent_on_selected_outcomes";
      }
      return {p,q,relation,minimum:exact(m),maximum:exact(M),
              minimizing_weights:weights(low),maximizing_weights:weights(high)};
    });
    return {name:s.name,vertices:vertices.map(weights),pairs:comparisons,edges};
  });
  const edges = certificates[0].edges.filter(edge=>certificates.every(s=>s.edges.some(other=>other[0]===edge[0] && other[1]===edge[1]))).sort();
  const crossings = pairs(active).flatMap(([p,q])=>{
    const [a,b] = scores[p].map((v,i)=>sub(v,scores[q][i]));
    if (!cmp(a,b)) return [];
    const w = div(neg(b),sub(a,b));
    return cmp(w,zero)>=0 && cmp(w,one)<=0 ? [{p,q,reading_weight:shown(w)}] : [];
  });
  return {status:trace.some(row=>row.eligible) ? "EVALUATED" : "ABSTAINED",scope:contract,mode,gate_trace:trace,
          safeguards:statuses,retention_factor:factor ? shown(factor) : null,outcomes,crossings,edges,stakeholders:certificates,
          undominated:active.filter(id=>!edges.some(edge=>edge[1]===id))};
}
function localBundle(kind, parameters) {
  const ids = kind === "validation" ? [...new Set(CATALOG.demo.replays.flatMap(row=>row.source_users))] : parameters.ids;
  const profiles = ids.map(id=>{
    const record = CATALOG.profiles.find(row=>row.id===id);
    if (!record) throw Error("Unknown record ID.");
    return record;
  });
  const snapshot = {profiles,demo:CATALOG.demo};
  const result = kind === "validation" ? replayRows(snapshot.demo.replays) : evaluate(parameters,profiles,snapshot.demo,kind==="scenario");
  return {version:VERSION,kind,parameters,snapshot,result};
}
if (typeof module !== "undefined") module.exports = {localBundle,shown,read,retentionFactor};
