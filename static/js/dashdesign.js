/* Design dashboard: pick Default or My own design; add, arrange, size and set up widgets.
   The widget list is posted as JSON (the server checks every value: apps/sitebuilder/dashboard.py). */
(() => {
  "use strict";
  const form = document.querySelector("[data-dash-form]");
  const cfgEl = document.getElementById("dash-design");
  if (!form || !cfgEl) return;
  const D = JSON.parse(cfgEl.textContent);
  const list = form.querySelector("[data-dash-list]");
  const menu = form.querySelector("[data-dash-menu]");
  const addBtn = form.querySelector("[data-dash-add]");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const TYPE = Object.fromEntries(D.types.map((t) => [t.type, t]));
  const SPAN = { third: "lg:col-span-2", half: "lg:col-span-3", two_thirds: "lg:col-span-4", full: "lg:col-span-6" };
  const SIZE_NAME = { third: "Small", half: "Half", two_thirds: "Large", full: "Full width" };
  const DOT = { indigo: "bg-indigo-500", emerald: "bg-emerald-500", amber: "bg-amber-500", rose: "bg-rose-500", sky: "bg-sky-500", stone: "bg-stone-400" };
  let widgets = (D.widgets || []).map((w) => ({ ...w }));
  let open = -1;
  let dirty = false;

  const defaults = (type) => {
    const first = D.forms[0] ? D.forms[0].slug : "all";
    return {
      stat: { form: "all", period: "7d", filter: "all", color: "indigo" },
      chart: { form: "all", days: 30, color: "indigo" },
      recent: { form: first, limit: 5 },
      links: { links: [{ label: "See all data", url: "/admin/data/" }] },
      note: { text: "", color: "amber" },
      html: { html: '<div style="padding:16px">\n  <h3 style="margin:0">Hello!</h3>\n  <p>Write any HTML, CSS and JavaScript here.</p>\n</div>', height: 240 },
    }[type] || {};
  };

  // ------------------------------------------------------------------ field builders
  const opt = (pairs, cur) => pairs.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(cur) ? "selected" : ""}>${esc(l)}</option>`).join("");
  const formOpts = (cur, allowAll = true) => opt([...(allowAll ? [["all", "All forms"]] : []), ...D.forms.map((f) => [f.slug, f.name])], cur);
  const field = (label, html, wide) => `<label class="block ${wide ? "sm:col-span-2" : ""}"><span class="mb-1 block text-xs font-semibold text-stone-600">${label}</span>${html}</label>`;
  const sel = (k, options) => `<select class="input py-2 text-sm" data-k="${k}">${options}</select>`;
  const colors = (cur) => `<div class="flex gap-1.5" role="radiogroup" aria-label="Colour">${D.colors.map((c) =>
    `<button type="button" role="radio" aria-checked="${c === cur}" aria-label="${c}" data-color="${c}" class="size-7 rounded-full ${DOT[c]} ring-offset-2 ${c === cur ? "ring-2 ring-stone-900" : "hover:ring-2 hover:ring-stone-300"}"></button>`).join("")}</div>`;

  const settings = (w) => {
    const rows = [field("Title", `<input class="input py-2 text-sm" data-k="title" maxlength="80" value="${esc(w.title)}" placeholder="${esc(TYPE[w.type].name)}">`),
      field("Size", sel("size", opt(D.sizes.map((s) => [s, SIZE_NAME[s]]), w.size)))];
    if (w.type === "stat") {
      rows.push(field("Count entries of", sel("form", formOpts(w.form))), field("Which entries", sel("filter", opt(Object.entries(D.filters), w.filter))),
        field("Period", sel("period", opt(Object.entries(D.periods), w.period))), field("Colour", colors(w.color)));
    } else if (w.type === "chart") {
      rows.push(field("Entries of", sel("form", formOpts(w.form))), field("Days", sel("days", opt(D.days.map((d) => [d, `Last ${d} days`]), w.days))), field("Colour", colors(w.color)));
    } else if (w.type === "recent") {
      rows.push(field("Form", sel("form", formOpts(w.form))), field("How many", sel("limit", opt([3, 5, 8, 10, 15, 20].map((n) => [n, `${n} entries`]), w.limit))));
    } else if (w.type === "note") {
      rows.push(field("Colour", colors(w.color)), field("Text", `<textarea class="input min-h-24 text-sm" data-k="text" maxlength="2000">${esc(w.text)}</textarea>`, true));
    } else if (w.type === "links") {
      rows.push(`<div class="sm:col-span-2"><span class="mb-1 block text-xs font-semibold text-stone-600">Links</span><div class="space-y-2" data-links>${(w.links || []).map((l, i) =>
        `<div class="flex gap-2"><input class="input py-2 text-sm" placeholder="Label" maxlength="40" value="${esc(l.label)}" data-link="${i}" data-part="label">
          <input class="input py-2 text-sm" placeholder="/admin/data/ or https://…" value="${esc(l.url)}" data-link="${i}" data-part="url">
          <button type="button" class="btn-ghost px-2.5 py-2 text-sm" data-link-del="${i}" aria-label="Remove link">✕</button></div>`).join("")}</div>
        ${(w.links || []).length < 12 ? '<button type="button" class="mt-2 text-sm font-semibold text-indigo-600 hover:underline" data-link-add>+ Add a link</button>' : ""}
        <p class="mt-1 text-xs text-stone-500">Links start with / (a page of this site or the admin) or https://.</p></div>`);
    } else if (w.type === "html") {
      rows.push(field("Height (pixels)", `<input type="number" min="80" max="1200" step="10" class="input py-2 text-sm" data-k="height" value="${esc(w.height)}">`),
        field("HTML, CSS and JavaScript", `<textarea class="input min-h-48 font-mono text-[13px]" spellcheck="false" data-k="html">${esc(w.html)}</textarea>`, true),
        '<p class="text-xs text-stone-500 sm:col-span-2">It runs in a safe frame: it can show anything and load public data (like your form feeds), but it can\'t act as you in the admin.</p>');
    }
    return `<div class="mt-3 grid gap-3 border-t border-stone-100 pt-3 sm:grid-cols-2" data-settings>${rows.join("")}</div>`;
  };

  const summary = (w) => {
    const fname = (s) => (s === "all" ? "All forms" : (D.forms.find((f) => f.slug === s) || {}).name || s);
    return {
      stat: () => `${fname(w.form)} · ${D.periods[w.period]}${w.filter !== "all" ? " · " + D.filters[w.filter] : ""}`,
      chart: () => `${fname(w.form)} · last ${w.days} days`,
      recent: () => `${fname(w.form)} · ${w.limit} entries`,
      links: () => `${(w.links || []).length} link${(w.links || []).length === 1 ? "" : "s"}`,
      note: () => (w.text || "Empty note").slice(0, 60),
      html: () => `${(w.html || "").length.toLocaleString()} characters · ${w.height}px high`,
    }[w.type]?.() || TYPE[w.type].help;
  };

  // ------------------------------------------------------------------ render
  const render = () => {
    form.querySelector("[data-dash-count]").textContent = `${widgets.length} of ${D.max}`;
    addBtn.disabled = widgets.length >= D.max;
    if (!widgets.length) {
      list.innerHTML = '<p class="py-12 text-center text-sm text-stone-500 lg:col-span-6">No widgets yet. Use <b>+ Add widget</b> or start from a layout.</p>';
      return;
    }
    list.innerHTML = widgets.map((w, i) => `
      <div class="${open === i ? "lg:col-span-6" : SPAN[w.size]} rounded-xl border bg-white p-3 shadow-xs transition ${open === i ? "border-indigo-400 ring-4 ring-indigo-500/10" : "border-stone-200 hover:border-stone-300"}" draggable="${open === i ? "false" : "true"}" data-i="${i}">
        <div class="flex items-start gap-2">
          <span class="mt-0.5 cursor-grab text-stone-300 select-none" title="Drag to move" aria-hidden="true">⋮⋮</span>
          <button type="button" class="min-w-0 flex-1 text-left" data-toggle aria-expanded="${open === i}">
            <span class="flex items-center gap-2"><span class="truncate text-sm font-semibold">${esc(w.title || TYPE[w.type].name)}</span>
              ${w.color && DOT[w.color] ? `<span class="size-2 shrink-0 rounded-full ${DOT[w.color]}"></span>` : ""}</span>
            <span class="mt-0.5 block truncate text-xs text-stone-500">${esc(TYPE[w.type].name)} · ${esc(SIZE_NAME[w.size])} · ${esc(summary(w))}</span>
          </button>
          <div class="flex shrink-0 items-center">
            <button type="button" class="grid size-7 place-items-center rounded-md text-stone-400 hover:bg-stone-100 hover:text-stone-800 disabled:opacity-30" data-move="-1" ${i === 0 ? "disabled" : ""} aria-label="Move up">↑</button>
            <button type="button" class="grid size-7 place-items-center rounded-md text-stone-400 hover:bg-stone-100 hover:text-stone-800 disabled:opacity-30" data-move="1" ${i === widgets.length - 1 ? "disabled" : ""} aria-label="Move down">↓</button>
            <button type="button" class="grid size-7 place-items-center rounded-md text-stone-400 hover:bg-stone-100 hover:text-stone-800" data-dup aria-label="Duplicate" title="Duplicate">⧉</button>
            <button type="button" class="grid size-7 place-items-center rounded-md text-stone-400 hover:bg-red-50 hover:text-red-600" data-del aria-label="Remove" title="Remove">✕</button>
          </div>
        </div>
        ${open === i ? settings(w) : ""}
      </div>`).join("");
  };

  const change = () => { dirty = true; };
  const at = (el) => +el.closest("[data-i]").dataset.i;

  list.addEventListener("click", (e) => {
    const card = e.target.closest("[data-i]");
    if (!card) return;
    const i = at(card), w = widgets[i];
    if (e.target.closest("[data-toggle]")) { open = open === i ? -1 : i; render(); return; }
    const mv = e.target.closest("[data-move]");
    if (mv) { const j = i + +mv.dataset.move; [widgets[i], widgets[j]] = [widgets[j], widgets[i]]; if (open === i) open = j; else if (open === j) open = i; change(); render(); return; }
    if (e.target.closest("[data-dup]") && widgets.length < D.max) { widgets.splice(i + 1, 0, JSON.parse(JSON.stringify(w))); open = i + 1; change(); render(); return; }
    if (e.target.closest("[data-del]")) { widgets.splice(i, 1); open = -1; change(); render(); return; }
    const c = e.target.closest("[data-color]");
    if (c) { w.color = c.dataset.color; change(); render(); return; }
    if (e.target.closest("[data-link-add]")) { (w.links = w.links || []).push({ label: "", url: "" }); change(); render(); card.parentNode.querySelector(`[data-i="${i}"] [data-link="${w.links.length - 1}"]`)?.focus(); return; }
    const ld = e.target.closest("[data-link-del]");
    if (ld) { w.links.splice(+ld.dataset.linkDel, 1); change(); render(); }
  });
  const onField = (e) => {
    const card = e.target.closest("[data-i]");
    if (!card) return;
    const w = widgets[at(card)];
    const k = e.target.dataset.k;
    if (k) {
      w[k] = ["days", "limit", "height"].includes(k) ? +e.target.value : e.target.value;
      change();
      if (e.type === "change" && e.target.tagName === "SELECT") { render(); }
      else {
        const s = card.querySelector("[data-toggle] span.block"); if (s) s.textContent = `${TYPE[w.type].name} · ${SIZE_NAME[w.size]} · ${summary(w)}`;
        const h = card.querySelector("[data-toggle] .truncate"); if (h && k === "title") h.textContent = w.title || TYPE[w.type].name;
      }
    }
    if (e.target.dataset.link !== undefined) { w.links[+e.target.dataset.link][e.target.dataset.part] = e.target.value; change(); }
  };
  list.addEventListener("input", onField);
  list.addEventListener("change", onField);

  // drag to reorder
  let from = null;
  list.addEventListener("dragstart", (e) => { const c = e.target.closest("[data-i]"); if (!c) return; from = +c.dataset.i; e.dataTransfer.effectAllowed = "move"; c.classList.add("opacity-40"); });
  list.addEventListener("dragend", () => { from = null; render(); });
  list.addEventListener("dragover", (e) => { if (from !== null) e.preventDefault(); });
  list.addEventListener("drop", (e) => {
    e.preventDefault();
    const c = e.target.closest("[data-i]");
    if (from === null || !c) return;
    const to = +c.dataset.i;
    const [w] = widgets.splice(from, 1);
    widgets.splice(to, 0, w);
    from = null; open = -1; change(); render();
  });

  // add menu
  menu.innerHTML = D.types.map((t) => `<button type="button" role="menuitem" class="flex w-full flex-col rounded-lg px-3 py-2 text-left hover:bg-stone-50" data-type="${t.type}">
    <span class="text-sm font-semibold">${esc(t.name)}</span><span class="text-xs text-stone-500">${esc(t.help)}</span></button>`).join("");
  const toggleMenu = (on) => { menu.classList.toggle("hidden", !on); addBtn.setAttribute("aria-expanded", on); };
  addBtn.addEventListener("click", (e) => { e.stopPropagation(); toggleMenu(menu.classList.contains("hidden")); });
  document.addEventListener("click", (e) => { if (!menu.contains(e.target)) toggleMenu(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") toggleMenu(false); });
  menu.addEventListener("click", (e) => {
    const b = e.target.closest("[data-type]");
    if (!b || widgets.length >= D.max) return;
    const t = TYPE[b.dataset.type];
    widgets.push({ type: t.type, size: t.size, title: "", ...defaults(t.type) });
    open = widgets.length - 1;
    toggleMenu(false); change(); render();
    list.lastElementChild.scrollIntoView({ behavior: "smooth", block: "center" });
    list.lastElementChild.querySelector('[data-k="title"]')?.focus({ preventScroll: true });
  });

  // layouts
  form.querySelector("[data-dash-preset]").addEventListener("change", (e) => {
    const v = e.target.value;
    e.target.value = "";
    if (!v) return;
    if (widgets.length && !confirmReplace()) return;
    widgets = v === "empty" ? [] : JSON.parse(JSON.stringify(D.presets[v]));
    open = -1; change(); render();
  });
  // a quiet inline confirmation instead of a browser dialog
  let armed = 0;
  const confirmReplace = () => {
    if (Date.now() - armed < 4000) return true;
    armed = Date.now();
    const n = document.createElement("p");
    n.className = "mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900";
    n.textContent = "This replaces your widgets. Choose the layout again within 4 seconds to confirm.";
    list.before(n);
    setTimeout(() => n.remove(), 4000);
    return false;
  };

  // mode switch
  const custom = form.querySelector("[data-dash-custom]");
  const screenBox = form.querySelector("[data-dash-screen]");
  form.querySelectorAll("[data-dash-mode]").forEach((r) => r.addEventListener("change", () => {
    if (!r.checked) return;
    custom.hidden = r.value !== "custom";
    if (screenBox) screenBox.hidden = r.value !== "screen";
    change();
  }));
  // "Design it with AI" (adminui/_ai.html): a widget list, checked again on the server when saved
  const ai = document.querySelector("[data-ai-card]");
  if (ai) {
    ai.aiCurrent = () => widgets;
    ai.addEventListener("ai:apply", (e) => {
      const list = Array.isArray(e.detail) ? e.detail : e.detail && e.detail.widgets;
      if (!Array.isArray(list)) { e.reason = "Expected a JSON list of widgets."; e.preventDefault(); return; }
      const known = new Set(D.types.map((t) => t.type));
      widgets = list.filter((w) => w && typeof w === "object" && known.has(w.type)).slice(0, D.max).map((w) => ({ ...w }));
      const r = form.querySelector("[data-dash-mode][value=custom]");
      r.checked = true; custom.hidden = false; if (screenBox) screenBox.hidden = true;
      change(); render();
    });
  }

  form.addEventListener("submit", () => { form.querySelector("[data-dash-json]").value = JSON.stringify(widgets); dirty = false; });
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  render();
})();
