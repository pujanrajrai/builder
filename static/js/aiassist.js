/* "Design it with AI" on the dashboard builder's screens (templates/sites/admin/adminui/_ai.html).
   The page's own script says what "now" is and what to do with an answer:
     card.aiCurrent = () => <the current design, any JSON value>
     card.addEventListener("ai:apply", (e) => use(e.detail))      // e.detail: the parsed JSON
   An answer is never trusted: the page checks it, and the server checks it again on Save. */
(() => {
  const card = document.querySelector("[data-ai-card]");
  if (!card) return;
  const $ = (s) => card.querySelector(s);
  const prompt = JSON.parse(document.getElementById("ai-prompt-data").textContent || '""');
  const status = $("[data-ai-status]");
  const say = (text, ok) => { status.textContent = text; status.className = "text-xs " + (ok ? "text-emerald-700" : "text-red-600"); };

  const copy = async (text) => {
    try { await navigator.clipboard.writeText(text); return true; } catch {
      const ta = document.createElement("textarea"); ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
      document.body.appendChild(ta); ta.select(); let ok = false; try { ok = document.execCommand("copy"); } catch {} ta.remove(); return ok;
    }
  };
  $("[data-ai-copy-prompt]").addEventListener("click", async (e) => {
    const want = $("[data-ai-want]").value.trim() || "[describe what you want here]";
    const now = typeof card.aiCurrent === "function" ? card.aiCurrent() : null;
    const text = [prompt, `What I want: ${want}`, "",
      now == null ? "## What I have now\n\n(nothing yet)" : "## What I have now (improve it; keep what works)\n\n```json\n" + JSON.stringify(now, null, 2) + "\n```"].join("\n");
    const label = e.currentTarget.querySelector("span");
    const ok = await copy(text);
    label.textContent = ok ? "Copied: paste it into your AI" : "Couldn't copy";
    setTimeout(() => { label.textContent = "Copy AI prompt"; }, 2500);
  });

  // the JSON inside an answer: a ```json block, else the first {…} or […] that parses
  const extract = (text) => {
    const fence = text.match(/```(?:json)?\s*([\s\S]*?)```/i);
    const tries = [];
    if (fence) tries.push(fence[1]);
    tries.push(text);
    for (const open of ["{", "["]) {
      const i = text.indexOf(open), j = text.lastIndexOf(open === "{" ? "}" : "]");
      if (i >= 0 && j > i) tries.push(text.slice(i, j + 1));
    }
    for (const t of tries) { try { return JSON.parse(t.trim()); } catch {} }
    return undefined;
  };
  $("[data-ai-apply]").addEventListener("click", () => {
    const text = $("[data-ai-answer]").value;
    if (!text.trim()) return say("Paste the AI's answer first.");
    if (text.length > 400000) return say("That's too long to be a design.");
    const data = extract(text);
    if (data === undefined) return say("No JSON found in that answer. Ask the AI to reply with one ```json block.");
    const ev = new CustomEvent("ai:apply", { detail: data, cancelable: true });
    card.dispatchEvent(ev);
    if (ev.defaultPrevented) return say(ev.reason || "That doesn't look like the right format.");
    say("Done. Check it below, then Save.", true);
  });
})();
