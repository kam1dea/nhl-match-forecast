document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("#fixture-form");
  const floating = document.querySelector("#floating-predict");
  if (!form || !floating) return;
  const update = () => {
    floating.hidden = !form.querySelector('input[name="game_id"]:checked');
  };
  form.addEventListener("change", update);
  document.addEventListener("click", event => {
    if (event.target.closest(".fixture-row") || event.target.closest("#floating-predict")) return;
    const selected = form.querySelector('input[name="game_id"]:checked');
    if (selected) {
      selected.checked = false;
      update();
    }
  });
  update();
});
