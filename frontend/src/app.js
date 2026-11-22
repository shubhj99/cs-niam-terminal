let latest = null, sequence = 0, timer = 0;
function sensitivity(pair, quantities, lo, hi) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace,"svg");
  svg.setAttribute("viewBox","0 0 600 165");
  svg.setAttribute("class","sensitivity");
  svg.setAttribute("role","img");
  svg.setAttribute("aria-label", pair.p + " versus " + pair.q + ". Zero-margin crossover at reading weight " +
    pair.reading_weight.exact + ". Shaded range is the analyst’s admissible reading weight.");
  const p = quantities[pair.p].normalized.map(x=>Number(x.decimal));
  const q = quantities[pair.q].normalized.map(x=>Number(x.decimal));
  const a = p[0]-q[0], b = p[1]-q[1];
  const scale = Math.max(Math.abs(a),Math.abs(b));
  const x = weight => 40 + 520*weight;
  const y = difference => 74 - 49*difference/scale;
  function mark(name,attributes,content) {
    const node = document.createElementNS(namespace,name);
    Object.entries(attributes).forEach(([key,value])=>node.setAttribute(key,String(value)));
    if (content) node.textContent=content;
    svg.append(node);
  }
  mark("rect",{x:x(lo),y:12,width:x(hi)-x(lo),height:120,fill:"#e3e9ed"});
  mark("line",{x1:40,x2:560,y1:74,y2:74,stroke:"#687580","stroke-dasharray":"4 4"});
  mark("line",{x1:40,x2:560,y1:y(b),y2:y(a),stroke:"#153e59","stroke-width":3});
  mark("circle",{cx:x(Number(pair.reading_weight.decimal)),cy:74,r:5,fill:"#153e59"});
  mark("text",{x:38,y:152},"0% reading");
  mark("text",{x:563,y:152,"text-anchor":"end"},"100% reading");
  return svg;
}
function parameters() {
  const pct = id => String(Number($(id).value)/100);
  const lower = pct("lo"), upper = pct("hi"), retention = pct("rho");
  $("lo-display").textContent = $("lo").value + "%";
  $("hi-display").textContent = $("hi").value + "%";
  $("rho-display").textContent = retention;
  return {ids:[...$("settings").querySelectorAll("input[name=programme]:checked")].map(x=>x.value),
    stakeholders:[{name:"Analyst preference",lower:[lower,exact(sub(one,read(upper)))],
      upper:[upper,exact(sub(one,read(lower)))],inequalities:[]}],
    margin:$("margin").value.trim(),mode:"point_estimates",retention,hypothetical_clearance:$("clearance").checked};
}
function render() {
  const ticket = ++sequence;
  try {
    const p = parameters();
    const bundle = localBundle("scenario",p);
    const {result} = bundle;
    latest = bundle;
    $("error").hidden = true;
    $("export").disabled = false;
    const entries = Object.entries(result.outcomes);
    const factor = numeric(result.retention_factor);
    $("outcomes").replaceChildren(
      el("p","1 + " + p.retention + " + " + p.retention + "² = " + factor,"formula"),
      table(["Programme","Denominator","Initial reading / attendance","Q reading / attendance","S reading / attendance"],
        entries.map(([id,row])=>[id + " · " + result.safeguards[id],row.population + " " + row.denominator + " of " + row.eligible + " eligible",
          row.initial_effects.join(" / "),row.quantities.map(v=>numeric(v)).join(" / "),row.normalized.map(v=>numeric(v)).join(" / ")]),"Quantity and normalized outcome values"),
      el("p","Q = participant count × initial gain × " + factor + ". S = Q ÷ (participant count × 3 × benchmark increment).","muted"),
      el("p","Benchmarks: 10 test points and 0.10 attendance share. Q uses point-person-years and attendance-equivalent years.","muted"));
    const pane = gateView(result);
    pane.append(el("p","Undominated among cleared candidates: " + (result.undominated.join(", ") || "none")));
    for (const crossover of result.crossings) {
      pane.append(el("p",crossover.p + " / " + crossover.q + " · zero-margin crossing w = " +
        crossover.reading_weight.exact + " (≈ " + numeric(crossover.reading_weight) + ")","formula"),
        sensitivity(crossover,result.outcomes,Number($("lo").value)/100,Number($("hi").value)/100));
    }
    for (const stakeholder of result.stakeholders) {
      if (!stakeholder.pairs.length) continue;
      pane.append(table(["Pair","Result","Min · witness","Max · witness"],stakeholder.pairs.map(pair=>[
        pair.p + " / " + pair.q,pair.relation.replaceAll("_"," "),
        pair.minimum + " at (" + pair.minimizing_weights.join(", ") + ")",
        pair.maximum + " at (" + pair.maximizing_weights.join(", ") + ")"]),"Exact preference certificates"));
    }
    $("ordering").replaceChildren(pane);
    announce("Scenario recalculated.");
    checkServer(bundle).then(status=>{
      if (ticket===sequence && status) $("ordering").append(el("p",status,"muted"));
    });
  } catch (err) {
    latest = null;
    $("export").disabled = true;
    $("outcomes").replaceChildren();
    $("ordering").replaceChildren();
    $("error").textContent = err.message;
    $("error").hidden = false;
  }
}
function schedule() {
  clearTimeout(timer);
  $("export").disabled = true;
  timer = setTimeout(render,100);
}
$("settings").addEventListener("submit",event=>{ event.preventDefault();clearTimeout(timer);render(); });
$("settings").addEventListener("input",schedule);
$("settings").addEventListener("reset",schedule);
$("export").addEventListener("click",()=>{ if (latest) save(latest); });
window.addEventListener("terminal:connected",render);
render();
connect();
