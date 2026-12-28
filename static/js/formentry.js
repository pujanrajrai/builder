/* Entry editor: image pickers, filter for long pick lists (rich text: richtext.js). */
(() => {
  "use strict";
  // image field: show the chosen image
  document.querySelectorAll("[data-image-pick]").forEach((sel) => {
    const prev = sel.parentNode.querySelector("[data-image-preview]");
    const show = () => {
      const url = sel.selectedOptions[0] && sel.selectedOptions[0].dataset.url;
      prev.classList.toggle("hidden", !url);
      if (url) prev.src = url;
    };
    sel.addEventListener("change", show);
    show();
  });

  // long pick lists: filter
  document.querySelectorAll("[data-pick-filter]").forEach((input) => {
    const items = input.closest("[data-pick-many]").querySelectorAll("[data-pick-item]");
    input.addEventListener("input", () => {
      const q = input.value.trim().toLowerCase();
      items.forEach((it) => { it.hidden = q && !it.textContent.toLowerCase().includes(q); });
    });
  });
})();
