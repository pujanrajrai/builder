/* Form builder: fields are written as code, like a Django model.
 *
 *     title    = CharField(max_length=200, required=True, public=True)
 *     category = ForeignKey("blog-categories", public=True)
 *
 * The code is read as you type into the JSON field list (hidden "schema"
 * input) that the server validates and saves. Nothing saves while the code
 * has an error.
 */
(() => {
  "use strict";
  const root = document.querySelector("[data-form-builder]");
  if (!root) return;
  const $ = (s, r = root) => r.querySelector(s);
  const data = (id) => JSON.parse(document.getElementById(id).textContent);
  const NAMES = data("type-names");           // type -> Django-style name, e.g. richtext -> "RichTextField"
  const FORMS = data("link-forms");           // forms a ForeignKey / ManyToManyField can point to
  const EXISTING = new Set(data("existing-keys"));
  const CHOICE = new Set(["select", "checkboxes"]);
  const LINK = new Set(["link", "links"]);
  const UNIQUE = new Set(["text", "slug", "email", "phone", "url", "number", "date", "select", "link"]);
  const formById = (id) => FORMS.find((x) => x.id === +id);
  const formBySlug = (slug) => FORMS.find((x) => x.slug === slug);
  const defaultLabel = (key) => key.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

  const input = $("[data-schema]"), adminInput = $("[data-admin]");
  let fields = [], admin = {};
  try { fields = JSON.parse(input.value || "[]"); } catch { fields = []; }
  try { admin = JSON.parse(adminInput.value || "{}") || {}; } catch { admin = {}; }
  const ADMIN_OPTIONS = ["list_display", "list_filter", "search_fields", "ordering", "list_per_page"];
  const META = ["id", "created_at", "updated_at", "source", "is_published"];
  fields.forEach((f) => { if (f.type === "radio") f.type = "select"; });

  // ------------------------------------------------------------ Code tab (Django style)
  const CLASS_TO = Object.fromEntries(Object.entries(NAMES).map(([t, n]) => [n, { type: t }]));
  Object.assign(CLASS_TO, {
    IntegerField: { type: "number", integer: true }, PositiveIntegerField: { type: "number", integer: true, min_value: 0 },
    FloatField: { type: "number" }, HTMLField: { type: "richtext" }, TinyMCEField: { type: "richtext" },
    TypedChoiceField: { type: "select" }, OneToOneField: { type: "link", unique: true },
  });
  const OPTIONS = ["verbose_name", "label", "required", "blank", "public", "unique", "max_length", "min_value",
    "max_value", "default", "choices", "to", "null", "help_text", "on_delete", "related_name", "db_index"];
  const IGNORED = new Set(["null", "help_text", "on_delete", "related_name", "db_index"]);

  const py = (v) => typeof v === "string" ? JSON.stringify(v) : v === true ? "True" : v === false ? "False"
    : Array.isArray(v) ? `[${v.map(py).join(", ")}]` : String(v);

  const toCode = () => {
    const width = Math.max(0, ...fields.map((f) => f.key.length));
    return [
      "# Fields of this form, written like a Django model.",
      "# Options: verbose_name, required, public, unique, max_length, min_value, max_value, default, choices",
      "",
      ...fields.map((f) => {
        const args = [];
        let cls = NAMES[f.type];
        if (f.type === "number" && f.integer) cls = "IntegerField";
        if (LINK.has(f.type)) args.push(py((formById(f.target) || {}).slug || "form-id"));
        if (f.label !== defaultLabel(f.key)) args.push(`verbose_name=${py(f.label)}`);
        if (CHOICE.has(f.type)) args.push(`choices=${py((f.options || []).filter((o) => o.trim()))}`);
        ["max_length", "min_value", "max_value"].forEach((k) => { if (f[k] !== undefined && f[k] !== null && f[k] !== "") args.push(`${k}=${f[k]}`); });
        if (f.default !== undefined && f.default !== null && f.default !== "") args.push(`default=${py(f.default)}`);
        if (f.unique) args.push("unique=True");
        if (f.required) args.push("required=True");
        if (f.public) args.push("public=True");
        return `${f.key.padEnd(width)} = ${cls}(${args.join(", ")})`;
      }),
      "",
      "class Admin:  # how the Data table lists entries",
      ...(ADMIN_OPTIONS.some((k) => admin[k] !== undefined)
        ? ADMIN_OPTIONS.filter((k) => admin[k] !== undefined).map((k) => `    ${k.padEnd(13)} = ${py(admin[k])}`)
        : [`    list_display  = ${py(fields.slice(0, 3).map((f) => f.key).concat("created_at"))}`]),
    ].join("\n");
  };

  // a tiny reader for Python literals: "str", 'str', 12, 1.5, True, False, None, [..], (..)
  const readArgs = (src) => {
    let i = 0;
    const ws = () => { while (i < src.length && /\s/.test(src[i])) i++; };
    const value = () => {
      ws();
      const c = src[i];
      if (c === '"' || c === "'") {
        let out = ""; i++;
        while (i < src.length && src[i] !== c) { if (src[i] === "\\") i++; out += src[i++]; }
        if (src[i] !== c) throw new Error("a text value is missing its closing quote");
        i++; return out;
      }
      if (c === "[" || c === "(") {
        const close = c === "[" ? "]" : ")", arr = []; i++; ws();
        while (src[i] !== close) {
          if (i >= src.length) throw new Error(`missing “${close}”`);
          arr.push(value()); ws();
          if (src[i] === ",") { i++; ws(); }
        }
        i++; return arr;
      }
      const m = src.slice(i).match(/^(-?\d+(?:\.\d+)?|True|False|None|[A-Za-z_][\w.]*)/);
      if (!m) throw new Error(`can't read “${src.slice(i, i + 12)}”`);
      i += m[0].length;
      return m[0] === "True" ? true : m[0] === "False" ? false : m[0] === "None" ? null : /^-?\d/.test(m[0]) ? +m[0] : { name: m[0] };
    };
    const pos = [], kw = {};
    ws();
    while (i < src.length) {
      const name = src.slice(i).match(/^([A-Za-z_]\w*)\s*=(?!=)/);
      if (name) { i += name[0].length; kw[name[1]] = value(); } else pos.push(value());
      ws();
      if (i < src.length) {
        if (src[i] !== ",") throw new Error(`expected “,” near “${src.slice(i, i + 12)}”`);
        i++; ws();
      }
    }
    return { pos, kw };
  };

  const fromCode = (text) => {
    const out = [], seen = new Set(), adminOut = {};
    const lines = text.split("\n");
    for (let n = 0; n < lines.length; n++) {
      const line = lines[n].replace(/\s+#.*$/, "").trim();
      if (!line || line.startsWith("#") || /^class\s+\w+.*:$/.test(line) || line === "pass") continue;
      const fail = (msg) => ({ error: `Line ${n + 1}: ${msg}` });
      const opt = line.match(/^([a-z_]+)\s*=\s*([\["'0-9(].*)$/);
      if (opt && !/^\w+\s*=\s*(?:models\.)?[A-Za-z]\w*\s*\(/.test(line)) {
        if (!ADMIN_OPTIONS.includes(opt[1])) return fail(`unknown Admin option “${opt[1]}”. Use: ${ADMIN_OPTIONS.join(", ")}.`);
        let v;
        try { const parsed = readArgs(opt[2]); if (parsed.pos.length !== 1) throw new Error("give one value"); v = parsed.pos[0]; }
        catch (err) { return fail(err.message); }
        if (opt[1] === "list_per_page") {
          if (![10, 20, 50, 100].includes(v)) return fail("list_per_page must be 10, 20, 50 or 100.");
        } else {
          if (typeof v === "string") v = [v];
          if (!Array.isArray(v) || !v.every((x) => typeof x === "string")) return fail(`${opt[1]} must be a list of names, e.g. ["title"].`);
        }
        adminOut[opt[1]] = v;
        continue;
      }
      const m = line.match(/^([A-Za-z_]\w*)\s*=\s*(?:models\.)?([A-Za-z]\w*)\s*\((.*)\)\s*$/);
      if (!m) return fail('write it as  name = CharField(...)');
      const key = m[1].toLowerCase();
      if (!/^[a-z][a-z0-9_]{0,39}$/.test(key)) return fail(`“${m[1]}”: names start with a letter and use a-z, 0-9 and _ (max 40).`);
      if (["hp_website", "ts", "csrfmiddlewaretoken", "id", "limit", "offset"].includes(key)) return fail(`“${key}” is reserved; pick another name.`);
      if (seen.has(key)) return fail(`“${key}” is defined twice.`);
      seen.add(key);
      const base = CLASS_TO[m[2]];
      if (!base) return fail(`unknown field “${m[2]}”. Use: ${[...new Set(Object.values(NAMES).concat("IntegerField"))].join(", ")}.`);
      let args;
      try { args = readArgs(m[3]); } catch (err) { return fail(err.message); }
      const { pos, kw } = args;
      for (const k of Object.keys(kw)) if (!OPTIONS.includes(k)) return fail(`unknown option “${k}”. Use: ${OPTIONS.filter((o) => !IGNORED.has(o)).join(", ")}.`);
      const f = { ...base, key, label: defaultLabel(key), required: false, public: false, unique: !!base.unique, options: [], target: null };
      if (LINK.has(f.type)) {
        const to = kw.to ?? pos.find((p) => typeof p === "string") ?? (pos[0] && pos[0].name);
        if (!to) return fail(`say which form it links to, e.g.  ${key} = ${m[2]}("${(FORMS[0] || { slug: "blog-categories" }).slug}")`);
        const t = formBySlug(String(to).toLowerCase());
        if (!t) return fail(`no form with the ID “${to}”. Forms: ${FORMS.map((x) => x.slug).join(", ") || "none yet"}.`);
        f.target = t.id;
      } else if (pos.length && typeof pos[0] === "string") {
        f.label = pos[0];  // Django: first positional arg is verbose_name
      }
      const label = kw.verbose_name ?? kw.label;
      if (typeof label === "string" && label.trim()) f.label = label.trim();
      if ("required" in kw) f.required = kw.required === true;
      if ("blank" in kw) f.required = kw.blank === false;
      f.public = kw.public === true;
      if ("unique" in kw) f.unique = kw.unique === true;
      if (f.unique && !UNIQUE.has(f.type)) return fail(`unique=True can't be used on ${m[2]}.`);
      if (CHOICE.has(f.type)) {
        const ch = kw.choices;
        if (!Array.isArray(ch) || !ch.length) return fail(`add choices, e.g.  ${key} = ${m[2]}(choices=["One", "Two"])`);
        f.options = ch.map((c) => Array.isArray(c) ? String(c[c.length - 1]) : String(c));
      }
      for (const k of ["max_length", "min_value", "max_value"]) {
        if (kw[k] === undefined || kw[k] === null) continue;
        if (typeof kw[k] !== "number") return fail(`${k} must be a number.`);
        if (k === "max_length" && !["text", "slug", "textarea"].includes(f.type)) return fail(`max_length only works on CharField, SlugField and TextField.`);
        if (k !== "max_length" && f.type !== "number") return fail(`${k} only works on number fields.`);
        f[k] = kw[k];
      }
      if (kw.default !== undefined && kw.default !== null) {
        if (typeof kw.default === "object" && !Array.isArray(kw.default)) return fail("default must be a value like \"Draft\", 10 or True.");
        if (f.type === "select" && !f.options.includes(String(kw.default))) return fail(`default “${kw.default}” isn't one of the choices.`);
        f.default = kw.default;
      }
      const prev = fields.find((x) => x.key === key);
      if (!prev && !EXISTING.has(key)) f._new = true;
      out.push(f);
    }
    // Admin options must name real fields (checked again on the server)
    const keys = new Set(out.map((f) => f.key));
    for (const [k, v] of Object.entries(adminOut)) {
      if (!Array.isArray(v)) continue;
      const bad = v.map((x) => x.replace(/^-/, "")).find((x) => !keys.has(x) && !META.includes(x));
      if (bad) return { error: `Admin: ${k} uses “${bad}”, which isn't a field. Fields: ${[...keys].join(", ")}.` };
    }
    return { fields: out, admin: adminOut };
  };

  // ------------------------------------------------------------ editor
  const code = $("[data-code]"), msg = $("[data-code-msg]"), notes = $("[data-code-notes]");
  let codeError = null;
  const grow = () => { code.rows = Math.max(12, code.value.split("\n").length + 2); };
  const show = () => {
    msg.textContent = codeError || (fields.length ? `✓ ${fields.length} field${fields.length > 1 ? "s" : ""}` : "No fields yet");
    msg.className = `text-xs font-medium ${codeError ? "text-red-600" : fields.length ? "text-emerald-700" : "text-stone-500"}`;
    // fields that already hold data and are about to be removed
    const gone = [...EXISTING].filter((k) => !fields.some((f) => f.key === k));
    notes.textContent = !codeError && gone.length
      ? `Removing ${gone.join(", ")}: answers already saved stay in each entry as a removed field.` : "";
  };
  const read = () => {
    const res = fromCode(code.value);
    codeError = res.error || null;
    if (!codeError) {
      fields = res.fields;
      admin = res.admin;
      input.value = JSON.stringify(fields.map(({ _new, ...f }) => f));
      adminInput.value = JSON.stringify(admin);
    }
    show();
  };
  code.value = toCode();
  grow();
  read();
  code.addEventListener("input", () => { read(); grow(); });
  code.addEventListener("keydown", (e) => {
    if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); document.execCommand("insertText", false, "    "); }
    if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); root.requestSubmit(); }
  });

  // ------------------------------------------------------------ form ID from the name (new forms)
  const name = $("[data-form-name]"), slug = $("[data-form-slug]");
  const slugify = (v) => v.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60);
  let slugTouched = !!slug.value || slug.hasAttribute("data-locked");
  name.addEventListener("input", () => { if (!slugTouched) slug.value = slugify(name.value); });
  slug.addEventListener("input", () => { slugTouched = true; });

  // ------------------------------------------------------------ save / leave
  let dirty = false, sending = false;
  const unsaved = document.querySelector("[data-unsaved]"), blocked = $("[data-save-blocked]");
  const markDirty = () => { dirty = true; if (unsaved) unsaved.classList.remove("hidden"); };
  root.addEventListener("input", markDirty);
  if (!$("[data-form-slug]").hasAttribute("data-locked")) markDirty();  // a new form isn't saved until you create it
  root.addEventListener("submit", (e) => {
    if (codeError || !fields.length) {
      e.preventDefault();
      blocked.textContent = codeError ? `Not saved: ${codeError}` : "Not saved: add at least one field.";
      blocked.classList.remove("hidden");
      code.classList.add("ring-4", "ring-red-500/40");
      code.scrollIntoView({ behavior: "smooth", block: "center" });
      code.focus();
      return;
    }
    blocked.classList.add("hidden");
    sending = true;
  });
  code.addEventListener("input", () => { if (!codeError) code.classList.remove("ring-4", "ring-red-500/40"); });
  window.addEventListener("beforeunload", (e) => { if (dirty && !sending) { e.preventDefault(); e.returnValue = ""; } });
})();
