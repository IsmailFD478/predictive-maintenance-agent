/* Navigation between the analysis and the authorized decision register. */
(() => {
  "use strict";

  const get = (id) => document.getElementById(id);
  let pendingHistory = null;

  function message(text, kind = "info") {
    const area = get("suite-message");
    area.textContent = text;
    area.dataset.kind = kind;
    area.hidden = !text;
  }

  function isConnected() {
    return !document.getElementById("disconnect").disabled;
  }

  function filterHistory(vehicleId) {
    get("vehicle-filter").value = vehicleId;
    get("status-filter").value = "";
    get("filter-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
  }

  function openTab(name, focus = false) {
    const history = name === "decisions";
    if (history && !get("suite-analysis").hidden) {
      for (const id of ["agent-token", "approver-token"]) get(id).value = "";
    }
    get("suite-analysis").hidden = history;
    get("suite-decisions").hidden = !history;
    if (!history && window.ScaniaWizard) {
      const match = /^#step-([1-4])$/.exec(location.hash);
      window.ScaniaWizard.goToStep(match ? Number(match[1]) : 1, { updateHash: false });
    }
    for (const tab of get("suite-tabs").querySelectorAll("[role='tab']")) {
      const selected = tab.dataset.suiteTarget === name;
      tab.setAttribute("aria-selected", String(selected));
      tab.tabIndex = selected ? 0 : -1;
      if (selected && focus) tab.focus();
    }
  }

  function navigate(name) {
    // Keep both panels mounted (including form values and the current decision).
    if (name === "analysis") {
      const current = window.ScaniaWizard?.getState?.().wizardStep;
      const target = current >= 1 && current <= 4 ? `#step-${current}` : "#step-1";
      if (location.hash !== target) location.hash = target;
      else openTab(name, true);
      return;
    }
    if (location.hash !== `#${name}`) location.hash = name;
    openTab(name, true);
    window.scrollTo(0, 0);
  }

  function applyHistory({ vehicle, draft }) {
    filterHistory(vehicle);
    if (draft) get("suite-decisions").dispatchEvent(new CustomEvent("scania:decision-open", {
      detail: draft,
    }));
  }

  function openHistoryForCurrentVehicle() {
    const vehicle = get("vehicle").value;
    const draft = get("order").dataset.approvedDraft;
    navigate("decisions");
    if (isConnected()) applyHistory({ vehicle, draft });
    else {
      get("vehicle-filter").value = vehicle;
      get("status-filter").value = "";
      pendingHistory = { vehicle, draft };
      message("");
      get("access-token").focus();
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const nav = get("suite-tabs");
    if (!nav) return;
    const fromHash = () => {
      const isHistory = location.hash === "#decisions" || (!location.hash && location.pathname === "/decision-center");
      openTab(isHistory ? "decisions" : "analysis");
      if (!isHistory) window.dispatchEvent(new CustomEvent("scania:wizard-hash", { detail: location.hash }));
    };

    get("suite-review-order").addEventListener("click", openHistoryForCurrentVehicle);
    get("suite-inline-history").addEventListener("click", openHistoryForCurrentVehicle);
    get("suite-decisions").addEventListener("scania:history-access", (event) => {
      get("history-role").hidden = !event.detail;
      if (!event.detail || !pendingHistory) return;
      const target = pendingHistory;
      pendingHistory = null;
      message("");
      applyHistory(target);
    });
    get("suite-decisions").addEventListener("scania:decision-viewed", (event) => {
      if (event.detail === get("t-draft").textContent) setStep(5, "done", "Décision consultée");
    });

    const back = get("suite-from-history");
    back.addEventListener("click", () => {
      const id = back.dataset.vehicle;
      const select = get("vehicle");
      if (![...select.options].some((option) => option.value === id && id)) {
        message("Ce véhicule ne figure pas dans le jeu de démonstration C1 installé.", "warning");
        return;
      }
      if (select.value !== id) {
        select.value = id;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      message("");
      navigate("analysis");
      select.focus();
    });

    for (const tab of nav.querySelectorAll("[role='tab']")) {
      tab.addEventListener("click", () => {
        message("");
        navigate(tab.dataset.suiteTarget);
      });
      tab.addEventListener("keydown", (event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        event.preventDefault();
        const name = event.key === "Home" ? "analysis" : event.key === "End" ? "decisions"
          : tab.dataset.suiteTarget === "analysis" ? "decisions" : "analysis";
        navigate(name);
      });
    }
    window.addEventListener("hashchange", fromHash);
    fromHash();
  });
})();
