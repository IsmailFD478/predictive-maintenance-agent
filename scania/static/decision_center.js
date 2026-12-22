(() => {
  "use strict";

  const byId = (id) => document.getElementById(id);
  const BASE = "/decision-center/decisions";
  const state = { token: null, offset: 0, limit: 10, total: 0, rows: [], vehicle: "", status: "", revision: 0 };
  let detailRevision = 0;
  const history = () => byId("suite-decisions");
  const signal = (name, detail) => history()?.dispatchEvent(new CustomEvent(name, { detail }));

  function notice(message, kind = "") {
    const node = byId("status-message");
    node.textContent = message;
    node.className = `feedback ${kind}`;
  }

  function setText(id, value) {
    byId(id).textContent = value === null || value === undefined || value === "" ? "—" : String(value);
  }

  function score(value) {
    return typeof value === "number" && Number.isFinite(value)
      ? value.toLocaleString("fr-FR", { maximumFractionDigits: 4 })
      : "—";
  }

  function statusLabel(value) {
    return ({ MONITOR: "Surveillance", DATA_REVIEW: "Revue des données",
      PENDING_HUMAN_APPROVAL: "En attente", APPROVED: "Approuvée",
      REJECTED: "Rejetée", CANCELLED: "Annulée", EXPIRED: "Expirée" })[value] || value;
  }

  const ACTIONS = { INSPECTION_REVIEW: "Inspection à examiner", MONITOR: "Surveillance",
    DATA_REVIEW: "Revue des données" };
  const PRIORITIES = { HIGH: "Haute", NORMAL: "Normale", LOW: "Basse" };
  const chipClass = (value) => value === "APPROVED" ? "approved"
    : value === "PENDING_HUMAN_APPROVAL" ? "pending" : "neutral";
  const when = (iso, options) => iso ? new Date(iso).toLocaleString("fr-FR",
    options || { dateStyle: "medium", timeStyle: "short" }) : null;

  function chip(status) {
    const node = document.createElement("span");
    node.className = `chip ${chipClass(status)}`;
    node.textContent = statusLabel(status);
    return node;
  }

  function renderAgenda(items) {
    const target = byId("agenda");
    if (!target) return;
    target.replaceChildren();
    const booked = items.filter((item) => item.slot && item.slot.start)
      .sort((a, b) => new Date(a.slot.start) - new Date(b.slot.start));
    if (!booked.length) {
      const empty = document.createElement("p");
      empty.className = "empty";
      empty.textContent = "Aucun créneau réservé.";
      target.append(empty);
      return;
    }
    const days = new Map();
    for (const item of booked) {
      const day = when(item.slot.start, { weekday: "long", day: "numeric", month: "long" });
      if (!days.has(day)) days.set(day, []);
      days.get(day).push(item);
    }
    const hour = { hour: "2-digit", minute: "2-digit" };
    for (const [day, entries] of days) {
      const column = document.createElement("section");
      column.className = "agenda-day";
      const title = document.createElement("h3");
      title.textContent = day;
      column.append(title);
      for (const item of entries) {
        const entry = document.createElement("button");
        entry.type = "button";
        entry.className = `agenda-slot ${chipClass(item.status)}`;
        const time = document.createElement("strong");
        time.textContent = `${when(item.slot.start, hour)} – ${when(item.slot.end, hour)}`;
        const vehicle = document.createElement("span");
        vehicle.textContent = `Véhicule ${item.vehicle_id}`;
        entry.append(time, vehicle, chip(item.status));
        entry.addEventListener("click", () => openDetail(item.draft_id));
        column.append(entry);
      }
      target.append(column);
    }
  }

  function enableControls(enabled) {
    for (const name of ["apply", "clear"]) byId(name).disabled = !enabled;
    byId("disconnect").disabled = !enabled;
    byId("connect").disabled = enabled;
    byId("access-token").disabled = enabled;
    if (!enabled) {
      for (const name of ["prev", "next", "csv"]) byId(name).disabled = true;
    }
  }

  async function request(path) {
    if (!state.token) throw new Error("Authentification requise.");
    const response = await fetch(path, {
      method: "GET",
      headers: { "X-Write-Token": state.token, "Accept": "application/json" },
      cache: "no-store", credentials: "same-origin"
    });
    if (!response.ok) {
      if (response.status === 403) throw new Error("Accès refusé : jeton d’approbateur incorrect.");
      if (response.status === 503) throw new Error("Le rôle approbateur n’est pas configuré sur ce serveur.");
      if (response.status === 404) throw new Error("Décision introuvable.");
      throw new Error(`Erreur API HTTP ${response.status}`);
    }
    return response.json();
  }

  function query(params = {}) {
    const q = new URLSearchParams({ limit: String(params.limit ?? state.limit), offset: String(params.offset ?? state.offset) });
    const vehicle = params.vehicle ?? state.vehicle;
    const status = params.status ?? state.status;
    if (vehicle !== "") q.set("vehicle_id", String(vehicle));
    if (status !== "") q.set("status", String(status));
    return `${BASE}?${q.toString()}`;
  }

  function cell(row, value) {
    const td = document.createElement("td");
    td.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    row.append(td);
    return td;
  }

  function renderRows(items) {
    const target = byId("decision-rows");
    target.replaceChildren();
    if (!items.length) {
      const tr = document.createElement("tr");
      const td = cell(tr, "Aucune décision pour ces filtres.");
      td.colSpan = 6;
      td.className = "empty";
      target.append(tr);
      return;
    }
    for (const item of items) {
      const tr = document.createElement("tr");
      cell(tr, item.vehicle_id);
      cell(tr, ACTIONS[item.action] || item.action);
      cell(tr, PRIORITIES[item.priority] || item.priority);
      cell(tr, `${score(item.risk_score)} / ${score(item.threshold)}`);
      const statusCell = document.createElement("td");
      statusCell.append(chip(item.status));
      tr.append(statusCell);
      const actionCell = document.createElement("td");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "table-action";
      button.textContent = "Consulter";
      button.setAttribute("aria-label", `Consulter la décision du véhicule ${item.vehicle_id}`);
      button.addEventListener("click", () => openDetail(item.draft_id));
      actionCell.append(button);
      tr.append(actionCell);
      target.append(tr);
    }
  }

  async function reload() {
    const revision = ++state.revision;
    notice("Chargement des décisions…");
    byId("csv").disabled = true;
    byId("prev").disabled = true;
    byId("next").disabled = true;
    try {
      const [current, all, pending, approved] = await Promise.all([
        request(query()),
        request(query({ limit: 1, offset: 0, vehicle: "", status: "" })),
        request(query({ limit: 100, offset: 0, vehicle: "", status: "PENDING_HUMAN_APPROVAL" })),
        request(query({ limit: 100, offset: 0, vehicle: "", status: "APPROVED" }))
      ]);
      if (revision !== state.revision) return;
      state.rows = current.items;
      state.total = current.total;
      setText("stat-total", all.total);
      setText("stat-pending", pending.total);
      setText("stat-approved", approved.total);
      if (byId("stat-orders")) setText("stat-orders", approved.total);
      renderRows(current.items);
      renderAgenda([...pending.items, ...approved.items]);
      const start = current.total ? current.offset + 1 : 0;
      const end = Math.min(current.offset + current.items.length, current.total);
      setText("page-info", `${start}–${end} sur ${current.total} résultat(s)`);
      byId("prev").disabled = state.offset === 0;
      byId("next").disabled = state.offset + state.limit >= current.total;
      byId("csv").disabled = current.items.length === 0;
      enableControls(true);
      notice(`${current.total} décision(s) correspondant aux filtres.`, "success");
    } catch (error) {
      if (revision !== state.revision) return;
      notice(error.message, "error");
      state.rows = [];
      renderEmpty("Les décisions n’ont pas pu être chargées.");
    }
  }

  function renderEmpty(message) {
    const row = document.createElement("tr");
    const text = cell(row, message);
    text.className = "empty";
    text.colSpan = 6;
    byId("decision-rows").replaceChildren(row);
  }

  function addDetail(label, value) {
    const wrapper = document.createElement("div");
    wrapper.className = "detail-field";
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = label;
    dd.textContent = value === null || value === undefined || value === "" ? "—" : String(value);
    wrapper.append(dt, dd);
    byId("detail-fields").append(wrapper);
  }

  async function openDetail(id) {
    const revision = state.revision;
    const detail = ++detailRevision;
    notice("Ouverture du dossier…");
    try {
      const data = await request(`${BASE}/${encodeURIComponent(id)}`);
      if (revision !== state.revision || detail !== detailRevision) return;
      const draft = data.draft || {};
      const order = data.work_order || null;
      const diagnosis = draft.diagnosis || {};
      byId("detail-fields").replaceChildren();
      addDetail("Identifiant du brouillon", data.draft_id);
      addDetail("Véhicule", draft.vehicle_id);
      addDetail("Pas de temps anonymisé", draft.observation_step);
      addDetail("Action proposée", ACTIONS[draft.action] || draft.action);
      addDetail("Priorité", draft.priority && (PRIORITIES[draft.priority.level] || draft.priority.level));
      addDetail("Score C1 (non calibré)", score(draft.risk_score ?? draft.risk_within_48_steps));
      addDetail("Seuil du modèle", score(draft.threshold));
      addDetail("Modèle", draft.model_name);
      addDetail("Version", draft.model_version);
      addDetail("Validation", statusLabel(order ? "APPROVED" : draft.status));
      addDetail("Ordre de travail simulé", order && order.id);
      addDetail("Décision prise par", order ? order.approver : draft.closed_by);
      addDetail("Date de la décision", when(order ? order.approved_at : draft.closed_at));
      addDetail("Créneau proposé", draft.plan && draft.plan.slot
        ? `${when(draft.plan.slot.start)} → ${when(draft.plan.slot.end)}` : "Non défini");
      if (byId("suite-from-history")) {
        byId("suite-from-history").dataset.vehicle = String(draft.vehicle_id ?? "");
      }
      setText("detail-diagnosis", diagnosis.summary || diagnosis.status || "Explication non disponible pour cette proposition.");
      const factors = byId("detail-factors");
      factors.replaceChildren();
      if (Array.isArray(diagnosis.factors) && diagnosis.factors.length) {
        for (const factor of diagnosis.factors) {
          const li = document.createElement("li");
          const heading = document.createElement("strong");
          heading.textContent = String(factor.label || factor.feature || "Facteur");
          const description = document.createElement("span");
          description.textContent = `${factor.direction || ""} · contribution ${score(factor.contribution)}`;
          li.append(heading, description);
          factors.append(li);
        }
      }
      byId("details").hidden = false;
      if (!history()?.hidden) byId("details").scrollIntoView({ block: "start" });
      notice("Dossier consulté en lecture seule.", "success");
      signal("scania:decision-viewed", data.draft_id);
    } catch (error) {
      if (revision === state.revision && detail === detailRevision) notice(error.message, "error");
    }
  }

  function safeCsv(value) {
    const raw = value === null || value === undefined ? "" : String(value);
    const protectedText = /^[\s]*[=+\-@\t\r]/.test(raw) ? `'${raw}` : raw;
    return `"${protectedText.replace(/"/g, '""')}"`;
  }

  function exportCsv() {
    if (!state.token || !state.rows.length) return;
    const columns = ["draft_id", "vehicle_id", "observation_step", "action", "priority", "risk_score", "threshold", "score_type", "model_name", "model_version", "status", "work_order_id", "approver"];
    const lines = [columns.map(safeCsv).join(",")];
    for (const row of state.rows) lines.push(columns.map((key) => safeCsv(row[key])).join(","));
    const blob = new Blob(["\ufeff", lines.join("\r\n"), "\r\n"], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "scania-decision-center-page.csv";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notice("Export CSV de la page courante créé à partir des décisions affichées.", "success");
  }

  function logout() {
    state.revision++;
    state.token = null;
    state.rows = [];
    state.offset = 0;
    state.total = 0;
    byId("access-token").value = "";
    byId("details").hidden = true;
    byId("detail-fields").replaceChildren();
    renderEmpty("Authentification requise.");
    if (byId("agenda")) {
      const locked = document.createElement("p");
      locked.className = "empty";
      locked.textContent = "Authentification requise.";
      byId("agenda").replaceChildren(locked);
    }
    setText("stat-total", "—"); setText("stat-pending", "—"); setText("stat-approved", "—");
    if (byId("stat-orders")) setText("stat-orders", "—");
    setText("page-info", "Aucune donnée chargée");
    enableControls(false);
    signal("scania:history-access", false);
    notice("Session locale effacée. Reconnectez-vous pour consulter les décisions.");
  }

  document.addEventListener("DOMContentLoaded", () => {
    byId("access-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const token = byId("access-token").value.trim();
      if (!token) return notice("Saisissez le jeton d’approbateur.", "error");
      state.token = token;
      state.offset = 0;
      state.vehicle = byId("vehicle-filter").value;
      state.status = byId("status-filter").value;
      byId("connect").disabled = true;
      await reload();
      if (!byId("disconnect").disabled) {
        byId("access-token").value = "";
        signal("scania:history-access", true);
      } else {
        state.token = null;
        enableControls(false);
      }
    });
    byId("disconnect").addEventListener("click", logout);
    byId("filter-form").addEventListener("submit", (event) => {
      event.preventDefault();
      state.vehicle = byId("vehicle-filter").value;
      state.status = byId("status-filter").value;
      state.offset = 0;
      byId("details").hidden = true;
      reload();
    });
    byId("clear").addEventListener("click", () => {
      byId("vehicle-filter").value = "";
      byId("status-filter").value = "";
      state.vehicle = "";
      state.status = "";
      state.offset = 0;
      byId("details").hidden = true;
      reload();
    });
    byId("prev").addEventListener("click", () => {
      state.offset = Math.max(0, state.offset - state.limit);
      reload();
    });
    byId("next").addEventListener("click", () => {
      state.offset += state.limit;
      reload();
    });
    byId("close-detail").addEventListener("click", () => {
      detailRevision++;
      byId("details").hidden = true;
    });
    history()?.addEventListener("scania:decision-open", (event) => openDetail(event.detail));
    byId("csv").addEventListener("click", exportCsv);
  });
})();
