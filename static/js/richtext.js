/* Rich text editor for RichTextField: toolbar, block styles, links, images from Files, tables,
   HTML source view, full screen, element path and word count. No dependencies.
   What it saves is cleaned here (paste, source view) and again on the server (nh3). */
(() => {
  "use strict";

  // ------------------------------------------------------------------ icons (24×24 strokes)
  const P = {
    undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    redo: '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    bold: '<path d="M7 5h6a3.5 3.5 0 0 1 0 7H7zM7 12h7a3.5 3.5 0 0 1 0 7H7z" stroke-width="2.4"/>',
    italic: '<path d="M19 4h-9M14 20H5M15 4 9 20"/>',
    underline: '<path d="M6 4v6a6 6 0 0 0 12 0V4M4 20h16"/>',
    strike: '<path d="M16 4H9a3 3 0 0 0-2.8 4M14 12a4 4 0 0 1 0 8H6M4 12h16"/>',
    clear: '<path d="M4 7V4h16v3M5 20h6M13 4 8 20M15 15l5 5M20 15l-5 5"/>',
    left: '<path d="M4 6h16M4 10h10M4 14h16M4 18h10"/>',
    center: '<path d="M4 6h16M7 10h10M4 14h16M7 18h10"/>',
    right: '<path d="M4 6h16M10 10h10M4 14h16M10 18h10"/>',
    justify: '<path d="M4 6h16M4 10h16M4 14h16M4 18h16"/>',
    ul: '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1" fill="currentColor"/><circle cx="4.5" cy="12" r="1" fill="currentColor"/><circle cx="4.5" cy="18" r="1" fill="currentColor"/>',
    ol: '<path d="M10 6h10M10 12h10M10 18h10M4 4h1v4M4 8h2M6 18H4c0-1 2-2 2-3s-1-1.5-2-1"/>',
    outdent: '<path d="M21 6H11M21 12H11M21 18H11M7 8l-4 4 4 4"/>',
    indent: '<path d="M21 6H11M21 12H11M21 18H11M3 8l4 4-4 4"/>',
    link: '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
    image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="m21 16-5-5L5 20"/>',
    table: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16M15 4v16"/>',
    hr: '<path d="M3 12h18"/><path d="M8 7h8M8 17h8" opacity=".35"/>',
    code: '<path d="m8 8-4 4 4 4M16 8l4 4-4 4M14 5l-4 14"/>',
    full: '<path d="M8 3H5a2 2 0 0 0-2 2v3M21 8V5a2 2 0 0 0-2-2h-3M3 16v3a2 2 0 0 0 2 2h3M16 21h3a2 2 0 0 0 2-2v-3"/>',
    exit: '<path d="M8 3v3a2 2 0 0 1-2 2H3M21 8h-3a2 2 0 0 1-2-2V3M3 16h3a2 2 0 0 1 2 2v3M16 21v-3a2 2 0 0 1 2-2h3"/>',
    chevron: '<path d="m6 9 6 6 6-6"/>',
    trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3"/>',
  };
  const icon = (name, cls = "size-[18px]") =>
    `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name]}</svg>`;

  // ------------------------------------------------------------------ cleaning (paste, source view, save)
  const BLOCKS = { p: "Paragraph", h2: "Heading 2", h3: "Heading 3", h4: "Heading 4", blockquote: "Quote", pre: "Code block" };
  const KEEP = new Set(["P", "BR", "STRONG", "B", "EM", "I", "U", "S", "H2", "H3", "H4", "UL", "OL", "LI", "BLOCKQUOTE",
    "A", "IMG", "HR", "CODE", "PRE", "TABLE", "THEAD", "TBODY", "TR", "TH", "TD", "FIGURE", "FIGCAPTION"]);
  const RENAME = { STRIKE: "S", DEL: "S", H1: "H2", H5: "H4", H6: "H4", DIV: "P", SECTION: "P", ARTICLE: "P" };
  const DROP = new Set(["SCRIPT", "STYLE", "IFRAME", "OBJECT", "EMBED", "META", "LINK", "TITLE", "NOSCRIPT", "TEMPLATE", "SVG", "MATH", "FORM", "INPUT", "BUTTON", "SELECT", "TEXTAREA"]);
  const ALIGNABLE = new Set(["P", "H2", "H3", "H4", "LI", "TD", "TH", "BLOCKQUOTE"]);
  const safeUrl = (u, img) => {
    u = (u || "").trim();
    if (/^(https?:|mailto:|tel:)/i.test(u) && !(img && /^(mailto|tel):/i.test(u))) return u;
    if (/^[/#?]/.test(u) && !u.startsWith("//")) return u;
    return "";
  };
  const clean = (html) => {
    const doc = new DOMParser().parseFromString(`<body>${html || ""}</body>`, "text/html");  // inert: nothing runs
    const out = document.createElement("div");
    const walk = (from, to) => {
      from.childNodes.forEach((n) => {
        if (n.nodeType === 3) { to.append(n.textContent); return; }
        if (n.nodeType !== 1 || DROP.has(n.tagName)) return;
        let tag = RENAME[n.tagName] || n.tagName;
        // Google Docs / Word: bold and italic written as styles on spans
        if (tag === "SPAN") {
          const st = n.getAttribute("style") || "";
          let inner = to;
          if (/font-weight:\s*(bold|[6-9]00)/i.test(st)) { const b = document.createElement("strong"); inner.append(b); inner = b; }
          if (/font-style:\s*italic/i.test(st)) { const i = document.createElement("em"); inner.append(i); inner = i; }
          walk(n, inner); return;
        }
        if (!KEEP.has(tag)) { walk(n, to); return; }  // unknown wrapper: keep its content
        if (tag === "B") tag = "STRONG";
        if (tag === "I") tag = "EM";
        const el = document.createElement(tag);
        if (tag === "A") {
          const href = safeUrl(n.getAttribute("href"));
          if (!href) { walk(n, to); return; }
          el.setAttribute("href", href);
          if (n.getAttribute("target") === "_blank") el.setAttribute("target", "_blank");
        } else if (tag === "IMG") {
          const src = safeUrl(n.getAttribute("src"), true);
          if (!src) return;
          el.setAttribute("src", src);
          el.setAttribute("alt", n.getAttribute("alt") || "");
        } else if (tag === "TD" || tag === "TH") {
          ["colspan", "rowspan"].forEach((a) => { const v = n.getAttribute(a); if (v && /^\d{1,2}$/.test(v)) el.setAttribute(a, v); });
        }
        const align = (n.style && n.style.textAlign) || n.getAttribute("align");
        if (ALIGNABLE.has(tag) && /^(left|center|right|justify)$/.test(align || "") && align !== "left") el.style.textAlign = align;
        if (["H2", "H3", "H4", "P", "LI", "BLOCKQUOTE", "PRE"].includes(tag) && to.closest && to.tagName === tag) { walk(n, to); return; }
        to.append(el);
        walk(n, el);
      });
    };
    walk(doc.body, out);
    out.querySelectorAll(":is(ul, ol) > :is(ul, ol)").forEach((list) => {
      const li = list.previousElementSibling;
      if (li && li.tagName === "LI") li.append(list); else { const w = document.createElement("li"); list.before(w); w.append(list); }
    });
    let loose = null;
    [...out.childNodes].forEach((n) => {
      const block = n.nodeType === 1 && /^(P|H2|H3|H4|UL|OL|BLOCKQUOTE|PRE|TABLE|HR|FIGURE)$/.test(n.tagName);
      if (block) { loose = null; return; }
      if (n.nodeType === 3 && !n.textContent.trim() && !loose) { n.remove(); return; }
      if (!loose) { loose = document.createElement("p"); n.before(loose); }
      loose.append(n);
    });
    // empty inline wrappers left behind by editing
    out.querySelectorAll("strong, em, u, s, code, a").forEach((el) => { if (!el.textContent && !el.querySelector("img")) el.remove(); });
    let html2 = out.innerHTML.replace(/<p><\/p>/g, "").trim();
    if (html2 === "<br>" || html2 === "<p><br></p>") html2 = "";
    return html2;
  };

  // ------------------------------------------------------------------ one editor
  const IMAGES = (() => { const el = document.getElementById("image-files"); return el ? JSON.parse(el.textContent) : []; })();
  const btnCls = "grid h-8 min-w-[30px] place-items-center rounded-md px-1 text-stone-600 transition hover:bg-stone-200/70 hover:text-stone-900 aria-pressed:bg-stone-900/[.08] aria-pressed:text-stone-900 disabled:pointer-events-none disabled:opacity-35";
  const sep = '<span class="mx-1 h-5 w-px shrink-0 bg-stone-200" aria-hidden="true"></span>';
  const B = (cmd, name, title, extra = "") => `<button type="button" class="${btnCls}" data-do="${cmd}" title="${title}" aria-label="${title}" ${extra}>${icon(name)}</button>`;
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform);
  const K = (k) => (isMac ? "⌘" : "Ctrl+") + k;

  const build = (box) => {
    const value = box.querySelector("[data-rt-value]");
    const label = box.dataset.label || "Text";
    value.hidden = true;
    box.className = `rt relative flex flex-col rounded-xl border bg-white transition focus-within:ring-4 focus-within:ring-indigo-500/15 ${box.dataset.error ? "border-red-400" : "border-stone-300 focus-within:border-indigo-500"}`;
    box.insertAdjacentHTML("afterbegin", `
      <div class="flex flex-wrap items-center gap-0.5 rounded-t-xl border-b border-stone-200 bg-stone-50/80 px-1.5 py-1" role="toolbar" aria-label="Formatting" data-bar>
        ${B("undo", "undo", `Undo (${K("Z")})`)}${B("redo", "redo", `Redo (${K("⇧Z")})`)}${sep}
        <button type="button" class="${btnCls} w-[7.5rem] justify-between! flex! items-center gap-1 px-2! text-[13px] font-medium" data-do="block" aria-haspopup="menu" title="Text style"><span data-block-label class="truncate">Paragraph</span>${icon("chevron", "size-3.5 shrink-0 text-stone-400")}</button>${sep}
        ${B("bold", "bold", `Bold (${K("B")})`, 'aria-pressed="false"')}${B("italic", "italic", `Italic (${K("I")})`, 'aria-pressed="false"')}${B("underline", "underline", `Underline (${K("U")})`, 'aria-pressed="false"')}${B("strikeThrough", "strike", "Strikethrough", 'aria-pressed="false"')}${sep}
        ${B("justifyLeft", "left", "Align left", 'aria-pressed="false"')}${B("justifyCenter", "center", "Align center", 'aria-pressed="false"')}${B("justifyRight", "right", "Align right", 'aria-pressed="false"')}${B("justifyFull", "justify", "Justify", 'aria-pressed="false"')}${sep}
        ${B("insertUnorderedList", "ul", "Bullet list", 'aria-pressed="false"')}${B("insertOrderedList", "ol", "Numbered list", 'aria-pressed="false"')}${B("outdent", "outdent", "Decrease indent")}${B("indent", "indent", "Increase indent")}${sep}
        ${B("link", "link", `Link (${K("K")})`, 'aria-haspopup="dialog"')}${B("image", "image", "Insert image", 'aria-haspopup="dialog"')}${B("table", "table", "Table", 'aria-haspopup="menu"')}${B("insertHorizontalRule", "hr", "Divider line")}${sep}
        ${B("removeFormat", "clear", "Clear formatting")}
        <span class="ml-auto flex items-center gap-0.5">${B("source", "code", "HTML source", 'aria-pressed="false"')}${B("full", "full", "Full screen", 'aria-pressed="false"')}</span>
      </div>
      <div class="hidden flex-wrap items-center gap-1 border-b border-stone-200 bg-indigo-50/50 px-2 py-1 text-[12px] font-medium text-stone-700" data-table-bar>
        <span class="mr-1 inline-flex items-center gap-1 text-indigo-700">${icon("table", "size-3.5")}Table</span>
        <button type="button" class="rounded px-2 py-1 hover:bg-white" data-tb="rowAbove">+ Row above</button>
        <button type="button" class="rounded px-2 py-1 hover:bg-white" data-tb="rowBelow">+ Row below</button>
        <button type="button" class="rounded px-2 py-1 hover:bg-white" data-tb="colLeft">+ Column left</button>
        <button type="button" class="rounded px-2 py-1 hover:bg-white" data-tb="colRight">+ Column right</button>
        <button type="button" class="rounded px-2 py-1 hover:bg-white" data-tb="header">Header row</button>
        <span class="mx-1 h-4 w-px bg-indigo-200"></span>
        <button type="button" class="rounded px-2 py-1 text-red-600 hover:bg-white" data-tb="delRow">Delete row</button>
        <button type="button" class="rounded px-2 py-1 text-red-600 hover:bg-white" data-tb="delCol">Delete column</button>
        <button type="button" class="rounded px-2 py-1 text-red-600 hover:bg-white" data-tb="delTable">Delete table</button>
      </div>
      <div class="hidden flex-wrap items-center gap-2 border-b border-stone-200 bg-indigo-50/50 px-2 py-1.5 text-[12px] font-medium text-stone-700" data-img-bar>
        <span class="inline-flex items-center gap-1 text-indigo-700">${icon("image", "size-3.5")}Image</span>
        <label class="flex min-w-0 flex-1 items-center gap-1.5">Alt text <input class="h-7 min-w-0 flex-1 rounded-md border border-stone-300 bg-white px-2 text-[13px] font-normal" data-img-alt placeholder="Describe the image (for search engines and screen readers)"></label>
        <button type="button" class="rounded px-2 py-1 text-red-600 hover:bg-white" data-img-remove>Remove</button>
      </div>
      <div class="rt-body relative min-h-0 flex-1">
        <div class="rt-content h-80 min-h-40 resize-y overflow-auto px-5 py-4 focus:outline-none" contenteditable="true" role="textbox" aria-multiline="true" aria-label="${label.replace(/"/g, "&quot;")}" data-placeholder="Start writing…" spellcheck="true" data-area></div>
        <textarea class="hidden h-80 min-h-40 w-full resize-y bg-stone-950 px-4 py-3 font-mono text-[13px] leading-relaxed text-stone-100 focus:outline-none" spellcheck="false" aria-label="HTML source" data-src></textarea>
      </div>
      <div class="flex items-center gap-3 rounded-b-xl border-t border-stone-200 bg-stone-50/80 px-3 py-1 text-[11px] text-stone-500 select-none">
        <span class="min-w-0 flex-1 truncate font-mono" data-path>p</span>
        <span class="tabular-nums" data-count>0 words</span>
      </div>
      <div class="absolute z-30 hidden rounded-xl border border-stone-200 bg-white p-1.5 text-sm shadow-xl" data-panel role="menu"></div>`);

    const $ = (s) => box.querySelector(s);
    const area = $("[data-area]"), src = $("[data-src]"), bar = $("[data-bar]"), panel = $("[data-panel]");
    const tableBar = $("[data-table-bar]"), imgBar = $("[data-img-bar]"), imgAlt = $("[data-img-alt]");
    area.innerHTML = clean(value.value);
    // an empty editor starts with a paragraph, so the first line typed is a <p>
    const ensureParagraph = () => { if (!area.firstElementChild && !area.textContent.trim()) area.innerHTML = "<p><br></p>"; };
    area.addEventListener("focus", ensureParagraph);
    let range = null, sourceMode = false, selectedImg = null;

    const placeholder = () => area.classList.toggle("rt-empty", !area.textContent.trim() && !area.querySelector("img, table, hr, li"));
    const save = () => { placeholder(); save2(); };
    const save2 = () => { value.value = sourceMode ? clean(src.value) : clean(area.innerHTML); count(); };
    const count = () => {
      const text = (sourceMode ? clean(src.value).replace(/<[^>]+>/g, " ") : area.innerText) || "";
      const n = (text.match(/\S+/g) || []).length;
      $("[data-count]").textContent = `${n} word${n === 1 ? "" : "s"}`;
    };
    const inArea = (node) => node && area.contains(node.nodeType === 1 ? node : node.parentNode);
    const remember = () => { const s = getSelection(); if (s.rangeCount && inArea(s.anchorNode)) range = s.getRangeAt(0).cloneRange(); };
    const restore = () => {
      // still typing in the editor: the live caret is the right one (a remembered one may be stale)
      if (document.activeElement === area) { const s = getSelection(); if (s.rangeCount && inArea(s.anchorNode)) return; }
      area.focus({ preventScroll: true });
      if (range) { const s = getSelection(); s.removeAllRanges(); s.addRange(range); }
    };
    // Browsers sometimes put a list, table or heading inside a <p>: lift it out, keeping the caret.
    const BLOCK_CHILD = "ul, ol, p, h2, h3, h4, blockquote, pre, table, hr, figure";
    const normalize = () => {
      const sel = getSelection(), r = sel.rangeCount ? sel.getRangeAt(0) : null;
      const keep = r && [r.startContainer, r.startOffset, r.endContainer, r.endOffset];
      let changed = false;
      area.querySelectorAll("p").forEach((p) => {
        if (!p.querySelector(BLOCK_CHILD)) return;
        changed = true;
        let run = null;  // inline content next to the blocks becomes its own <p>
        [...p.childNodes].forEach((n) => {
          if (n.nodeType === 1 && n.matches(BLOCK_CHILD)) { run = null; p.before(n); }
          else if (n.nodeType === 3 && !n.textContent.trim() && !run) n.remove();
          else { if (!run) { run = document.createElement("p"); p.before(run); } run.append(n); }
        });
        p.remove();
      });
      area.querySelectorAll(":is(ul, ol) > :is(ul, ol)").forEach((list) => {  // <ul><li/><ul> → inside the <li>
        const li = list.previousElementSibling;
        if (li && li.tagName === "LI") { li.append(list); changed = true; }
      });
      area.querySelectorAll("p:empty").forEach((p) => p.append(document.createElement("br")));
      if (changed && keep && area.contains(keep[0]) && area.contains(keep[2])) {
        try { const nr = document.createRange(); nr.setStart(keep[0], keep[1]); nr.setEnd(keep[2], keep[3]); sel.removeAllRanges(); sel.addRange(nr); } catch { /* caret stays where the browser put it */ }
      }
    };
    const exec = (cmd, arg = null) => { restore(); document.execCommand(cmd, false, arg); normalize(); remember(); save(); update(); };
    const current = () => { const s = getSelection(); return s.rangeCount && inArea(s.anchorNode) ? (s.anchorNode.nodeType === 1 ? s.anchorNode : s.anchorNode.parentNode) : null; };
    const up = (node, test) => { for (let n = node; n && n !== area; n = n.parentNode) if (n.nodeType === 1 && test(n)) return n; return null; };

    document.execCommand("defaultParagraphSeparator", false, "p");
    document.execCommand("styleWithCSS", false, false);

    // ---------------------------------------------------------------- toolbar state
    const update = () => {
      if (sourceMode) return;
      const node = current();
      bar.querySelectorAll("[aria-pressed][data-do]").forEach((b) => {
        const c = b.dataset.do;
        if (c === "source" || c === "full") return;
        let on = false;
        try { on = node ? document.queryCommandState(c) : false; } catch { on = false; }
        b.setAttribute("aria-pressed", String(on));
      });
      const block = node && up(node, (n) => n.tagName.toLowerCase() in BLOCKS);
      $("[data-block-label]").textContent = BLOCKS[block ? block.tagName.toLowerCase() : "p"];
      const inList = node && up(node, (n) => n.tagName === "LI");
      bar.querySelector('[data-do="indent"]').disabled = !inList;
      bar.querySelector('[data-do="outdent"]').disabled = !inList;
      const cell = node && up(node, (n) => n.tagName === "TD" || n.tagName === "TH");
      tableBar.classList.toggle("hidden", !cell); tableBar.classList.toggle("flex", !!cell);
      const path = [];
      for (let n = node; n && n !== area; n = n.parentNode) if (n.nodeType === 1) path.unshift(n.tagName.toLowerCase());
      $("[data-path]").textContent = path.length ? path.join(" › ") : "p";
    };
    document.addEventListener("selectionchange", () => { if (box.contains(document.activeElement)) { remember(); update(); } });

    // ---------------------------------------------------------------- panels (dropdowns)
    const closePanel = () => { panel.classList.add("hidden"); panel.innerHTML = ""; bar.querySelectorAll("[aria-expanded]").forEach((b) => b.setAttribute("aria-expanded", "false")); };
    const openPanel = (btn, fill, width = "") => {
      const open = !panel.classList.contains("hidden") && panel.dataset.for === btn.dataset.do;
      closePanel();
      if (open) return;
      remember();
      panel.dataset.for = btn.dataset.do;
      panel.style.width = width;
      fill(panel);
      panel.classList.remove("hidden");
      btn.setAttribute("aria-expanded", "true");
      const bx = box.getBoundingClientRect(), b = btn.getBoundingClientRect();
      panel.style.top = `${b.bottom - bx.top + 4}px`;
      panel.style.left = `${Math.max(4, Math.min(b.left - bx.left, bx.width - panel.offsetWidth - 4))}px`;
      const first = panel.querySelector("input, button");
      if (first && first.tagName === "INPUT") first.focus();
    };
    document.addEventListener("mousedown", (e) => { if (!panel.contains(e.target) && !e.target.closest("[aria-haspopup]")) closePanel(); });
    box.addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.classList.contains("hidden")) { e.preventDefault(); closePanel(); restore(); } });
    const item = (html, onClick, cls = "") => {
      const b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "menuitem");
      b.className = `flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left hover:bg-stone-100 ${cls}`;
      b.innerHTML = html;
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.addEventListener("click", () => { closePanel(); onClick(); });
      return b;
    };

    const blockMenu = (p) => {
      const styles = { p: "text-[14px]", h2: "text-xl font-semibold", h3: "text-lg font-semibold", h4: "text-[15px] font-semibold", blockquote: "border-l-2 border-stone-300 pl-2 italic text-stone-600", pre: "font-mono text-[13px]" };
      Object.entries(BLOCKS).forEach(([tag, name]) => p.append(item(`<span class="${styles[tag]}">${name}</span>`, () => exec("formatBlock", `<${tag}>`))));
    };

    const linkDialog = (p) => {
      restore();
      const a = up(current(), (n) => n.tagName === "A");
      const selected = getSelection().toString();
      p.innerHTML = `
        <div class="grid gap-2 p-1.5" data-link-form>
          <label class="grid gap-1 text-[12px] font-medium text-stone-600">Address<input type="text" class="input py-1.5 text-sm" placeholder="https://example.com or /contact" data-url value=""></label>
          ${a || selected ? "" : '<label class="grid gap-1 text-[12px] font-medium text-stone-600">Text to show<input type="text" class="input py-1.5 text-sm" data-text></label>'}
          <label class="flex items-center gap-2 text-[13px] text-stone-700"><input type="checkbox" class="size-4 accent-stone-900" data-blank> Open in a new tab</label>
          <p class="hidden text-[12px] text-red-600" data-err>Use a web address (https://…), a page on your site (/…), mailto: or tel:.</p>
          <div class="flex items-center gap-2 pt-1">
            ${a ? '<button type="button" class="mr-auto rounded-md px-2 py-1 text-[13px] font-semibold text-red-600 hover:bg-red-50" data-unlink>Remove link</button>' : ""}
            <button type="button" class="ml-auto rounded-md px-2.5 py-1 text-[13px] font-semibold text-stone-600 hover:bg-stone-100" data-cancel>Cancel</button>
            <button type="button" class="rounded-md bg-stone-900 px-3 py-1 text-[13px] font-semibold text-white hover:bg-stone-700" data-apply>${a ? "Update" : "Add link"}</button>
          </div>
        </div>`;
      const f = p.querySelector("[data-link-form]"), url = p.querySelector("[data-url]"), blank = p.querySelector("[data-blank]");
      if (a) { url.value = a.getAttribute("href") || ""; blank.checked = a.getAttribute("target") === "_blank"; }
      p.querySelector("[data-cancel]").addEventListener("click", () => { closePanel(); restore(); });
      const un = p.querySelector("[data-unlink]");
      if (un) un.addEventListener("click", () => { closePanel(); restore(); const s = getSelection(); s.selectAllChildren(a); document.execCommand("unlink"); save(); });
      // (a <div>, not a <form>: the editor sits inside the entry form, and forms can't nest)
      f.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target.tagName === "INPUT" && e.target.type === "text") { e.preventDefault(); apply(); } });
      p.querySelector("[data-apply]").addEventListener("click", () => apply());
      const apply = () => {
        const href = safeUrl(url.value);
        if (!href) { p.querySelector("[data-err]").classList.remove("hidden"); url.focus(); return; }
        const text = ((p.querySelector("[data-text]") || {}).value || "").trim() || href;  // read before the panel closes
        const newTab = blank.checked;
        closePanel(); restore();
        let link = a;
        if (link) link.setAttribute("href", href);
        else if (getSelection().isCollapsed) {
          link = document.createElement("a"); link.href = href; link.textContent = text;
          const r = getSelection().getRangeAt(0); r.insertNode(link); r.setStartAfter(link); r.collapse(true);
          getSelection().removeAllRanges(); getSelection().addRange(r);
        } else {
          document.execCommand("createLink", false, href);
          link = up(current(), (n) => n.tagName === "A") || [...area.querySelectorAll("a")].find((x) => x.getAttribute("href") === href);
        }
        if (link) { if (newTab) link.setAttribute("target", "_blank"); else link.removeAttribute("target"); }
        remember(); save(); update();
      };
    };

    const imageMenu = (p) => {
      p.innerHTML = '<p class="px-2 pt-1 pb-1.5 text-[11px] font-semibold tracking-wider text-stone-400 uppercase">From Files</p>';
      if (!IMAGES.length) {
        p.insertAdjacentHTML("beforeend", '<p class="px-2 pb-2 text-sm text-stone-500">No images yet. Upload them in <a class="font-medium text-indigo-600 hover:underline" href="/admin/files/">Files</a>.</p>');
        return;
      }
      const grid = document.createElement("div");
      grid.className = "grid max-h-72 grid-cols-3 gap-1.5 overflow-auto p-1";
      IMAGES.forEach((img) => {
        const b = item("", () => {
          restore();
          const el = document.createElement("img"); el.src = img.url; el.alt = img.title || "";
          document.execCommand("insertHTML", false, el.outerHTML);
          remember(); save();
        }, "flex-col! items-stretch! p-1! gap-1!");
        const t = document.createElement("img"); t.src = img.url; t.alt = ""; t.loading = "lazy";
        t.className = "aspect-square w-full rounded-md object-cover ring-1 ring-stone-200";
        const s = document.createElement("span"); s.className = "truncate text-[11px] text-stone-600"; s.textContent = img.title;
        b.append(t, s); grid.append(b);
      });
      p.append(grid);
    };

    const tableMenu = (p) => {
      const N = 8;
      p.innerHTML = `<p class="px-1 pb-1.5 text-[12px] font-medium text-stone-600" data-size>Insert table</p><div class="grid gap-0.5 p-1" style="grid-template-columns:repeat(${N},1fr)" data-grid></div>`;
      const grid = p.querySelector("[data-grid]"), size = p.querySelector("[data-size]");
      for (let r = 1; r <= N; r++) for (let c = 1; c <= N; c++) {
        const cell = document.createElement("button");
        cell.type = "button"; cell.dataset.r = r; cell.dataset.c = c;
        cell.className = "size-5 rounded-[3px] border border-stone-300 bg-white";
        cell.setAttribute("aria-label", `${r} × ${c} table`);
        cell.addEventListener("mouseenter", () => {
          grid.querySelectorAll("button").forEach((x) => {
            const on = +x.dataset.r <= r && +x.dataset.c <= c;
            x.classList.toggle("bg-indigo-500", on); x.classList.toggle("border-indigo-500", on); x.classList.toggle("bg-white", !on);
          });
          size.textContent = `${r} × ${c} table`;
        });
        cell.addEventListener("mousedown", (e) => e.preventDefault());
        cell.addEventListener("click", () => {
          closePanel(); restore();
          const row = (tag) => `<tr>${`<${tag}><br></${tag}>`.repeat(c)}</tr>`;
          const html = `<table data-new><thead>${row("th")}</thead><tbody>${row("td").repeat(Math.max(r - 1, 1))}</tbody></table><p><br></p>`;
          document.execCommand("insertHTML", false, html);
          normalize();
          const t = area.querySelector("table[data-new]");
          if (t) {
            t.removeAttribute("data-new");
            const first = t.querySelector("th, td"), rr = document.createRange();
            rr.setStart(first, 0); rr.collapse(true);
            getSelection().removeAllRanges(); getSelection().addRange(rr);
          }
          remember(); save(); update();
        });
        grid.append(cell);
      }
    };

    // ---------------------------------------------------------------- table tools
    const tableAction = (what) => {
      restore();
      const cell = up(current(), (n) => n.tagName === "TD" || n.tagName === "TH");
      if (!cell) return;
      const tr = cell.parentNode, table = up(cell, (n) => n.tagName === "TABLE"), idx = [...tr.children].indexOf(cell);
      const rows = [...table.querySelectorAll("tr")];
      const blankRow = (tag) => { const r = document.createElement("tr"); [...tr.children].forEach(() => { const c = document.createElement(tag); c.innerHTML = "<br>"; r.append(c); }); return r; };
      if (what === "rowAbove") tr.before(blankRow(tr.parentNode.tagName === "THEAD" ? "th" : "td"));
      if (what === "rowBelow") {
        if (tr.parentNode.tagName === "THEAD") { let body = table.querySelector("tbody"); if (!body) { body = document.createElement("tbody"); table.append(body); } body.prepend(blankRow("td")); }
        else tr.after(blankRow("td"));
      }
      if (what === "colLeft" || what === "colRight") rows.forEach((r) => {
        const ref = r.children[Math.min(idx, r.children.length - 1)];
        const c = document.createElement(r.parentNode.tagName === "THEAD" ? "th" : "td"); c.innerHTML = "<br>";
        if (ref) (what === "colLeft" ? ref.before(c) : ref.after(c)); else r.append(c);
      });
      if (what === "header") {
        const head = table.querySelector("thead");
        if (head) { // turn the header row back into a normal row
          const r = head.querySelector("tr");
          const body = table.querySelector("tbody") || table.appendChild(document.createElement("tbody"));
          const nr = document.createElement("tr");
          [...r.children].forEach((h) => { const d = document.createElement("td"); d.innerHTML = h.innerHTML; nr.append(d); });
          body.prepend(nr); head.remove();
        } else {
          const first = table.querySelector("tr"); const h = document.createElement("thead"); const nr = document.createElement("tr");
          [...first.children].forEach((d) => { const th = document.createElement("th"); th.innerHTML = d.innerHTML; nr.append(th); });
          h.append(nr); table.prepend(h); first.remove();
        }
      }
      if (what === "delRow") { tr.remove(); if (!table.querySelector("tr")) table.remove(); }
      if (what === "delCol") { rows.forEach((r) => r.children[idx] && r.children[idx].remove()); if (!table.querySelector("td, th")) table.remove(); }
      if (what === "delTable") table.remove();
      table.querySelectorAll("thead, tbody").forEach((s) => { if (!s.children.length) s.remove(); });
      save(); update();
    };
    tableBar.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
    tableBar.querySelectorAll("[data-tb]").forEach((b) => b.addEventListener("click", () => tableAction(b.dataset.tb)));

    // ---------------------------------------------------------------- images in the text: alt text, remove
    const selectImg = (img) => {
      if (selectedImg) selectedImg.classList.remove("rt-selected");
      selectedImg = img;
      imgBar.classList.toggle("hidden", !img); imgBar.classList.toggle("flex", !!img);
      if (img) { img.classList.add("rt-selected"); imgAlt.value = img.getAttribute("alt") || ""; }
    };
    area.addEventListener("click", (e) => selectImg(e.target.tagName === "IMG" ? e.target : null));
    area.addEventListener("keydown", () => selectImg(null));
    imgAlt.addEventListener("input", () => { if (selectedImg) { selectedImg.setAttribute("alt", imgAlt.value); save(); } });
    $("[data-img-remove]").addEventListener("click", () => { if (selectedImg) { selectedImg.remove(); selectImg(null); save(); } });

    // ---------------------------------------------------------------- source view and full screen
    const setSource = (on) => {
      sourceMode = on;
      if (on) { src.value = clean(area.innerHTML).replace(/(<\/(p|h2|h3|h4|blockquote|pre|ul|ol|table|figure)>|<hr>)/g, "$1\n").trim(); src.style.height = `${area.offsetHeight}px`; }
      else { area.innerHTML = clean(src.value); area.style.height = `${src.offsetHeight}px`; }
      area.classList.toggle("hidden", on); src.classList.toggle("hidden", !on);
      bar.querySelectorAll("[data-do]").forEach((b) => { if (b.dataset.do !== "source" && b.dataset.do !== "full") b.disabled = on; });
      bar.querySelector('[data-do="source"]').setAttribute("aria-pressed", String(on));
      tableBar.classList.add("hidden"); selectImg(null);
      $("[data-path]").textContent = on ? "HTML source: only safe tags are kept" : "p";
      (on ? src : area).focus();
      save();
    };
    src.addEventListener("input", save);
    let full = false;
    const setFull = (on) => {
      full = on;
      box.classList.toggle("rt-full", on);
      document.body.style.overflow = on ? "hidden" : "";
      const b = bar.querySelector('[data-do="full"]');
      b.setAttribute("aria-pressed", String(on)); b.innerHTML = icon(on ? "exit" : "full");
      b.title = on ? "Exit full screen (Esc)" : "Full screen";
      (sourceMode ? src : area).focus();
    };
    box.addEventListener("keydown", (e) => { if (e.key === "Escape" && full && panel.classList.contains("hidden")) setFull(false); });

    // ---------------------------------------------------------------- buttons
    bar.addEventListener("mousedown", (e) => { const b = e.target.closest("button"); if (b && !b.closest("[data-panel]")) e.preventDefault(); });
    bar.querySelectorAll("[data-do]").forEach((b) => b.addEventListener("click", () => {
      const c = b.dataset.do;
      if (c === "block") return openPanel(b, blockMenu, "12rem");
      if (c === "link") return openPanel(b, linkDialog, "20rem");
      if (c === "image") {
        if (!window.MediaPicker) return openPanel(b, imageMenu, "20rem");
        remember();
        return window.MediaPicker.open({
          type: "images", title: "Insert an image",
          onPick: (img) => {
            restore();
            const el = document.createElement("img"); el.src = img.url; el.alt = img.title || "";
            document.execCommand("insertHTML", false, el.outerHTML);
            remember(); save();
          },
        });
      }
      if (c === "table") return openPanel(b, tableMenu);
      if (c === "source") return setSource(!sourceMode);
      if (c === "full") return setFull(!full);
      if (c === "removeFormat") { exec("removeFormat"); exec("formatBlock", "<p>"); return; }
      exec(c);
    }));

    // ---------------------------------------------------------------- typing, keys, paste
    area.addEventListener("input", () => { normalize(); save(); update(); });
    area.addEventListener("keydown", (e) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "k") { e.preventDefault(); openPanel(bar.querySelector('[data-do="link"]'), linkDialog, "20rem"); }
      if (e.key === "Tab" && up(current(), (n) => n.tagName === "LI")) { e.preventDefault(); exec(e.shiftKey ? "outdent" : "indent"); return; }
      const cell = e.key === "Tab" && up(current(), (n) => n.tagName === "TD" || n.tagName === "TH");
      if (cell) { // Tab / Shift+Tab move between cells; Tab in the last cell adds a row
        e.preventDefault();
        const cells = [...up(cell, (n) => n.tagName === "TABLE").querySelectorAll("th,td")];
        let next = cells[cells.indexOf(cell) + (e.shiftKey ? -1 : 1)];
        if (!next && !e.shiftKey) {
          const tr = document.createElement("tr");
          [...cell.parentNode.children].forEach(() => { const c = document.createElement("td"); c.innerHTML = "<br>"; tr.append(c); });
          const body = cell.closest("tbody") || cell.closest("table").appendChild(document.createElement("tbody"));
          body.append(tr);
          next = tr.firstChild;
        }
        if (next) {
          const r = document.createRange(); r.selectNodeContents(next); r.collapse(false);
          const s = getSelection(); s.removeAllRanges(); s.addRange(r);
          save();
        }
      }
    });
    area.addEventListener("paste", (e) => {
      e.preventDefault();
      const cd = e.clipboardData || window.clipboardData;
      const html = cd.getData("text/html");
      if (html && !e.shiftKey) document.execCommand("insertHTML", false, clean(html));
      else document.execCommand("insertText", false, cd.getData("text/plain"));
      save();
    });
    area.addEventListener("drop", (e) => { if (e.dataTransfer && e.dataTransfer.files.length) e.preventDefault(); });  // images come from Files
    box.closest("form").addEventListener("submit", save);
    placeholder(); count(); update();
  };

  document.querySelectorAll("[data-rt]").forEach(build);
})();
