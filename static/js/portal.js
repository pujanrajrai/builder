(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  // Sidebar (mobile)
  const app = $(".app");
  $$("[data-sidebar-toggle]").forEach(b => b.addEventListener("click", () => app.classList.toggle("sb-open")));
  $$("[data-sidebar-close]").forEach(b => b.addEventListener("click", () => app.classList.remove("sb-open")));

  // Close the user menu when clicking elsewhere
  document.addEventListener("click", e => $$(".usermenu[open]").forEach(d => { if (!d.contains(e.target)) d.removeAttribute("open"); }));

  // Toasts
  $$("[data-dismiss]").forEach(b => b.addEventListener("click", () => b.closest(".toast").remove()));
  setTimeout(() => $$(".toast-success").forEach(t => t.remove()), 6000);

  // Clickable table rows
  $$("tr[data-href]").forEach(tr => tr.addEventListener("click", e => { if (!e.target.closest("a,button,form")) location.href = tr.dataset.href; }));

  // Confirm before destructive forms
  $$("form[data-confirm]").forEach(f => f.addEventListener("submit", e => { if (!confirm(f.dataset.confirm)) e.preventDefault(); }));

  // Toggle panels (change plan, add login)
  $$("[data-toggle-panel]").forEach(b => b.addEventListener("click", () => {
    const p = $(`[data-panel="${b.dataset.togglePanel}"]`);
    if (!p) return;
    p.hidden = !p.hidden;
    if (!p.hidden) { p.querySelector("input, select")?.focus(); updatePlanSummaries(); }
  }));

  // ---------- Formsets: add / remove rows ----------
  const visibleRows = c => $$("[data-row]", c).filter(r => !r.classList.contains("is-deleted"));
  function refreshFormset(name) {
    const c = $(`[data-formset="${name}"]`);
    if (!c) return;
    const rows = visibleRows(c);
    const empty = $(`[data-empty-for="${name}"]`);
    if (empty) empty.hidden = rows.length > 0;
    const min = parseInt(c.dataset.min || "0", 10);
    rows.forEach(r => { const b = $("[data-remove-row]", r); if (b) b.style.visibility = rows.length <= min ? "hidden" : ""; });
  }
  $$("[data-add-row]").forEach(btn => btn.addEventListener("click", () => {
    const name = btn.dataset.addRow;
    const c = $(`[data-formset="${name}"]`);
    const total = $(`#id_${name}-TOTAL_FORMS`);
    const max = parseInt($(`#id_${name}-MAX_NUM_FORMS`).value, 10);
    const idx = parseInt(total.value, 10);
    if (visibleRows(c).length >= max) return;
    const html = $(`#${name}-template`).innerHTML.replace(/__prefix__/g, idx);
    c.insertAdjacentHTML("beforeend", html);
    total.value = idx + 1;
    c.lastElementChild.querySelector("input:not([type=hidden]):not([type=checkbox])")?.focus();
    refreshFormset(name);
  }));
  document.addEventListener("click", e => {
    const btn = e.target.closest("[data-remove-row]");
    if (!btn) return;
    const row = btn.closest("[data-row]");
    const del = row.querySelector('input[type=checkbox][name$="-DELETE"]');
    if (del) del.checked = true;
    row.classList.add("is-deleted");
    refreshFormset(row.closest("[data-formset]").dataset.formset);
  });
  $$("[data-formset]").forEach(c => refreshFormset(c.dataset.formset));

  // ---------- Subdomain: suggest from name + live preview ----------
  const nameIn = $("[data-site-name]"), subIn = $("[data-subdomain]"), preview = $("[data-subdomain-preview]");
  const slugify = s => s.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").replace(/^[^a-z]+/, "").slice(0, 42).replace(/-+$/, "");
  function showPreview() {
    if (!preview || !subIn) return;
    const v = subIn.value.trim().toLowerCase();
    preview.textContent = v ? preview.dataset.origin.replace("{sub}", v) : "";
  }
  if (subIn) {
    let touched = subIn.value.trim() !== "";
    subIn.addEventListener("input", () => { touched = subIn.value.trim() !== ""; subIn.value = subIn.value.toLowerCase().replace(/[^a-z0-9-]/g, ""); showPreview(); });
    nameIn?.addEventListener("input", () => { if (!touched) { subIn.value = slugify(nameIn.value); showPreview(); } });
    showPreview();
  }

  // ---------- Passwords ----------
  function generatePassword(len = 16) {
    const sets = ["ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnopqrstuvwxyz", "23456789", "!@#$%*?-_"];
    const all = sets.join(""), rnd = n => { const a = new Uint32Array(1); crypto.getRandomValues(a); return a[0] % n; };
    const out = sets.map(s => s[rnd(s.length)]);
    while (out.length < len) out.push(all[rnd(all.length)]);
    for (let i = out.length - 1; i > 0; i--) { const j = rnd(i + 1); [out[i], out[j]] = [out[j], out[i]]; }
    return out.join("");
  }
  $$("[data-generate-password]").forEach(b => b.addEventListener("click", () => {
    const input = b.closest(".input-group").querySelector("input");
    input.value = generatePassword(); input.focus(); input.select();
  }));
  $$("[data-copy-password]").forEach(b => b.addEventListener("click", async () => {
    const input = b.closest(".input-group").querySelector("input");
    if (!input.value) return;
    try { await navigator.clipboard.writeText(input.value); b.textContent = "Copied"; setTimeout(() => (b.textContent = "Copy"), 1500); } catch { input.select(); }
  }));

  // ---------- Plan summary (site form + change plan) ----------
  const plansEl = $("#plans-data");
  const PLANS = plansEl ? JSON.parse(plansEl.textContent) : {};
  const fmt = n => Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function addDuration(d, value, unit) {
    const r = new Date(d.getTime());
    if (unit === "day") { r.setDate(r.getDate() + value); return r; }
    const months = unit === "year" ? value * 12 : value;
    const day = r.getDate(); r.setDate(1); r.setMonth(r.getMonth() + months);
    const last = new Date(r.getFullYear(), r.getMonth() + 1, 0).getDate();
    r.setDate(Math.min(day, last)); return r;
  }
  const fmtDate = d => d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  function updatePlanSummaries() {
    $$("[data-plan-summary]").forEach(box => {
      const scope = box.closest("form");
      const sel = $("[data-plan-select]", scope), startIn = $("[data-plan-start]", scope);
      const p = sel && PLANS[sel.value];
      if (!p) { box.hidden = true; return; }
      const cur = document.body.dataset.currency || "Rs";
      const chargeSel = $("[data-plan-charge]", scope);
      const isRenewal = chargeSel && chargeSel.value === "renewal";
      let dates = "";
      if (startIn && startIn.value) {
        const [y, m, d] = startIn.value.split("-").map(Number);
        const start = new Date(y, m - 1, d);
        const end = isRenewal ? addDuration(start, p.renewal_value, p.renewal_unit) : addDuration(start, p.value, p.unit);
        dates = `<div class="ps-dates"><span>Starts <strong>${fmtDate(start)}</strong></span><span>Expires <strong>${fmtDate(end)}</strong></span><span>${esc(isRenewal ? p.renewal_duration : p.duration)}</span></div>`;
      }
      const strike = !isRenewal && p.discount ? `<span class="strike">${fmt(p.price)}</span>` : "";
      const amount = isRenewal ? p.renewal : p.final;
      const what = isRenewal ? `${p.maintenance ? "Maintenance" : "Renewal"} for ${esc(p.renewal_duration)}` : `First ${esc(p.per)}${p.maintenance ? ", includes development" : ""}${p.discount ? " · " + esc(p.discount) : ""}`;
      box.innerHTML = `<div class="ps-top"><div><p class="ps-name">${esc(p.name)}</p>${p.description ? `<p class="ps-desc">${esc(p.description)}</p>` : ""}</div>
        <div><div class="ps-price">${esc(cur)} ${fmt(amount)}${strike}<small>${what}</small></div>
        <p class="ps-renew">Then ${esc(cur)} ${fmt(p.renewal)} / ${esc(p.renewal_per)}${p.maintenance ? " maintenance" : ""}</p></div></div>
        ${p.items.length ? `<ul class="ps-items">${p.items.map(i => `<li>${esc(i)}</li>`).join("")}</ul>` : ""}${dates}`;
      box.hidden = false;
    });
  }
  $$("[data-plan-select], [data-plan-start], [data-plan-charge]").forEach(el => el.addEventListener("change", updatePlanSummaries));
  updatePlanSummaries();

  // ---------- Plan form: live final price ----------
  const priceIn = $("[data-price]"), typeSel = $("[data-discount-type]"), valIn = $("[data-discount-value]"), out = $("[data-price-preview]");
  const renewIn = $("[data-renewal]"), maintChk = $("[data-has-maintenance]");
  const firstVal = $("[data-first-value]"), firstUnit = $("[data-first-unit]"), renVal = $("[data-renew-value]"), renUnit = $("[data-renew-unit]");
  const perOf = (valEl, unitEl) => {
    const v = parseInt(valEl?.value || "1", 10) || 1, u = unitEl?.value || "year";
    const names = { day: ["day", "days"], month: ["month", "months"], year: ["year", "years"] }[u];
    return v === 1 ? names[0] : `${v} ${names[1]}`;
  };
  function updatePrice() {
    if (!out) return;
    const price = parseFloat(priceIn.value) || 0, type = typeSel.value;
    let val = parseFloat(valIn.value) || 0;
    const field = $("[data-discount-field]"); field.style.visibility = type === "none" ? "hidden" : "";
    $("[data-discount-addon]").textContent = type === "percent" ? "%" : (out.dataset.currency || "Rs");
    let disc = type === "percent" ? price * Math.min(val, 100) / 100 : type === "fixed" ? Math.min(val, price) : 0;
    disc = Math.round(disc * 100) / 100;
    const cur = out.dataset.currency || "Rs";
    const maint = !maintChk || maintChk.checked;
    $$("[data-maintenance-only]").forEach(el => (el.hidden = !maint));
    const noM = $("[data-no-maintenance]"); if (noM) noM.hidden = maint;
    const mt = $("[data-maint-text]"); if (mt) mt.textContent = maint ? "Charged after the first term" : "No maintenance fee";
    const hint = $("[data-price-hint]"); if (hint) hint.textContent = maint ? "Once, at registration. Includes development." : "Charged every period.";
    const first = perOf(firstVal, firstUnit);
    const every = maint ? perOf(renVal, renUnit) : first;
    const renew = maint ? (parseFloat(renewIn?.value) || 0) : price;
    const addon = $("[data-per-addon]"); if (addon) addon.textContent = `/ ${every}`;
    out.innerHTML = `<span>First ${esc(first)} <strong>${esc(cur)} ${fmt(price - disc)}</strong>${disc ? ` <span class="muted">(${esc(cur)} ${fmt(price)} − ${fmt(disc)})</span>` : ""}</span><span>Then <strong>${esc(cur)} ${fmt(renew)}</strong> / ${esc(every)}${maint ? " maintenance" : ""}</span>`;
  }
  [priceIn, typeSel, valIn, renewIn, firstVal, firstUnit, renVal, renUnit, maintChk].forEach(el => { el?.addEventListener("input", updatePrice); el?.addEventListener("change", updatePrice); });
  updatePrice();
})();
