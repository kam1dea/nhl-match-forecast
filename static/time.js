document.addEventListener("DOMContentLoaded", () => {
  const selector = document.querySelector("#display-zone");
  if (!selector) return;
  const known = new Set([...selector.options].map(option => option.value));
  if (typeof Intl.supportedValuesOf === "function") {
    const group = document.createElement("optgroup");
    group.label = "Другие города";
    for (const zone of Intl.supportedValuesOf("timeZone")) {
      if (known.has(zone)) continue;
      const option = document.createElement("option");
      option.value = zone;
      option.textContent = zone.replaceAll("_", " ");
      group.append(option);
    }
    selector.append(group);
  }
  // Offsets are calculated for the current date, so seasonal clock changes
  // are reflected in the selector rather than being hard-coded.
  const deviceZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  for (const option of selector.options) {
    const zone = option.value || deviceZone;
    try {
      const parts = new Intl.DateTimeFormat("en-US", {
        timeZone: zone, timeZoneName: "shortOffset"
      }).formatToParts(new Date());
      const offset = parts.find(part => part.type === "timeZoneName")?.value;
      if (offset && /^GMT(?:[+-].*)?$/.test(offset)) {
        option.textContent += ` · ${offset === "GMT" ? "UTC +0" : offset.replace("GMT", "UTC ")}`;
      }
    } catch (_) {
      // Keep the zone name if the browser cannot determine its offset.
    }
  }
  try { selector.value = localStorage.getItem("nhl-display-zone") || ""; } catch (_) {}
  function update() {
    const options = {day:"2-digit", month:"2-digit", year:"numeric", hour:"2-digit", minute:"2-digit", hour12:false};
    if (selector.value) options.timeZone = selector.value;
    const formatter = new Intl.DateTimeFormat("ru-RU", options);
    const clock = new Intl.DateTimeFormat("ru-RU", {hour:"2-digit", minute:"2-digit", hour12:false, ...(selector.value ? {timeZone:selector.value} : {})});
    function regroup(container, rowSelector, sectionClass, titleClass, listClass) {
      if (!container) return;
      const zone = selector.value ? {timeZone:selector.value} : {};
      const dateKey = new Intl.DateTimeFormat("sv-SE", {year:"numeric", month:"2-digit", day:"2-digit", ...zone});
      const dateTitle = new Intl.DateTimeFormat("ru-RU", {weekday:"long", day:"numeric", month:"long", year:"numeric", ...zone});
      const rows = [...container.querySelectorAll(rowSelector)].sort((a,b) => Date.parse(a.dataset.matchUtc)-Date.parse(b.dataset.matchUtc));
      container.replaceChildren();
      const sections = new Map();
      for (const row of rows) {
        const date = new Date(row.dataset.matchUtc);
        const key = dateKey.format(date);
        if (!sections.has(key)) {
          const section = document.createElement("section");
          section.className = sectionClass;
          const title = document.createElement("h3");
          title.className = titleClass;
          title.textContent = dateTitle.format(date);
          const list = document.createElement("div");
          list.className = listClass;
          section.append(title, list);
          container.append(section);
          sections.set(key, list);
        }
        sections.get(key).append(row);
      }
    }
    regroup(document.querySelector("#fixtures"), ".fixture-row", "fixture-day", "fixture-date", "fixture-list");
    regroup(document.querySelector("#history-matches"), ".history-card", "history-day", "history-date", "history-list");
    document.querySelectorAll("[data-utc]").forEach(element => {
      const date = new Date(element.dataset.utc);
      if (Number.isNaN(date.getTime())) return;
      const time = element.dataset.format === "clock" ? clock.format(date) : formatter.format(date);
      element.textContent = element.dataset.label ? `${element.dataset.label} · ${time}` : time;
    });
  }
  selector.addEventListener("change", () => {
    try { localStorage.setItem("nhl-display-zone", selector.value); } catch (_) {}
    update();
  });
  update();
});
