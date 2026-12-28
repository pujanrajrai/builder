/* The admin bridge, admin side. Admin screens and dashboard HTML widgets run in sandboxed
   frames (iframe[data-admin-frame], no allow-same-origin): they can't touch this page, its
   cookies or its session. They post messages; only these requests are answered:

     data   -> POST /admin/api/data/ (the server checks and limits everything: adminapi.py)
     run    -> POST /run/<slug>/ as the signed-in person (the server limits runs per person)
     go     -> open an /admin/… address here      open  -> open an http(s) address in a new tab
     toast  -> a short message                    height -> the frame's height (auto-height frames)
     upload -> POST /admin/api/upload/ one private file (only where the page allows it: data-upload)
     pref   -> remember a small setting for this person on this computer (e.g. the sidebar folded)

   Here we also keep a frame from flooding the server: at most 6 calls at once per frame
   (more wait their turn, up to 200 waiting), and a frame whose calls keep failing with
   "too many" waits before its next call. */
(() => {
  // Loaded in <head>, not deferred: a frame's script can start before the page has finished
  // loading, and its first calls must not be lost. Its settings are on its own <script> tag.
  const me = document.currentScript;
  if (!me || !me.dataset.api) return;
  const conf = () => ({ API: me.dataset.api, CSRF: me.dataset.csrf, UPLOAD: me.dataset.upload || "" });
  const PREF_KEY = /^[a-z0-9_-]{1,40}$/, PREF_MAX = 30;
  const MAX_ACTIVE = 6, MAX_WAITING = 200;
  const state = new WeakMap(); // frame window -> {active, queue, pauseUntil}

  const frames = () => Array.from(document.querySelectorAll("iframe[data-admin-frame]"));
  const frameFor = (win) => frames().find((f) => f.contentWindow === win);

  const toast = (text, kind) => {
    let box = document.querySelector("[data-bridge-toasts]");
    if (!box) {
      box = document.createElement("div");  // (only after the page has loaded: toasts come from calls)
      box.setAttribute("data-bridge-toasts", "");
      box.className = "pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2";
      box.setAttribute("role", "status");
      document.body.appendChild(box);
    }
    const t = document.createElement("div");
    const tone = kind === "error" ? "border-red-200 bg-red-50 text-red-800" : kind === "info" ? "border-stone-200 bg-white text-stone-700" : "border-emerald-200 bg-emerald-50 text-emerald-800";
    t.className = `pointer-events-auto rounded-xl border px-4 py-3 text-sm font-medium shadow-lg ${tone}`;
    t.textContent = String(text).slice(0, 300);
    box.appendChild(t);
    setTimeout(() => t.remove(), 4000);
  };

  const signOut = () => { // signing out is a POST (with the CSRF token), never a link
    const f = document.createElement("form");
    f.method = "post"; f.action = "/admin/logout/";
    const t = document.createElement("input");
    t.type = "hidden"; t.name = "csrfmiddlewaretoken"; t.value = conf().CSRF;
    f.appendChild(t); document.body.appendChild(f); f.submit();
  };

  const post = async (url, body) => {
    const r = await fetch(url, {
      method: "POST", credentials: "same-origin", redirect: "error",
      headers: { "Content-Type": "application/json", "X-CSRFToken": conf().CSRF, "Accept": "application/json" },
      body: JSON.stringify(body),
    });
    let data;
    try { data = await r.json(); } catch { throw Object.assign(new Error(r.status === 403 ? "Signed out or the page is old: reload it." : `Failed (${r.status}).`), { status: r.status }); }
    if (!r.ok || data.ok === false) throw Object.assign(new Error(data.error || `Failed (${r.status}).`), { status: r.status });
    return data.result;
  };

  const handlers = {
    data: (a) => post(conf().API, a),
    run: (a) => {
      const slug = String(a.slug || "");
      if (!/^[a-z0-9][a-z0-9_-]{0,79}$/.test(slug)) throw new Error("Unknown algorithm.");
      return post(`/run/${slug}/`, a.input && typeof a.input === "object" ? a.input : {});
    },
    go: (a) => {
      const p = String(a.path || "");
      if (!p.startsWith("/admin/") || p.startsWith("//") || p.includes("\\")) throw new Error("go() only opens /admin/… addresses.");
      if (p.split("?")[0] === "/admin/logout/") { signOut(); return true; }
      if (window.dashNavigate && window.dashNavigate(p, !!a.reload)) return true; // the own dashboard: same frame
      location.assign(p);
      return true;
    },
    open: (a) => {
      const u = String(a.url || "");
      if (!/^https?:\/\//i.test(u) && !(u.startsWith("/") && !u.startsWith("//"))) throw new Error("open() only opens http(s) links.");
      window.open(u, "_blank", "noopener,noreferrer");
      return true;
    },
    toast: (a) => { toast(a.text || "", a.kind); return true; },
    upload: async (a) => {
      if (!conf().UPLOAD) throw new Error("Uploads aren't available here.");
      const f = a.file;
      if (!(f instanceof Blob)) throw new Error("upload() needs a file.");
      if (f.size > 5 * 1024 * 1024) throw new Error("Too big: at most 5 MB.");
      const body = new FormData();
      body.append("file", f, (f.name || "file").slice(0, 200));
      const r = await fetch(conf().UPLOAD, { method: "POST", credentials: "same-origin", redirect: "error",
        headers: { "X-CSRFToken": conf().CSRF, "Accept": "application/json" }, body });
      let d;
      try { d = await r.json(); } catch { throw Object.assign(new Error(`Upload failed (${r.status}).`), { status: r.status }); }
      if (!r.ok || !d.ok) throw Object.assign(new Error(d.error || `Upload failed (${r.status}).`), { status: r.status });
      return d.result;
    },
    pref: (a) => window.dashPrefs ? window.dashPrefs.set(a.key, a.value) : null,
  };

  // Small settings the dashboard keeps for this person on this computer (its frame has no storage of
  // its own). Strings only, a few keys; they're given to the next page when it loads (window.__PREFS__).
  window.dashPrefs = {
    all() {
      try { const v = JSON.parse(localStorage.getItem("dash-prefs") || "{}"); return v && typeof v === "object" ? v : {}; } catch { return {}; }
    },
    set(key, value) {
      key = String(key || "");
      if (!PREF_KEY.test(key)) throw new Error("A setting's name: a-z, 0-9, - and _ only.");
      const all = this.all();
      if (value === null || value === undefined) delete all[key];
      else {
        if (!(key in all) && Object.keys(all).length >= PREF_MAX) throw new Error("Too many settings.");
        all[key] = String(value).slice(0, 200);
      }
      try { localStorage.setItem("dash-prefs", JSON.stringify(all)); } catch { /* private mode: not kept */ }
      return true;
    },
  };

  const pump = (win) => {
    const s = state.get(win);
    if (!s) return;
    const wait = s.pauseUntil - Date.now();
    if (wait > 0) { if (!s.timer) s.timer = setTimeout(() => { s.timer = null; pump(win); }, wait); return; }
    while (s.active < MAX_ACTIVE && s.queue.length) {
      const job = s.queue.shift();
      s.active++;
      Promise.resolve().then(() => handlers[job.op](job.args))
        .then((result) => win.postMessage({ __admin: 1, id: job.id, ok: true, result }, "*"),
              (err) => {
                if (err && err.status === 429) s.pauseUntil = Date.now() + 5000; // slow a frame that floods
                win.postMessage({ __admin: 1, id: job.id, ok: false, error: String((err && err.message) || err) }, "*");
              })
        .finally(() => { s.active--; pump(win); });
    }
  };

  window.addEventListener("message", (e) => {
    const d = e.data;
    if (!d || d.__admin !== 1 || typeof d.op !== "string") return;
    const frame = frameFor(e.source);
    if (!frame) return; // only our own sandboxed frames
    if (d.op === "height") {
      if (frame.hasAttribute("data-auto-height")) {
        const h = Math.max(120, Math.min(20000, Number(d.h) || 0));
        frame.style.height = h + "px";
      }
      return;
    }
    if (!Object.prototype.hasOwnProperty.call(handlers, d.op)) {
      e.source.postMessage({ __admin: 1, id: d.id, ok: false, error: `Unknown call ${d.op}.` }, "*");
      return;
    }
    let s = state.get(e.source);
    if (!s) { s = { active: 0, queue: [], pauseUntil: 0, timer: null }; state.set(e.source, s); }
    if (s.queue.length >= MAX_WAITING) {
      e.source.postMessage({ __admin: 1, id: d.id, ok: false, error: "Too many calls waiting: wait for answers before asking again." }, "*");
      return;
    }
    s.queue.push({ id: d.id, op: d.op, args: d.args && typeof d.args === "object" ? d.args : {} });
    pump(e.source);
  });
})();
