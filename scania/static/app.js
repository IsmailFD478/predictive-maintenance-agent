// SCANIA demonstration dashboard. Tokens stay in the password fields only: never kept in
// browser storage, never put in a URL, never logged. All data shown come from the API.
"use strict";

const $ = (id) => document.getElementById(id);
// gen changes with each vehicle selection: a response obtained for a previous vehicle is
// ignored, so a score, proposal or approval is never shown under another vehicle.
const state = { gen: 0, payload: null, vehicle: null, prediction: null, draftId: null, action: null };
const stale = (gen) => gen !== state.gen;
const fmt = (x, d = 3) =>
  Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const step = (x) => `pas ${fmt(x, 1)}`;
const when = (iso) => new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

// ---- Feedback -------------------------------------------------------------------------------

function toast(message, error = false) {
  const t = $("toast");
  t.textContent = message;
  t.className = error ? "toast error" : "toast";
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 4500);
}

// SHAP factors of the score (textContent only: no HTML from the server is interpreted).
function renderWhy(explanation) {
  const list = $("s-why-list");
  list.textContent = "";
  const factors = (explanation && explanation.factors) || [];
  $("s-why").hidden = factors.length === 0;
  for (const f of factors) {
    const li = document.createElement("li");
    li.className = f.contribution > 0 ? "why-up" : "why-down";
    const label = document.createElement("span");
    label.textContent = f.label;
    const value = document.createElement("span");
    value.className = "why-value";
    const sign = f.contribution > 0 ? "+" : "";
    value.textContent = `${sign}${f.contribution.toFixed(3)} · ${f.direction}`;
    li.append(label, value);
    list.append(li);
  }
}

function showError(id, message) {
  const el = $(id);
  el.textContent = message;
  el.hidden = !message;
}

function setState(id, text, kind) {
  const el = $(id);
  el.textContent = text;
  el.className = `state state-${kind}`;
}

// Stepper: kind = "todo" | "active" | "done" | "error" | "skip"
function setStep(n, kind, text) {
  const li = document.querySelector(`.step[data-step="${n}"]`);
  li.classList.remove("is-active", "is-done", "is-error", "is-skip");
  if (kind !== "todo") li.classList.add(`is-${kind}`);
  if (kind === "active") li.setAttribute("aria-current", "step");
  else li.removeAttribute("aria-current");
  $(`st-${n}`).textContent = text;
}

const MESSAGES = {
  403: "Accès refusé : jeton absent, invalide ou sans ce droit.",
  404: "Élément introuvable.",
  409: "Action impossible dans l'état actuel.",
  422: "Requête refusée : données invalides.",
};

async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(path, { cache: "no-store", ...options });
  } catch {
    throw new Error("Service injoignable.");
  }
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) {
    // Server detail only where it explains a state conflict (e.g. no future slot).
    const detail = res.status === 409 && body && typeof body.detail === "string" ? ` (${body.detail})` : "";
    throw new Error(`${MESSAGES[res.status] || `Erreur ${res.status}.`}${detail}`);
  }
  return body;
}

function tokenHeader(inputId) {
  const value = $(inputId).value.trim();
  if (!value) throw new Error("Saisissez le jeton correspondant à ce droit.");
  return { "x-write-token": value };
}

// ---- Model and vehicles ---------------------------------------------------------------------

async function loadHealth() {
  try {
    const h = await api("/health");
    const name = h.model_name || "modèle injecté";
    $("model-badge").textContent = `${name} · v${h.model_version}`;
    $("model-status").textContent = h.model_status || "RESEARCH_ONLY";
    $("t-name").textContent = name;
    $("t-version").textContent = h.model_version;
    $("t-run").textContent = h.run_id || "—";
    $("t-sha").textContent = h.model_sha256 || "—";
    $("t-verified").textContent =
      h.sha256_verified === true ? "Oui" : h.sha256_verified === false ? "Non (sélection sans empreinte)" : "—";
    $("t-type").textContent = h.score_type;
    $("t-threshold").textContent = String(h.threshold);
  } catch (e) {
    $("model-badge").textContent = "Modèle indisponible";
    toast(e.message, true);
  }
}

async function loadVehicles() {
  const select = $("vehicle");
  try {
    const data = await api("/demo/vehicles");
    select.textContent = "";
    select.add(new Option("Choisir un véhicule…", ""));
    for (const v of data.vehicles) {
      const opt = new Option(`Véhicule ${v.vehicle_id} · ${v.readouts} relevés`, String(v.vehicle_id));
      opt.dataset.info = JSON.stringify(v);
      select.add(opt);
    }
    if (!data.vehicles.length) select.add(new Option("Aucun jeu de démonstration installé", ""));
  } catch (e) {
    select.textContent = "";
    select.add(new Option("Jeu de démonstration indisponible", ""));
    toast(e.message, true);
  }
}

// ---- Step 1: vehicle ------------------------------------------------------------------------

function resetFrom(n) {
  if (n <= 2) {
    state.prediction = null;
    $("score-box").hidden = true;
    $("score-empty").hidden = false;
    $("context-card").hidden = true;
    setStep(2, "todo", "En attente");
  }
  if (n <= 3) {
    state.draftId = null;
    state.action = null;
    $("proposal").hidden = true;
    $("btn-propose").disabled = !state.prediction;
    showError("p-error", "");
    setState("p-state", state.prediction ? "Prête à préparer" : "En attente de l'analyse", "idle");
    $("t-draft").textContent = "—";
    setStep(3, "todo", "En attente");
  }
  $("order").hidden = true;
  $("btn-approve").disabled = true;
  $("btn-status").disabled = true;
  showError("o-error", "");
  setState("o-state", "En attente d'une proposition", "idle");
  setStep(4, "todo", "En attente");
}

async function chooseVehicle() {
  const gen = ++state.gen;
  const opt = $("vehicle").selectedOptions[0];
  state.payload = null;
  state.vehicle = null;
  resetFrom(2);
  $("btn-score").disabled = true;
  if (!opt || !opt.value) {
    $("history").hidden = true;
    $("vehicle-id").hidden = true;
    setStep(1, "active", "À choisir");
    return;
  }
  const v = JSON.parse(opt.dataset.info);
  state.vehicle = v;
  $("v-num").textContent = `n° ${v.vehicle_id}`;
  $("f-readouts").textContent = v.readouts;
  $("f-sensors").textContent = v.sensors;
  $("f-first").textContent = step(v.first_time_step);
  $("f-last").textContent = step(v.last_time_step);
  $("f-missing").textContent = `${v.missing_in_last_readout} sur ${v.sensors}`;
  $("vehicle-id").hidden = false;
  $("history").hidden = false;
  try {
    const payload = await api(`/demo/vehicles/${encodeURIComponent(v.vehicle_id)}`);
    if (stale(gen)) return;
    state.payload = payload;
    $("btn-score").disabled = false;
    setStep(1, "done", `n° ${v.vehicle_id}`);
    setStep(2, "active", "À lancer");
  } catch (e) {
    if (stale(gen)) return;
    setStep(1, "error", "Erreur");
    toast(e.message, true);
  }
}

// ---- Step 2: analysis -----------------------------------------------------------------------

async function showRul(gen, payload) {
  const status = $("rul-status");
  const grid = $("rul-grid");
  const summary = $("rul-quantiles");
  grid.replaceChildren();
  summary.textContent = "";
  status.textContent = "Estimation en cours…";
  try {
    const r = await api("/rul", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (stale(gen)) return;
    if (!r.available) {
      status.textContent = r.reason;
      return;
    }
    status.textContent = `Probabilité de rester sans réparation depuis le 2ᵉ relevé fourni (pas ${fmt(r.origin, 1)}).`;
    for (const point of r.survival) {
      const cell = document.createElement("div");
      const value = document.createElement("strong");
      value.textContent = `${fmt(100 * point.probability, 2)} %`;
      cell.append(`+${point.steps} pas`, value);
      grid.append(cell);
    }
    const labels = { q25: "Q25", q50: "Médiane", q75: "Q75" };
    summary.textContent = Object.entries(labels).map(([key, label]) =>
      label + " : " + (r.quantiles[key] == null ? "non estimable" : step(r.quantiles[key]))
    ).join(" · ");
    if (Object.values(r.quantiles).includes(null)) summary.textContent += ". " + r.null_reason;
  } catch {
    if (!stale(gen)) status.textContent = "Estimation indisponible. Le score C1 reste accessible.";
  }
}

async function score() {
  if (!state.payload) return;
  const gen = state.gen;
  try {
    const p = await api("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.payload),
    });
    if (stale(gen)) return;
    state.prediction = p;
    $("s-value").textContent = fmt(p.risk_score);
    $("s-threshold").textContent = fmt(p.threshold);
    $("s-vehicle").textContent = `n° ${p.vehicle_id}`;
    $("s-mark-label").textContent = `seuil ${fmt(p.threshold)}`;
    $("s-fill").style.width = `${Math.max(0, Math.min(1, p.risk_score)) * 100}%`;
    $("s-mark").style.left = `calc(${p.threshold * 100}% - 1.5px)`;
    const verdict = $("s-verdict");
    if (p.alert) {
      verdict.className = "verdict is-above";
      $("s-verdict-use").setAttribute("href", "#i-alert");
      $("s-verdict-text").textContent = "Seuil d'alerte dépassé — inspection à examiner";
    } else {
      verdict.className = "verdict is-below";
      $("s-verdict-use").setAttribute("href", "#i-info");
      $("s-verdict-text").textContent = "Seuil d'alerte non dépassé — aucun risque exclu";
    }
    $("s-incomplete").hidden = !p.data_incomplete;
    renderWhy(p.explanation);
    $("s-step").textContent =
      `Instant évalué : ${step(p.time_step)} (anonymisé) · statut ${p.status}`;
    $("score-empty").hidden = true;
    $("score-box").hidden = false;
    void showRul(gen, state.payload);
    // Demonstration context, only after the analysis and apart from the prediction.
    $("c-label").textContent = state.vehicle ? state.vehicle.category_label : "";
    $("context-card").hidden = !state.vehicle;
    setStep(2, "done", p.alert ? "Seuil dépassé" : "Sous le seuil");
    resetFrom(3);
    setStep(3, "active", "À préparer");
  } catch (e) {
    if (stale(gen)) return;
    setStep(2, "error", "Erreur");
    toast(e.message, true);
  }
}

// ---- Step 3: proposal -----------------------------------------------------------------------

function addSlot(startValue = "", endValue = "") {
  const row = document.createElement("div");
  row.className = "slot";
  const n = $("slots").children.length + 1;
  for (const [label, value, cls] of [["Début", startValue, "s-start"], ["Fin", endValue, "s-end"]]) {
    const wrap = document.createElement("div");
    const id = `slot-${n}-${cls}`;
    const l = document.createElement("label");
    l.htmlFor = id;
    l.textContent = `${label} du créneau ${n}`;
    const input = document.createElement("input");
    input.type = "datetime-local";
    input.className = cls;
    input.id = id;
    input.value = value;
    wrap.append(l, input);
    row.append(wrap);
  }
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "btn btn-ghost btn-sm";
  remove.textContent = "Retirer";
  remove.setAttribute("aria-label", `Retirer le créneau ${n}`);
  remove.addEventListener("click", () => row.remove());
  row.append(remove);
  $("slots").append(row);
}

const localValue = (d) => {
  const pad = (x) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
};
const iso = (value) => (value ? new Date(value).toISOString() : null);

function constraints() {
  const slots = [...document.querySelectorAll("#slots .slot")]
    .map((r) => ({ start: iso(r.querySelector(".s-start").value), end: iso(r.querySelector(".s-end").value) }))
    .filter((s) => s.start && s.end);
  return {
    slots,
    inspection_minutes: Number($("minutes").value) || 60,
    deadline: iso($("deadline").value),
  };
}

const ACTIONS = {
  INSPECTION_REVIEW: "Inspection à examiner",
  MONITOR: "Surveillance",
  DATA_REVIEW: "Revue des données",
};
const PLANS = {
  PROPOSED_MANUAL_CONSTRAINTS: "Créneau proposé parmi les disponibilités saisies",
  HUMAN_SCHEDULING_REQUIRED: "Planification humaine nécessaire",
};

async function propose() {
  if (!state.prediction) return;
  showError("p-error", "");
  const gen = state.gen;
  try {
    const body = { ...state.payload, constraints: constraints() };
    const r = await api("/agent/proposals", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...tokenHeader("agent-token") },
      body: JSON.stringify(body),
    });
    if (stale(gen)) return;
    const d = r.proposal;
    state.draftId = d.draft_id;
    state.action = d.action;
    $("p-action").textContent = ACTIONS[d.action] || d.action;
    $("p-action-box").className = d.action === "INSPECTION_REVIEW" ? "action-hero is-inspection" : "action-hero";
    $("p-plan").textContent = PLANS[d.plan.status] || d.plan.status;
    $("p-slot").textContent = d.plan.slot ? `${when(d.plan.slot.start)} → ${when(d.plan.slot.end)}` : "Aucun";
    $("p-task").textContent = d.action === "INSPECTION_REVIEW"
      ? "Inspecter le composant X ; le technicien détermine la cause et les pièces"
      : d.action === "DATA_REVIEW" ? "Vérifier la qualité des relevés transmis" : "Poursuivre le suivi des relevés";
    const inspection = d.action === "INSPECTION_REVIEW";
    $("p-parts").textContent = inspection ? "À évaluer par le technicien" : "Sans objet";
    $("p-order").textContent = inspection ? "Aucun avant validation humaine" : "Aucun (pas d'inspection)";
    $("t-draft").textContent = d.draft_id;
    $("proposal").hidden = false;
    setStep(3, "done", ACTIONS[d.action] || d.action);
    const approvable = d.action === "INSPECTION_REVIEW" && d.plan.slot && d.status !== "APPROVED";
    if (d.action !== "INSPECTION_REVIEW") {
      setState("p-state", "Proposition enregistrée", "done");
      setState("o-state", "Non applicable : pas d'inspection", "na");
      setStep(4, "skip", "Non applicable");
      $("btn-approve").disabled = true;
    } else if (!d.plan.slot) {
      setState("p-state", "En attente de planification", "pending");
      setState("o-state", "Créneau requis avant validation", "na");
      setStep(4, "skip", "Créneau requis");
      $("btn-approve").disabled = true;
    } else {
      setState("p-state", "En attente de validation", "pending");
      setState("o-state", "En attente de validation", "pending");
      setStep(4, "active", "À valider");
      $("btn-approve").disabled = !approvable;
    }
    $("btn-status").disabled = false;
    if (d.status === "APPROVED") await status();
    else toast("Proposition enregistrée. Aucun ordre de travail sans validation humaine.");
  } catch (e) {
    if (stale(gen)) return;
    showError("p-error", e.message);
    setState("p-state", "Erreur", "error");
    setStep(3, "error", "Erreur");
  }
}

// ---- Step 4: validation and status ----------------------------------------------------------

function showOrder(s) {
  const draft = s.draft || {};
  const order = s.work_order;
  $("o-draft").textContent = draft.status === "APPROVED" ? "Approuvé" : "En attente de validation";
  $("o-order").textContent = order ? `${order.id} · ${order.status === "OPEN" ? "ouvert" : order.status}` : "Aucun";
  $("o-approver").textContent = order ? order.approver : "—";
  $("o-date").textContent = order ? when(order.approved_at) : "—";
  $("order").hidden = false;
  if (order) {
    setState("o-state", "Approuvé · ordre créé", "done");
    setState("p-state", "Approuvée", "done");
    setStep(4, "done", "Ordre créé");
    $("btn-approve").disabled = true;
  }
}

async function approve() {
  if (!state.draftId) return;
  showError("o-error", "");
  const gen = state.gen;
  try {
    await api(`/gmao-mock/drafts/${state.draftId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...tokenHeader("approver-token") },
      body: "{}",
    });
    if (stale(gen)) return;
    await status();
    toast("Proposition validée par l'approbateur identifié.");
  } catch (e) {
    if (stale(gen)) return;
    showError("o-error", e.message);
    setState("o-state", "Erreur", "error");
    setStep(4, "error", "Erreur");
  }
}

async function status() {
  if (!state.draftId) return;
  const gen = state.gen;
  const draftId = state.draftId;
  try {
    const s = await api(`/gmao-mock/drafts/${draftId}`);
    if (stale(gen) || draftId !== state.draftId) return;
    showOrder(s);
  } catch (e) {
    if (!stale(gen)) showError("o-error", e.message);
  }
}

// ---- Start ----------------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", () => {
  const start = new Date(Date.now() + 24 * 3600 * 1000);
  start.setMinutes(0, 0, 0);
  addSlot(localValue(start), localValue(new Date(start.getTime() + 2 * 3600 * 1000)));
  $("deadline").value = localValue(new Date(start.getTime() + 2 * 24 * 3600 * 1000));
  $("vehicle").addEventListener("change", chooseVehicle);
  $("btn-score").addEventListener("click", score);
  $("btn-add-slot").addEventListener("click", () => addSlot());
  $("btn-propose").addEventListener("click", propose);
  $("btn-approve").addEventListener("click", approve);
  $("btn-status").addEventListener("click", status);
  loadHealth();
  loadVehicles();
});
