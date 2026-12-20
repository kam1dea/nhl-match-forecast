document.addEventListener("DOMContentLoaded", () => {
  const pickers = [...document.querySelectorAll(".team-picker")];
  for (const picker of pickers) {
    const select = picker.querySelector("select");
    const menu = picker.querySelector("details");
    const selected = picker.querySelector(".team-picker-selected");
    const error = picker.querySelector(".team-picker-error");
    const summary = menu.querySelector("summary");
    select.required = false;
    select.hidden = true;
    menu.hidden = false;
    picker.querySelectorAll(".team-picker-option").forEach(button => {
      button.addEventListener("click", () => {
        select.value = button.dataset.team;
        selected.replaceChildren(...[...button.childNodes].map(node => node.cloneNode(true)));
        picker.querySelectorAll(".team-picker-option").forEach(option => option.removeAttribute("aria-current"));
        button.setAttribute("aria-current", "true");
        error.hidden = true;
        menu.open = false;
        summary.focus();
        select.dispatchEvent(new Event("change", {bubbles:true}));
      });
    });
    menu.addEventListener("toggle", () => {
      if (menu.open) {
        for (const other of pickers) {
          if (other !== picker) other.querySelector("details").open = false;
        }
      }
    });
  }
  const form = pickers[0]?.closest("form");
  if (form) form.addEventListener("submit", event => {
    const invalid = pickers.filter(picker => !picker.querySelector("select").value);
    if (invalid.length) {
      event.preventDefault();
      invalid.forEach(picker => { picker.querySelector(".team-picker-error").hidden = false; });
      invalid[0].querySelector("details").open = true;
      invalid[0].querySelector("summary").focus();
    }
  });
  document.addEventListener("click", event => {
    for (const picker of pickers) {
      if (!picker.contains(event.target)) picker.querySelector("details").open = false;
    }
  });
});
