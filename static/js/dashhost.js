/* The site's own dashboard: one sealed, full-screen frame (no allow-same-origin). Moving between its
   pages loads the next page's document into the same frame (no full reload); Back / Forward work.
   Anything else (the builders, sign out…) is a normal page load. */
(() => {
  const frame = document.querySelector("iframe[data-dash-frame]");
  if (!frame) return;
  const edit = document.querySelector("[data-dash-edit]");
  const isDash = (p) => /^\/admin\/(d(\/|\?|$)|\?|$)/.test(p);
  let turn = 0;
  // The page's document, with this person's small settings (sidebar folded…) given to it up front.
  const withPrefs = (doc) => {
    const prefs = JSON.stringify(window.dashPrefs ? window.dashPrefs.all() : {}).replace(/</g, "\\u003c");
    return doc.replace(/<head>/i, () => `<head><script>window.__PREFS__=${prefs};<\/script>`);
  };
  const first = document.getElementById("dash-doc");
  if (first) frame.srcdoc = withPrefs(JSON.parse(first.textContent));
  const load = async (p, push) => {
    const mine = ++turn;
    try {
      const r = await fetch(p, { headers: { "X-Dash-Doc": "1", "Accept": "application/json" }, credentials: "same-origin" });
      if (!r.ok || !(r.headers.get("content-type") || "").includes("json")) { location.assign(p); return; }
      const d = await r.json();
      if (mine !== turn) return; // a later click won
      frame.srcdoc = withPrefs(d.doc);
      document.title = d.title;
      if (edit) { edit.href = d.edit || edit.dataset.fallback; }
      if (push) history.pushState({ dash: 1 }, "", p);
    } catch { location.assign(p); }
  };
  window.dashNavigate = (p, reload) => {
    if (!isDash(p)) return false;
    const here = location.pathname + location.search;
    load(p, !(reload || p === here));
    return true;
  };
  window.addEventListener("popstate", () => load(location.pathname + location.search, false));
  frame.focus();
})();
