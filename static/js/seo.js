/* SEO fields: character counters and a live Google result preview. */
(() => {
  const byId = (id) => document.getElementById(id);
  document.querySelectorAll("[data-count-for]").forEach((c) => {
    const el = byId(c.dataset.countFor), max = +c.dataset.max;
    if (!el) return;
    const update = () => {
      const n = el.value.length;
      c.textContent = `${n} / ${max}`;
      c.classList.toggle("text-amber-600", n > max);
      c.title = n > max ? "Search engines cut off longer text" : "";
    };
    el.addEventListener("input", update);
    update();
  });

  document.querySelectorAll("[data-serp]").forEach((box) => {
    const els = (k) => (box.dataset[k] || "").split(" ").filter(Boolean).map(byId).filter(Boolean);
    const titles = els("titleFrom"), descs = els("descFrom"), sites = els("siteFrom"), paths = els("pathFrom");
    const suffix = box.dataset.suffix || "";
    const out = (k) => box.querySelector(`[data-serp-${k}]`);
    const update = () => {
      if (titles.length) {
        const own = titles[0].value.trim();
        let t = own || (titles[1] ? titles[1].value.trim() : "");
        const brand = suffix.replace(/^[\s|\-–—·:]+|[\s|\-–—·:]+$/g, "");
        if (!own && brand && t && !t.toLowerCase().includes(brand.toLowerCase())) t += suffix;
        out("title").textContent = t || box.dataset.titleFallback || "Untitled";
      }
      if (descs.length) {
        out("desc").textContent = descs.map((e) => e.value.trim()).find(Boolean)
          || box.dataset.descFallback || "Google will pick some text from the page.";
      }
      if (sites.length) out("site").textContent = sites[0].value.trim() || "Your site";
      if (paths.length) {
        const p = paths[0].value.trim();
        out("url").textContent = (box.dataset.base || "") + (p && p !== "/" ? p.replace(/\/\*$/, "/…") : "");
      }
    };
    [...titles, ...descs, ...sites, ...paths].forEach((e) => e.addEventListener("input", update));
    update();
  });
})();

/* "When someone shares the link" card, and the favicon in the Google preview: live from the pickers. */
(() => {
  const byId = (id) => document.getElementById(id);
  const picked = (id) => {
    const sel = byId(id), opt = sel && sel.selectedOptions[0];
    return (opt && opt.value && opt.dataset.url) || "";
  };
  document.querySelectorAll("[data-share-card]").forEach((card) => {
    const d = card.dataset, ids = (k) => (d[k] || "").split(" ").filter(Boolean);
    const img = card.querySelector("[data-share-img]"), empty = card.querySelector("[data-share-empty]");
    const note = card.querySelector("[data-share-logo-note]");
    const update = () => {
      let url = "";
      for (const id of ids("imageFrom")) if ((url = picked(id))) break;
      const logo = ids("imageFrom").includes("id_logo") ? picked("id_logo") : d.logo;
      url = url || d.imageFallback || "";
      const isLogo = !!url && url === logo;
      img.classList.toggle("hidden", !url);
      empty.classList.toggle("hidden", !!url);
      img.classList.toggle("object-contain", isLogo);
      img.classList.toggle("p-8", isLogo);
      img.classList.toggle("object-cover", !isLogo);
      if (url && img.getAttribute("src") !== url) img.src = url;
      note.classList.toggle("hidden", !isLogo);
      const t = ids("titleFrom").map((id) => byId(id)).filter(Boolean).map((e) => e.value.trim()).find(Boolean);
      const de = ids("descFrom").map((id) => byId(id)).filter(Boolean).map((e) => e.value.trim()).find(Boolean);
      card.querySelector("[data-share-title]").textContent = t || d.titleFallback || "Untitled";
      card.querySelector("[data-share-desc]").textContent = de || d.descFallback || "";
    };
    [...ids("imageFrom"), ...ids("titleFrom"), ...ids("descFrom")].map(byId).filter(Boolean)
      .forEach((e) => { e.addEventListener("change", update); e.addEventListener("input", update); });
    update();
  });

  // Google preview favicon on the SEO page: favicon, else logo, else the letter icon.
  const fav = byId("id_favicon"), box = document.querySelector("[data-serp-favicon]");
  if (fav && box) {
    const img = box.querySelector("img");
    const update = () => { img.src = picked("id_favicon") || picked("id_logo") || box.dataset.letter; };
    [fav, byId("id_logo")].filter(Boolean).forEach((e) => e.addEventListener("change", update));
    update();
  }
})();

/* Page editor: the Content panel of "/x/*" pages. */
(() => {
  const card = document.querySelector("[data-source-card]");
  const data = document.getElementById("source-forms");
  if (!card || !data) return;
  const forms = JSON.parse(data.textContent);
  const path = document.getElementById("id_path"), formSel = document.getElementById("id_source_form");
  const fieldSel = card.querySelector("[data-source-field]"), tokens = card.querySelector("[data-source-tokens]");
  const example = card.querySelector("[data-source-example]");
  const wild = () => (path && !path.disabled ? path.value.trim() : "").endsWith("/*");
  const render = () => {
    card.classList.toggle("hidden", !wild());
    const f = forms[formSel.value];
    const keep = fieldSel.value || fieldSel.dataset.value;
    fieldSel.replaceChildren();
    tokens.replaceChildren();
    fieldSel.disabled = !f;
    if (!f) {
      fieldSel.append(new Option("—", ""));
      tokens.append(Object.assign(document.createElement("span"), { className: "px-1 text-xs text-stone-500", textContent: "Pick a form to see what you can put in." }));
      if (example) example.textContent = "The page's own script decides what to show.";
      return;
    }
    f.slugs.forEach((x) => fieldSel.append(new Option(`${x.label} (${x.key})`, x.key, false, x.key === keep)));
    if (!f.slugs.length) fieldSel.append(new Option("No public slug field", ""));
    f.tokens.forEach((t) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "rounded-md bg-white px-2 py-1 font-mono text-[11px] text-stone-700 ring-1 ring-stone-200 hover:text-indigo-600 hover:ring-indigo-300";
      b.textContent = t.token;
      b.title = `${t.label}: click to copy`;
      b.addEventListener("click", () => { navigator.clipboard && navigator.clipboard.writeText(t.token); b.classList.add("text-emerald-700"); setTimeout(() => b.classList.remove("text-emerald-700"), 900); });
      tokens.append(b);
    });
    if (example) {
      const base = path.value.trim().replace(/\/\*$/, "");
      example.textContent = f.public
        ? `Like ${base}/my-first-post. Only entries you make public are shown.`
        : `Turn on “Show entries publicly” in ${f.name} first.`;
      example.classList.toggle("text-amber-700", !f.public);
    }
  };
  [path, formSel].forEach((e) => e && e.addEventListener("input", render));
  formSel.addEventListener("change", render);
  render();
})();
