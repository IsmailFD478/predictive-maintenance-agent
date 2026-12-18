/* SCANIA Component X: one desktop workflow, preserving API contracts and roles.
 * All observations come from the existing page or authorized API responses.
 * No secrets in URL, browser storage, logs or cross-panel state.
 */
(() => {
  "use strict";

  const get = (id) => document.getElementById(id);
  let pendingVehicleFilter = null;
  let scheduled = false;

  function element(name, className, text) {
    const node = document.createElement(name);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clearInput(id) {
    const node = get(id);
    if (node) node.value = "";
  }

  function message(text, type = "info") {
    const area = get("suite-message");
    if (!area) return;
    area.textContent = text;
    area.dataset.kind = type;
    area.hidden = !text;
  }

  function isConnected() {
    const disconnect = document.getElementById("disconnect");
    return Boolean(disconnect && !disconnect.disabled);
  }

  function filterHistory(vehicleId) {
    const input = get("vehicle-filter");
    const form = get("filter-form");
    if (!input || !form) return;
    input.value = vehicleId || "";
    const statusFilter = get("status-filter");
    if (statusFilter) statusFilter.value = "";
    if (isConnected()) {
      pendingVehicleFilter = null;
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    } else {
      pendingVehicleFilter = vehicleId || null;
      message("Connectez-vous avec le jeton d’approbateur pour consulter cet historique.");
      const token = get("access-token");
      if (token) token.focus();
    }
  }

  function openTab(name, scroll = false) {
    const isDecision = name === "decisions";
    const analysis = get("suite-analysis");
    const decisions = get("suite-decisions");
    const nav = get("suite-tabs");
    if (!analysis || !decisions || !nav) return;

    const changed = decisions.hidden !== isDecision;
    if (changed) {
      if (isDecision) {
        // Distinct roles: do not carry the original agent/approval tokens into history.
        for (const id of ["agent-token", "approver-token"]) clearInput(id);
      } else {
        // Clear the authorized history session as soon as that panel is left.
        const disconnect = document.getElementById("disconnect");
        if (disconnect && !disconnect.disabled) disconnect.click();
        pendingVehicleFilter = null;
      }
    }
    analysis.hidden = isDecision;
    decisions.hidden = !isDecision;
    for (const tab of nav.querySelectorAll("[role='tab']")) {
      const selected = tab.dataset.suiteTarget === name;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
    }
    const summary = get("suite-context");
    if (summary) summary.textContent = isDecision
      ? "Registre des décisions et ordres de travail"
      : "Analyse C1, proposition et validation humaine";
    const back = get("suite-back-analysis");
    if (back) back.hidden = !isDecision;
    if (scroll) nav.scrollIntoView({ block: "start" });
    scheduleRender();
  }

  function navigate(name, scroll = false) {
    if (location.hash !== `#${name}`) location.hash = name;
    openTab(name, scroll);
  }

  function openHistoryForCurrentVehicle() {
    const vehicleId = get("vehicle")?.value || "";
    navigate("decisions", true);
    filterHistory(vehicleId);
  }

  function currentStage() {
    const vehicle = get("vehicle")?.value || "";
    const scored = Boolean(vehicle && get("score-box") && !get("score-box").hidden && get("s-value")?.textContent?.trim());
    const proposed = Boolean(scored && get("proposal") && !get("proposal").hidden && get("p-action")?.textContent?.trim());
    const orderId = get("o-order")?.textContent?.trim() || "";
    const approved = Boolean(proposed && get("order") && !get("order").hidden && orderId && orderId !== "—");
    return { vehicle, scored, proposed, approved, orderId, phase: !vehicle ? 0 : !scored ? 1 : !proposed ? 2 : !approved ? 3 : 4 };
  }

  function renderWorkflow() {
    const state = currentStage();
    const titles = [
      "Choisir un véhicule de démonstration",
      "Lancer l’analyse C1",
      "Préparer la proposition",
      "Soumettre à la validation humaine",
      "Retrouver l’ordre dans l’historique"
    ];
    const label = get("suite-workflow-title");
    const detail = get("suite-workflow-detail");
    if (label) label.textContent = titles[state.phase];
    if (detail) {
      const id = state.vehicle ? `Véhicule ${state.vehicle} · ` : "";
      detail.textContent = state.approved
        ? `${id}Ordre de travail ${state.orderId} enregistré dans la GMAO simulée.`
        : `${id}Parcours de recherche : aucune intervention réelle n’est déclenchée.`;
    }
    const progress = get("suite-progress");
    if (progress) {
      progress.style.width = `${Math.round((state.phase / 4) * 100)}%`;
      progress.setAttribute("aria-valuenow", String(state.phase));
    }
    for (const step of document.querySelectorAll("[data-workflow-step]")) {
      const index = Number(step.dataset.workflowStep);
      step.classList.toggle("is-current", index === state.phase);
      step.classList.toggle("is-complete", index < state.phase);
      if (index === state.phase) step.setAttribute("aria-current", "step");
      else step.removeAttribute("aria-current");
    }
    const follow = get("suite-review-order");
    if (follow) {
      follow.disabled = false;
      follow.textContent = state.approved
        ? "Consulter l’ordre dans le Decision Center"
        : "Consulter les décisions enregistrées";
    }
  }

  function scheduleRender() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(() => { scheduled = false; renderWorkflow(); });
  }

  function watchWorkflow() {
    const ids = ["score-box", "proposal", "order", "s-value", "p-action", "o-order"];
    for (const id of ids) {
      const target = get(id);
      if (!target) continue;
      new MutationObserver(scheduleRender).observe(target, {
        subtree: true, attributes: true, characterData: true, childList: true
      });
    }
    get("vehicle")?.addEventListener("change", () => {
      message("");
      scheduleRender();
    });
  }

  function makeWorkflow() {
    const nav = get("suite-tabs");
    if (!nav || get("suite-workflow")) return;
    const section = element("section", "suite-workflow");
    section.id = "suite-workflow";
    section.setAttribute("aria-label", "Parcours SCANIA de bout en bout");
    const container = element("div", "wrap suite-workflow-inner");
    const heading = element("div", "suite-workflow-copy");
    const kicker = element("p", "suite-kicker", "PARCOURS DE MAINTENANCE · COMPONENT X");
    const title = element("h2", "suite-workflow-title");
    title.id = "suite-workflow-title";
    const detail = element("p", "suite-workflow-detail");
    detail.id = "suite-workflow-detail";
    heading.append(kicker, title, detail);

    const actions = element("div", "suite-workflow-actions");
    const review = element("button", "suite-primary", "Consulter l’historique des décisions");
    review.type = "button";
    review.id = "suite-review-order";
    review.addEventListener("click", openHistoryForCurrentVehicle);
    const back = element("button", "suite-secondary", "Analyse du véhicule");
    back.type = "button";
    back.id = "suite-back-analysis";
    back.addEventListener("click", () => navigate("analysis", true));
    actions.append(review, back);
    const messageBox = element("p", "suite-message");
    messageBox.id = "suite-message";
    messageBox.setAttribute("role", "status");
    messageBox.setAttribute("aria-live", "polite");
    messageBox.hidden = true;
    container.append(heading, actions, messageBox);

    const journey = element("ol", "wrap suite-journey");
    const stages = [
      ["01", "Véhicule"], ["02", "C1 & SHAP"], ["03", "Proposition"],
      ["04", "Approbation"], ["05", "Historique"]
    ];
    stages.forEach(([number, name], index) => {
      const item = element("li", "suite-journey-step");
      item.dataset.workflowStep = String(index);
      item.append(element("span", "suite-stage-number", number), element("span", "suite-stage-name", name));
      journey.append(item);
    });
    const track = element("div", "suite-track");
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "4");
    track.setAttribute("aria-label", "Étape SCANIA atteinte");
    const bar = element("div", "suite-progress");
    bar.id = "suite-progress";
    track.id = "suite-progress-track";
    track.append(bar);
    section.append(container, journey, track);
    nav.after(section);
    renderWorkflow();
  }

  function addAnalysisAction() {
    const approval = document.querySelector("#suite-analysis .card-approval .actions");
    if (!approval || get("suite-inline-history")) return;
    const button = element("button", "btn btn-ghost suite-history-button", "Ouvrir l’historique du véhicule");
    button.id = "suite-inline-history";
    button.type = "button";
    button.addEventListener("click", openHistoryForCurrentVehicle);
    approval.append(button);
  }

  function getDetailVehicle() {
    const fields = get("detail-fields");
    if (!fields) return "";
    for (const field of fields.querySelectorAll(".detail-field")) {
      if (field.querySelector("dt")?.textContent?.trim() === "Véhicule") {
        return field.querySelector("dd")?.textContent?.trim() || "";
      }
    }
    return "";
  }

  function addHistoryActions() {
    const detailHeader = document.querySelector("#suite-decisions .details .section-head");
    if (detailHeader && !get("suite-from-history")) {
      const button = element("button", "secondary suite-from-history", "Revoir ce véhicule dans l’analyse");
      button.type = "button";
      button.id = "suite-from-history";
      button.addEventListener("click", () => {
        const vehicleId = getDetailVehicle();
        const select = get("vehicle");
        if (!vehicleId || !select) return;
        const option = Array.from(select.options).find((x) => x.value === vehicleId);
        if (!option) {
          message("Ce véhicule ne figure pas dans le jeu de démonstration C1 installé.", "warning");
          return;
        }
        select.value = vehicleId;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        navigate("analysis", true);
        const heading = get("h-vehicle");
        heading?.scrollIntoView({ block: "center" });
        message(`Véhicule ${vehicleId} sélectionné. Lancez l’analyse pour recalculer le score.`);
      });
      detailHeader.append(button);
    }
    const historyHeader = document.querySelector("#suite-decisions .workspace .section-head");
    if (historyHeader && !get("suite-refresh-history")) {
      const button = element("button", "secondary suite-refresh-history", "Actualiser");
      button.type = "button";
      button.id = "suite-refresh-history";
      button.addEventListener("click", () => {
        if (!isConnected()) {
          message("Connectez-vous avec le rôle approbateur pour actualiser.");
          get("access-token")?.focus();
          return;
        }
        get("filter-form")?.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      });
      historyHeader.append(button);
    }
  }

  function watchHistoryLogin() {
    const status = get("status-message");
    if (!status) return;
    const changed = () => {
      if (pendingVehicleFilter !== null && isConnected() && status.classList.contains("success")) {
        const target = pendingVehicleFilter;
        pendingVehicleFilter = null;
        filterHistory(target);
        message("");
      }
    };
    new MutationObserver(changed).observe(status, { attributes: true, childList: true, characterData: true });
  }

  function init() {
    if (!get("suite-tabs") || !get("suite-decisions")) return;
    const header = document.querySelector("body > .topbar .brand h1");
    if (header) header.textContent = "SCANIA Maintenance Intelligence";
    document.title = "SCANIA Maintenance Intelligence · Component X";
    makeWorkflow();
    addAnalysisAction();
    addHistoryActions();
    watchWorkflow();
    watchHistoryLogin();

    const nav = get("suite-tabs");
    function fromHash() {
      openTab(location.hash === "#decisions" ? "decisions" : "analysis");
    }
    for (const tab of nav.querySelectorAll("[role='tab']")) {
      tab.addEventListener("click", () => {
        navigate(tab.dataset.suiteTarget, true);
      });
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const choice = event.key === "Home" ? "analysis" :
          event.key === "End" ? "decisions" :
          tab.dataset.suiteTarget === "analysis" ? "decisions" : "analysis";
        const other = get(`suite-tab-${choice}`);
        other?.click();
        other?.focus();
      });
    }
    window.addEventListener("hashchange", fromHash);
    fromHash();
    renderWorkflow();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
