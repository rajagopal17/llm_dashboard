"use strict";
const $ = (id) => document.getElementById(id);
const state = { catalog: [], reports: [], options: null, byId: {} };

async function j(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

async function init() {
  try {
    const [cat, opt] = await Promise.all([j("/api/catalog"), j("/api/options")]);
    state.catalog = cat.skills;
    state.reports = cat.reports;
    state.options = opt;
    state.byId = Object.fromEntries(cat.skills.map((s) => [s.id, s]));
    state.llm = cat.llm_available;
    $("status").textContent =
      `${cat.skills.length} skills · ${cat.playbooks || 0} playbooks · ${opt.months.join(", ")} · ` +
      `LLM ${cat.llm_available ? "on" : "off (form only)"}`;
    if (cat.max_routed_skills) $("maxSkills").textContent = cat.max_routed_skills;
    if (!cat.llm_available) {
      for (const id of ["narrate", "narrateAsk"]) { $(id).checked = false; $(id).disabled = true; }
      $("modeDynamic").title = "Needs an OpenAI API key";
    }
    buildSkillSelect();
    renderParams();
  } catch (e) {
    $("results").innerHTML = `<p class="placeholder">Could not load: ${e.message}. Has the data been ingested?</p>`;
  }
}

function buildSkillSelect() {
  const sel = $("skill");
  sel.innerHTML = "";
  const gR = document.createElement("optgroup"); gR.label = "Reports";
  for (const r of state.reports) gR.append(new Option(r.title, "report:" + r.id));
  sel.append(gR);
  const gS = document.createElement("optgroup"); gS.label = "Skills";
  for (const s of state.catalog) gS.append(new Option(s.title, "skill:" + s.id));
  sel.append(gS);
  sel.onchange = renderParams;
}

function monthSelect(name, required) {
  const s = document.createElement("select");
  s.name = name;
  if (!required) s.append(new Option("— any —", ""));
  for (const m of state.options.months) s.append(new Option(m, m));
  return s;
}
function lookupSelect(name, list, labeler, required) {
  const s = document.createElement("select"); s.name = name;
  if (!required) s.append(new Option("— any —", ""));
  for (const o of list) s.append(new Option(labeler(o), o.code));
  return s;
}

function renderParams() {
  const box = $("params"); box.innerHTML = "";
  const val = $("skill").value;
  if (val.startsWith("report:")) return; // reports run with defaults
  const skill = state.byId[val.slice("skill:".length)];
  const props = skill.params_schema.properties || {};
  const required = new Set(skill.params_schema.required || []);
  for (const [name, spec] of Object.entries(props)) {
    const lbl = document.createElement("label");
    lbl.textContent = name.replace(/_/g, " ") + (required.has(name) ? " *" : "");
    let ctl;
    if (name === "period_from" || name === "period_to") ctl = monthSelect(name, false);
    else if (name === "supplier_code") ctl = lookupSelect(name, state.options.suppliers, (o) => `${o.name} (${o.code})`, required.has(name));
    else if (name === "item_code") ctl = lookupSelect(name, state.options.items, (o) => `${o.code} — ${o.desc}`, required.has(name));
    else if (spec.enum) { ctl = document.createElement("select"); ctl.name = name; for (const e of spec.enum) ctl.append(new Option(e, e)); if (spec.default != null) ctl.value = spec.default; }
    else if (spec.type === "integer" || spec.type === "number") { ctl = document.createElement("input"); ctl.type = "number"; ctl.name = name; if (spec.default != null) ctl.value = spec.default; }
    else if (spec.type === "boolean") { ctl = document.createElement("input"); ctl.type = "checkbox"; ctl.name = name; ctl.checked = !!spec.default; }
    else { ctl = document.createElement("input"); ctl.type = "text"; ctl.name = name; }
    lbl.append(ctl); box.append(lbl);
  }
}

function collectParams() {
  const params = {};
  for (const el of $("params").querySelectorAll("[name]")) {
    if (el.type === "checkbox") { params[el.name] = el.checked; continue; }
    const v = el.value.trim();
    if (v === "") continue;
    params[el.name] = el.type === "number" ? Number(v) : v;
  }
  return params;
}

// ---------- formatting ----------
function fmtValue(v, fmt, unit) {
  if (typeof v !== "number") return unit ? `${v}` : `${v}`;
  if (fmt === "money") return "₹" + inr(Math.round(v));
  if (fmt === "pct") return v.toFixed(2) + "%";
  if (fmt === "rate") return "₹" + v.toFixed(2);
  if (fmt === "int") return inr(v);
  return inr(round2(v));
}
function inr(n) { return n.toLocaleString("en-IN"); }
function round2(n) { return Math.round(n * 100) / 100; }
function cell(v) {
  if (v === null || v === undefined) return "";
  if (typeof v === "number") return inr(round2(v));
  return String(v);
}

// ---------- rendering ----------
function renderReport(rep) {
  const el = $("results"); el.innerHTML = "";
  if (rep.needs_input) {
    $("askMsg").textContent = rep.message || "Please use the form.";
    if (rep.skill_id) {
      setMode("static");
      $("skill").value = "skill:" + rep.skill_id; renderParams(); prefill(rep.params || {});
    }
    return;
  }
  $("askMsg").textContent = "";
  if (rep.narration) {
    const n = document.createElement("div"); n.className = "narration"; n.textContent = rep.narration; el.append(n);
  }
  const m = rep.meta || {};
  if (m.narration_error) {
    const w = document.createElement("div"); w.className = "narration warn";
    w.textContent = "Narration unavailable: " + m.narration_error;
    el.append(w);
  }
  const meta = document.createElement("div"); meta.className = "reportmeta";
  let routedTxt = "";
  if (rep.routed) {
    const skills = rep.routed.skills || (rep.routed.skill_id ? [rep.routed.skill_id] : []);
    routedTxt = ` · routed→${skills.join(", ")} (${(rep.routed.confidence * 100).toFixed(0)}%)`;
    if (rep.routed.skipped && rep.routed.skipped.length)
      routedTxt += ` · needs form: ${rep.routed.skipped.join(", ")}`;
  }
  meta.textContent = `${rep.title} · ${rep.period} · ${m.ms}ms · ${m.tokens || 0} tokens` +
    (m.cached ? " · cached" : "") + routedTxt;
  el.append(meta);
  for (const res of rep.results) el.append(renderSkill(res));
}

function renderSkill(res) {
  const b = document.createElement("div"); b.className = "skill-block";
  const h = document.createElement("h3"); h.textContent = res.title; b.append(h);
  if (res.kpis && res.kpis.length) {
    const tiles = document.createElement("div"); tiles.className = "tiles";
    for (const k of res.kpis) {
      const t = document.createElement("div"); t.className = "tile";
      const kk = document.createElement("div"); kk.className = "k"; kk.textContent = k.label;
      const vv = document.createElement("div"); vv.className = "v";
      if (k.fmt === "pct" && typeof k.value === "number") vv.classList.add(k.value >= 0 ? "pos" : "neg");
      vv.textContent = fmtValue(k.value, k.fmt, k.unit);
      t.append(kk, vv); tiles.append(t);
    }
    b.append(tiles);
  }
  for (const tbl of res.tables || []) b.append(renderTable(tbl));
  return b;
}

function renderTable(tbl) {
  const wrap = document.createElement("div"); wrap.className = "tbl-wrap";
  const t = document.createElement("table");
  const cap = document.createElement("caption"); cap.textContent = tbl.name; t.append(cap);
  const thead = document.createElement("thead"); const htr = document.createElement("tr");
  for (const c of tbl.columns) { const th = document.createElement("th"); th.textContent = c.replace(/_/g, " "); htr.append(th); }
  thead.append(htr); t.append(thead);
  const tb = document.createElement("tbody");
  for (const row of tbl.rows) {
    const tr = document.createElement("tr");
    for (const c of row) { const td = document.createElement("td"); td.textContent = cell(c); tr.append(td); }
    tb.append(tr);
  }
  t.append(tb); wrap.append(t); return wrap;
}

function prefill(params) {
  for (const [k, v] of Object.entries(params)) {
    const el = $("params").querySelector(`[name="${k}"]`);
    if (el) el.value = v;
  }
}

// ---------- actions ----------
async function run() {
  const val = $("skill").value; const narrate = $("narrate").checked;
  const body = val.startsWith("report:")
    ? { report_id: val.slice("report:".length), narrate }
    : { skill_id: val.slice("skill:".length), params: collectParams(), narrate };
  $("runBtn").disabled = true; $("runBtn").textContent = "Running…";
  try { renderReport(await j("/api/report", post(body))); }
  catch (e) { $("results").innerHTML = `<p class="placeholder">Error: ${e.message}</p>`; }
  finally { $("runBtn").disabled = false; $("runBtn").textContent = "Run"; }
}

async function ask() {
  const q = $("nl").value.trim(); if (!q) return;
  $("askBtn").disabled = true; $("askMsg").textContent = "Thinking…";
  try { renderReport(await j("/api/ask", post({ question: q, narrate: $("narrateAsk").checked }))); }
  catch (e) { $("askMsg").textContent = "Error: " + e.message; }
  finally { $("askBtn").disabled = false; }
}

function post(body) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
}

// ---------- mode toggle ----------
function setMode(mode) {
  const dyn = mode === "dynamic";
  $("dynamicPanel").classList.toggle("hidden", !dyn);
  $("staticPanel").classList.toggle("hidden", dyn);
  $("modeDynamic").classList.toggle("active", dyn);
  $("modeStatic").classList.toggle("active", !dyn);
  $("modeDynamic").setAttribute("aria-selected", String(dyn));
  $("modeStatic").setAttribute("aria-selected", String(!dyn));
}

$("runBtn").onclick = run;
$("askBtn").onclick = ask;
$("modeStatic").onclick = () => setMode("static");
$("modeDynamic").onclick = () => setMode("dynamic");
init();
