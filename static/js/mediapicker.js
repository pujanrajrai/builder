/* File picker: a pop-up with your images as thumbnails, search, pages of 30, and upload
   (button or drag and drop). Used by every image/file choice in the admin:

     <select data-media-pick data-media-type="images|all"> … </select>   (enhanced in place)
     MediaPicker.open({ type: "images", current: 12, onPick(file) { … } })

   The <select> stays the real form field, so saving works exactly as before (and without JS). */
(() => {
  "use strict";
  const cfgEl = document.querySelector("[data-media-config]");
  if (!cfgEl) return;
  // data-mp-* names: plain data-upload etc. would collide with other admin scripts' selectors
  const d = cfgEl.dataset;
  const cfg = { library: d.mpLibrary, upload: d.mpUpload, accept: d.mpAccept, maxMb: d.mpMaxMb, csrf: d.mpCsrf };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const IMAGE_EXT = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".ico"];
  const icon = {
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
    file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    check: '<path d="m5 12 5 5L20 7"/>',
    left: '<path d="m15 18-6-6 6-6"/>', right: '<path d="m9 18 6-6-6-6"/>',
  };
  const svg = (name, cls = "size-4") => `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icon[name]}</svg>`;

  // ------------------------------------------------------------------ the pop-up
  let dlg, state;
  const build = () => {
    dlg = document.createElement("div");
    dlg.className = "fixed inset-0 z-[60] hidden items-center justify-center bg-stone-900/50 p-3 backdrop-blur-[2px] sm:p-6";
    dlg.setAttribute("role", "dialog");
    dlg.setAttribute("aria-modal", "true");
    dlg.setAttribute("aria-labelledby", "mp-title");
    dlg.innerHTML = `
      <div class="relative flex h-[min(88vh,780px)] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl ring-1 ring-stone-900/5" data-box>
        <div class="flex items-center gap-3 border-b border-stone-200 px-5 py-3.5">
          <h2 id="mp-title" class="text-base font-semibold tracking-tight" data-title>Choose an image</h2>
          <span class="text-xs text-stone-500 tabular-nums" data-total></span>
          <button type="button" class="ml-auto grid size-8 place-items-center rounded-lg text-stone-500 hover:bg-stone-100 hover:text-stone-900" data-close aria-label="Close">${svg("x", "size-5")}</button>
        </div>
        <div class="flex flex-wrap items-center gap-2 border-b border-stone-100 bg-stone-50/60 px-5 py-2.5">
          <label class="relative min-w-0 flex-1 sm:max-w-sm">
            <span class="sr-only">Search files</span>
            <span class="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-stone-400">${svg("search")}</span>
            <input type="search" class="input py-2 pl-9 text-sm" placeholder="Search by name" autocomplete="off" data-q>
          </label>
          <div class="flex rounded-lg bg-stone-200/60 p-0.5 text-[13px] font-semibold" data-kinds>
            <button type="button" class="rounded-md px-3 py-1.5" data-kind="images">Images</button>
            <button type="button" class="rounded-md px-3 py-1.5" data-kind="all">All files</button>
          </div>
          <label class="btn-primary ml-auto cursor-pointer py-2 text-sm">${svg("upload")}<span>Upload</span>
            <input type="file" multiple class="sr-only" data-file></label>
        </div>
        <div class="hidden border-b border-red-200 bg-red-50 px-5 py-2 text-sm font-medium text-red-800" role="alert" data-error></div>
        <div class="hidden border-b border-indigo-100 bg-indigo-50 px-5 py-2" data-progress>
          <div class="flex items-center justify-between text-xs font-semibold text-indigo-800"><span data-progress-label>Uploading…</span><span data-progress-pct>0%</span></div>
          <div class="mt-1.5 h-1.5 overflow-hidden rounded-full bg-indigo-100"><div class="h-full w-0 rounded-full bg-indigo-600 transition-[width]" data-progress-bar></div></div>
        </div>
        <div class="relative min-h-0 flex-1 overflow-y-auto p-5" data-scroll>
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5" role="listbox" aria-label="Files" data-grid></div>
          <div class="hidden h-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-stone-300 p-10 text-center" data-empty></div>
          <div class="pointer-events-none absolute inset-3 hidden flex-col items-center justify-center rounded-2xl border-2 border-dashed border-indigo-400 bg-indigo-50/90 text-indigo-800" data-drop>
            ${svg("upload", "size-8")}<p class="mt-2 font-semibold">Drop to upload</p><p class="text-sm text-indigo-700/80">Up to 20 files, ${esc(cfg.maxMb)} MB each</p>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-3 border-t border-stone-200 px-5 py-3">
          <div class="flex items-center gap-1" data-pager>
            <button type="button" class="grid size-8 place-items-center rounded-lg text-stone-600 ring-1 ring-stone-200 hover:bg-stone-50 disabled:opacity-40" data-prev aria-label="Previous page">${svg("left")}</button>
            <span class="min-w-24 px-2 text-center text-[13px] font-medium text-stone-600 tabular-nums" data-page-label></span>
            <button type="button" class="grid size-8 place-items-center rounded-lg text-stone-600 ring-1 ring-stone-200 hover:bg-stone-50 disabled:opacity-40" data-next aria-label="Next page">${svg("right")}</button>
          </div>
          <p class="hidden min-w-0 flex-1 truncate text-sm text-stone-600 sm:block" data-chosen></p>
          <div class="ml-auto flex items-center gap-2">
            <button type="button" class="btn-ghost py-2 text-sm" data-close>Cancel</button>
            <button type="button" class="btn-primary py-2 text-sm disabled:cursor-not-allowed disabled:opacity-40" data-use disabled>Use image</button>
          </div>
        </div>
      </div>`;
    document.body.append(dlg);
    const $ = (s) => dlg.querySelector(s);

    dlg.addEventListener("click", (e) => {
      if (e.target === dlg || e.target.closest("[data-close]")) close();
      const card = e.target.closest("[data-id]");
      if (card) select(+card.dataset.id);
      const kind = e.target.closest("[data-kind]");
      if (kind && !kind.disabled) { state.type = kind.dataset.kind; state.page = 1; load(); }
      if (e.target.closest("[data-upload-empty]")) $("[data-file]").click();
    });
    dlg.addEventListener("dblclick", (e) => { const card = e.target.closest("[data-id]"); if (card) { select(+card.dataset.id); use(); } });
    $("[data-use]").addEventListener("click", use);
    $("[data-prev]").addEventListener("click", () => { if (state.page > 1) { state.page -= 1; load(); } });
    $("[data-next]").addEventListener("click", () => { if (state.page < state.pages) { state.page += 1; load(); } });
    let t;
    $("[data-q]").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { state.q = e.target.value.trim(); state.page = 1; load(); }, 250); });
    $("[data-file]").addEventListener("change", (e) => { upload([...e.target.files]); e.target.value = ""; });
    document.addEventListener("keydown", (e) => {
      if (dlg.classList.contains("hidden")) return;
      if (e.key === "Escape") { e.preventDefault(); close(); }
      if (e.key === "Enter" && state.selected && e.target.tagName !== "INPUT") { e.preventDefault(); use(); }
      const keys = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols(), ArrowUp: -cols() };
      if (keys[e.key] && e.target.tagName !== "INPUT") {
        e.preventDefault();
        const i = state.items.findIndex((x) => x.id === state.selected);
        const next = state.items[Math.min(Math.max(i + keys[e.key], 0), state.items.length - 1)];
        if (next) { select(next.id); dlg.querySelector(`[data-id="${next.id}"]`).focus(); }
      }
    });
    // drag and drop anywhere on the pop-up
    let depth = 0;
    const box = $("[data-box]"), drop = $("[data-drop]");
    box.addEventListener("dragenter", (e) => { if ([...e.dataTransfer.types].includes("Files")) { depth += 1; drop.classList.replace("hidden", "flex"); } });
    box.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) drop.classList.replace("flex", "hidden"); });
    box.addEventListener("dragover", (e) => e.preventDefault());
    box.addEventListener("drop", (e) => { e.preventDefault(); depth = 0; drop.classList.replace("flex", "hidden"); upload([...e.dataTransfer.files]); });
  };
  const $ = (s) => dlg.querySelector(s);
  const cols = () => getComputedStyle($("[data-grid]")).gridTemplateColumns.split(" ").length;

  const showError = (msg) => { const el = $("[data-error]"); el.textContent = msg || ""; el.classList.toggle("hidden", !msg); };

  const skeleton = () => {
    $("[data-grid]").innerHTML = Array.from({ length: 10 }, () =>
      '<div class="animate-pulse"><div class="aspect-square rounded-xl bg-stone-100"></div><div class="mt-2 h-3 w-3/4 rounded bg-stone-100"></div></div>').join("");
  };

  let ctrl;
  const load = async () => {
    $("[data-kinds]").classList.toggle("hidden", state.lockType);
    $("[data-kinds]").querySelectorAll("[data-kind]").forEach((b) => {
      const on = b.dataset.kind === state.type;
      b.className = `rounded-md px-3 py-1.5 transition ${on ? "bg-white text-stone-900 shadow-sm" : "text-stone-500 hover:text-stone-800"}`;
      b.disabled = state.lockType && !on;
      b.hidden = state.lockType && !on;
    });
    if (ctrl) ctrl.abort();
    ctrl = new AbortController();
    skeleton();
    $("[data-empty]").classList.add("hidden");
    $("[data-grid]").classList.remove("hidden");
    const url = `${cfg.library}?type=${state.type}&page=${state.page}&q=${encodeURIComponent(state.q)}`;
    try {
      const r = await fetch(url, { signal: ctrl.signal, headers: { Accept: "application/json" }, credentials: "same-origin" });
      if (!r.ok) throw new Error();
      const d = await r.json();
      Object.assign(state, { items: d.items, page: d.page, pages: d.pages, total: d.total });
      d.items.forEach((x) => { state.known[x.id] = x; });
      render();
    } catch (err) {
      if (err.name === "AbortError") return;
      $("[data-grid]").innerHTML = "";
      showError("Couldn't load your files. Check your connection and try again.");
    }
  };

  const render = () => {
    const grid = $("[data-grid]");
    $("[data-total]").textContent = state.total ? `${state.total} ${state.type === "images" ? "image" : "file"}${state.total === 1 ? "" : "s"}` : "";
    $("[data-page-label]").textContent = state.pages > 1 ? `Page ${state.page} of ${state.pages}` : (state.total ? "All shown" : "");
    $("[data-prev]").disabled = state.page <= 1;
    $("[data-next]").disabled = state.page >= state.pages;
    $("[data-pager]").classList.toggle("invisible", state.pages <= 1);
    if (!state.items.length) {
      grid.innerHTML = "";
      grid.classList.add("hidden");
      const empty = $("[data-empty]");
      empty.classList.replace("hidden", "flex");
      empty.innerHTML = state.q
        ? `<p class="font-semibold">Nothing matches “${esc(state.q)}”</p><p class="mt-1 text-sm text-stone-500">Try another word, or upload a new file.</p>`
        : `<span class="grid size-14 place-items-center rounded-2xl bg-indigo-50 text-indigo-600">${svg("image", "size-7")}</span>
           <p class="mt-4 font-semibold">No ${state.type === "images" ? "images" : "files"} yet</p>
           <p class="mt-1 max-w-sm text-sm text-stone-500">Drag ${state.type === "images" ? "pictures" : "files"} here from your computer, or</p>
           <button type="button" class="btn-primary mt-4 py-2 text-sm" data-upload-empty>${svg("upload")}Upload</button>`;
      return;
    }
    grid.innerHTML = state.items.map((f) => {
      const on = f.id === state.selected;
      const thumb = f.image
        ? `<img src="${esc(f.url)}" alt="" loading="lazy" decoding="async" class="size-full object-${f.ext === "SVG" || f.ext === "ICO" ? "contain p-4" : "cover"} transition duration-200 group-hover:scale-[1.03]">`
        : `<span class="grid size-full place-items-center text-stone-400">${svg("file", "size-9")}<span class="absolute bottom-2 rounded bg-white px-1.5 font-mono text-[11px] font-semibold text-stone-600 ring-1 ring-stone-200">${esc(f.ext)}</span></span>`;
      return `<button type="button" role="option" aria-selected="${on}" data-id="${f.id}" title="${esc(f.title)}"
          class="group rounded-xl p-1 text-left transition focus:outline-none focus-visible:ring-4 focus-visible:ring-indigo-500/30 ${on ? "bg-indigo-50 ring-2 ring-indigo-500" : "hover:bg-stone-50"}">
          <span class="relative block aspect-square overflow-hidden rounded-lg bg-[repeating-conic-gradient(#f5f5f4_0_25%,#fff_0_50%)] bg-[length:16px_16px] ring-1 ring-stone-200">${thumb}
            <span class="absolute top-2 right-2 grid size-6 place-items-center rounded-full bg-indigo-600 text-white shadow ${on ? "" : "hidden"}">${svg("check", "size-3.5")}</span>
          </span>
          <span class="mt-1.5 block truncate px-0.5 text-[13px] font-medium text-stone-800">${esc(f.title)}</span>
          <span class="block truncate px-0.5 text-[11px] text-stone-500">${esc(f.ext)} · ${esc(f.size)}</span>
        </button>`;
    }).join("");
  };

  const select = (id) => {
    state.selected = id;
    const f = state.known[id];
    $("[data-use]").disabled = !f;
    $("[data-chosen]").innerHTML = f ? `Selected: <span class="font-semibold text-stone-900">${esc(f.title)}</span>` : "";
    dlg.querySelectorAll("[data-id]").forEach((b) => {
      const on = +b.dataset.id === id;
      b.setAttribute("aria-selected", on);
      b.classList.toggle("bg-indigo-50", on); b.classList.toggle("ring-2", on); b.classList.toggle("ring-indigo-500", on);
      b.classList.toggle("hover:bg-stone-50", !on);
      b.querySelector("[class*='bg-indigo-600']").classList.toggle("hidden", !on);
    });
  };

  const use = () => {
    const f = state.known[state.selected];
    if (!f) return;
    const cb = state.onPick;
    close();
    if (cb) cb(f);
  };

  const upload = (files) => {
    if (!files.length) return;
    showError("");
    const max = (+cfg.maxMb || 20) * 1048576;
    const okExt = (cfg.accept || "").split(",");
    const bad = [];
    const good = files.filter((f) => {
      const ext = (f.name.match(/\.[^.]+$/) || [""])[0].toLowerCase();
      if (okExt.length && okExt[0] && !okExt.includes(ext)) { bad.push(`${f.name}: this file type isn't allowed.`); return false; }
      if (state.type === "images" && !IMAGE_EXT.includes(ext)) { bad.push(`${f.name}: not an image.`); return false; }
      if (f.size > max) { bad.push(`${f.name}: larger than ${cfg.maxMb} MB.`); return false; }
      return true;
    }).slice(0, 20);
    if (!good.length) { showError(bad.join(" ")); return; }
    const body = new FormData();
    good.forEach((f) => body.append("files", f));
    body.append("type", state.type);
    const xhr = new XMLHttpRequest();
    const bar = $("[data-progress]");
    bar.classList.remove("hidden");
    $("[data-progress-label]").textContent = `Uploading ${good.length} file${good.length === 1 ? "" : "s"}…`;
    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      const pct = Math.round((e.loaded / e.total) * 100);
      $("[data-progress-bar]").style.width = pct + "%";
      $("[data-progress-pct]").textContent = pct + "%";
    };
    xhr.onloadend = () => {
      bar.classList.add("hidden");
      $("[data-progress-bar]").style.width = "0";
      let d = {};
      try { d = JSON.parse(xhr.responseText); } catch {}
      const errors = bad.concat(d.errors || []);
      if (xhr.status === 0) errors.push("Upload failed: check your connection.");
      else if (!d.items && xhr.status >= 400) errors.push("Upload failed. Try again.");
      showError(errors.join(" "));
      (d.items || []).forEach((x) => { state.known[x.id] = x; });
      if (d.items && d.items.length) {
        state.page = 1; state.q = ""; $("[data-q]").value = "";
        load().then(() => select(d.items[0].id));
      }
    };
    xhr.open("POST", cfg.upload);
    xhr.setRequestHeader("X-CSRFToken", cfg.csrf);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.send(body);
  };

  let lastFocus;
  const open = (opts = {}) => {
    if (!dlg) build();
    lastFocus = document.activeElement;
    state = { type: opts.type === "all" ? "all" : "images", lockType: opts.type === "images", q: "", page: 1, pages: 1,
              total: 0, items: [], known: {}, selected: opts.current ? +opts.current : null, onPick: opts.onPick };
    if (opts.currentFile) state.known[opts.currentFile.id] = opts.currentFile;
    $("[data-title]").textContent = opts.title || (state.type === "images" ? "Choose an image" : "Choose a file");
    $("[data-use]").textContent = state.type === "images" ? "Use image" : "Use file";
    $("[data-file]").accept = state.type === "images" ? IMAGE_EXT.join(",") : (cfg.accept || "");
    $("[data-q]").value = "";
    showError("");
    select(state.selected);
    dlg.classList.replace("hidden", "flex");
    document.body.style.overflow = "hidden";
    load();
    setTimeout(() => $("[data-q]").focus(), 30);
  };
  const close = () => {
    dlg.classList.replace("flex", "hidden");
    document.body.style.overflow = "";
    if (ctrl) ctrl.abort();
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  };
  window.MediaPicker = { open };

  // ------------------------------------------------------------------ <select data-media-pick>
  const enhance = (sel) => {
    if (sel.dataset.mediaReady) return;
    sel.dataset.mediaReady = "1";
    const type = sel.dataset.mediaType === "all" ? "all" : "images";
    const noneLabel = (sel.options[0] && sel.options[0].value === "" && sel.options[0].textContent.trim()) || "None";
    sel.classList.add("sr-only");
    sel.tabIndex = -1;
    sel.setAttribute("aria-hidden", "true");
    const ui = document.createElement("div");
    ui.className = `flex items-center gap-3 rounded-xl border bg-white p-2 pr-2.5 transition ${sel.classList.contains("border-red-400") ? "border-red-400" : "border-stone-300"}`;
    sel.after(ui);
    // keep the old inline preview out of the way: this widget shows the picture
    const oldPrev = sel.parentNode.querySelector("[data-image-preview]");
    if (oldPrev) oldPrev.remove();

    const draw = () => {
      const o = sel.selectedOptions[0];
      const has = o && o.value;
      const url = has ? o.dataset.url : "";
      const isImg = url && IMAGE_EXT.some((x) => url.toLowerCase().endsWith(x));
      ui.innerHTML = `
        <button type="button" class="relative grid size-14 shrink-0 place-items-center overflow-hidden rounded-lg bg-stone-100 text-stone-400 ring-1 ring-stone-200 hover:ring-indigo-300" data-pick aria-label="${has ? "Change" : "Choose"} ${type === "images" ? "image" : "file"}">
          ${isImg ? `<img src="${esc(url)}" alt="" class="size-full object-cover">` : svg(has ? "file" : "image", "size-6")}
        </button>
        <div class="min-w-0 flex-1">
          <p class="truncate text-sm font-medium ${has ? "text-stone-900" : "text-stone-500"}">${esc(has ? o.textContent.trim() : noneLabel)}</p>
          <p class="truncate text-xs text-stone-500">${has ? esc(url) : (type === "images" ? "Pick from your images or upload a new one" : "Pick from your files or upload a new one")}</p>
        </div>
        ${has ? `<button type="button" class="grid size-8 shrink-0 place-items-center rounded-lg text-stone-400 hover:bg-red-50 hover:text-red-600" data-clear title="Remove" aria-label="Remove">${svg("x")}</button>` : ""}
        <button type="button" class="shrink-0 rounded-lg px-3 py-1.5 text-[13px] font-semibold text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50" data-pick>${has ? "Change" : "Choose"}</button>`;
    };
    ui.addEventListener("click", (e) => {
      if (e.target.closest("[data-clear]")) {
        sel.value = "";
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        draw();
      }
      if (e.target.closest("[data-pick]")) {
        const label = sel.id && document.querySelector(`label[for="${sel.id}"]`);
        const cur = sel.selectedOptions[0];
        open({
          type, current: sel.value || null,
          currentFile: cur && cur.value ? { id: +cur.value, title: cur.textContent.trim(), url: cur.dataset.url || "" } : null,
          title: label ? `Choose: ${label.textContent.trim()}` : undefined,
          onPick: (f) => {
            let opt = [...sel.options].find((x) => x.value === String(f.id));
            if (!opt) { opt = new Option(f.title, f.id); sel.append(opt); }
            opt.dataset.url = f.url;
            sel.value = String(f.id);
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            sel.dispatchEvent(new Event("input", { bubbles: true }));
            draw();
          },
        });
      }
    });
    sel.addEventListener("change", draw);
    draw();
  };
  const scan = (root = document) => root.querySelectorAll("select[data-media-pick]").forEach(enhance);
  scan();
  window.MediaPicker.scan = scan;
})();
