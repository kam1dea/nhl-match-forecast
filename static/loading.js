document.addEventListener("DOMContentLoaded", () => {
  const indicator = document.querySelector("#loading-indicator");
  if (!indicator) return;
  const text = indicator.querySelector(".loading-text");
  let updateRunning = Boolean(document.querySelector("[data-update-running]"));
  let navigating = false;
  const render = () => {
    indicator.hidden = !(updateRunning || navigating);
    text.textContent = navigating ? "Загрузка…" : "Обновление данных…";
  };
  async function checkUpdate() {
    try {
      const response = await fetch("/update/status", {cache: "no-store"});
      if (!response.ok) throw new Error("Status unavailable");
      const state = await response.json();
      const wasRunning = updateRunning;
      updateRunning = state.running === true;
      if (wasRunning && !updateRunning && location.pathname === "/update") {
        location.reload();
        return;
      }
      render();
    } catch (_) {
      // Retain the last known state and retry if the local service is unavailable.
    }
    window.setTimeout(checkUpdate, 2500);
  }
  document.addEventListener("submit", event => {
    if (event.defaultPrevented) return;
    navigating = true;
    render();
  });
  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
        link.target || link.hasAttribute("download")) return;
    const url = new URL(link.href, location.href);
    if (url.origin === location.origin && (url.pathname !== location.pathname || url.search !== location.search)) {
      navigating = true;
      render();
    }
  });
  window.addEventListener("pageshow", () => { navigating = false; render(); });
  render();
  checkUpdate();
});
