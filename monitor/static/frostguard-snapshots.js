(() => {
  const PAGE = 48;
  const byId = (id) => document.getElementById(id);
  const panel = byId("snapshot-panel");
  const grid = byId("snapshot-grid");
  const categorySelect = byId("snapshot-category");
  const moreButton = byId("snapshot-more");
  const refreshButton = byId("snapshot-refresh");
  const summary = byId("log-summary");
  const viewer = byId("snapshot-viewer");
  const viewerImage = byId("snapshot-viewer-image");
  const viewerTitle = byId("snapshot-viewer-title");
  const viewerMessage = byId("snapshot-viewer-message");
  const openLink = byId("snapshot-open");
  const prevButton = byId("snapshot-prev");
  const nextButton = byId("snapshot-next");

  const state = {
    visible: false,
    filters: { profileId: "", query: "", category: "" },
    loadedKey: null,
    items: [],
    total: 0,
    folderTotal: 0,
    request: 0,
    timer: 0,
    loading: false,
    viewerIndex: -1,
    viewerPath: "",
  };

  function imageUrl(path, thumb = false) {
    return `/api/frostguard/snapshots/image?path=${encodeURIComponent(path)}${thumb ? "&thumb=true" : ""}`;
  }

  function when(value) {
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  }

  function filterKey() {
    const { profileId, query, category } = state.filters;
    return JSON.stringify([profileId, query, category]);
  }

  function renderSummary() {
    if (!state.visible || !summary) return;
    if (state.loading && !state.items.length) {
      summary.textContent = "Loading debug screenshots…";
      return;
    }
    const shown = state.items.length.toLocaleString();
    const total = state.total.toLocaleString();
    const folder = state.folderTotal !== state.total ? ` · ${state.folderTotal.toLocaleString()} in folder` : "";
    summary.textContent = `${shown} of ${total} debug screenshots${folder} · logs/snapshot`;
  }

  function card(item, index) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "snapshot-card";
    button.dataset.index = String(index);
    const image = document.createElement("img");
    image.loading = "lazy";
    image.decoding = "async";
    image.alt = `${item.category} ${item.label}`.trim();
    image.src = imageUrl(item.path, true);
    const meta = document.createElement("span");
    meta.className = "snapshot-card-meta";
    const title = document.createElement("strong");
    title.textContent = item.category || "screenshot";
    const account = document.createElement("span");
    account.textContent = item.account;
    const label = document.createElement("span");
    label.textContent = item.label;
    const time = document.createElement("span");
    time.className = "snapshot-card-time";
    time.textContent = when(item.capturedAt);
    meta.append(title, account, label, time);
    button.append(image, meta);
    return button;
  }

  function renderCategories(categories) {
    const current = state.filters.category;
    const options = [new Option("All tasks", "")];
    for (const row of categories) {
      if (row.name) options.push(new Option(`${row.name} (${row.count.toLocaleString()})`, row.name));
    }
    if (current && !categories.some((row) => row.name === current)) options.push(new Option(`${current} (0)`, current));
    categorySelect.replaceChildren(...options);
    categorySelect.value = current;
  }

  function message(text) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = text;
    grid.replaceChildren(empty);
  }

  async function load({ append = false, fresh = false } = {}) {
    const request = ++state.request;
    const offset = append ? state.items.length : 0;
    state.loadedKey = filterKey();
    state.loading = true;
    if (!append) {
      state.items = [];
      message("Loading debug screenshots…");
      moreButton.classList.add("hidden");
    }
    moreButton.disabled = true;
    renderSummary();
    const params = new URLSearchParams({
      profileId: state.filters.profileId,
      category: state.filters.category,
      q: state.filters.query,
      offset: String(offset),
      limit: String(PAGE),
    });
    if (fresh) params.set("fresh", "true");
    try {
      const response = await fetch(`/api/frostguard/snapshots?${params}`, { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      if (request !== state.request) return;
      state.loading = false;
      state.total = data.total || 0;
      state.folderTotal = data.folderTotal || 0;
      renderCategories(data.categories || []);
      if (!append) grid.replaceChildren();
      for (const item of data.items || []) {
        state.items.push(item);
        grid.append(card(item, state.items.length - 1));
      }
      if (!state.items.length) message("No debug screenshots match.");
      moreButton.classList.toggle("hidden", state.items.length >= state.total);
      renderSummary();
    } catch (error) {
      if (request !== state.request) return;
      state.loading = false;
      state.loadedKey = null;
      if (!append) message(`Could not load debug screenshots: ${error.message}`);
      if (summary) summary.textContent = "Debug screenshots unavailable";
    } finally {
      if (request === state.request) moreButton.disabled = false;
    }
  }

  function setVisible(visible) {
    state.visible = visible;
    panel.classList.toggle("hidden", !visible);
    if (!visible) {
      clearTimeout(state.timer);
      state.loadedKey = null;
      state.request += 1;
      state.loading = false;
    }
  }

  function update({ profileId = "", query = "" }) {
    const trimmed = query.trim();
    const queryChanged = trimmed !== state.filters.query;
    state.filters.profileId = profileId;
    state.filters.query = trimmed;
    if (filterKey() === state.loadedKey) {
      renderSummary();
      return;
    }
    clearTimeout(state.timer);
    if (queryChanged) {
      state.timer = setTimeout(() => load(), 300);
    } else {
      load();
    }
  }

  function setTitle(item) {
    viewerTitle.textContent = [item.category, item.account, item.label, when(item.capturedAt)].filter(Boolean).join(" · ");
  }

  async function open(path, { index = -1, context = "" } = {}) {
    state.viewerIndex = index;
    state.viewerPath = path;
    const item = index >= 0 ? state.items[index] : null;
    if (item) setTitle(item);
    else viewerTitle.textContent = path;
    viewerImage.classList.remove("hidden");
    viewerImage.src = imageUrl(path);
    openLink.href = imageUrl(path);
    viewerMessage.textContent = context;
    prevButton.classList.toggle("hidden", index < 0);
    nextButton.classList.toggle("hidden", index < 0);
    prevButton.disabled = index <= 0;
    nextButton.disabled = index < 0 || index >= state.items.length - 1;
    if (!viewer.open) viewer.showModal();
    try {
      const response = await fetch(`/api/frostguard/snapshots/detail?path=${encodeURIComponent(path)}`);
      if (state.viewerPath !== path) return;
      if (response.status === 404) {
        viewerImage.classList.add("hidden");
        viewerMessage.textContent = "This screenshot is no longer in the snapshot folder.";
        return;
      }
      if (!response.ok) return;
      const detail = await response.json();
      if (state.viewerPath !== path) return;
      setTitle(detail);
      if (detail.log) viewerMessage.textContent = `[${detail.log.level}] ${detail.log.message}`;
      else if (!context) viewerMessage.textContent = "No matching log line found.";
    } catch {
      /* The image is still shown without its log line. */
    }
  }

  function step(delta) {
    const next = state.viewerIndex + delta;
    if (state.viewerIndex < 0 || next < 0 || next >= state.items.length) return;
    open(state.items[next].path, { index: next });
  }

  categorySelect.addEventListener("change", () => {
    state.filters.category = categorySelect.value;
    load();
  });
  refreshButton.addEventListener("click", () => load({ fresh: true }));
  moreButton.addEventListener("click", () => load({ append: true }));
  grid.addEventListener("click", (event) => {
    const button = event.target.closest(".snapshot-card");
    if (!button) return;
    const index = Number(button.dataset.index);
    open(state.items[index].path, { index });
  });
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("[data-snapshot-path]");
    if (!link || event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    open(link.dataset.snapshotPath, { context: link.closest(".message")?.textContent || "" });
  });
  prevButton.addEventListener("click", () => step(-1));
  nextButton.addEventListener("click", () => step(1));
  byId("snapshot-close").addEventListener("click", () => viewer.close());
  viewer.addEventListener("click", (event) => {
    if (event.target === viewer) viewer.close();
  });
  viewer.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") step(-1);
    if (event.key === "ArrowRight") step(1);
  });
  viewer.addEventListener("close", () => {
    state.viewerPath = "";
    viewerImage.removeAttribute("src");
  });

  window.FrostguardSnapshots = { imageUrl, setVisible, update, open };

  navigator.serviceWorker?.addEventListener("message", (event) => {
    if (event.data?.type !== "open-snapshot" || !event.data.path) return;
    event.ports[0]?.postMessage({ ok: true });
    open(event.data.path);
  });
  navigator.serviceWorker?.startMessages?.();

  const params = new URLSearchParams(window.location.search);
  const linked = params.get("snapshot");
  if (linked) {
    params.delete("snapshot");
    const rest = params.toString();
    window.history.replaceState(window.history.state, "", `${window.location.pathname}${rest ? `?${rest}` : ""}${window.location.hash}`);
    open(linked);
  }
})();
