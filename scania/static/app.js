// SCANIA demonstration UI. Tokens stay in the password fields only: never kept in
// browser storage, never put in a URL, never logged.
"use strict";

const $ = (id) => document.getElementById(id);
const state = { payload: null, prediction: null, draftId: null, threshold: null };
const fmt = (x, d = 3) =>
  Number(x).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d });
const step = (x) => `pas ${fmt(x, 1)} (anonymisé)`;

function toast(message, error = false) {
  const t = $("toast");
  t.textContent = message;
  t.className = error ? "toast error" : "toast";
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 5000);
}

async function api(path, options = {}) {
  const res = await fetch(path, { cache: "no-store", ...options });
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) {
    const detail = body && body.detail ? (typeof body.detail === "string" ? body.detail : "requête refusée") : res.statusText;
    throw new Error(`${res.status} — ${detail}`);
  }
  return body;
}

function tokenHeader(inputId) {
  const value = $(inputId).value.trim();
  if (!value) throw new Error("Saisissez le jeton correspondant à ce droit.");
  return { "x-write-token": value };
}

async function loadHealth() {
  try {
    const h = await api("/health");
    state.threshold = h.threshold;
    const name = h.model_name || "modèle injecté";
    $("model-badge").textContent = `Modèle : ${name} v${h.model_version}`;
    $("model-status").textContent = h.model_status || "RESEARCH_ONLY";
  } catch (e) {
    $("model-badge").textContent = "Modèle indisponible";
    toast(`Service indisponible : ${e.message}`, true);
  }
}

async function loadVehicles() {
  const select = $("vehicle");
  try {
    const data = await api("/demo/vehicles");
    if (data.notice) $("demo-notice").textContent = data.notice;
    select.textContent = "";
    const first = new Option("Choisir un véhicule…", "");
    select.add(first);
    for (const v of data.vehicles) {
      const opt = new Option(`Véhicule ${v.vehicle_id} — ${v.readouts} relevés`, String(v.vehicle_id));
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

async function chooseVehicle() {
  const opt = $("vehicle").selectedOptions[0];
  state.payload = null;
  resetScore();
  $("btn-score").disabled = true;
  if (!opt || !opt.value) { $("history").hidden = true; $("f-context").hidden = true; return; }
  const v = JSON.parse(opt.dataset.info);
  $("f-readouts").textContent = v.readouts;
  $("f-first").textContent = step(v.first_time_step);
  $("f-last").textContent = step(v.last_time_step);
  $("f-sensors").textContent = v.sensors;
  $("f-missing").textContent = `${v.missing_in_last_readout} sur ${v.sensors}`;
  $("history").hidden = false;
  $("f-context").textContent =
    `Contexte connu car véhicule d'entraînement : ${v.category_label}. ` +
    "Il ne mesure pas la performance du modèle.";
  $("f-context").hidden = false;
  try {
    state.payload = await api(`/demo/vehicles/${encodeURIComponent(v.vehicle_id)}`);
    $("btn-score").disabled = false;
  } catch (e) { toast(e.message, true); }
}

function resetScore() {
  state.prediction = null;
  state.draftId = null;
  $("score-box").hidden = true;
  $("score-empty").hidden = false;
  $("proposal").hidden = true;
  $("order").hidden = true;
  $("btn-propose").disabled = true;
  $("btn-approve").disabled = true;
  $("btn-status").disabled = true;
}

async function score() {
  if (!state.payload) return;
  try {
    const p = await api("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.payload),
    });
    state.prediction = p;
    $("s-value").textContent = fmt(p.risk_score);
    $("s-threshold").textContent = fmt(p.threshold, 6);
    $("s-threshold-label").textContent = `seuil ${fmt(p.threshold)}`;
    $("s-model").textContent = `${p.model_name || "modèle injecté"} v${p.model_version}`;
    $("s-status").textContent = p.status;
    $("s-step").textContent = step(p.time_step);
    const chip = $("s-alert");
    chip.textContent = p.alert ? "Au-dessus du seuil : inspection à examiner" : "Sous le seuil : surveillance";
    chip.className = p.alert ? "chip alert" : "chip calm";
    $("s-fill").style.width = `${Math.max(0, Math.min(1, p.risk_score)) * 100}%`;
    $("s-mark").style.left = `calc(${p.threshold * 100}% - 1px)`;
    $("s-incomplete").hidden = !p.data_incomplete;
    $("score-empty").hidden = true;
    $("score-box").hidden = false;
    $("btn-propose").disabled = false;
  } catch (e) { toast(e.message, true); }
}

function addSlot(startValue = "", endValue = "") {
  const row = document.createElement("div");
  row.className = "slot";
  const n = $("slots").children.length + 1;
  for (const [label, value, cls] of [["Début", startValue, "s-start"], ["Fin", endValue, "s-end"]]) {
    const wrap = document.createElement("div");
    const l = document.createElement("label");
    l.textContent = `${label} du créneau ${n}`;
    const input = document.createElement("input");
    input.type = "datetime-local";
    input.className = cls;
    input.value = value;
    l.append(input);
    wrap.append(l);
    row.append(wrap);
  }
  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "ghost";
  remove.textContent = "Retirer";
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
  MONITOR: "Surveillance (sous le seuil)",
  DATA_REVIEW: "Revue des données (données incomplètes)",
};
const PLANS = {
  PROPOSED_MANUAL_CONSTRAINTS: "Créneau proposé parmi les disponibilités saisies",
  HUMAN_SCHEDULING_REQUIRED: "Planification humaine nécessaire",
};
const STATUSES = { PENDING_HUMAN_APPROVAL: "En attente de validation humaine", APPROVED: "Validé" };

async function propose() {
  if (!state.prediction) return;
  try {
    const body = { ...state.payload, constraints: constraints() };
    const r = await api("/agent/proposals", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...tokenHeader("agent-token") },
      body: JSON.stringify(body),
    });
    const d = r.proposal;
    state.draftId = d.draft_id;
    $("p-action").textContent = ACTIONS[d.action] || d.action;
    $("p-plan").textContent = PLANS[d.plan.status] || d.plan.status;
    $("p-slot").textContent = d.plan.slot
      ? `${new Date(d.plan.slot.start).toLocaleString("fr-FR")} → ${new Date(d.plan.slot.end).toLocaleString("fr-FR")}`
      : "Aucun";
    $("p-task").textContent = "Inspecter le composant X ; le technicien détermine la cause et les pièces";
    $("p-status").textContent = STATUSES[d.status] || d.status;
    $("p-draft").textContent = `${d.draft_id.slice(0, 16)}…`;
    $("proposal").hidden = false;
    $("btn-approve").disabled = false;
    $("btn-status").disabled = false;
    toast("Proposition préparée. Aucun ordre de travail n'est créé sans validation.");
  } catch (e) { toast(e.message, true); }
}

function showOrder(s) {
  const draft = s.draft || s;
  const order = s.work_order;
  $("o-draft").textContent = STATUSES[draft.status] || draft.status;
  $("o-order").textContent = order ? `${order.id} (${order.status === "OPEN" ? "ouvert" : order.status})` : "Aucun : en attente de validation";
  $("o-approver").textContent = order ? order.approver : "—";
  $("o-date").textContent = order ? new Date(order.approved_at).toLocaleString("fr-FR") : "—";
  $("order").hidden = false;
}

async function approve() {
  if (!state.draftId) return;
  try {
    await api(`/gmao-mock/drafts/${state.draftId}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...tokenHeader("approver-token") },
      body: "{}",
    });
    await status();
    toast("Proposition validée par l'approbateur identifié.");
  } catch (e) { toast(e.message, true); }
}

async function status() {
  if (!state.draftId) return;
  try { showOrder(await api(`/gmao-mock/drafts/${state.draftId}`)); } catch (e) { toast(e.message, true); }
}

document.addEventListener("DOMContentLoaded", () => {
  const now = new Date();
  const start = new Date(now.getTime() + 24 * 3600 * 1000);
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
