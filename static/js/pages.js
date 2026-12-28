/* Pages list: search, status filters, and folding the pages under a parent. */
(() => {
  const root = document.querySelector("[data-pages]");
  if (!root) return;
  const rows = [...root.querySelectorAll("[data-row]")];
  const search = root.querySelector("[data-page-search]");
  const chips = [...root.querySelectorAll("[data-filter]")];
  const none = root.querySelector("[data-no-match]");
  const shown = root.querySelector("[data-shown]");
  const KEY = "siteadmin:pages:folded";
  let folded = new Set();
  try { folded = new Set(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch {}
  let status = "";

  const apply = () => {
    const q = search.value.trim().toLowerCase();
    const filtering = q || status;
    let n = 0;
    rows.forEach((r) => {
      const match = (!q || r.dataset.search.includes(q)) && (!status || r.dataset.status === status);
      // folded children stay hidden unless a search or filter is looking for them
      const hiddenByFold = !filtering && r.dataset.parent && folded.has(r.dataset.parent);
      const show = match && !hiddenByFold;
      r.hidden = !show;
      if (match) n += 1;
    });
    root.querySelectorAll("[data-toggle-children]").forEach((b) => {
      const open = filtering || !folded.has(b.dataset.toggleChildren);
      b.setAttribute("aria-expanded", String(!!open));
      b.querySelector("svg").style.transform = open ? "" : "rotate(-90deg)";
    });
    if (none) none.classList.toggle("hidden", n > 0);
    if (shown) shown.textContent = filtering ? `${n} of ${rows.length} pages` : `${rows.length} page${rows.length === 1 ? "" : "s"}`;
  };

  search.addEventListener("input", apply);
  chips.forEach((c) => c.addEventListener("click", () => {
    status = c.dataset.filter;
    chips.forEach((x) => x.setAttribute("aria-pressed", String(x === c)));
    apply();
  }));
  root.addEventListener("click", (e) => {
    const b = e.target.closest("[data-toggle-children]");
    if (b) {
      const p = b.dataset.toggleChildren;
      folded.has(p) ? folded.delete(p) : folded.add(p);
      try { localStorage.setItem(KEY, JSON.stringify([...folded])); } catch {}
      apply();
    }
    if (e.target.closest("[data-clear]")) {
      search.value = ""; status = "";
      chips.forEach((x, i) => x.setAttribute("aria-pressed", String(i === 0)));
      apply();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/input|textarea|select/i.test(document.activeElement.tagName)) { e.preventDefault(); search.focus(); }
    if (e.key === "Escape" && document.activeElement === search) { search.value = ""; apply(); search.blur(); }
  });
  apply();
})();
