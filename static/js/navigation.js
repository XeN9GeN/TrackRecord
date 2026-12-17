(() => {
  if (window.matchMedia("(max-width: 860px)").matches) {
    document.querySelectorAll("details[data-collapse-mobile]").forEach(panel => panel.open = false);
  }

  const button = document.querySelector(".menu-toggle");
  const setOpen = open => button.setAttribute("aria-expanded", String(open));
  button.hidden = false;
  button.addEventListener("click", () => setOpen(button.getAttribute("aria-expanded") !== "true"));
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && button.getAttribute("aria-expanded") === "true" && button.offsetWidth) {
      setOpen(false);
      button.focus();
    }
  });
})();
