(() => {
  const loader = document.getElementById("page-loader");
  let pendingLoads = 0;
  function updateLoader() {
    if (loader) loader.hidden = pendingLoads === 0;
  }
  window.pageLoading = {
    begin() {
      pendingLoads += 1;
      updateLoader();
      let finished = false;
      return () => {
        if (finished) return;
        finished = true;
        pendingLoads = Math.max(0, pendingLoads - 1);
        updateLoader();
      };
    }
  };
  const initialLoad = window.pageLoading.begin();
  if (document.readyState === "complete") initialLoad();
  else window.addEventListener("load", initialLoad, {once:true});
  let navigationDone;
  window.addEventListener("pageshow", () => {
    navigationDone?.();
    initialLoad();
  });
  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.ctrlKey ||
        event.metaKey || event.shiftKey || event.altKey || link.hasAttribute("download") ||
        (link.target && link.target !== "_self")) return;
    const url = new URL(link.href, location.href);
    if (url.origin !== location.origin || !["http:", "https:"].includes(url.protocol) ||
        /\.(csv|xlsx|pdf)$/i.test(url.pathname) || url.hash) return;
    navigationDone?.();
    navigationDone = window.pageLoading.begin();
    window.setTimeout(() => navigationDone?.(), 20000);
  });
  document.addEventListener("submit", event => {
    if (event.defaultPrevented || event.target.target === "_blank") return;
    navigationDone?.();
    navigationDone = window.pageLoading.begin();
    window.setTimeout(() => navigationDone?.(), 20000);
  });
  const root = document.documentElement;
  const shell = document.querySelector(".shell");
  try { if (localStorage.getItem("commerceiq-navigation") === "compact") shell?.classList.add("nav-collapsed"); } catch (_) {}
  const navigation = document.querySelector(".navigation");
  if (navigation) {
    const scrollKey = "commerceiq-sidebar-scroll";
    function saveNavigationPosition() {
      try { sessionStorage.setItem(scrollKey, String(navigation.scrollTop)); } catch (_) {}
    }
    function restoreNavigationPosition() {
      let saved = null;
      try { saved = sessionStorage.getItem(scrollKey); } catch (_) {}
      if (saved !== null && Number.isFinite(Number(saved))) {
        navigation.scrollTop = Number(saved);
      } else {
        const selected = navigation.querySelector('[aria-current="page"]');
        if (selected) {
          const item = selected.getBoundingClientRect();
          const container = navigation.getBoundingClientRect();
          if (item.bottom > container.bottom) navigation.scrollTop += item.bottom - container.bottom + 8;
        }
      }
    }
    restoreNavigationPosition();
    window.addEventListener("load", restoreNavigationPosition, {once:true});
    window.addEventListener("pageshow", restoreNavigationPosition);
    navigation.addEventListener("scroll", saveNavigationPosition, {passive:true});
    navigation.addEventListener("click", saveNavigationPosition, {capture:true});
    window.addEventListener("pagehide", saveNavigationPosition);
  }
  document.getElementById("sidebar-toggle")?.addEventListener("click", () => {
    const compact = shell.classList.toggle("nav-collapsed");
    try { localStorage.setItem("commerceiq-navigation", compact ? "compact" : "expanded"); } catch (_) {}
    window.setTimeout(() => window.dispatchEvent(new Event("resize")), 50);
  });
  const theme = document.getElementById("theme-toggle");
  function themeIcon() {
    if (theme) theme.firstElementChild.className = "bi " + (root.dataset.theme === "dark" ? "bi-sun" : "bi-moon-stars");
  }
  themeIcon();
  theme?.addEventListener("click", () => {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    root.classList.toggle("dark", next === "dark");
    try { localStorage.setItem("commerceiq-theme", next); } catch (_) {}
    themeIcon();
    document.dispatchEvent(new Event("commerceiq:theme"));
  });
  for (const button of document.querySelectorAll("[data-show-password]")) {
    button.addEventListener("click", () => {
      const field = document.getElementById(button.dataset.showPassword);
      const visible = field.type === "password";
      field.type = visible ? "text" : "password";
      button.setAttribute("aria-label", visible ? "Hide password" : "Show password");
      button.firstElementChild.className = "bi " + (visible ? "bi-eye-slash" : "bi-eye");
    });
  }
  document.querySelectorAll("[data-autosubmit]").forEach(field => {
    field.addEventListener("change", () => field.form.requestSubmit());
  });
  document.querySelectorAll("[data-fullscreen]").forEach(button => {
    button.addEventListener("click", async () => {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await document.querySelector(".workspace").requestFullscreen();
      window.dispatchEvent(new Event("resize"));
    });
  });
  document.querySelectorAll("[data-page]").forEach(link => {
    const url = new URL(location.href);
    url.searchParams.set("page", link.dataset.page);
    link.href = url;
  });
  document.querySelectorAll("[data-sort]").forEach(link => {
    const url = new URL(location.href);
    const same = url.searchParams.get("sort") === link.dataset.sort;
    url.searchParams.set("sort", link.dataset.sort);
    url.searchParams.set("dir", same && url.searchParams.get("dir") === "asc" ? "desc" : "asc");
    url.searchParams.delete("page");
    link.href = url;
  });
  document.querySelectorAll("form[data-confirm]").forEach(form => {
    form.addEventListener("submit", event => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
  document.querySelectorAll("[data-print]").forEach(btn => btn.addEventListener("click", () => window.print()));
  document.querySelectorAll(".toast").forEach(el => bootstrap.Toast.getOrCreateInstance(el).show());
  if (window.jQuery) {
    window.jQuery("[data-select-all]").on("change", event => {
      window.jQuery("input[data-row-select]").prop("checked", event.target.checked);
    });
  }

  function iso(day) {
    return new Date(day.getTime() - day.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  }
  document.querySelectorAll("[data-preset]").forEach(preset => {
    const form = preset.form;
    const start = form.elements.namedItem("from");
    const end = form.elements.namedItem("to");
    if (start.value || end.value) preset.value = "custom";
    preset.addEventListener("change", () => {
      const now = new Date();
      let first = new Date(now);
      let last = new Date(now);
      switch (preset.value) {
        case "all": start.value = ""; end.value = ""; return;
        case "last7": first.setDate(first.getDate() - 6); break;
        case "last30": first.setDate(first.getDate() - 29); break;
        case "month": first.setDate(1); break;
        case "previous":
          first = new Date(now.getFullYear(), now.getMonth() - 1, 1);
          last = new Date(now.getFullYear(), now.getMonth(), 0);
          break;
        case "year": first = new Date(now.getFullYear(), 0, 1); break;
        case "custom": start.focus(); return;
      }
      start.value = iso(first);
      end.value = iso(last);
    });
    for (const field of [start, end]) field.addEventListener("change", () => { preset.value = "custom"; });
    form.querySelector("[data-filter-reset]")?.addEventListener("click", () => {
      for (const field of form.elements) {
        if (!field.name || ["company_id", "companies", "tab", "kind"].includes(field.name)) continue;
        if (field.name === "grain") field.value = "month";
        else field.value = "";
      }
      preset.value = "all";
      form.dispatchEvent(new Event("filters:reset"));
    });
  });

  const upload = document.querySelector("[data-upload]");
  if (upload) {
    const input = upload.querySelector("input[type=file]");
    const zone = upload.querySelector(".drop-zone");
    const label = upload.querySelector("[data-file-label]");
    const progress = upload.querySelector("progress");
    const error = upload.querySelector("[data-upload-error]");
    for (const name of ["dragenter", "dragover"]) zone.addEventListener(name, event => {
      event.preventDefault();
      zone.classList.add("dragging");
    });
    zone.addEventListener("dragleave", () => zone.classList.remove("dragging"));
    zone.addEventListener("drop", event => {
      event.preventDefault();
      zone.classList.remove("dragging");
      const file = event.dataTransfer.files[0];
      if (!file) return;
      const transfer = new DataTransfer();
      transfer.items.add(file);
      input.files = transfer.files;
      input.dispatchEvent(new Event("change", {bubbles:true}));
    });
    input.addEventListener("change", () => {
      const file = input.files[0];
      label.textContent = file ? file.name + " · " + new Intl.NumberFormat().format(Math.ceil(file.size / 1024)) + " KB" : "Browse for a file";
    });
    upload.addEventListener("submit", event => {
      event.preventDefault();
      const button = upload.querySelector("button[type=submit]");
      error.hidden = true;
      progress.parentElement.hidden = false;
      progress.value = 0;
      button.disabled = true;
      const xhr = new XMLHttpRequest();
      const uploadDone = window.pageLoading.begin();
      xhr.addEventListener("loadend", uploadDone, {once:true});
      xhr.open("POST", upload.action);
      xhr.setRequestHeader("X-Requested-With", "XMLHttpRequest");
      xhr.setRequestHeader("Accept", "application/json");
      xhr.responseType = "json";
      xhr.upload.addEventListener("progress", e => {
        if (e.lengthComputable) progress.value = Math.round(e.loaded / e.total * 100);
      });
      xhr.addEventListener("load", () => {
        if (xhr.status === 200 && xhr.response?.location) location.assign(xhr.response.location);
        else {
          error.textContent = xhr.response?.error || "The upload could not be read. Check the file type and upload limit.";
          error.hidden = false;
          button.disabled = false;
          progress.parentElement.hidden = true;
        }
      });
      xhr.addEventListener("error", () => {
        error.textContent = "Connection interrupted. Try uploading the file again.";
        error.hidden = false;
        button.disabled = false;
        progress.parentElement.hidden = true;
      });
      xhr.send(new FormData(upload));
    });
  }
  const importMode = document.getElementById("import-mode");
  if (importMode) {
    const confirmation = document.getElementById("replace-confirmation");
    function replace() { confirmation.hidden = importMode.value !== "replace"; }
    replace();
    importMode.addEventListener("change", replace);
  }
  const reportOptions = document.querySelector("[data-report-options]");
  if (reportOptions) {
    const kind = reportOptions.elements.namedItem("kind");
    const choices = reportOptions.querySelector("[data-compare-options]");
    function showComparison() { if (choices) choices.hidden = kind.value !== "comparison"; }
    kind.addEventListener("change", showComparison);
    showComparison();
    reportOptions.addEventListener("submit", event => {
      event.preventDefault();
      const button = event.submitter;
      if (!button?.dataset.reportUrl) return;
      const target = button.dataset.reportUrl.replace("REPORT_KIND", kind.value).replace("REPORT_FORMAT", button.value);
      const params = new URLSearchParams();
      for (const [key, value] of new FormData(reportOptions)) {
        if (key !== "kind" && value && (key !== "companies" || kind.value === "comparison")) params.append(key, value);
      }
      if (button.value === "print") window.open(target + "?" + params, "_blank", "noopener");
      else location.assign(target + "?" + params);
    });
  }
  const liveRecords = document.querySelector("[data-live-records]");
  if (liveRecords) {
    let refreshing = false;
    const baseline = liveRecords.textContent.replace(/\s+/g, " ").trim();
    window.setInterval(async () => {
      if (document.hidden || refreshing ||
          document.activeElement?.matches("input, select, textarea") ||
          document.querySelector("input[data-row-select]:checked")) return;
      refreshing = true;
      try {
        const response = await fetch(location.href, {cache:"no-store"});
        if (!response.ok || response.redirected) return;
        const next = new DOMParser().parseFromString(await response.text(), "text/html")
          .querySelector("[data-live-records]");
        if (next && next.textContent.replace(/\s+/g, " ").trim() !== baseline) location.reload();
      } catch (_) {
        // The next scheduled refresh retries after a temporary connection failure.
      } finally {
        refreshing = false;
      }
    }, 5000);
  }
})();
