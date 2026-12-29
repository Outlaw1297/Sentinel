(() => {
  "use strict";

  const RANGES = [
    ["run", "Current run"],
    ["24h", "24 hours"],
    ["3d", "3 days"],
    ["7d", "7 days"],
  ];
  const SHOTS = [
    ["issues", "Warnings and errors"],
    ["all", "All screenshots"],
    ["none", "No screenshots"],
  ];
  const LARGE_BYTES = 1024 ** 3;

  let dialog = null;
  let ui = {};
  let preview = null;
  let previewError = "";
  let request = 0;

  function node(tag, props = {}, children = []) {
    const element = document.createElement(tag);
    Object.assign(element, props);
    element.append(...children);
    return element;
  }

  function options(rows) {
    return rows.map(([value, text]) => node("option", { value, textContent: text }));
  }

  function formatBytes(bytes) {
    const value = Number(bytes || 0);
    if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(1)} GB`;
    if (value >= 1024 ** 2) return `${(value / 1024 ** 2).toFixed(1)} MB`;
    if (value >= 1024) return `${Math.round(value / 1024)} KB`;
    return `${value} B`;
  }

  function count(value, word) {
    return `${Number(value || 0).toLocaleString()} ${word}${value === 1 ? "" : "s"}`;
  }

  function formatTime(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
  }

  function field(label, control) {
    return node("label", { className: "export-field" }, [node("span", { textContent: label }), control]);
  }

  function build() {
    ui.range = node("select", { className: "sort-select" }, options(RANGES));
    ui.account = node("select", { className: "sort-select" });
    ui.logs = node("input", { type: "checkbox", checked: true });
    ui.shots = node("select", { className: "sort-select" }, options(SHOTS));
    ui.summary = node("div", { className: "export-summary" });
    ui.summary.setAttribute("aria-live", "polite");
    ui.download = node("a", { className: "btn export-download", textContent: "Download zip", href: "#" });
    ui.download.setAttribute("download", "");
    const close = node("button", { type: "button", className: "btn btn-ghost", textContent: "Close" });

    dialog = node("dialog", { className: "export-dialog" }, [
      node("div", { className: "export-head" }, [node("strong", { textContent: "Export logs and screenshots" })]),
      node("div", { className: "export-body" }, [
        field("Time range", ui.range),
        field("Account", ui.account),
        node("label", { className: "export-check" }, [ui.logs, node("span", { textContent: "Logs and task history" })]),
        field("Screenshots", ui.shots),
        ui.summary,
      ]),
      node("div", { className: "export-actions" }, [close, ui.download]),
    ]);
    dialog.setAttribute("aria-label", "Export logs and screenshots");
    document.body.append(dialog);

    close.addEventListener("click", () => dialog.close());
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("close", () => {
      request += 1;
    });
    ui.range.addEventListener("change", loadPreview);
    ui.account.addEventListener("change", loadPreview);
    ui.logs.addEventListener("change", render);
    ui.shots.addEventListener("change", render);
    ui.download.addEventListener("click", (event) => {
      if (ui.download.getAttribute("aria-disabled") === "true") {
        event.preventDefault();
        return;
      }
      setTimeout(() => dialog.close(), 0);
    });
  }

  function query() {
    const params = new URLSearchParams({ window: ui.range.value });
    if (ui.account.value) params.set("accountId", ui.account.value);
    return params;
  }

  async function loadPreview() {
    const id = ++request;
    preview = null;
    previewError = "";
    render();
    try {
      const response = await fetch(`/api/frostguard/export/preview?${query()}`, { cache: "no-store" });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.detail || `HTTP ${response.status}`);
      if (id !== request) return;
      preview = body;
    } catch (error) {
      if (id !== request) return;
      previewError = error.message || "Could not check the export size.";
    }
    render();
  }

  function line(text, className = "") {
    return node("p", { textContent: text, className });
  }

  function render() {
    const logs = ui.logs.checked;
    const shots = ui.shots.value;
    const params = query();
    params.set("logs", String(logs));
    params.set("screenshots", shots);
    ui.download.href = `/api/frostguard/export?${params}`;

    const lines = [];
    let ready = false;
    if (!logs && shots === "none") {
      lines.push(line("Choose logs, screenshots or both."));
    } else if (previewError) {
      lines.push(line(previewError, "export-warning"));
    } else if (!preview) {
      lines.push(line("Checking what is available…"));
    } else {
      const run = preview.run;
      const span = `${formatTime(preview.from)} to ${formatTime(preview.to)}`;
      if (run) {
        const source = run.source === "uptime" ? "Since Frostguard opened" : run.active ? "Current run" : "Latest run";
        lines.push(line(`${source}: ${span}`));
      } else {
        lines.push(line(span));
      }
      let total = 0;
      let items = 0;
      if (logs) {
        total += preview.logBytes;
        items += preview.logFiles;
        lines.push(line(`${count(preview.logFiles, "log file")} · ${formatBytes(preview.logBytes)} before compression`));
      }
      if (shots !== "none") {
        const shotCount = shots === "all" ? preview.screenshots : preview.issueScreenshots;
        const shotBytes = shots === "all" ? preview.screenshotBytes : preview.issueScreenshotBytes;
        total += shotBytes;
        items += shotCount;
        lines.push(line(`${count(shotCount, "screenshot")} · ${formatBytes(shotBytes)}`));
      }
      if (total >= LARGE_BYTES) {
        lines.push(line("This is a large download. Pick one account or a shorter range to make it smaller.", "export-warning"));
      }
      ready = items > 0;
      if (!ready) lines.push(line("Nothing to export in this range."));
    }
    ui.summary.replaceChildren(...lines);
    ui.download.setAttribute("aria-disabled", String(!ready));
  }

  async function open({ window: range = "24h", accountId = "", accounts = null } = {}) {
    if (!dialog) build();
    let list = accounts;
    if (!list || !list.some((account) => /^\d+$/.test(String(account.id ?? "")))) {
      try {
        const response = await fetch("/api/frostguard/profiles", { cache: "no-store" });
        list = response.ok ? (await response.json()).profiles || [] : [];
      } catch (_error) {
        list = [];
      }
    }
    const rows = list
      .filter((account) => /^\d+$/.test(String(account.id ?? "")))
      .map((account) => [String(account.id), String(account.name || account.id)])
      .sort((a, b) => a[1].localeCompare(b[1], undefined, { sensitivity: "base" }));
    ui.account.replaceChildren(...options([["", "All accounts"], ...rows]));
    ui.account.value = rows.some(([id]) => id === String(accountId)) ? String(accountId) : "";
    ui.range.value = RANGES.some(([value]) => value === range) ? range : "24h";
    if (!dialog.open) dialog.showModal();
    loadPreview();
  }

  window.FrostguardExport = { open };
})();
