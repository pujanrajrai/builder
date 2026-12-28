/* Site admin: small helpers + the page/component code editor. No dependencies. */
(() => {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

  /* ---------- mobile: sidebar drawer ---------- */
  const html = document.documentElement, openBtn = $("[data-drawer-open]");
  const setDrawer = (open) => {
    if (open) html.dataset.drawer = "open"; else delete html.dataset.drawer;
    document.body.style.overflow = open ? "hidden" : "";
    if (openBtn) openBtn.setAttribute("aria-expanded", String(open));
    if (open) { const first = $("#site-sidebar a, #site-sidebar button"); if (first) first.focus({ preventScroll: true }); }
  };
  if (openBtn) openBtn.addEventListener("click", () => setDrawer(true));
  $$("[data-drawer-close]").forEach((b) => b.addEventListener("click", () => setDrawer(false)));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && html.dataset.drawer) setDrawer(false); });
  $$("#site-sidebar a").forEach((a) => a.addEventListener("click", () => setDrawer(false)));
  window.matchMedia("(min-width: 64rem)").addEventListener("change", (e) => { if (e.matches) setDrawer(false); });

  /* ---------- collapsible sidebar (remembered per browser) ---------- */
  const sbBtn = $("[data-sidebar-toggle]");
  if (sbBtn) sbBtn.addEventListener("click", () => {
    const root = document.documentElement, collapsed = root.dataset.sidebar !== "collapsed";
    if (collapsed) root.dataset.sidebar = "collapsed"; else delete root.dataset.sidebar;
    sbBtn.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
    try { localStorage.setItem("siteadmin:sidebar", collapsed ? "collapsed" : "open"); } catch {}
  });

  /* ---------- sidebar group heading: hide/show its items (remembered) ---------- */
  // website / dashboard (the default menu): state on <html>, set before first paint by layout.html
  // any other name (groups of an own menu): state on the group itself
  const ROOT_GROUPS = { website: "webNav", dashboard: "dashNav" };
  $$("[data-group-toggle]").forEach((b) => {
    const root = document.documentElement, name = b.dataset.groupToggle, key = ROOT_GROUPS[name];
    const group = key ? null : b.closest("[data-group]");
    const store = `siteadmin:nav:${key ? name : "g:" + name}`;
    const isClosed = () => key ? root.dataset[key] === "closed" : group.hasAttribute("data-closed");
    const set = (closed) => {
      if (key) { if (closed) root.dataset[key] = "closed"; else delete root.dataset[key]; }
      else { group.toggleAttribute("data-closed", closed); $$("[data-group-items]", group).forEach((el) => el.toggleAttribute("hidden", closed)); }
      b.setAttribute("aria-expanded", String(!closed));
    };
    if (!key) { let saved = null; try { saved = localStorage.getItem(store); } catch {} if (saved === "closed") set(true); }
    b.setAttribute("aria-expanded", String(!isClosed()));
    b.addEventListener("click", () => {
      const closed = !isClosed();
      set(closed);
      try { localStorage.setItem(store, closed ? "closed" : "open"); } catch {}
    });
  });

  /* ---------- collapsed sidebar: click a group icon to open its menu ---------- */
  const closeFly = (except) => $$("[data-fly][data-open]").forEach((f) => {
    if (f !== except) { delete f.dataset.open; $("[data-fly-btn]", f).setAttribute("aria-expanded", "false"); }
  });
  $$("[data-fly-btn]").forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    const f = b.closest("[data-fly]"), open = !("open" in f.dataset);
    closeFly(f);
    if (open) f.dataset.open = ""; else delete f.dataset.open;
    b.setAttribute("aria-expanded", String(open));
  }));
  document.addEventListener("click", (e) => { if (!e.target.closest("[data-fly]")) closeFly(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeFly(); });

  /* ---------- confirm before destructive submits ---------- */
  document.addEventListener("submit", (e) => {
    const msg = e.target.dataset && e.target.dataset.confirm;
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  /* ---------- copy buttons ---------- */
  async function copy(text, btn) {
    try { await navigator.clipboard.writeText(text); }
    catch { const t = Object.assign(document.createElement("textarea"), { value: text }); document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
    if (btn) { const old = btn.textContent; btn.textContent = "Copied"; setTimeout(() => (btn.textContent = old), 1200); }
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-copy]");
    if (b) copy(b.dataset.copy.startsWith("/") ? location.origin + b.dataset.copy : b.dataset.copy, b);
  });

  /* ---------- flash messages fade ---------- */
  $$("[data-flash]").forEach((el) => setTimeout(() => { el.style.transition = "opacity .4s"; el.style.opacity = "0"; setTimeout(() => el.remove(), 400); }, 4500));

  /* ---------- uploads: drag & drop, name, then Upload ---------- */
  const upForm = $("form[data-upload]");
  if (upForm) {
    const zone = $("[data-dropzone]", upForm), input = $("input[type=file]", upForm);
    const label = $("[data-upload-label]", upForm), btn = $("[data-upload-btn]", upForm);
    const title = $("[data-upload-title]", upForm), hint = $("[data-upload-hint]", upForm);
    const hintText = hint.innerHTML;
    const pretty = (n) => n.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ").trim().replace(/^./, (c) => c.toUpperCase());
    const chosen = () => {
      const n = input.files.length;
      btn.disabled = !n;
      btn.textContent = n > 1 ? `Upload ${n} files` : "Upload";
      label.textContent = n ? (n === 1 ? input.files[0].name : `${n} files selected`) : "Drop files here or browse";
      title.disabled = n > 1;
      if (n === 1 && !title.value) title.value = pretty(input.files[0].name);
      hint.innerHTML = n > 1 ? "Each file is named after its file name. You can rename them after uploading." : hintText;
      if (n === 1) title.focus();
    };
    input.addEventListener("change", chosen);
    ["dragenter", "dragover"].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); zone.dataset.drag = ""; }));
    ["dragleave", "drop"].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); delete zone.dataset.drag; }));
    zone.addEventListener("drop", (e) => { if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; chosen(); } });
    upForm.addEventListener("submit", () => { btn.disabled = true; btn.textContent = "Uploading…"; });
  }

  /* ---------- dashboard: scale the live site preview to fit its box ---------- */
  $$("[data-live-preview]").forEach((box) => {
    const frame = box.querySelector("iframe"), w = +box.dataset.width || 1280;
    const fit = () => { const k = box.clientWidth / w; frame.style.transform = `scale(${k})`; frame.style.height = `${box.clientHeight / k}px`; };
    fit();
    new ResizeObserver(fit).observe(box);
  });

  /* ---------- close <details> menus on outside click ---------- */
  document.addEventListener("click", (e) => {
    $$("details[data-menu][open]").forEach((d) => { if (!d.contains(e.target)) d.open = false; });
  });

  // ---------------------------------------------------------------- data table
  $$("form[data-autosubmit] [data-filter]").forEach((sel) => sel.addEventListener("change", () => sel.form.requestSubmit()));
  const table = $("[data-table]");
  if (table) {
    // click anywhere on a row to open it (links, buttons and checkboxes keep their own job)
    table.addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-href]");
      if (!tr || e.target.closest("a, button, input, select, label, form, [data-no-row-click]")) return;
      if (window.getSelection().toString()) return;  // selecting text, not clicking
      if (e.metaKey || e.ctrlKey) window.open(tr.dataset.href, "_blank"); else location.href = tr.dataset.href;
    });
    // select rows → floating action bar
    const rows = $$("[data-check-row]"), all = $("[data-check-all]"), bar = $("[data-bulk-bar]"), count = $("[data-bulk-count]");
    const refresh = () => {
      const n = rows.filter((r) => { r.closest("tr").toggleAttribute("data-selected", r.checked); return r.checked; }).length;
      bar.hidden = !n;
      count.textContent = `${n} selected`;
      if (all) { all.checked = n > 0 && n === rows.length; all.indeterminate = n > 0 && n < rows.length; }
    };
    let last = null;
    rows.forEach((r, i) => r.addEventListener("click", (e) => {  // shift-click selects a range
      if (e.shiftKey && last !== null) {
        const [a, b] = [Math.min(last, i), Math.max(last, i)];
        for (let k = a; k <= b; k++) rows[k].checked = r.checked;
      }
      last = i; refresh();
    }));
    if (all) all.addEventListener("change", () => { rows.forEach((r) => (r.checked = all.checked)); refresh(); });
    const clear = $("[data-bulk-clear]");
    if (clear) clear.addEventListener("click", () => { rows.forEach((r) => (r.checked = false)); refresh(); });
    const bulk = $("form[data-bulk]");
    if (bulk) bulk.addEventListener("submit", (e) => {
      if (e.submitter && e.submitter.value === "delete" && !window.confirm(bulk.dataset.confirmDelete)) e.preventDefault();
    });
    // "/" jumps to search
    document.addEventListener("keydown", (e) => {
      const search = $("[data-search]");
      if (e.key === "/" && search && !e.target.closest("input, textarea, select, [contenteditable]")) { e.preventDefault(); search.focus(); search.select(); }
    });
  }

  /* ================= editor ================= */
  const form = $("[data-editor]");
  if (!form) return;
  const kind = form.dataset.kind;
  const areas = { html: $("textarea[data-lang=html]", form), css: $("textarea[data-lang=css]", form), js: $("textarea[data-lang=js]", form) };
  const components = JSON.parse($("#components-data").textContent || "{}");
  const frame = $("[data-preview]"), box = $("[data-frame-box]");
  const modal = $("[data-modal]"), modalFrame = $("[data-modal-frame]"), modalBox = $("[data-modal-box]");
  const storeKey = `siteadmin:editor:${kind}`;
  let current = "html";

  // tabs
  const showTab = (lang) => {
    current = lang;
    $$("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === lang;
      b.setAttribute("aria-selected", on);
      b.classList.toggle("bg-white", on); b.classList.toggle("text-stone-900", on); b.classList.toggle("shadow-xs", on);
      b.classList.toggle("text-stone-500", !on);
    });
    $$("[data-pane]").forEach((p) => p.classList.toggle("hidden", p.dataset.pane !== lang));
    areas[lang].focus({ preventScroll: true });
  };
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.tab)));
  // open the first tab that has an error, else HTML
  const errPane = $$("[data-pane]").find((p) => p.querySelector("p"));
  showTab(errPane ? errPane.dataset.pane : "html");

  // line numbers
  const gutter = (ta) => {
    const g = ta.parentElement.querySelector("[data-gutter]");
    const n = ta.value.split("\n").length;
    if (g.dataset.n != n) { g.textContent = Array.from({ length: n }, (_, i) => i + 1).join("\n"); g.dataset.n = n; }
    g.scrollTop = ta.scrollTop;
  };
  Object.values(areas).forEach((ta) => {
    gutter(ta);
    ta.addEventListener("scroll", () => gutter(ta));
    ta.addEventListener("input", () => gutter(ta));
  });

  // editing keys: Tab / Shift+Tab indent, Enter keeps indentation
  const replaceRange = (ta, start, end, text, selStart, selEnd) => {
    ta.setRangeText(text, start, end, "end");
    if (selStart != null) ta.setSelectionRange(selStart, selEnd ?? selStart);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
  };
  Object.values(areas).forEach((ta) => ta.addEventListener("keydown", (e) => {
    const { selectionStart: s, selectionEnd: en, value: v } = ta;
    if (e.key === "Tab") {
      e.preventDefault();
      const lineStart = v.lastIndexOf("\n", s - 1) + 1;
      if (s === en && !e.shiftKey) return replaceRange(ta, s, en, "  ");
      const block = v.slice(lineStart, en);
      const out = e.shiftKey ? block.replace(/^ {1,2}/gm, "") : block.replace(/^/gm, "  ");
      replaceRange(ta, lineStart, en, out, lineStart, lineStart + out.length);
    } else if (e.key === "Enter" && !e.metaKey && !e.ctrlKey) {
      const lineStart = v.lastIndexOf("\n", s - 1) + 1;
      const indent = (v.slice(lineStart, s).match(/^\s*/) || [""])[0];
      const extra = /[{[(>]$/.test(v.slice(lineStart, s).trimEnd()) && !/<\//.test(v.slice(lineStart, s)) ? "  " : "";
      if (indent || extra) { e.preventDefault(); replaceRange(ta, s, en, "\n" + indent + extra); }
    }
  }));

  // insert at cursor in the current tab
  const insert = (text, lang = current) => {
    const ta = areas[lang];
    showTab(lang);
    const s = ta.selectionStart ?? ta.value.length;
    replaceRange(ta, s, ta.selectionEnd ?? s, text);
  };
  $$("[data-insert-component]").forEach((b) => b.addEventListener("click", () => {
    insert(`<x-component name="${b.dataset.insertComponent}"></x-component>`, "html");
    b.closest("details").open = false;
  }));
  $$("[data-insert-form]").forEach((b) => b.addEventListener("click", () => {
    insert(`<x-form name="${b.dataset.insertForm}"></x-form>`, "html");
    b.closest("details").open = false;
  }));
  $$("[data-insert-file]").forEach((b) => b.addEventListener("click", () => {
    const url = b.dataset.insertFile, name = b.dataset.fileName.replace(/"/g, "&quot;");
    let text = url;
    if (current === "html") text = b.dataset.fileImage ? `<img src="${url}" alt="${name}">` : `<a href="${url}">${name}</a>`;
    else if (current === "css") text = `url("${url}")`;
    else text = `"${url}"`;
    insert(text);
    b.closest("details").open = false;
  }));

  // component ID: auto from name until edited; tag preview + copy
  const nameIn = $("input[name=name]", form) || $("input[name=title]", form), slugIn = $("input[name=slug]", form), tagPrev = $("[data-tag-preview]");
  if (slugIn && nameIn) {
    const slugify = (s) => s.toLowerCase().normalize("NFKD").replace(/[^\w\s-]/g, "").trim().replace(/[\s_-]+/g, "-").replace(/^-+|-+$/g, "");
    let touched = !!slugIn.value;
    const sync = () => { if (tagPrev) tagPrev.textContent = `<x-component name="${slugIn.value || "…"}"></x-component>`; };
    nameIn.addEventListener("input", () => { if (!touched) { slugIn.value = slugify(nameIn.value); sync(); } });
    slugIn.addEventListener("input", () => { touched = true; sync(); });
    const copyTag = $("[data-copy-tag]");
    if (copyTag) copyTag.addEventListener("click", (e) => copy(tagPrev.textContent, e.currentTarget));
  }

  // dashboard page: icon picker (built-in icons, or an emoji)
  const iconPicker = $("[data-icon-picker]");
  if (iconPicker) {
    const svgs = JSON.parse($("#icon-svgs").textContent || "{}");
    const input = $("input[name=icon]", form), cur = $("[data-icon-current]", iconPicker), grid = $("[data-icon-grid]", iconPicker), emoji = $("[data-icon-emoji]", iconPicker);
    const draw = (el, name) => {
      el.textContent = "";
      if (svgs[name]) {
        const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor");
        svg.setAttribute("stroke-width", "1.8"); svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round");
        svg.setAttribute("class", "size-5"); svg.innerHTML = svgs[name]; // our own icon set, not user input
        el.appendChild(svg);
      } else { el.textContent = name || "?"; el.classList.add("text-lg", "leading-none"); }
    };
    const pick = (name) => { input.value = name; draw(cur, name); input.dispatchEvent(new Event("input", { bubbles: true })); };
    Object.keys(svgs).sort().forEach((name) => {
      const b = document.createElement("button");
      b.type = "button"; b.title = name; b.setAttribute("aria-label", name);
      b.className = "grid size-8 place-items-center rounded-md text-stone-600 hover:bg-indigo-50 hover:text-indigo-700";
      draw(b, name);
      b.addEventListener("click", () => { pick(name); iconPicker.open = false; });
      grid.appendChild(b);
    });
    emoji.addEventListener("change", () => { const v = emoji.value.trim(); if (v && !/[\x00-\x7f]/.test(v)) { pick(v); iconPicker.open = false; } });
    draw(cur, input.value || "grid");
  }

  // page path: always starts with "/"
  const pathIn = $("input[name=path]", form);
  if (pathIn && !pathIn.disabled) pathIn.addEventListener("blur", () => {
    let v = pathIn.value.trim().toLowerCase().replace(/\s+/g, "-").replace(/\/+/g, "/");
    if (v && !v.startsWith("/")) v = "/" + v;
    pathIn.value = v.length > 1 ? v.replace(/\/$/, "") : v;
  });

  /* ---------- live preview (sandboxed: no access to this admin) ---------- */
  const TAG = /<x-component\s+name\s*=\s*["']([a-z0-9][a-z0-9_-]*)["']\s*(?:\/>|>\s*<\/x-component\s*>)/gi;
  const expand = (html, used, stack = []) => html.replace(TAG, (_, raw) => {
    const slug = raw.toLowerCase(), c = components[slug];
    if (!c) return `<div style="padding:12px;border:1px dashed #f87171;color:#b91c1c;font:13px system-ui">Component “${slug}” not found</div>`;
    if (stack.includes(slug) || stack.length >= 5) return "";
    if (!used.includes(slug)) used.push(slug);
    return expand(c.html, used, [...stack, slug]);
  });
  const formsData = (() => { const el = $("#forms-data"); return el ? JSON.parse(el.textContent) : { css: "", forms: {} }; })();
  const FORM_TAG = /<x-form\s+name\s*=\s*["']([a-z0-9][a-z0-9_-]*)["']\s*(?:\/>|>([\s\S]*?)<\/x-form\s*>)/gi;
  const esc = (s, tag) => s.replace(new RegExp(`</${tag}`, "gi"), `<\\/${tag}`);
  // an entry page (/blogs/* linked to a form): fill {{ entry.x }} with a real entry, like the server does
  const sample = (() => { const el = $("#entry-sample"); return el ? JSON.parse(el.textContent) : null; })();
  const ENTRY_TOKEN = /\{\{\s*entry\.([a-z][a-z0-9_]*)(?:\.(title|url))?\s*(?:\|\s*(date|text))?\s*\}\}/g;
  const ENTRY_IF = /<x-if\s+entry\s*=\s*["'](!?)([a-z][a-z0-9_]*)["']\s*>([\s\S]*?)<\/x-if\s*>/gi;
  const escHtml = (v) => String(v ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
  const fillEntry = (html) => {
    if (!sample) return html;
    html = html.replace(ENTRY_IF, (_, not, key, inner) => (!!sample[key] !== !!not ? inner : ""));
    return html.replace(ENTRY_TOKEN, (_, key, part, flt, at, all) => {
      const head = all.slice(0, at), inTag = head.lastIndexOf("<") > head.lastIndexOf(">");
      const rich = (key + "|text") in sample;
      if (rich && !inTag && flt !== "text") return sample[key] || "";
      const v = sample[key + (part ? "." + part : "") + (flt ? "|" + flt : "")] ?? (rich ? sample[key + "|text"] : sample[key]);
      return escHtml(v);
    });
  };
  const build = () => {
    const used = [];
    let hasForm = false;
    const body = fillEntry(expand(areas.html.value, used)).replace(FORM_TAG, (_, raw, inner) => {
      const fd = formsData.forms[raw.toLowerCase()], h = fd && fd.html;
      hasForm = true;
      if (!h) return `<div style="padding:12px;border:1px dashed #f87171;color:#b91c1c;font:13px system-ui">Form “${raw}” not found</div>`;
      if (inner && inner.trim()) {
        const body = inner.replace(/<\/?form\b[^>]*>/gi, "")
          .replace(/<x-field\s+name\s*=\s*["']([a-z][a-z0-9_]*)["']\s*(?:\/>|>\s*<\/x-field\s*>)/gi, (_, k) => fd.fields[k.toLowerCase()] || "");
        return `<form class="bf-form" onsubmit="return false">${body}</form>`;
      }
      return h.replace("<form ", '<form onsubmit="return false" ');
    });
    const css = (hasForm ? [formsData.css] : []).concat(used.map((s) => components[s].css)).concat(areas.css.value).filter((x) => x && x.trim()).join("\n");
    const js = used.map((s) => components[s].js).concat(areas.js.value).filter((x) => x && x.trim());
    const title = ($("input[name=title]", form) || $("input[name=name]", form) || {}).value || "";
    const bridge = "";
    return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><base href="${location.origin}/" target="_blank"><title>${title.replace(/</g, "&lt;")}</title>${bridge}<style>${esc(css, "style")}</style></head><body>${body}${js.map((j) => `<script>${esc(j, "script")}<\/script>`).join("")}</body></html>`;
  };
  // Dashboard pages and components: the server builds the preview (layout, components, the
  // algorithm, {{ … }}, <x-for>, <x-if>), from the unsaved code, with real data.
  const serverUrl = form.dataset.previewUrl;
  const previewIn = $("[data-preview-in]");
  let turn = 0;
  const serverDoc = async () => {
    const val = (n) => { const el = $(`[name=${n}]`, form); return el ? (el.type === "checkbox" ? el.checked : el.value) : ""; };
    const body = { kind, pk: form.dataset.pk || null, html: areas.html.value, css: areas.css.value, js: areas.js.value,
      title: val("title"), path: val("path"), algorithm: val("algorithm"), use_layout: val("use_layout"),
      name: val("name"), slug: val("slug"), in_page: previewIn ? previewIn.value : null };
    const csrf = $("input[name=csrfmiddlewaretoken]", form).value;
    try {
      const r = await fetch(serverUrl, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify(body) });
      const d = await r.json();
      return d.ok ? d.doc : `<p style="font:14px system-ui;color:#b91c1c;padding:16px">${String(d.error || "Preview failed").replace(/</g, "&lt;")}</p>`;
    } catch { return '<p style="font:14px system-ui;color:#b91c1c;padding:16px">Preview failed: check your connection.</p>'; }
  };
  const show = async (target) => {
    if (!serverUrl) { target.srcdoc = build(); return; }
    const mine = ++turn, doc = await serverDoc();
    if (mine === turn) target.srcdoc = doc;
  };
  let timer;
  const refresh = () => { clearTimeout(timer); timer = setTimeout(() => show(frame), serverUrl ? 700 : 350); };
  if (previewIn) previewIn.addEventListener("change", refresh);

  // Mobile / Tablet / Desktop: the frame gets the device's real width
  const WIDTHS = { mobile: "390px", tablet: "820px", desktop: "100%" };
  const setDevice = (d, scope) => {
    if (!WIDTHS[d]) d = "desktop";
    $$("[data-device]", scope).forEach((b) => { const on = b.dataset.device === d; b.classList.toggle("bg-white", on); b.classList.toggle("shadow-xs", on); b.classList.toggle("text-stone-900", on); b.classList.toggle("text-stone-500", !on); });
    (scope === modal ? modalBox : box).style.width = WIDTHS[d];
    try { localStorage.setItem(storeKey + (scope === modal ? ":modal" : ""), d); } catch {}
  };
  const stored = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  $$("[data-device]").forEach((b) => b.addEventListener("click", () => setDevice(b.dataset.device, b.closest("[data-modal]") || document.querySelector("[data-preview-card]"))));
  setDevice(stored(storeKey) || "desktop", $("[data-preview-card]"));
  show(frame);

  // full-screen pop-up
  const openModal = () => { show(modalFrame); setDevice(stored(storeKey + ":modal") || "desktop", modal); modal.classList.remove("hidden"); modal.classList.add("flex"); document.body.style.overflow = "hidden"; };
  const closeModal = () => { modal.classList.add("hidden"); modal.classList.remove("flex"); modalFrame.srcdoc = ""; document.body.style.overflow = ""; };
  $("[data-fullscreen]").addEventListener("click", openModal);
  $("[data-close-modal]").addEventListener("click", closeModal);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.classList.contains("hidden")) closeModal(); });

  // Publish asks first
  const pubBtn = $("[data-publish-btn]");
  if (pubBtn) pubBtn.addEventListener("click", (e) => { if (!window.confirm(pubBtn.dataset.confirmClick)) e.preventDefault(); });

  /* ---------- AI prompt: rules + site inventory + this page's current code ---------- */
  const aiBtn = $("[data-ai-copy]");
  if (aiBtn) aiBtn.addEventListener("click", () => {
    const val = (n) => { const el = $(`[name=${n}]`, form); return el ? el.value.trim() : ""; };
    const fence = (lang, code) => "```" + lang + "\n" + (code || "") + "\n```";
    const details = kind === "dpage"
      ? [`Dashboard page: ${val("title") || "(not set)"}`, `Address: /admin/d${val("path") || "/…"}`, `Runs first: ${($("select[name=algorithm]", form) || {}).selectedOptions?.[0]?.textContent || "nothing"}`, `Uses the layout: ${($("input[name=use_layout]", form) || {}).checked ? "yes" : "no"}`]
      : kind === "dcomponent"
      ? [`Dashboard component: ${val("name") || "(not set)"}`, `Component id: ${val("slug") || "(not set)"}`, `Insert tag: <x-component name="${val("slug") || "component-id"}"></x-component>`]
      : kind === "component"
      ? [`Name: ${val("name") || "(not set)"}`, `Component id: ${val("slug") || "(not set)"}`, `Insert tag: <x-component name="${val("slug") || "component-id"}"></x-component>`]
      : [`Title: ${val("title") || "(not set)"}`, `Address: ${val("path") || "(not set)"}`, `Search description: ${val("description") || "(not set)"}`];
    const hasCode = Object.values(areas).some((a) => a.value.trim());
    const text = [
      JSON.parse($("#ai-prompt-data").textContent),
      details.join("\n"),
      "",
      "What I want: [describe the sections, content and style you want here]",
      "",
      hasCode ? `## Current code (improve it; keep what works)\n\n${fence("html", areas.html.value)}\n${fence("css", areas.css.value)}\n${fence("js", areas.js.value)}` : "## Current code\n\n(empty: build it from scratch)",
    ].join("\n");
    copy(text, aiBtn.querySelector("span"));
  });

  /* ---------- unsaved changes ---------- */
  let dirty = false, submitting = false;
  const dot = $("[data-dirty-dot]");
  form.addEventListener("input", () => { dirty = true; dot.classList.remove("hidden"); refresh(); });
  form.addEventListener("change", () => { dirty = true; dot.classList.remove("hidden"); });
  // The server accepts about 2.5 MB per save; check first so nothing typed is lost to a bare error page.
  const MAX_SAVE = +(form.dataset.maxBytes || 2400000);
  form.addEventListener("submit", (e) => {
    const bytes = new Blob([...new FormData(form).values()].filter((v) => typeof v === "string")).size;
    if (bytes > MAX_SAVE) {
      e.preventDefault();
      e.stopImmediatePropagation();
      let note = form.querySelector("[data-too-big]");
      if (!note) {
        note = document.createElement("div");
        note.dataset.tooBig = "";
        note.setAttribute("role", "alert");
        note.className = "rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800";
        form.prepend(note);
      }
      note.textContent = `This is too big to save: ${(bytes / 1048576).toFixed(1)} MB of code (the limit is ${(MAX_SAVE / 1048576).toFixed(1)} MB). ` +
        "Move big parts into components, and upload images in Files instead of pasting them as data: links. Nothing was lost: your changes are still here.";
      note.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    submitting = true;
  });
  window.addEventListener("beforeunload", (e) => { if (dirty && !submitting) { e.preventDefault(); e.returnValue = ""; } });

  // Cmd/Ctrl + S
  document.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); $("[data-save]").click(); }
  });

})();
