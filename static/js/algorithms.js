// Algorithm editor: code area keys, address from name, Test run.
(() => {
  const form = document.getElementById("algo-form");
  if (!form) return;
  const code = form.querySelector("[data-algo-code]");
  const name = form.querySelector("[data-algo-name]");
  const slug = form.querySelector("[data-algo-slug]");
  const test = document.querySelector("[data-algo-test]");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;

  // address follows the name until it is typed in (new algorithms only)
  if (slug && !slug.hasAttribute("data-locked")) {
    let touched = !!slug.value;
    slug.addEventListener("input", () => { touched = true; });
    name.addEventListener("input", () => {
      if (!touched) slug.value = name.value.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 80);
    });
  }

  // Tab / Shift+Tab indent with 4 spaces, Enter keeps the indentation
  code.addEventListener("keydown", (e) => {
    const { selectionStart: s, selectionEnd: t, value: v } = code;
    if (e.key === "Tab") {
      e.preventDefault();
      const lineStart = v.lastIndexOf("\n", s - 1) + 1;
      if (s === t && !e.shiftKey) { code.setRangeText("    ", s, t, "end"); return; }
      const block = v.slice(lineStart, t);
      const out = e.shiftKey ? block.replace(/^ {1,4}/gm, "") : block.replace(/^/gm, "    ");
      code.setRangeText(out, lineStart, t, "select");
    } else if (e.key === "Enter" && !e.metaKey && !e.ctrlKey) {
      const lineStart = v.lastIndexOf("\n", s - 1) + 1;
      const line = v.slice(lineStart, s);
      let indent = line.match(/^ */)[0];
      if (/:\s*(#.*)?$/.test(line)) indent += "    ";
      e.preventDefault();
      code.setRangeText("\n" + indent, s, t, "end");
    }
  });

  document.addEventListener("keydown", (e) => {
    if (!(e.metaKey || e.ctrlKey)) return;
    if (e.key === "s") { e.preventDefault(); form.requestSubmit(); }
    if (e.key === "Enter" && test) { e.preventDefault(); run(); }
  });

  if (!test) return;
  const out = test.querySelector("[data-out]");
  const status = test.querySelector("[data-status]");
  const result = test.querySelector("[data-result]");
  const logs = test.querySelector("[data-logs]");
  const btn = test.querySelector("[data-run]");

  async function run() {
    btn.disabled = true;
    btn.textContent = "Running…";
    const body = new FormData();
    body.append("code", code.value);
    body.append("query", test.querySelector("[data-query]").value || "{}");
    body.append("body", test.querySelector("[data-body]").value || "null");
    body.append("keep", test.querySelector("[data-keep]").checked ? "1" : "0");
    let data;
    try {
      const r = await fetch(test.dataset.url, { method: "POST", body, headers: { "X-CSRFToken": csrf }, credentials: "same-origin" });
      data = await r.json();
    } catch {
      data = { ok: false, error: "Couldn't reach the server." };
    }
    btn.disabled = false;
    btn.textContent = "Run";
    out.classList.remove("hidden");
    const tone = data.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700";
    status.innerHTML = "";
    const pill = document.createElement("span");
    pill.className = "rounded-md px-1.5 py-0.5 font-semibold " + tone;
    pill.textContent = data.ok ? "OK" : "Failed";
    const meta = document.createElement("span");
    meta.className = "text-stone-500 tabular-nums";
    meta.textContent = [data.ms != null ? data.ms + " ms" : "", data.ops != null ? data.ops + " data operations" : "",
      data.ok ? (data.batch ? "changes kept" : "changes undone") : ""].filter(Boolean).join(" · ");
    status.append(pill, meta);
    result.textContent = data.ok ? JSON.stringify(data.result, null, 2) : data.error;
    result.classList.toggle("text-red-700", !data.ok);
    logs.textContent = data.logs || "";
    logs.classList.toggle("hidden", !data.logs);
  }
  btn.addEventListener("click", run);
})();
