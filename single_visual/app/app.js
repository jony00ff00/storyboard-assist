// The single-visual app: pick a passage, choose an idea, then work on the text
// and the visual together. The Python in single_visual/ runs in the browser
// through Pyodide; Claude is called with the writer's own key. Nothing else
// leaves this browser. In the build that opens inside Claude (site/claude.js),
// Claude answers on the writer's own Claude account and there is no key.
const IN_CLAUDE = window.SB_CLAUDE;
const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#view");
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const KINDS = { "dot-count": "Dots", "bar-chart": "Bar chart", map: "Map", diagram: "Diagram" };
const DEPTHS = {
  light: ["Light", "Your sentences stay. The visual gets a title, labels and a caption."],
  stepped: ["Stepped", "The passage is split into steps, and each one changes the visual."],
  "visual-led": ["Visual-led", "The visual carries the facts. The text keeps cause, voice and doubt."],
};

let py; // Set by boot().
const ask = (name, data = {}) => JSON.parse(py(name, JSON.stringify(data)));

let toastTimer;
function toast(words) {
  const el = $("#toast");
  el.textContent = words;
  el.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("on"), 3500);
}

// ---------------------------------------------------------------- saved work
// A piece is {id, title, text, passage, depth, drafts: {depth: desc}, before}.
const STORE = "sv.pieces";
const pieces = () => { try { return JSON.parse(localStorage.getItem(STORE)) || []; } catch { return []; } };
function save(piece) {
  piece.saved = Date.now();
  try {
    localStorage.setItem(STORE, JSON.stringify([piece, ...pieces().filter((p) => p.id !== piece.id)]));
  } catch {
    toast("This browser has no room left to save. Download the pack to keep your work.");
  }
}
const remove = (id) => localStorage.setItem(STORE, JSON.stringify(pieces().filter((p) => p.id !== id)));

// -------------------------------------------------------------------- Claude
const KEY_STORE = "sb.anthropicKey"; // The same key as in Storyboard assist.
let apiKey = localStorage.getItem(KEY_STORE) || "";
let running = null; // The stream Claude is writing, so it can be stopped.

const keyField = () => IN_CLAUDE ? `<p class="soft">Claude works on your own Claude account, with no API key. It asks your permission the first time, and it counts towards your plan’s usage.</p>` : `<label for="key">Your Anthropic API key</label>
  <input type="password" id="key" autocomplete="off" placeholder="sk-ant-..." value="${esc(apiKey)}">
  <label class="choice"><input type="checkbox" id="keep" ${localStorage.getItem(KEY_STORE) ? "checked" : ""}> Remember the key in this browser</label>
  <p class="soft">The key and your article go only to Anthropic, and use is billed to your key. Without a key you can still open the examples and work on saved pieces.</p>`;

function readKey() {
  if (IN_CLAUDE) return;
  apiKey = $("#key").value.trim();
  if (!apiKey) throw new Error("Add your Anthropic API key first.");
  if ($("#keep").checked) localStorage.setItem(KEY_STORE, apiKey); else localStorage.removeItem(KEY_STORE);
}

let sdk;
const loadSdk = () => (sdk ||= new Promise((ok, no) => {
  const s = document.createElement("script");
  s.src = "../vendor/anthropic-sdk.js";
  s.onload = ok;
  s.onerror = () => { sdk = null; no(new Error("The Claude library did not load. Check your connection and try again.")); };
  document.head.append(s);
}));

async function send(request, progress) {
  if (IN_CLAUDE) {
    running = new AbortController();
    try {
      const text = await IN_CLAUDE.chat(request, { signal: running.signal, onText: (t) => progress(`Claude is writing: ${t.length.toLocaleString("en")} characters so far.`) });
      return { reply: { content: text }, text };
    } finally {
      running = null;
    }
  }
  await loadSdk();
  const client = new window.Anthropic({ apiKey, dangerouslyAllowBrowser: true });
  let length = 0;
  running = client.beta.messages.stream(request);
  running.on("text", (t) => { length += t.length; progress(`Claude is writing: ${length.toLocaleString("en")} characters so far.`); });
  let reply;
  try {
    reply = await running.finalMessage();
  } catch (e) {
    if (e instanceof window.Anthropic.APIUserAbortError) throw new Error("Stopped.");
    if (e instanceof window.Anthropic.AuthenticationError) throw new Error("Anthropic did not accept this API key.");
    if (e instanceof window.Anthropic.RateLimitError) throw new Error("Anthropic says there have been too many requests. Wait a minute and try again.");
    if (e instanceof window.Anthropic.APIConnectionError) throw new Error("Could not reach Anthropic. Check your connection and try again.");
    throw new Error(`Claude could not answer: ${e.message}`);
  } finally {
    running = null;
  }
  if (reply.stop_reason === "refusal") throw new Error("Claude declined to work on this passage.");
  if (reply.stop_reason !== "end_turn") throw new Error("Claude’s answer was cut off. Try again, or pick a shorter passage.");
  return { reply, text: reply.content.filter((b) => b.type === "text").map((b) => b.text).join("") };
}

// Claude drafts, the checks answer, and Claude corrects, up to three times.
async function drafted(request, judge, progress) {
  progress("Claude is reading the passage.");
  for (let round = 1; round <= 3; round++) {
    const { reply, text } = await send(request, progress);
    const { desc, problems, again } = ask("judge", { ...judge, reply: text });
    if (!problems.length) return desc;
    if (round === 3) throw new Error(`The draft still has mistakes after three tries, so it is not shown. The first one: ${problems[0]}`);
    progress(`The checks found ${problems.length} ${problems.length === 1 ? "problem" : "problems"}. Claude is correcting the draft.`);
    request.messages.push({ role: "assistant", content: reply.content }, { role: "user", content: again });
  }
}

// Runs one Claude job with its button off, its progress shown and a way to stop it.
async function job(button, status, work) {
  const say = (words, bad) => { status.innerHTML = `<span class="${bad ? "error" : ""}">${esc(words)}</span>${bad ? "" : ' <button class="link" id="stop">Stop</button>'}`; const stop = $("#stop", status); if (stop) stop.onclick = () => running?.abort(); };
  button.disabled = true;
  try {
    readKey();
    await work((words) => say(words));
    status.textContent = "";
  } catch (e) {
    say(e.message, true);
  }
  button.disabled = false;
}

// ---------------------------------------------------------------------- home
function home() {
  const examples = ask("examples");
  const saved = pieces();
  app.innerHTML = `<div class="narrow"><h1>Work on one visual</h1>
    <p>Paste an article and pick a passage. You get a detailed mock-up of one visual, your text rewritten to work with it, and a pack for the graphics desk.</p>
    <label for="article">Your article, headline first</label><textarea id="article"></textarea>
    <p class="error" id="msg" role="alert"></p><button class="main" id="next">Pick a passage</button>
    ${saved.length ? `<h2>Your visuals</h2><ul class="list">${saved.map((p) => `<li><a href="#/v/${p.id}">${esc(p.title)}<small>Saved ${new Date(p.saved).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</small></a><button class="link" data-del="${p.id}" aria-label="Delete ${esc(p.title)}">Delete</button></li>`).join("")}</ul>` : ""}
    <h2>Examples</h2><p class="soft">Finished pieces to look around in. ${IN_CLAUDE ? "They open without asking Claude." : "No key needed."}</p>
    <ul class="list">${examples.map((e) => `<li><a href="#/example/${e.id}">${esc(e.title)}<small>${KINDS[e.kind]}, ${e.scroll ? "scrolling" : "still"}</small></a></li>`).join("")}</ul></div>`;
  $("#next").onclick = () => {
    const text = $("#article").value.trim();
    if (text.split("\n").filter((l) => l.trim()).length < 2) return ($("#msg").textContent = "Paste a headline and at least one paragraph, each on its own line.");
    const piece = { id: crypto.randomUUID().slice(0, 8), title: text.split("\n")[0].trim(), text, passage: [], depth: "stepped", drafts: {} };
    save(piece);
    location.hash = `#/v/${piece.id}`;
  };
  for (const b of $$("[data-del]")) b.onclick = () => {
    if (b.textContent === "Delete") return (b.textContent = "Really delete?");
    remove(b.dataset.del);
    home();
  };
}

// ------------------------------------------------------------------- passage
function passage(piece) {
  const lines = ask("lines", { text: piece.text });
  app.innerHTML = `<div class="narrow"><h1>Pick a passage</h1><p>Choose up to six paragraphs in a row that one visual could carry.</p>
    <div class="paras">${lines.map((l) => (l.heading ? `<h3>${esc(l.text)}</h3>` : `<label><input type="checkbox" value="${l.n}" ${piece.passage.includes(l.n) ? "checked" : ""}>${esc(l.text)}</label>`)).join("")}</div>
    <fieldset><legend>How far may the text change?</legend>${Object.entries(DEPTHS).map(([k, [name, what]]) => `<label class="choice"><input type="radio" name="depth" value="${k}" ${piece.depth === k ? "checked" : ""}><span><b>${name}.</b> ${what}</span></label>`).join("")}</fieldset>
    ${keyField()}
    <button class="main" id="suggest">Suggest visuals</button> <p id="status" role="status"></p></div><div id="ideas"></div>`;
  const read = () => {
    piece.passage = $$(".paras input:checked").map((i) => +i.value);
    piece.depth = $("[name=depth]:checked").value;
    const words = piece.passage.filter((n, i) => i && lines.slice(piece.passage[i - 1] + 1, n).some((l) => !l.heading));
    if (!piece.passage.length) throw new Error("Tick at least one paragraph.");
    if (piece.passage.length > 6) throw new Error("Tick six paragraphs at most.");
    if (words.length) throw new Error("The paragraphs need to follow each other.");
    save(piece);
  };
  $("#suggest").onclick = () => job($("#suggest"), $("#status"), async (say) => {
    read();
    say("Claude is reading the article.");
    const { text } = await send(ask("ideas", piece), say);
    piece.ideas = ask("read_ideas", { reply: text });
    save(piece);
    ideas();
  });
  const ideas = () => {
    const { treatments, note } = piece.ideas;
    $("#ideas").innerHTML = `<h2>${treatments.length ? "Choose one" : "No visual suggested"}</h2><p class="narrow">${esc(note)}</p><div class="ideas">${treatments.map((t, i) => `<section class="idea">
      <h3>${esc(t.title)}</h3><small>${KINDS[t.kind]}, ${t.scroll ? "scrolling" : "still"}</small><p>${esc(t.point)}</p>
      ${t.ref ? `<div class="ref">${clip(t.ref)}<p>${borrows(t.ref)}</p></div>` : ""}<p role="status"></p><button class="main" data-i="${i}">Draft this one</button></section>`).join("")}</div>`;
    playClips($("#ideas"), treatments.map((t) => t.ref).filter(Boolean));
    for (const b of $$("[data-i]", $("#ideas"))) b.onclick = () => job(b, $("[role=status]", b.parentElement), async (say) => {
      read();
      const t = treatments[b.dataset.i];
      const still = piece.depth === "light";
      piece.want = { kind: t.kind, scroll: still ? false : t.scroll, depth: piece.depth, treatment: `${t.title}. ${t.point} Borrow from ${t.study}: ${t.lends}` };
      const desc = await drafted(ask("ask", piece), piece, say);
      piece.drafts = { [piece.depth]: desc };
      piece.title = desc.title;
      save(piece);
      route();
    });
  };
  if (piece.ideas) ideas();
}

// ---------------------------------------------------------------- references
const borrows = (r) => `<b>Borrows:</b> ${esc(r.lends)} <a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.publisher)}, “${esc(r.title)}”</a>`;
const clip = (r) => `<button class="clip" aria-label="Enlarge the reference from ${esc(r.publisher)}">${r.src ? "<video muted playsinline></video>" : `<img src="${esc(r.image)}" alt="The published graphic">`}</button>`;
// Loops one moment of a longer clip.
function play(video, r) {
  video.src = `${r.src}#t=${r.start}`;
  video.ontimeupdate = () => { if (video.currentTime >= r.end || video.currentTime < r.start - 0.3) video.currentTime = r.start; };
  video.onended = () => { video.currentTime = r.start; video.play().catch(() => {}); };
  if (!calm.matches) video.play().catch(() => {});
}
function playClips(el, refs) {
  $$(".clip", el).forEach((b, i) => {
    if (refs[i].src) play($("video", b), refs[i]);
    b.onclick = () => {
      $("#big-video").hidden = !refs[i].src;
      $("#big-image").hidden = !!refs[i].src;
      if (refs[i].src) play($("#big-video"), refs[i]); else $("#big-image").src = refs[i].image;
      $("#big-text").innerHTML = borrows(refs[i]);
      $("#big").showModal();
    };
  });
}
$("#big-close").onclick = () => $("#big").close();
$("#big").onclose = () => $("#big-video").pause();
$("#reader-close").onclick = () => $("#reader").close();
$("#reader").onclose = () => { $("#reader iframe").srcdoc = ""; };

// ----------------------------------------------------------------- workspace
function workspace(piece) {
  let mode = "changes", step = 1, picked = null, editing = null, V;
  const data = (more) => ({ text: piece.text, desc: piece.drafts[piece.depth], ...more });
  const change = (desc) => { piece.drafts[piece.depth] = desc; save(piece); draw(); };

  function draw() {
    V = ask("view", data());
    step = Math.min(step, V.steps.length);
    const trouble = [...V.notes, ...V.problems];
    app.innerHTML = `
      <div class="head"><div><h1>${esc(V.title)}</h1><p>${esc(V.point)}</p></div>
        <div class="tools"><button id="read">Open the mock-up</button>${IN_CLAUDE ? "" : '<button id="print">Print or save PDF</button>'}<button class="main" id="pack">Download the pack</button></div></div>
      <div class="head"><div class="seg" role="group" aria-label="Text view">${[["proposed", "Proposed"], ["changes", "Changes"], ["original", "My original"]].map(([k, name]) => `<button data-mode="${k}" aria-pressed="${mode === k}">${name}</button>`).join("")}</div>
        <div class="seg" role="group" aria-label="How far the text changes">${Object.entries(DEPTHS).map(([k, [name, what]]) => `<button data-depth="${k}" aria-pressed="${piece.depth === k}" title="${what}">${name}</button>`).join("")}</div></div>
      ${trouble.length ? `<div class="warn" role="status"><b>The text and the visual no longer agree.</b><ul>${trouble.map((n) => `<li>${esc(n)}</li>`).join("")}</ul><button id="redraw">Ask Claude to redraw it</button></div>` : ""}
      <div class="work"><section aria-label="The text">${V.sentences.map(sentence).join("")}</section>
        <section class="stage" aria-label="The visual"><h2>${esc(V.title)}</h2>
          <div id="art"><div class="wide">${V.wide}</div><div class="small">${V.small}</div></div>
          <dl class="notes"></dl>
          ${V.steps.length > 1 ? `<div class="strip" role="group" aria-label="Steps">${V.steps.map((s) => `<button data-step="${s.n}">${s.thumb}Step ${s.n}</button>`).join("")}</div>` : ""}
          <aside class="ref"></aside></section></div>
      <section class="narrow"><h2>Ask Claude for a change</h2><label for="wish">What should be different?</label><textarea id="wish" placeholder="Make step 2 shorter"></textarea>
        ${IN_CLAUDE ? keyField() : `<details ${apiKey ? "" : "open"}><summary class="rowed">API key</summary>${keyField()}</details>`}
        <div class="rowed"><button id="send">Ask Claude</button>${piece.before?.[piece.depth] ? '<button id="undo">Undo Claude’s last change</button>' : ""}</div><p id="status" role="status"></p></section>
      <h2>For the graphics desk</h2><p class="narrow"><b>On a phone:</b> ${esc(V.phone)}</p>
      <div class="pair"><table>${V.tables.desk}</table><div><h3>Still to be answered by you</h3><dl class="questions">${V.questions.map((q) => `<dt>${esc(q.title)}</dt><dd>${esc(q.ask)}</dd>`).join("")}</dl></div></div>
      <h2>How the text changed</h2><div class="pair"><table>${V.tables.why}</table><table>${V.tables.facts}</table></div>
      <h2>Original and proposed text, in full</h2><p class="narrow soft">${V.key}</p><div>${V.full}</div>`;
    wire();
    show();
  }

  function sentence(s, i) {
    const where = s.step ? (V.scroll ? `Step ${s.step}` : "Caption") : "In the text";
    const words = { proposed: esc(s.decision === "rejected" ? s.original : s.proposed), changes: s.changes, original: esc(s.original) }[mode];
    const verdict = (kind, name) => `<button class="${kind === "accepted" ? "yes" : "no"}" data-decide="${kind}" data-n="${i}" aria-pressed="${s.decision === kind}">${name}</button>`;
    const tied = s.group.length > 1 ? `<p class="why">Split from one sentence of yours, so its ${s.group.length} parts are accepted or rejected together.</p>` : "";
    return `<article class="sentence ${s.decision || ""}" data-s="${i}">
      <div class="meta"><b>${where}</b><span>${esc(s.edits.map((e, k) => (k ? e.toLowerCase() : e)).join(" and "))}</span></div>
      ${editing === i ? `<textarea aria-label="Your wording">${esc(s.proposed)}</textarea><div class="rowed"><button data-save="${i}">Save my wording</button><button data-cancel>Cancel</button></div>`
        : `<button class="say">${words || `<span class="none">${mode === "original" ? "No sentence here in your original." : "No sentence here."}</span>`}</button>
      ${s.changed && mode !== "original" ? s.why.map((w) => `<p class="why">${esc(w)}</p>`).join("") + tied : ""}
      <div class="rowed">${s.changed ? verdict("accepted", "Accept") + verdict("rejected", "Reject") : ""}<button class="link" data-edit="${i}">Write my own</button></div>`}</article>`;
  }

  // Show a step, and light up the parts the picked sentence is about.
  function show() {
    const now = V.steps[step - 1], parts = picked === null ? [] : V.sentences[picked].parts;
    $("#art").classList.toggle("lit", parts.length > 0);
    for (const g of $$("#art .layer")) {
      g.classList.toggle("on", g.dataset.steps.split(" ").includes(String(step)));
      g.classList.toggle("pick", parts.includes(g.dataset.part));
    }
    for (const svg of $$("#art svg")) svg.setAttribute("aria-label", now.describe);
    for (const b of $$("[data-step]")) b.setAttribute("aria-pressed", +b.dataset.step === step);
    for (const el of $$(".sentence")) el.classList.toggle("sel", +el.dataset.s === picked);
    $(".stage .notes").innerHTML = now.notes.map(([k, w]) => `<dt>${esc(k)}</dt><dd>${esc(w)}</dd>`).join("");
    // On a phone there is no room beside the text, so the picked sentence carries the notes and a button to the reference.
    for (const el of $$(".in-text")) el.remove();
    const refs = V.refs.filter((r) => r.step === step || r.step === null), side = $(".stage .ref"), key = refs.map((r) => r.clip).join();
    side.hidden = !refs.length;
    if (picked !== null) {
      $(".sel").insertAdjacentHTML("beforeend", `<div class="in-text"><dl class="notes">${$(".stage .notes").innerHTML}</dl>${refs.length ? "<button>See the reference</button>" : ""}</div>`);
      const see = $(".in-text button");
      if (see) see.onclick = () => $(".clip", side).click();
    }
    if (side.dataset.key === key) return;
    side.dataset.key = key;
    side.innerHTML = `<div class="top2"><h3>${V.scroll ? `Reference for step ${step}` : "Reference"}</h3><button class="link fold-ref"></button></div>${refs.map((r) => `${clip(r)}<p>${borrows(r)}</p>`).join("")}`;
    playClips(side, refs);
    const label = () => { $(".fold-ref", side).textContent = document.body.classList.contains("fold") ? "Show" : "Hide"; };
    $(".fold-ref", side).onclick = () => { document.body.classList.toggle("fold"); label(); };
    label();
  }

  function pick(i) {
    picked = picked === i ? null : i;
    if (picked !== null && (V.sentences[i].step || V.sentences[i].parts.length)) step = V.sentences[i].step || 1;
    show();
  }

  function wire() {
    for (const el of $$(".sentence")) { const say = $(".say", el); if (say) say.onclick = () => pick(+el.dataset.s); }
    for (const b of $$("[data-step]")) b.onclick = () => { step = +b.dataset.step; picked = null; show(); };
    for (const b of $$("[data-mode]")) b.onclick = () => { mode = b.dataset.mode; draw(); };
    for (const b of $$("[data-decide]")) b.onclick = () => {
      const undo = b.getAttribute("aria-pressed") === "true";
      change(ask("decide", data({ sentence: +b.dataset.n, decision: undo ? null : b.dataset.decide })));
      $(`[data-n="${b.dataset.n}"][data-decide=${b.dataset.decide}]`)?.focus({ preventScroll: true });
    };
    for (const b of $$("[data-edit]")) b.onclick = () => { editing = +b.dataset.edit; draw(); $(".sentence textarea").focus(); };
    const cancel = $("[data-cancel]");
    if (cancel) cancel.onclick = () => { editing = null; draw(); };
    const own = $("[data-save]");
    if (own) own.onclick = () => { const words = $(".sentence textarea").value; editing = null; change(ask("reword", data({ sentence: +own.dataset.save, words }))); };
    // Tap a part of the drawing to find the sentence about it, this step's first.
    $("#art").onclick = (e) => {
      const part = e.target.closest("[data-part]")?.dataset.part;
      const hits = V.sentences.map((s, i) => ({ i, step: s.step, has: s.parts.includes(part) })).filter((s) => s.has);
      const hit = hits.find((s) => s.step === step) || hits[0];
      if (!hit) return;
      const at = step;
      picked = null;
      pick(hit.i);
      if (hit.step !== at) toast(`That part belongs with step ${hit.step || 1}.`);
      if (innerWidth >= 760) $(`[data-s="${hit.i}"]`).scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
    };
    for (const b of $$("[data-depth]")) b.onclick = () => otherDepth(b.dataset.depth);
    $("#read").onclick = () => { $("#reader iframe").srcdoc = V.page; $("#reader").showModal(); };
    if ($("#print")) $("#print").onclick = printed;
    $("#pack").onclick = pack;
    $("#send").onclick = () => revise($("#wish").value.trim());
    if ($("#redraw")) $("#redraw").onclick = () => revise("I changed the text myself. Keep my words as they are now and change the visual, its steps and the list of facts to fit them.");
    if ($("#undo")) $("#undo").onclick = () => { const back = piece.before[piece.depth]; delete piece.before[piece.depth]; change(back); };
  }

  function revise(wish) {
    $("#status").scrollIntoView({ block: "center" });
    return job($("#send"), $("#status"), async (say) => {
      if (!wish) throw new Error("Say what should be different.");
      const desc = await drafted(ask("revise", data({ wish })), { text: piece.text, article: data().desc.article }, say);
      piece.before = { ...piece.before, [piece.depth]: data().desc };
      desc.depth = piece.depth;
      change(desc);
      toast("Claude’s change is in.");
    });
  }

  function otherDepth(depth) {
    if (piece.drafts[depth]) { piece.depth = depth; picked = editing = null; step = 1; save(piece); return draw(); }
    if (!piece.text) return toast(`This example was only made as “${DEPTHS[piece.depth][0]}”.`);
    $("#status").scrollIntoView({ block: "center" });
    return job($("#send"), $("#status"), async (say) => {
      const want = { ...piece.want, depth, scroll: depth === "light" ? false : null, treatment: data().desc.point };
      piece.drafts[depth] = await drafted(ask("ask", { ...piece, want }), { ...piece, want }, say);
      piece.depth = depth;
      picked = editing = null;
      step = 1;
      save(piece);
      draw();
    });
  }

  function printed() {
    const frame = document.createElement("iframe");
    frame.className = "printing";
    frame.style.cssText = "position:fixed;width:0;height:0;border:0";
    frame.onload = () => { frame.contentWindow.onafterprint = () => frame.remove(); frame.contentWindow.print(); };
    frame.srcdoc = ask("printed", data());
    document.body.append(frame);
  }

  async function pack() {
    const button = $("#pack");
    button.disabled = true;
    try {
      const media = {};
      for (const r of V.refs) {
        const file = await fetch(r.src || r.image);
        if (!file.ok) throw new Error(`The reference from ${r.publisher} did not load, so the pack was not made. Try again.`);
        const blob = await file.blob();
        media[`${r.clip}.${r.src ? "mp4" : "jpg"}`] = await base64(blob);
        if (r.src) media[`${r.clip}.jpg`] = await base64(await frame(blob, (r.start + r.end) / 2));
      }
      const zip = ask("bundle", data({ media }));
      const name = `${V.title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}-pack.zip`;
      if (IN_CLAUDE) {
        await IN_CLAUDE.save(name, new Blob([Uint8Array.from(atob(zip), (c) => c.charCodeAt(0))], { type: "application/zip" }));
      } else {
        const link = document.createElement("a");
        link.href = `data:application/zip;base64,${zip}`;
        link.download = name;
        link.click();
      }
    } catch (e) {
      toast(e.message || "The pack was not saved.");
    }
    button.disabled = false;
  }

  draw();
}

const base64 = (blob) => new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result.split(",")[1]); r.readAsDataURL(blob); });
// One frame of a clip as a picture, to stand in for it before it plays.
const frame = (blob, at) => new Promise((ok, no) => {
  const video = document.createElement("video");
  video.muted = true;
  video.src = URL.createObjectURL(blob);
  video.onloadeddata = () => { video.currentTime = at; };
  video.onerror = () => no(new Error("A reference clip could not be read, so the pack was not made."));
  video.onseeked = () => {
    const c = Object.assign(document.createElement("canvas"), { width: video.videoWidth, height: video.videoHeight });
    c.getContext("2d").drawImage(video, 0, 0);
    URL.revokeObjectURL(video.src);
    c.toBlob(ok, "image/jpeg", 0.8);
  };
});

// --------------------------------------------------------------------- start
function route() {
  running?.abort();
  const [, where, id] = location.hash.split("/");
  scrollTo(0, 0);
  if (where === "example") {
    // An example opens as its own saved copy only once something changes.
    const e = ask("examples").find((x) => x.id === id);
    const kept = pieces().find((p) => p.id === `example-${id}`);
    if (e) return workspace(kept || { id: `example-${id}`, title: e.title, depth: e.desc.depth, drafts: { [e.desc.depth]: e.desc } });
  }
  if (where === "v") {
    const piece = pieces().find((p) => p.id === id);
    if (piece) return piece.drafts[piece.depth] ? workspace(piece) : passage(piece);
  }
  home();
}

async function boot() {
  try {
    const [pyodide, files] = await Promise.all([IN_CLAUDE ? IN_CLAUDE.python() : loadPyodide(), fetch("files.json").then((r) => r.json())]);
    if (!IN_CLAUDE) await pyodide.loadPackage("jsonschema");
    for (const [path, text] of Object.entries(files)) {
      pyodide.FS.mkdirTree(`/repo/${path}`.replace(/\/[^/]*$/, ""));
      pyodide.FS.writeFile(`/repo/${path}`, text);
    }
    py = pyodide.runPython('import sys\nsys.path.insert(0, "/repo")\nfrom single_visual.screen import call\ncall');
    if (IN_CLAUDE) pyodide.runPython('from single_visual import screen\nscreen.MEDIA = "media/reference-media"'); // This page has its own clips.
    addEventListener("hashchange", route);
    route();
  } catch (e) {
    console.error(e);
    $("#boot").innerHTML = `<span class="error">The app did not load. Check your connection and reload the page. (${esc(e.message)})</span>`;
  }
}
boot();
