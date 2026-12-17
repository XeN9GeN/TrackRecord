"use strict";

{
  const toggle = document.querySelector(".admin-filter-toggle");
  if (toggle) {
    toggle.hidden = false;
    toggle.addEventListener("click", () => {
      toggle.setAttribute("aria-expanded", String(toggle.getAttribute("aria-expanded") !== "true"));
    });
  }

  // Reuse localized column titles for compact rows. Keep sorting and bulk actions available.
  const table = document.querySelector("#result_list");
  if (table) {
    const labels = Array.from(table.tHead.rows[0].cells, cell => cell.querySelector(".text").textContent.trim());
    for (const row of table.tBodies[0].rows) {
      Array.from(row.cells).forEach((cell, index) => {
        if (cell.tagName === "TD" && labels[index] && cell.colSpan === 1) {
          cell.dataset.label = labels[index];
        }
      });
    }
    table.classList.add("compact-ready");
  }
}
