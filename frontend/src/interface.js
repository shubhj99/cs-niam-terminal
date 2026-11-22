const $ = id => document.getElementById(id);
const el = (tag,text,klass) => {
  const out = document.createElement(tag);
  if (text !== undefined) out.textContent = text;
  if (klass) out.className = klass;
  return out;
};
const announce = text => { $("announcement").textContent = text; };
const engine = location.protocol === "file:" ? "http://127.0.0.1:8000" : location.origin;
let apiAvailable = false;
function sourceLink(url, label) {
  const link = el("a",label);
  const parsed = new URL(url);
  if (parsed.protocol !== "https:") throw Error("Expected an HTTPS source.");
  link.href = parsed.href;
  link.rel = "noreferrer";
  return link;
}
function table(headers, data, label) {
  const viewport = el("div",undefined,"scroll");
  viewport.tabIndex = 0;
  viewport.setAttribute("role","region");
  viewport.setAttribute("aria-label",label);
  const node = el("table");
  const head = el("thead"), line = el("tr");
  for (const h of headers) {
    const cell = el("th",h);
    cell.scope = "col";
    line.append(cell);
  }
  head.append(line);
  const body = el("tbody");
  for (const row of data) {
    const tr = el("tr");
    row.forEach((item,i)=>{
      const td = el(i===0 ? "th" : "td");
      if (!i) td.scope = "row";
      td.append(item instanceof Node ? item : item ?? "Unknown");
      tr.append(td);
    });
    body.append(tr);
  }
  node.append(head,body);
  viewport.append(node);
  return viewport;
}
function details(title) {
  const d = el("details");
  d.append(el("summary",title));
  return d;
}
async function connect() {
  try {
    const response = await fetch(engine + "/health",{signal:AbortSignal.timeout(1200), credentials:"omit"});
    if (!response.ok || (await response.json()).version !== VERSION) return;
    apiAvailable = true;
    $("connection").textContent = "API connected";
    window.dispatchEvent(new Event("terminal:connected"));
  } catch {
    // A pinned offline snapshot is the normal file-mode fallback.
  }
}
function equivalent(a,b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every(k=>Object.hasOwn(b,k) && equivalent(a[k],b[k]));
}
async function checkServer(bundle) {
  if (!apiAvailable) return null;
  const path = {compare:"/compare",scenario:"/scenario/evaluate",validation:"/replay/validation"}[bundle.kind];
  try {
    const opts = {signal:AbortSignal.timeout(2500),credentials:"omit"};
    if (bundle.kind !== "validation") Object.assign(opts,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(bundle.parameters)});
    const reply = await fetch(engine + path,opts);
    if (!reply.ok) throw Error("API rejected the evaluation.");
    return equivalent(await reply.json(),bundle) ? "API replay agrees with this export." : "API replay differs from this offline snapshot.";
  } catch {
    $("connection").textContent = "Offline snapshot";
    apiAvailable = false;
    return "API unavailable. Local replay is displayed.";
  }
}
function save(bundle) {
  const href = URL.createObjectURL(new Blob([JSON.stringify(bundle,null,2) + "\n"],{type:"application/json"}));
  const anchor = el("a");
  anchor.href = href;
  anchor.download = "cs-niam-" + bundle.kind + "-replay.json";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(()=>URL.revokeObjectURL(href),5000);
  announce("Replay bundle exported.");
}
function gateView(data) {
  const block = el("div");
  const summary = data.edges.length ? data.edges.map(([p,q])=>p + " preferred to " + q).join(" · ") :
    data.status === "ABSTAINED" ? "Ordering withheld by the comparison gates." : "No consensus preference edge.";
  block.append(el("p",summary,"result-head"));
  for (const pair of data.gate_trace) {
    const failed = pair.checks.filter(x=>!x.pass);
    const box = details(pair.p + " / " + pair.q + " · " + (pair.eligible ? "eligible" : failed.map(x=>x.gate).join(", ")));
    box.append(table(["Gate","Programme " + pair.p,"Programme " + pair.q,"Result"],
      pair.checks.map(row=>[row.gate,row.p,row.q,row.pass ? "Pass" : "Blocked"]),"Compatibility gate details"));
    block.append(box);
  }
  return block;
}
function numeric(value,places = 7) {
  return Number(value.decimal).toLocaleString("en-US",{maximumFractionDigits:places});
}
