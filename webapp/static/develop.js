/* Develop a suggested visual into a detailed mock-up: check the facts, let Claude
   finish it part by part, see it in the text, put it in the storyboard.
   Uses the helpers in app.js. Every answer is saved as it arrives (webapp/develop.py). */
"use strict";

const STOPPERS = /API key|usage limit|rate limited|permission|sign in|not available|connection/i;

async function developVisual(sid, key, opt) {
  key = decodeURIComponent(key);
  const back = `#/sb/${sid}/${key[0]}`;
  const send = (body) => api(`/api/storyboards/${sid}/develop`, { key, opt: +opt, ...body });
  let V = await send({ do: "open" });
  let busy = null; // the part Claude is on
  let stop = false;
  const here = () => location.hash.startsWith(`#/sb/${sid}/develop/`) && $("#dvpage");

  view().innerHTML = `
    <div class="sbbar"><div class="sbtitle"><a href="${back}">‹ Back to version ${key[0]}</a> <b>Develop this ${esc(V.kindName)}</b></div>
      <div class="actions"><button id="dvpack">Download desk pack</button><button id="dvuse" class="primary"></button></div></div>
    <div class="dvgrid">
      <div class="dvside">
        <section id="dvfacts"></section>
        <section id="dvclaude"></section>
        <section id="dvfit"></section>
      </div>
      <div class="dvmain"><div id="dvmsg"></div><iframe id="dvpage" title="The visual in the text"></iframe></div>
    </div>`;

  // ---- 1. the facts
  const isMap = V.kind === "map";
  const factRow = (f) => {
    const place = f.kind === "place";
    const fields = place
      ? `<input data-f="lon" value="${esc(f.lon ?? "")}" inputmode="decimal" placeholder="longitude" aria-label="Longitude of ${esc(f.label)}"><input data-f="lat" value="${esc(f.lat ?? "")}" inputmode="decimal" placeholder="latitude" aria-label="Latitude of ${esc(f.label)}">`
      : `<input data-f="value" value="${esc(f.value ?? "")}" inputmode="decimal" placeholder="figure" aria-label="Figure for ${esc(f.label)}"><input data-f="unit" value="${esc(f.unit || "")}" placeholder="what it counts" aria-label="What ${esc(f.label)} counts">`;
    const from = f.source ? `<span class="muted">¶${f.p}</span> ${markIn(f.source, place ? f.label : f.shown || String(f.value))}` : `<span class="muted">Added by you</span>`;
    return `<li class="fact ${f.on ? "on" : ""}" data-id="${esc(f.id)}" data-kind="${f.kind}">
      <input type="checkbox" data-f="on" ${f.on ? "checked" : ""} aria-label="Use ${esc(f.label)}"><input data-f="label" value="${esc(f.label)}" aria-label="Label">${fields}
      <p>${from}${f.by === "writer" && f.source ? ` <span class="pill">changed by you</span>` : ""}${f.claude ? ` <span class="pill claude">Claude</span>` : ""}</p></li>`;
  };
  const markIn = (text, words) => {
    const i = words ? text.indexOf(words) : -1;
    return i < 0 ? esc(text) : `${esc(text.slice(0, i))}<mark>${esc(words)}</mark>${esc(text.slice(i + words.length))}`;
  };
  function drawFacts() {
    const mine = V.facts.filter((f) => (f.kind === "place") === isMap);
    const on = mine.filter((f) => f.on), off = mine.filter((f) => !f.on);
    const wasOpen = $("#dvfacts details")?.open;
    $("#dvfacts").innerHTML = `<h2>1. Check the facts</h2>
      <p class="small muted">Found in your whole article. Correct a label or a ${isMap ? "position" : "figure"}, or untick what does not belong. The drawing follows at once.</p>
      <ul class="facts">${on.map(factRow).join("") || `<li class="small muted">None ticked yet.</li>`}</ul>
      <details ${wasOpen || !on.length ? "open" : ""}><summary>Other ${isMap ? "places" : "figures"} in the article (${off.length})</summary><ul class="facts">${off.map(factRow).join("")}</ul></details>
      <div class="row"><button class="sm" id="dvadd">Add a ${isMap ? "place" : "figure"}</button><button class="sm" id="dvagain">Find them again</button></div>`;
    $$("#dvfacts .fact input").forEach((x) => x.addEventListener("change", () => saveFacts(x.type === "checkbox")));
    $("#dvadd").addEventListener("click", () => {
      V.facts.push({ id: `w${Date.now() % 1e8}`, kind: isMap ? "place" : "number", label: "", on: true, source: "", unit: V.facts.find((f) => f.on)?.unit || "" });
      drawFacts();
      $$("#dvfacts .facts")[0].lastElementChild.querySelector('[data-f="label"]').focus();
    });
    $("#dvagain").addEventListener("click", async () => { V = await send({ do: "again" }); drawAll(); });
  }
  async function saveFacts(moved) {
    const rows = Object.fromEntries($$("#dvfacts .fact").map((li) => [li.dataset.id, li]));
    const facts = V.facts.map((f) => {
      const li = rows[f.id];
      if (!li) return f;
      const get = (n) => $(`[data-f="${n}"]`, li)?.value;
      return { ...f, on: $('[data-f="on"]', li).checked, label: get("label"), ...(f.kind === "place" ? { lon: get("lon"), lat: get("lat") } : { value: get("value"), unit: get("unit") }) };
    });
    try {
      V = await send({ do: "facts", facts });
    } catch (e) {
      return toast(`Not saved: ${e.message}`);
    }
    const typing = !moved && document.activeElement?.closest?.("#dvfacts .fact");
    const id = typing?.dataset.id, field = document.activeElement?.dataset?.f;
    drawFacts();
    if (id) $(`#dvfacts [data-id="${CSS.escape(id)}"] [data-f="${field}"]`)?.focus();
    drawRest();
  }

  // ---- 2. Claude, a part at a time
  const SAY = { waiting: "Not started", asking: "Not finished", done: "Done", failed: "Not done" };
  function drawClaude() {
    const todo = V.parts.filter((x) => x.state === "waiting" || x.state === "asking");
    const key = IN_CLAUDE ? "" : localStorage.getItem(KEY_STORE) || $("#dvkey")?.value || "";
    const keep = $("#dvkeep")?.checked, wish = $("#dvwish")?.value || "";
    const said = V.said;
    $("#dvclaude").innerHTML = `<h2>2. Finish it with Claude</h2>
      <p class="small muted">The drawing beside this is made from the facts alone. Claude adds the words, the notes${isMap ? ", the routes" : ""} and the desk's list, one part at a time. A part that fails is left out and never costs the others.</p>
      ${IN_CLAUDE ? "" : `<div class="row"><input type="password" id="dvkey" value="${esc(key)}" placeholder="Your Anthropic API key, sk-ant-…" autocomplete="off" aria-label="Your Anthropic API key"><label class="small"><input type="checkbox" id="dvkeep" ${keep || localStorage.getItem(KEY_STORE) ? "checked" : ""}> Remember it here</label></div>`}
      <ul class="dvparts">${V.parts.map((x) => {
        const now = busy === x.id;
        return `<li data-part="${x.id}" class="${now ? "now" : x.state}"><b>${esc(x.name)}</b> <span class="st">${now ? `<span class="spinner"></span> Claude is on it` : x.old ? "Written before you changed the facts" : SAY[x.state]}</span>
          ${busy ? "" : x.state === "failed" || x.old || x.state === "done" ? `<button class="sm" data-try="${x.id}">${x.state === "failed" ? "Try this part again" : "Write it again"}</button>` : ""}
          ${x.state === "failed" && x.why ? `<p class="why">${esc(x.why)}</p>` : ""}${x.state === "done" && x.left.length ? `<p class="why">${x.left.map(esc).join("<br>")}</p>` : ""}</li>`;
      }).join("")}</ul>
      ${busy ? `<button id="dvstop">Stop after this part</button>` : todo.length ? `<button id="dvgo" class="primary">${V.begun ? `Carry on (${todo.length} part${todo.length === 1 ? "" : "s"} left)` : "Draft with Claude"}</button>` : ""}
      ${V.begun ? `<label class="wish">Ask for a change<textarea id="dvwish" rows="2" placeholder="Make the title about the fall, not the record">${esc(wish)}</textarea></label>
        <button id="dvask" ${busy ? "disabled" : ""}>${busy === "wish" ? "Claude is on it…" : "Ask Claude"}</button>
        ${said.state === "done" ? `<p class="small">${esc(said.said || "Done.")}${said.left?.length ? `<br>${said.left.map(esc).join("<br>")}` : ""}</p>` : said.state === "failed" ? `<p class="why">${esc(said.why)}</p>` : ""}` : ""}`;
    $("#dvkey")?.addEventListener("change", keyChanged);
    $("#dvkeep")?.addEventListener("change", keyChanged);
    $("#dvgo")?.addEventListener("click", () => run());
    $("#dvstop")?.addEventListener("click", (e) => { stop = true; e.target.disabled = true; });
    $$("[data-try]", $("#dvclaude")).forEach((b) => b.addEventListener("click", () => run(b.dataset.try)));
    $("#dvask")?.addEventListener("click", () => {
      const words = $("#dvwish").value.trim();
      if (words) run("wish", words);
    });
  }
  function keyChanged() {
    const k = $("#dvkey").value.trim();
    if ($("#dvkeep").checked && k) localStorage.setItem(KEY_STORE, k);
    else localStorage.removeItem(KEY_STORE);
  }
  // One part, from the request to the saved answer. False when the next would fail the same way.
  async function one(part, wish) {
    busy = part;
    drawRest();
    let on = true;
    try {
      const r = await send({ do: "request", part, wish });
      let answer;
      try {
        if (!IN_CLAUDE && !navigator.onLine) throw new Error("there is no connection");
        answer = await claudeJSON(IN_CLAUDE ? "" : $("#dvkey").value.trim(), r.spec);
      } catch (e) {
        const why = e instanceof SyntaxError || e.code === "invalid_json" ? "Claude's answer was cut short, so it could not be read" : e.message || "Claude did not answer";
        V = await send({ do: "failed", part, why: `${why[0].toUpperCase()}${why.slice(1)}${/[.!?]$/.test(why) ? "" : "."}` });
        on = !STOPPERS.test(why);
        return on;
      }
      V = await send({ do: "answer", part, answer });
    } finally {
      busy = null;
      if (here()) { if (part === "facts") drawFacts(); drawRest(); }
    }
    return on;
  }
  async function run(only, wish) {
    if (busy) return;
    if (!IN_CLAUDE && !$("#dvkey").value.trim()) { toast("Add your Anthropic API key first."); return $("#dvkey").focus(); }
    stop = false;
    if (only) return void (await one(only, wish));
    const tried = new Set();
    while (!stop && here()) {
      const next = V.parts.find((x) => (x.state === "waiting" || x.state === "asking") && !tried.has(x.id));
      if (!next) break;
      tried.add(next.id);
      if (!(await one(next.id))) break;
    }
  }

  // ---- 3. the text around it
  function drawFit() {
    const el = $("#dvfit");
    if (V.version === "A") return void (el.innerHTML = `<h2>3. Your text</h2><p class="small muted">Version A keeps every word of your text, so nothing is changed here.</p>`);
    const a = V.fitAsked;
    el.innerHTML = `<h2>3. Fit the text to this visual</h2>
      <p class="small muted">Only if you ask. Claude proposes changes a sentence at a time, and you accept or reject each one. The full text is compared at the end of the page beside this.</p>
      <button id="dvfitgo" ${busy ? "disabled" : ""}>${busy === "fit" ? "Claude is on it…" : V.fit.length ? "Propose again" : "Propose changes"}</button>
      ${a?.state === "failed" ? `<p class="why">${esc(a.why)}</p>` : a?.state === "done" && !V.fit.length ? `<p class="small">Claude found nothing to change.</p>` : ""}${a?.state === "done" && a.left?.length ? `<p class="why">${a.left.map(esc).join("<br>")}</p>` : ""}
      <ol class="fits">${V.fit.map((c) => `<li class="${c.state}"><p>${c.marked}</p><p class="small muted">¶${c.p}. ${esc(c.why)}</p>
        <button class="sm" data-fit="${c.i}" data-s="${c.state === "rejected" ? "open" : "rejected"}">${c.state === "rejected" ? "Rejected. Undo" : "Reject"}</button> <button class="sm ${c.state === "accepted" ? "accd" : ""}" data-fit="${c.i}" data-s="${c.state === "accepted" ? "open" : "accepted"}">${c.state === "accepted" ? "Accepted" : "Accept"}</button></li>`).join("")}</ol>`;
    $("#dvfitgo").addEventListener("click", () => run("fit"));
    $$("[data-fit]", el).forEach((b) => b.addEventListener("click", async () => { V = await send({ do: "fit", i: +b.dataset.fit, state: b.dataset.s }); drawRest(); }));
  }

  // ---- the page itself
  let shown = null;
  function drawPage() {
    const other = V.others.map((o) => `<a href="#/sb/${sid}/develop/${encodeURIComponent(key)}/${o.i}">Develop the ${esc(o.type.replace(/-/g, " "))} instead</a>`).join(" · ");
    const say = [];
    if (V.suits) say.push(`${esc(V.suits.say)} ${other}`);
    if (V.fits && !V.fits.suits) say.push(`<b>Claude thinks another kind would suit these facts better.</b> ${esc(V.fits.why)} ${other}`);
    if (V.scrollLost) say.push("The storyboard suggests a scroll, but the sentences beside this visual do not name two of its facts one after the other. It is drawn as a still.");
    say.push(...V.left.map(esc));
    $("#dvmsg").innerHTML = say.map((x) => `<p class="dvsay">${x}</p>`).join("");
    const frame = $("#dvpage");
    frame.hidden = !V.page;
    if (V.page && V.page !== shown) {
      const at = shown ? frame.contentWindow?.scrollY : null;
      frame.onload = () => {
        const w = frame.contentWindow, spot = w.document.querySelector(".still,.scrolly");
        const y = at ?? (spot ? spot.getBoundingClientRect().top + w.scrollY - 160 : 0);
        w.scrollTo({ top: y, behavior: "instant" });
      };
      frame.srcdoc = V.page;
    }
    shown = V.page;
    $("#dvuse").textContent = V.used ? "In the storyboard. Take it out" : `Use it in version ${V.version}`;
    $("#dvuse").disabled = $("#dvpack").disabled = !V.page;
  }
  const drawRest = () => { if (here()) { drawClaude(); drawFit(); drawPage(); } };
  const drawAll = () => { drawFacts(); drawRest(); };

  $("#dvuse").addEventListener("click", async () => {
    V = await send({ do: "use", on: !V.used });
    if (V.used) {
      toast(`The developed visual now stands in version ${V.version}.`);
      sessionStorage.setItem("sb.goto", key);
      location.hash = back;
    } else drawRest();
  });
  $("#dvpack").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try {
      const media = {};
      for (const [name, c] of Object.entries(V.clips)) {
        const url = c.src || c.image;
        const r = await fetch(url).catch(() => null);
        if (r?.ok) media[`${name}.${/\.(mp4|jpg|png)$/.exec(url.split("?")[0])?.[1] || (c.src ? "mp4" : "jpg")}`] = await fileToBase64(await r.blob());
      }
      const r = await send({ do: "pack", media });
      const blob = new Blob([Uint8Array.from(atob(r.zip), (c) => c.charCodeAt(0))], { type: "application/zip" });
      if (IN_CLAUDE) await IN_CLAUDE.save(r.name, blob);
      else {
        const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: r.name });
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      }
    } catch (err) {
      toast(`The pack was not saved: ${err.message || err}`);
    }
    e.target.disabled = false;
  });
  drawAll();
}

/* ---- the developed visual in the storyboard, in place of its sketch */
const devText = (parts, seg) => parts.map((x) => (typeof x === "string" ? esc(x) : x.add !== undefined ? seg(x.add, "ins") : seg(x.cut, "del"))).join("");

function devHTML(d, seg) {
  const art = `<div class="devart" role="group">${d.wide}${d.phone}</div>`;
  if (!d.scroll) return `<div class="dev"><h3>${esc(d.title)}</h3>${art}<p class="devcap">${esc(d.caption)}</p></div>`;
  return `<div class="dev devscroll" data-describe="${esc(JSON.stringify(d.describe))}"><div class="devstage"><h3>${esc(d.title)}</h3>${art}</div>
    <div class="devsteps">${d.steps.map((s) => `<div class="devstep" data-step="${s.n}"><div class="only-print">${s.drawing}</div><p><small>Step ${s.n}. ${esc(s.label)}</small>${devText(s.parts, seg)}</p></div>`).join("")}</div></div>`;
}

// The step whose sentence has passed under the drawing is on; the rest fade.
function syncDev() {
  for (const el of $$(".devscroll")) {
    const line = $(".devstage", el).getBoundingClientRect().bottom + innerHeight * 0.22;
    let now = 1;
    for (const s of $$(".devstep p", el)) if (s.getBoundingClientRect().top < line) now = +s.closest(".devstep").dataset.step;
    if (el.dataset.now === String(now)) continue;
    el.dataset.now = now;
    const words = JSON.parse(el.dataset.describe);
    for (const svg of $$(".devart svg", el)) svg.setAttribute("aria-label", words[now - 1]);
    for (const g of $$(".devart .layer", el)) g.classList.toggle("on", g.dataset.steps.split(" ").includes(String(now)));
    for (const s of $$(".devstep", el)) s.classList.toggle("on", +s.dataset.step === now);
  }
}
addEventListener("scroll", syncDev, { passive: true });
addEventListener("resize", syncDev);
