const list = CATALOG.profiles;
const byId = Object.fromEntries(list.map(p=>[p.id,p]));
const profileNames = {I:"Impact",E:"Evidence",G:"Governance",F:"Financial viability",D:"Decision"};
const chosen = {id:"PR-HR", profile:"I"};
let latest = null, serial = 0;
const options = id => list.forEach(p=>{
  const option = el("option",p.organisation + " · " + p.id + (p.D.release === "SYNTHETIC_DEMO" ? " (demo)" : ""));
  option.value = p.id;
  $(id).append(option);
});
options("left"); options("right");
$("left").value = "PR-HR"; $("right").value = "PR-UP";
$("catalog-count").textContent = list.filter(p=>p.D.release==="PUBLIC_EVIDENCE").length + " public dossiers · " +
  list.filter(p=>p.D.release==="SYNTHETIC_DEMO").length + " scenario dossiers";

function renderDossier() {
  const record = byId[chosen.id];
  const container = $("profiles");
  container.replaceChildren();
  $("dossier").hidden = !record;
  if (!record) return;
  $("record-title").textContent = record.organisation;
  $("record-release").textContent = record.D.release === "SYNTHETIC_DEMO" ? "Synthetic demo" : "Public evidence";
  $("record-context").textContent = [record.I.programme,record.I.geography,record.I.period].join(" · ");
  const nav = el("div",undefined,"profile-nav");
  for (const [code,name] of Object.entries(profileNames)) {
    const button = el("button",code + " · " + name);
    button.setAttribute("aria-pressed",String(chosen.profile===code));
    button.addEventListener("click",()=>{
      chosen.profile=code;
      renderDossier();
      $("profile-" + code).focus();
    });
    button.id = "profile-" + code;
    nav.append(button);
  }
  container.append(nav);
  const body = el("div",undefined,"profile-body");
  const slice = record[chosen.profile];
  if (chosen.profile === "I") {
    body.append(el("p",slice.harms,record.D.safeguard === "CLEARED" ? "muted" : "disclosure"));
    if (!slice.outcomes.length) body.append(el("h3","No additional outcome estimated"));
    for (const claim of slice.outcomes) {
      const card = el("div",undefined,"claim");
      card.append(el("p",claim.kind.toLowerCase().replaceAll("_"," ") + " · " + claim.state,"eyebrow"),
        el("h3",claim.metric),el("p",[claim.value,claim.unit].filter(Boolean).join(" "),"metric"),
        el("p","Denominator: " + (claim.denominator || "No participant or eligible total verified"),"muted"));
      if (claim.scope) card.append(el("p",claim.scope.target_population + " · " + claim.scope.comparator_id,"muted"));
      body.append(card);
    }
    body.append(el("p",slice.time_basis),el("p","Distribution: " + slice.distribution));
  } else {
    const dl = el("dl",undefined,"facts");
    Object.entries(slice).filter(([key])=>key!=="url").forEach(([key,value])=>{
      const field = el("div");
      field.append(el("dt",key.replaceAll("_"," ")),el("dd",value ?? "No abstention recorded"));
      dl.append(field);
    });
    body.append(dl);
    if (slice.url) body.append(sourceLink(slice.url,"Open primary source ↗"));
  }
  container.append(body);
}
function renderRows(focusId) {
  const query = $("search").value.toLowerCase().trim();
  const release = $("release").value;
  const visible = list.filter(p=>(!release || p.D.release===release) &&
    [p.organisation,p.I.programme,p.sector,p.id].some(text=>text.toLowerCase().includes(query)));
  if (!visible.some(p=>p.id===chosen.id)) chosen.id = visible[0]?.id;
  $("rows").replaceChildren();
  $("empty").hidden = !!visible.length;
  for (const p of visible) {
    const tr = el("tr");
    const cell = el("th");
    cell.scope = "row";
    const button = el("button",p.organisation,"record-button");
    button.setAttribute("aria-pressed",String(chosen.id===p.id));
    button.id = "row-" + p.id;
    button.addEventListener("click",()=>{
      chosen.id=p.id;
      renderRows(p.id);
      announce(p.organisation + " dossier displayed.");
    });
    cell.append(button,el("small",p.id + " · " + p.I.programme));
    tr.append(cell,el("td",p.D.release==="SYNTHETIC_DEMO" ? "Synthetic demo" : "Public evidence"),el("td",p.sector));
    $("rows").append(tr);
  }
  renderDossier();
  if (focusId) $("row-" + focusId)?.focus();
  renderMemo();
}
function renderMemo() {
  const record = byId[chosen.id];
  const node = $("memo-body");
  node.replaceChildren();
  node.append(el("p","CS–NIAM decision briefing","eyebrow"));
  if (record) {
    node.append(el("h3",record.organisation),el("p",record.D.release.replaceAll("_"," ") + " · " + record.I.programme),
      el("p",record.D.abstention || "See synthetic scenario assumptions."),el("p",record.E.locator));
    if (record.E.url) node.append(sourceLink(record.E.url,record.E.source));
  }
  if (latest?.kind==="compare") {
    const data = latest.result;
    node.append(el("h3","Comparison " + latest.parameters.ids.join(" / ")),
      el("p",data.edges.length ? data.edges.map(e=>e.join(" over ")).join(" · ") : "No favourable edge released."),
      el("p",data.gate_trace.flatMap(pair=>pair.checks.filter(x=>!x.pass).map(x=>x.gate)).join(" · ")));
  }
  if (latest?.kind==="validation") node.append(el("p",latest.result.filter(r=>r.status==="MATCH").length + " published arithmetic matches. Context stress is reported separately."));
}
function commitBundle(bundle,node,view) {
  latest = bundle;
  const request = ++serial;
  node.replaceChildren(view);
  $("export").disabled = false;
  renderMemo();
  announce("Replay calculation ready.");
  checkServer(bundle).then(status=>{
    if (request===serial && status) node.append(el("p",status,"muted"));
  });
}
function runComparison(event) {
  event.preventDefault();
  try {
    const bundle = localBundle("compare",{ids:[$("left").value,$("right").value],margin:"0",mode:"point_estimates",
      stakeholders:[{name:"Broad education preference",lower:["0.2","0.2"],upper:["0.8","0.8"],inequalities:[]}]});
    commitBundle(bundle,$("comparison"),gateView(bundle.result));
  } catch (err) {
    serial++;
    latest = null;
    $("export").disabled = true;
    renderMemo();
    const message = el("p",err.message,"error");
    message.setAttribute("role","alert");
    $("comparison").replaceChildren(message);
  }
}
function runValidation() {
  try {
    const bundle = localBundle("validation",{});
    const frame = el("div");
    for (const row of bundle.result) {
      const entry = el("article",undefined,"validation-item");
      entry.append(el("h3",row.id + " · " + row.status.replaceAll("_"," ")),
        el("p",row.formula + " = " + (row.rounded ?? numeric(row.value)) + " " + row.unit,"formula"),
        el("p",row.note));
      frame.append(entry);
    }
    commitBundle(bundle,$("validation"),frame);
  } catch (err) {
    $("validation").replaceChildren(el("p",err.message,"error"));
    announce("Replay failed: " + err.message);
  }
}
$("search").addEventListener("input",()=>renderRows());
$("release").addEventListener("change",()=>renderRows());
$("compare-form").addEventListener("submit",runComparison);
$("run-validation").addEventListener("click",runValidation);
$("export").addEventListener("click",()=>{ if (latest) save(latest); });
$("print").addEventListener("click",()=>window.print());
window.addEventListener("terminal:connected",()=>{
  if (latest) checkServer(latest).then(status=>{ if (status) announce(status); });
});
renderRows();
connect();
