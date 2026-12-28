/* Storyboard assist web app. No framework: hash routes, fetch, template strings. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const view = () => $("#view");

// The Pages build sets window.SB: the same API, answered in the browser by
// the Python app running in Pyodide, with data kept in this browser only.
const STATIC = !!window.SB;
// The build that opens inside Claude (scripts/build_site.py --claude) sets
// SB.claude: Claude is asked on the reader's own Claude account, with no API key.
const IN_CLAUDE = STATIC && window.SB.claude;

async function api(path, body) {
  if (STATIC) {
    const r = await window.SB.call(path, body);
    if (r.code >= 400) throw new Error(r.json.error || `Request failed (${r.code})`);
    return r.json;
  }
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `Request failed (${r.status})`);
  return j;
}

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.remove("show"), Math.max(2200, msg.length * 50));
}

function fileToBase64(file) {
  return new Promise((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(",")[1] || "");
    r.onerror = no;
    r.readAsDataURL(file);
  });
}

const ROLE_HELP = {
  scene: "sets the scene",
  humanise: "puts a person in front of the reader",
  explain: "shows how something works",
  prove: "shows the evidence for a claim",
  participate: "lets the reader try it",
};
const VAR_NAMES = { A: "A  Keep my text", B: "B  Re-order", C: "C  Lead with one visual" };

// ---------------------------------------------------------------- router
const routes = [
  [/^#\/?$/, home],
  [/^#\/new$/, newStoryboard],
  [/^#\/sb\/(\w+)\/develop\/([^/]+)\/(\d+)$/, (...a) => developVisual(...a)],
  [/^#\/sb\/(\w+)\/print$/, (id) => storyboard(id, { print: true })],
  [/^#\/sb\/(\w+)(?:\/(A|B|C))?$/, (id, v) => storyboard(id, { variation: v })],
  [/^#\/s\/([\w-]+)(?:\/(A|B|C))?$/, (tok, v) => storyboard(null, { share: tok, variation: v })],
  [/^#\/style$/, stylePage],
  [/^#\/queue$/, queuePage],
];

async function route() {
  const h = location.hash || "#/";
  $$("nav.top a[data-nav]").forEach((a) => a.classList.toggle("on", h.startsWith(a.getAttribute("href")) && (a.getAttribute("href") !== "#/" || h === "#/")));
  for (const [re, fn] of routes) {
    const m = h.match(re);
    if (m) {
      try {
        await fn(...m.slice(1));
      } catch (e) {
        view().innerHTML = `<p class="err">${esc(e.message)}</p>`;
      }
      refreshQueueCount();
      return;
    }
  }
  view().innerHTML = "<p>Page not found.</p>";
}
window.addEventListener("hashchange", route);
if (STATIC) {
  // Downloads come from the in-browser API, not from a server.
  document.addEventListener("click", async (e) => {
    const a = e.target.closest('a[href^="/api/"]');
    if (!a) return;
    e.preventDefault();
    const r = await window.SB.call(a.getAttribute("href"));
    const name = (/filename=([^;]+)/.exec(r.headers["Content-Disposition"] || "") || [])[1] || "download";
    if (IN_CLAUDE) {
      try {
        await IN_CLAUDE.save(name, new Blob([r.text], { type: r.ctype }));
      } catch (err) {
        toast(`Not saved: ${err.message || "the download was declined"}`);
      }
      return;
    }
    const url = URL.createObjectURL(new Blob([r.text], { type: r.ctype }));
    const link = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  });
}
window.addEventListener("DOMContentLoaded", route);

async function refreshQueueCount() {
  if (STATIC) return;
  try {
    const q = await api("/api/queue");
    const el = $("#qcount");
    el.hidden = !q.entries.length;
    el.textContent = q.entries.length;
  } catch (_) {}
}

// ---------------------------------------------------------------- settings
// App settings, behind the gear at the top right on every page, remembered in
// this browser: which kinds of visual may be suggested and whether new
// storyboards start with the paragraph lock (off by default). Until a writer
// changes the kinds, the desk's defaults from the kit (kit/visual-kinds.json)
// apply.
const SET_STORE = "sb.settings";
let TYPE_GROUPS = null;
let DEFAULT_OFF = [];
function settings() {
  const s = JSON.parse(localStorage.getItem(SET_STORE) || "{}");
  return { offTypes: s.offTypes || DEFAULT_OFF.slice(), useLock: !!s.useLock };
}
function saveSettings(s) {
  localStorage.setItem(SET_STORE, JSON.stringify(s));
  window.dispatchEvent(new Event("sb-settings"));
}
async function loadTypes() {
  if (!TYPE_GROUPS) {
    const r = await api("/api/visual-types");
    TYPE_GROUPS = r.groups;
    DEFAULT_OFF = r.defaultOff || [];
  }
  return TYPE_GROUPS;
}
const allTypes = () => (TYPE_GROUPS || []).flatMap((g) => g.types);
function allowedTypes() {
  const off = new Set(settings().offTypes);
  return off.size ? allTypes().filter((t) => !off.has(t)) : undefined;
}
async function drawSettings() {
  await loadTypes();
  const S = settings();
  const off = new Set(S.offTypes);
  const all = allTypes();
  const panel = $("#settingsPanel");
  panel.innerHTML = `<div class="sphead"><h2>Settings</h2><button class="sm" id="closesettings" aria-label="Close settings">Close</button></div>
    <p class="small muted">These apply to every new storyboard made in this browser. Until you change them, your desk's defaults apply.</p>
    <h3>Kinds of visual to suggest</h3>
    <p class="small muted">Switch a kind off and the storyboards use another kind that does the same job, or leave that spot as text.</p>
    <div class="row"><button class="sm" id="tall" type="button">Select all</button> <button class="sm" id="tnone" type="button">Clear all</button> <span class="small muted" id="tcount">${all.length - all.filter((t) => off.has(t)).length} of ${all.length} kinds on</span></div>
    <div id="vtypes" class="vtypes">${TYPE_GROUPS.map((g) => `<fieldset><legend><label class="grp"><input type="checkbox" data-g="${esc(g.name)}" ${g.types.every((t) => !off.has(t)) ? "checked" : ""}> ${esc(g.name)}</label> <span class="small muted">${g.types.filter((t) => !off.has(t)).length}/${g.types.length}</span></legend>${g.types.map((t) => `<label><input type="checkbox" data-t="${esc(t)}" ${off.has(t) ? "" : "checked"}> ${esc(t.replace(/-/g, " ").replace(/^./, (c) => c.toUpperCase()))}</label>`).join("")}</fieldset>`).join("")}</div>
    <h3>Paragraph lock</h3>
    <label><input type="checkbox" id="uselock" ${S.useLock ? "checked" : ""}> Lock paragraphs before making storyboards</label>
    <p class="small muted">When on, new storyboards show the paragraphs so you can lock any that must stay put. Versions B and C never move locked text.</p>`;
  const save = (fn) => { const cur = settings(); fn(cur); saveSettings(cur); drawSettings(); };
  $("#closesettings").addEventListener("click", closeSettings);
  $$("#vtypes input[data-t]").forEach((el) => el.addEventListener("change", () => save((c) => {
    const o = new Set(c.offTypes);
    if (el.checked) o.delete(el.dataset.t);
    else o.add(el.dataset.t);
    c.offTypes = [...o];
  })));
  // One tick per category selects or clears every kind in it.
  $$("#vtypes input[data-g]").forEach((el) => {
    const g = TYPE_GROUPS.find((x) => x.name === el.dataset.g);
    el.indeterminate = g.types.some((t) => off.has(t)) && g.types.some((t) => !off.has(t));
    el.addEventListener("change", () => save((c) => {
      const o = new Set(c.offTypes);
      g.types.forEach((t) => (el.checked ? o.delete(t) : o.add(t)));
      c.offTypes = [...o];
    }));
  });
  $("#tall").addEventListener("click", () => save((c) => { c.offTypes = []; }));
  $("#tnone").addEventListener("click", () => save((c) => { c.offTypes = allTypes(); }));
  $("#uselock").addEventListener("change", () => save((c) => { c.useLock = $("#uselock").checked; }));
}
async function openSettings() {
  $("#settingsPanel").hidden = false;
  $("#gear").setAttribute("aria-expanded", "true");
  await drawSettings();
}
function closeSettings() {
  $("#settingsPanel").hidden = true;
  $("#gear").setAttribute("aria-expanded", "false");
}
(function mountGear() {
  const nav = document.querySelector("nav.top");
  if (!nav || $("#gear")) return;
  const g = document.createElement("button");
  g.id = "gear";
  g.className = "gear";
  g.type = "button";
  g.title = "Settings";
  g.setAttribute("aria-label", "Settings");
  g.setAttribute("aria-expanded", "false");
  g.innerHTML = `<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M19.4 13a7.6 7.6 0 0 0 0-2l2.1-1.6-2-3.5-2.5 1a7.4 7.4 0 0 0-1.7-1L15 3.3h-4l-.4 2.6a7.4 7.4 0 0 0-1.7 1l-2.5-1-2 3.5L6.6 11a7.6 7.6 0 0 0 0 2l-2.1 1.6 2 3.5 2.5-1a7.4 7.4 0 0 0 1.7 1l.4 2.6h4l.4-2.6a7.4 7.4 0 0 0 1.7-1l2.5 1 2-3.5zM13 15.5a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7z" transform="translate(-1 0)"/></svg>`;
  g.addEventListener("click", () => ($("#settingsPanel").hidden ? openSettings() : closeSettings()));
  nav.appendChild(g);
  const panel = document.createElement("aside");
  panel.id = "settingsPanel";
  panel.className = "settingspanel";
  panel.hidden = true;
  panel.setAttribute("aria-label", "Settings");
  document.body.appendChild(panel);
  document.addEventListener("keydown", (e) => e.key === "Escape" && !panel.hidden && closeSettings());
})();

// ---------------------------------------------------------------- home
async function home() {
  const list = await api("/api/storyboards");
  view().innerHTML = `
    <h1>Storyboards</h1>
    <p class="muted">Upload an article and get three storyboards: A keeps the text as written, B re-orders it, C leads with one summary visual that the rest of the story flows from.</p>
    <p><a class="btn primary" href="#/new">New storyboard</a></p>
    <div class="list">${
      list.length
        ? list.map((s) => `<div class="itemrow"><a class="item" href="#/sb/${s.id}"><b>${esc(s.title)}</b><br><span class="small muted">${new Date(s.created * 1000).toLocaleString()} · from ${esc(s.source)}</span></a><button class="sm delsb" data-sb="${esc(s.id)}" aria-label="Delete ${esc(s.title)}">Delete</button></div>`).join("")
        : `<p class="muted">No storyboards yet.</p>`
    }</div>`;
  // Two clicks to delete: the first asks, the second deletes (no pop-up).
  $$(".delsb").forEach((b) =>
    b.addEventListener("click", async () => {
      if (!b.classList.contains("confirm")) {
        b.classList.add("confirm");
        b.textContent = "Click again to delete";
        setTimeout(() => {
          b.classList.remove("confirm");
          b.textContent = "Delete";
        }, 4000);
        return;
      }
      b.disabled = true;
      await api(`/api/storyboards/${b.dataset.sb}/delete`, {});
      toast("Storyboard deleted");
      home();
    })
  );
}

// ---------------------------------------------------------------- new storyboard
async function newStoryboard() {
  const st = { kind: "text", locks: new Set(), assets: [], parsed: null, file: null };
  view().innerHTML = `
    <h1>New storyboard</h1>
    <div class="panel">
      <h3>1. The article</h3>
      <div class="tabs" id="src">
        <button data-k="text" class="on">Paste text</button>
        <button data-k="file">Upload a file</button>
        ${STATIC ? "" : `<button data-k="url">From a link</button>`}
      </div>
      <div data-pane="text"><textarea id="text" placeholder="Paste the article. Leave a blank line between paragraphs; put section headings on their own line."></textarea></div>
      <div data-pane="file" hidden><input type="file" id="file" accept=".txt,.md,.docx,.html,.htm"><p class="small muted">.docx, .txt, .md or .html. Headings in a Word file stay headings.</p></div>
      <div data-pane="url" hidden><input type="url" id="url" style="width:100%" placeholder="https://… (a published page, or a Google Doc shared as anyone with the link)"></div>
      <div class="row">
        <label>Headline <input type="text" id="title" size="50" placeholder="optional: taken from the first line otherwise"></label>
      </div>
      <div class="row"><label>Standfirst <input type="text" id="standfirst" size="70" placeholder="optional"></label></div>
      <button class="primary" id="parse">Next: check the paragraphs</button> <span id="parsemsg"></span>
    </div>
    <div class="panel" id="step2" hidden>
      <p class="small" id="setline"></p>
      <div id="lockwrap" hidden>
        <h3>2. Lock any paragraphs that must stay put</h3>
        <p class="small muted">Click a paragraph to lock it. Versions B and C never move locked text. Every frame points back to these numbers.</p>
        <div class="paras" id="paras"></div>
      </div>
      <h3>3. What you already have (optional)</h3>
      <p class="small muted">Photos, video, audio, data or maps on hand. Frames that can use them say so; the rest are marked as needing new material. Nothing here limits the storyboards.</p>
      <div id="assets"></div>
      <div class="row">
        <select id="akind"><option value="asset">Photo, video or audio</option><option value="data">Data or map</option></select>
        <input type="text" id="adesc" size="50" placeholder="e.g. portrait of Aminah at the jetty">
        <button id="aadd">Add</button>
      </div>
      <div class="row"><label>Platform priority <select id="platform"><option value="">No preference</option><option>mobile</option><option>desktop</option><option>print</option></select></label></div>
      <h3>4. Ask Claude to read it first (optional)</h3>
      ${IN_CLAUDE ? `<p class="small muted">Claude reads the article on your own Claude account, with no API key, and suggests its story type and up to five visuals before the storyboards are made. Claude asks your permission the first time, and it counts towards your plan's usage. Turn it off to use the rules alone.</p>
      <div class="row"><label><input type="checkbox" id="usemodel" checked> Use Claude for this article</label></div>` : `<p class="small muted">With your own Anthropic API key, Claude reads the article and suggests its story type and up to five visuals before the storyboards are made. The key stays in this browser and goes only to Anthropic; your article text is sent to Anthropic too. Without a key the storyboards are made by the rules alone.</p>
      <div class="row"><label><input type="checkbox" id="usemodel"> Use Claude for this article</label>
        <input type="password" id="apikey" size="40" placeholder="sk-ant-..." autocomplete="off">
        <label class="small"><input type="checkbox" id="keepkey"> Remember the key in this browser</label>
        <button class="sm" id="forgetkey" type="button">Forget key</button></div>`}
      <button class="primary" id="make">Make storyboards</button> <span id="makemsg"></span>
    </div>`;
  $$("#src button").forEach((b) =>
    b.addEventListener("click", () => {
      st.kind = b.dataset.k;
      $$("#src button").forEach((x) => x.classList.toggle("on", x === b));
      $$("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== st.kind));
    })
  );
  const source = async () => {
    const body = { kind: st.kind, title: $("#title").value.trim() || undefined };
    if (st.kind === "text") body.text = $("#text").value;
    if (st.kind === "url") body.url = $("#url").value.trim();
    if (st.kind === "file") {
      const f = $("#file").files[0];
      if (!f) throw new Error("Choose a file first.");
      body.name = f.name;
      body.data = await fileToBase64(f);
    }
    return body;
  };
  const reflectSettings = () => {
    const S = settings();
    $("#lockwrap").hidden = !S.useLock;
    const n = allTypes().length;
    const on = n ? n - S.offTypes.length : 39;
    $("#setline").innerHTML = `<span class="muted"><span id="parasfound"></span> Settings: ${on} of ${n || 39} kinds of visual on, paragraph lock ${S.useLock ? "on" : "off"}.</span> <button class="sm" type="button" id="opensettings">Change settings</button>`;
    if (st.parsed) $("#parasfound").textContent = `${st.parsed.paragraphs.length} paragraphs found.`;
    $("#opensettings").addEventListener("click", openSettings);
  };
  window.addEventListener("sb-settings", () => document.body.contains($("#setline")) && reflectSettings());
  const drawParas = () => {
    $("#paras").innerHTML = st.parsed.paragraphs
      .map((p) => `<div class="para ${p.heading ? "h" : ""} ${st.locks.has(p.n) ? "locked" : ""}" data-n="${p.n}"><span class="n">¶${p.n}${st.locks.has(p.n) ? " 🔒" : ""}</span><span>${esc(p.text)}</span></div>`)
      .join("");
    $$("#paras .para").forEach((el) =>
      el.addEventListener("click", () => {
        const n = +el.dataset.n;
        st.locks.has(n) ? st.locks.delete(n) : st.locks.add(n);
        drawParas();
      })
    );
  };
  const drawAssets = () => {
    $("#assets").innerHTML = st.assets.map((a, i) => `<div class="row small">${a.kind === "data" ? "Data" : "Asset"}: ${esc(a.description)} <button class="sm" data-i="${i}">remove</button></div>`).join("");
    $$("#assets button").forEach((b) => b.addEventListener("click", () => (st.assets.splice(+b.dataset.i, 1), drawAssets())));
  };
  $("#aadd").addEventListener("click", () => {
    const d = $("#adesc").value.trim();
    if (!d) return;
    st.assets.push({ kind: $("#akind").value, description: d });
    $("#adesc").value = "";
    drawAssets();
  });
  $("#parse").addEventListener("click", async () => {
    $("#parsemsg").innerHTML = `<span class="spinner"></span>`;
    try {
      st.body = await source();
      st.parsed = await api("/api/parse", st.body);
      if (!st.parsed.paragraphs.length) throw new Error("No paragraphs found in that source.");
      if (!$("#title").value && st.parsed.title) $("#title").value = st.parsed.title;
      $("#parsemsg").textContent = `${st.parsed.paragraphs.length} paragraphs found.`;
      $("#step2").hidden = false;
      drawParas();
      await loadTypes();
      reflectSettings();
      $("#step2").scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      $("#parsemsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  if (!IN_CLAUDE) {
    const saved = localStorage.getItem(KEY_STORE) || "";
    $("#apikey").value = saved;
    $("#keepkey").checked = !!saved;
    $("#usemodel").checked = !!saved;
    $("#forgetkey").addEventListener("click", () => {
      localStorage.removeItem(KEY_STORE);
      $("#apikey").value = "";
      $("#keepkey").checked = $("#usemodel").checked = false;
      toast("Key removed from this browser");
    });
    $("#apikey").addEventListener("input", () => { if ($("#apikey").value.trim()) $("#usemodel").checked = true; });
  }
  $("#make").addEventListener("click", async () => {
    $("#make").disabled = true;
    $("#makemsg").innerHTML = `<span class="spinner"></span> Building storyboards…`;
    try {
      let hints, modelNote = "";
      const key = IN_CLAUDE ? "" : $("#apikey").value.trim();
      if (!IN_CLAUDE) {
        if ($("#keepkey").checked && key) localStorage.setItem(KEY_STORE, key);
        else localStorage.removeItem(KEY_STORE);
      }
      if ($("#usemodel").checked && (key || IN_CLAUDE)) {
        $("#makemsg").innerHTML = `<span class="spinner"></span> Claude is reading the article (this can take a minute)…`;
        try {
          hints = await modelHints(key, $("#title").value.trim() || st.parsed.title, st.parsed.paragraphs);
        } catch (e) {
          modelNote = `Claude could not read it (${e.message}); made with the rules alone.`;
        }
        $("#makemsg").innerHTML = `<span class="spinner"></span> Building storyboards…`;
      }
      // The text the writer checked is what gets storyboarded.
      const body = {
        kind: "text",
        text: st.parsed.text,
        title: $("#title").value.trim() || st.parsed.title || undefined,
        standfirst: $("#standfirst").value.trim() || undefined,
        locks: settings().useLock ? [...st.locks] : [],
        allowed_types: allowedTypes(),
        assets: st.assets,
        platform: $("#platform").value || undefined,
        source_kind: st.body.kind,
        url: st.body.url,
        name: st.body.name,
        hints,
      };
      const r = await api("/api/storyboards", body);
      if (hints) {
        $("#makemsg").innerHTML = `<span class="spinner"></span> Claude is rewriting the drafted captions and bridges…`;
        try {
          await modelWording(key, r.id);
        } catch (e) {
          modelNote = `Claude could not rewrite the drafts (${e.message}); the rule drafts are shown.`;
        }
      }
      if (modelNote) toast(modelNote);
      location.hash = `#/sb/${r.id}`;
    } catch (e) {
      $("#make").disabled = false;
      $("#makemsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
}

// ------------------------------------------------------------ Claude pass
// Stage 6: an optional model pass with the writer's own API key. The browser
// calls Anthropic directly (the Pages site has no server); the app only
// supplies the prompt and schema (/api/model-request) and takes the hints.
const KEY_STORE = "sb.anthropicKey";
let sdkLoading;
function loadSdk() {
  if (window.Anthropic) return Promise.resolve();
  sdkLoading ||= new Promise((ok, no) => {
    const s = document.createElement("script");
    s.src = (STATIC ? "" : "/static/") + "vendor/anthropic-sdk.js";
    s.onload = ok;
    s.onerror = () => { sdkLoading = null; no(new Error("could not load the Claude library")); };
    document.head.appendChild(s);
  });
  return sdkLoading;
}

async function claudeJSON(apiKey, spec) {
  if (IN_CLAUDE) return IN_CLAUDE.ask(spec);
  await loadSdk();
  const client = new window.Anthropic({ apiKey, dangerouslyAllowBrowser: true });
  // Streaming avoids request timeouts on long articles; server-side fallbacks
  // re-run a declined request on another model inside the same call.
  const stream = client.beta.messages.stream({
    model: spec.model,
    max_tokens: spec.max_tokens,
    thinking: { type: "adaptive" },
    output_config: { effort: spec.effort, format: { type: "json_schema", schema: spec.schema } },
    betas: ["server-side-fallback-2026-07-01"],
    fallbacks: "default",
    system: spec.system,
    messages: [{ role: "user", content: spec.user }],
  });
  let msg;
  try {
    msg = await stream.finalMessage();
  } catch (e) {
    const st = e && e.status;
    if (st === 401) throw new Error("the API key was not accepted");
    if (st === 429) throw new Error("rate limited, try again shortly");
    throw new Error((e && e.message) || "request failed");
  }
  if (msg.stop_reason === "refusal") throw new Error("Claude declined this article");
  if (msg.stop_reason === "max_tokens") throw new Error("the answer was cut off");
  const text = msg.content.filter((b) => b.type === "text").map((b) => b.text).join("");
  return JSON.parse(text);
}

async function modelHints(apiKey, title, paragraphs) {
  const spec = await api("/api/model-request", { title, paragraphs });
  return claudeJSON(apiKey, spec);
}

// Second call, after the engine: Claude rewrites the drafted captions (C)
// and bridge sentences (B) from the writer's own paragraphs.
async function modelWording(apiKey, sid) {
  const { spec } = await api(`/api/storyboards/${sid}/wording-request`, {});
  if (!spec) return 0;
  const wording = await claudeJSON(apiKey, spec);
  return (await api(`/api/storyboards/${sid}/wording`, { wording })).changed;
}

// ---------------------------------------------------------------- storyboard
const REJECT_REASONS = ["wrong kind of visual", "wrong place in the story", "not needed here", "we can't get the material", "the text already does this"];
const visKey = (v, f, vis) => `${v}:v:${vis.id}@${f.beat}`;
const textKey = (v, f) => `${v}:t:${f.beat}`;

async function storyboard(id, opts = {}) {
  const p = opts.share ? await api(`/api/share/${opts.share}`) : await api(`/api/storyboards/${id}`);
  const ro = !!opts.share;
  const R = p.result;
  const dec = p.decisions;
  let cur = opts.variation || dec.choice?.note || "A";
  if (cur === "C" && R.variations.C.offered === false) cur = "A";
  let mode = opts.print ? "proposed" : "changes";
  const openDetails = new Set();
  // Room for the examples beside the article (same width as in app.css).
  const wide = matchMedia("(min-width:1240px)");
  const SIDE_STORE = "sb.sideHidden";
  let sideHidden = localStorage.getItem(SIDE_STORE) === "1";
  const beside = () => wide.matches && !opts.print;
  const sideToggle = () => `<button class="sidetoggle" aria-expanded="${!sideHidden}">${sideHidden ? "Show" : "Hide"} examples</button>`;
  const base = opts.share ? `#/s/${opts.share}` : `#/sb/${p.id}`;

  const a = R.article;
  const arch = R.archetype;
  const paras = Object.fromEntries(a.paragraphs.map((x) => [x.n, x]));
  const roleTag = (role) => `<span class="role" style="background:${p.role_colours[role] || "#777"}" title="${esc(ROLE_HELP[role] || "")}">${esc(role)}</span>`;
  const kindName = (t) => t.replace(/-/g, " ").replace(/^./, (c) => c.toUpperCase());

  // ---- decisions
  const state = (key) => dec[key]?.state || "";
  const optKey = (k, f, v) => `${k}:o:${v.id}@${f.beat}`;
  const chosenOpt = (k, f, v) => {
    const n = parseInt(dec[optKey(k, f, v)]?.note || "0", 10);
    return n > 0 && n < (v.options || []).length ? n : 0;
  };
  async function decide(key, st, note) {
    const r = await api(`/api/storyboards/${p.id}/decisions`, { key, state: st, note: note || "" });
    Object.keys(dec).forEach((k) => delete dec[k]);
    Object.assign(dec, r.decisions);
  }

  // ---- the suggestions of one version, in reading order, numbered
  function visualsOf(k) {
    const out = [];
    for (const f of R.variations[k].frames) for (const v of f.visuals) if (!v.continues && !(k === "C" && v.central)) out.push({ f, v });
    return out;
  }
  function movesOf() {
    const d = R.variations.B.diff || { moved: [], bridges: [] };
    return d.moved.map((m, i) => ({ i, m, key: `B:m:${i}` }));
  }
  const cKey = () => {
    const f = R.variations.C.frames.find((f) => f.visuals.some((v) => v.central));
    return f ? { f, v: f.visuals.find((v) => v.central), key: visKey("C", f, f.visuals.find((v) => v.central)) } : null;
  };
  function suggestionKeys(k) {
    const keys = [];
    if (k === "C" && R.variations.C.offered !== false && cKey()) keys.push(cKey().key);
    if (k === "B") movesOf().forEach((x) => keys.push(x.key));
    visualsOf(k).forEach(({ f, v }) => keys.push(visKey(k, f, v)));
    return keys;
  }

  // ---- developed visuals (develop.js): the detailed drawing stands where its sketch stood
  const asSketch = new Set(); // figures the writer turned back to the sketch for a look
  const devAt = (k, f, v) => {
    const key = visKey(k, f, v);
    return mode === "original" || state(key) === "rejected" || asSketch.has(key) ? null : p.developed?.[`${key}#${chosenOpt(k, f, v)}`] || null;
  };
  let fits = {}; // {paragraph: its parts}, the text changes that came with this version's developed visuals
  function fitsOf(k) {
    const out = {};
    if (k !== "A") for (const f of R.variations[k].frames) for (const v of f.visuals) if (!v.continues) Object.assign(out, devAt(k, f, v)?.fit);
    return out;
  }

  // ---- pieces
  const seg = (text, kind) => {
    if (kind === "ins") return mode === "original" ? "" : `<span class="${mode === "changes" ? "ins" : ""}">${esc(text)}</span>`;
    if (kind === "del") return mode === "proposed" ? "" : `<span class="${mode === "changes" ? "del" : ""}">${esc(text)}</span>`;
    return esc(text);
  };
  const paraHTML = (n, pre = "", label = "") => {
    const x = paras[n];
    if (!x) return "";
    if (x.heading) return `<h2 class="ah">${esc(x.text)}</h2>`;
    return `${label ? `<div class="plabel">${label}</div>` : ""}<p class="ap">${pre}${fits[n] ? devText(fits[n], seg) : esc(x.text)}</p>`;
  };
  const num = (k) => {
    const m = {};
    suggestionKeys(k).forEach((key, i) => (m[key] = i + 1));
    return m;
  };

  const NO_EXAMPLES = "The library has no example of this kind of visual yet.";
  function exampleHTML(r, i, attr) {
    const thumb = r.media
      ? r.media.kind === "clip"
        ? `<video src="${esc(r.media.url)}" muted loop playsinline preload="metadata"></video><span class="play" aria-hidden="true">▶</span>`
        : `<img loading="lazy" src="${esc(r.media.url)}" alt="">`
      : `<span class="nomedia">No capture yet</span>`;
    return `<button class="ex" ${attr} data-i="${i}" aria-label="Open example: ${esc(r.publisher)}, ${esc(r.shows)}"><span class="exm">${thumb}</span><span class="exc"><span class="exk">${esc(kindName(r.type))}${r.form ? ` · ${esc(r.form)}` : ""}${(r.why || []).some((w) => w.startsWith("a related kind")) ? " · related kind" : ""}</span><b>${esc(r.publisher)}</b><br>${esc(r.shows)}</span></button>`;
  }
  function examplesGrid(refs, gkey) {
    if (!refs?.length) return `<div class="small muted">${NO_EXAMPLES}</div>`;
    return `<div class="exgrid">${refs.map((r, i) => exampleHTML(r, i, `data-lb="${esc(gkey)}"`)).join("")}</div>`;
  }
  // The examples column folded up: a drop-down bar with the pictures as thumbnails.
  function exampleMenu(refs, key) {
    const thumbs = refs.map((r, i) => `<button class="exthumb" data-i="${i}" title="${esc(r.publisher)}: ${esc(r.shows)}" aria-label="Open example: ${esc(r.publisher)}, ${esc(r.shows)}">${
      !r.media ? "" : r.media.kind === "clip" ? `<video src="${esc(r.media.url)}" muted playsinline preload="metadata"></video>` : `<img src="${esc(r.media.url)}" alt="">`}</button>`).join("");
    const h = sideHeads[key];
    return `<div class="exmenu"><span class="num">${h.n}</span><b title="${esc(h.kind)}">${esc(h.kind)}</b>${thumbs || `<span class="muted">no examples yet</span>`}${sideToggle()}</div>`;
  }
  const lightboxSets = {};
  const sideHeads = {};

  function figureHTML(k, f, v, n, opts2 = {}) {
    const key = visKey(k, f, v);
    const st = state(key);
    const oi = chosenOpt(k, f, v);
    const o = (v.options || [])[oi] || v;
    const sk = p.sketches[`${v.id}@${f.beat}${oi ? "#" + oi : ""}`] || p.sketches[`${v.id}@${f.beat}`] || "";
    const nd = o.needs || v.needs || {};
    const refs = o.references || v.references || [];
    lightboxSets[key] = refs;
    sideHeads[key] = { n, kind: kindName(o.type) };
    const isOpen = openDetails.has(key);
    if (st === "rejected" && mode === "proposed") return "";
    if (st === "rejected" && mode === "changes")
      return `<div class="figrej"><span><span class="num">${n}</span> Rejected: ${esc(kindName(o.type).toLowerCase())}${opts2.central ? ". C keeps your text without signposts" : ""}${dec[key]?.note ? ` (${esc(dec[key].note)})` : ""}.</span>${ro ? "" : `<button class="sm" data-dec="${esc(key)}" data-s="open">Undo</button>`}</div>`;
    const chips = (v.options || []).length > 1
      ? `<div class="opts"><span class="small muted">${v.options.length} options fit here:</span>${v.options
          .map((x, i) => `<button class="chip ${i === oi ? "on" : ""}" aria-pressed="${i === oi}" ${ro ? "disabled" : ""} data-opt="${esc(optKey(k, f, v))}" data-i="${i}" data-acc="${esc(key)}">${esc(kindName(x.type))}${i === 0 ? " (recommended)" : ""}</button>`)
          .join("")}</div>`
      : "";
    const dev = devAt(k, f, v), made = p.developed?.[`${key}#${oi}`];
    const ready = (v.options || [v]).filter((x) => p.developable?.[x.type]).map((x) => kindName(x.type).toLowerCase());
    const develop = ro || opts.print ? "" : p.developable?.[o.type]
      ? `<a class="btn ${made ? "" : "primary"}" href="#/sb/${p.id}/develop/${encodeURIComponent(key)}/${oi}">${made ? "Edit the developed visual" : "Develop this visual"}</a>`
      : `<span class="small muted">${ready.length ? `To develop it in detail, choose ${ready.join(" or ")} above.` : "This kind can’t be developed in detail yet."}</span>`;
    return `<figure class="fig ${st} ${opts2.central ? "central" : ""}" data-key="${esc(key)}">
      <div class="fighead"><span class="num">${n}</span>${roleTag(v.role)}${v.model ? `<span class="pill claude" title="${esc(v.model_why || "")}">Claude</span>` : ""}${v.summary ? `<span class="pill overview" title="Long pieces in the library often carry one overview visual">Overview</span>` : ""}<b>${esc(kindName(o.type))}</b><span class="muted">${esc(o.form || v.form)}${v.steps > 1 && !opts2.central ? `, ${v.steps} steps` : ""}${opts2.central ? ", the summary the story flows from" : v.marker ? `, detail of marker ${v.marker}` : ""}</span><span class="figst">${st === "accepted" ? "Accepted" : "Suggested"}</span></div>
      ${chips}
      ${made && !opts.print ? `<div class="devswitch"><button class="chip ${dev ? "on" : ""}" aria-pressed="${!!dev}" data-devsk="${esc(key)}" data-on="1">Developed</button><button class="chip ${dev ? "" : "on"}" aria-pressed="${!dev}" data-devsk="${esc(key)}">Rough sketch</button></div>` : ""}
      ${dev ? devHTML(dev, seg) : `<div class="sk">${sk}${ro ? "" : `<button class="fb" data-fb="${esc(v.id)}" data-vtype="${esc(o.type)}">style feedback</button>`}</div>`}
      <figcaption><b>Shows:</b> ${esc(o.shows || v.shows)}${opts2.central && R.variations.C.plan?.summary ? leadExtras() : ""}</figcaption>
      <div class="figfoot"><span><b>Needs:</b> ${esc(nd.detail || "")}${nd.on_hand ? ` <b>On hand:</b> ${esc(nd.on_hand)}` : ""}</span>
        <span class="figbtns">${develop}<button data-det="${esc(key)}" aria-expanded="${isOpen}">${isOpen ? "Hide details" : beside() ? "Why here" : "Why and examples"}</button>${beside() ? sideToggle() : ""}${ro ? "" : `<button data-dec="${esc(key)}" data-s="rejected">Reject</button><button class="${st === "accepted" ? "accd" : "primary"}" data-dec="${esc(key)}" data-s="accepted" data-note="option=${oi}">${st === "accepted" ? "Accepted" : "Accept"}</button>`}</span></div>
      ${isOpen ? `<div class="figdet">
        <div><b>Why here.</b> It supports: ${esc((v.claim || "").slice(0, 220))}</div>
        ${v.layout_note ? `<div><b>Layout.</b> ${esc(v.layout_note)}</div>` : ""}
        ${v.model ? `<div><b>Claude suggested it.</b> ${esc(v.model_why || "")}</div>` : ""}
        ${v.history && (v.history.accepted || v.history.rejected) ? `<div class="muted">Writers accepted this kind of visual ${v.history.accepted} time${v.history.accepted === 1 ? "" : "s"} and rejected it ${v.history.rejected} in other storyboards.</div>` : ""}
        ${beside() ? "" : `<div><b>Done well elsewhere</b></div>${examplesGrid(refs, key)}`}
      </div>` : ""}
    </figure>`;
  }

  // ---- A and B: the article in its (new) order with figures in place
  function orderedFrames(k) {
    const frames = R.variations[k].frames;
    if (k !== "B") return frames;
    const byBeat = Object.fromEntries(frames.map((f) => [f.beat, f]));
    let order = frames.map((f) => f.beat);
    const original = R.beats.map((b) => b.n);
    for (const { m, key } of movesOf()) {
      if (state(key) !== "rejected" && mode !== "original") continue;
      const b = R.beats.find((b) => b.paragraphs[0] === m.paragraphs[0])?.n;
      if (b == null) continue;
      order = order.filter((x) => x !== b);
      const prev = original[original.indexOf(b) - 1];
      order.splice(prev == null ? 0 : order.indexOf(prev) + 1, 0, b);
    }
    return order.map((n) => byBeat[n]);
  }

  // A developed scroll reads out paragraphs of its section, so it stands in their place.
  function overlaid(k, f) {
    const N = num(k);
    for (const v of f.visuals) {
      const d = v.continues || v.central ? null : devAt(k, f, v);
      if (d?.covered.length) return { v, at: Object.fromEntries(d.covered.map((n, i) => [n, i ? "" : figureHTML(k, f, v, N[visKey(k, f, v)])])) };
    }
    return { at: {} };
  }

  function articleAB(k) {
    const N = num(k);
    const out = [];
    const moves = k === "B" ? movesOf() : [];
    const movedBeat = {};
    for (const x of moves) {
      const b = R.beats.find((b) => b.paragraphs[0] === x.m.paragraphs[0]);
      if (b) movedBeat[b.n] = x;
    }
    const bridges = (k === "B" && R.variations.B.diff?.bridges) || [];
    const frames = mode === "original" ? R.variations.A.frames : orderedFrames(k);
    const original = R.beats.map((b) => b.n);
    let lastHeading = null;
    for (const f of frames) {
      const mv = movedBeat[f.beat];
      const live = mv && state(mv.key) !== "rejected" && mode !== "original";
      // headings: in A every heading stays in place; in B a heading goes with the first beat of its section
      const hParas = a.paragraphs.filter((x) => x.heading && x.n < f.paragraphs[0] && !a.paragraphs.some((y) => !y.heading && y.n > x.n && y.n < f.paragraphs[0]));
      for (const h of hParas) if (h.n !== lastHeading && !live) { out.push(paraHTML(h.n)); lastHeading = h.n; }
      const over = overlaid(k, f);
      f.paragraphs.forEach((n, j) => {
        if (over.at[n] !== undefined) return void out.push((j === 0 && live ? `<div class="plabel">Moved: ${esc(mv.m.why)}</div>` : "") + over.at[n]);
        let pre = "";
        const br = bridges.find((b) => b.before_paragraph === n && b.draft);
        if (br && j === 0 && live) pre = seg(br.draft + " ", "ins") + (mode === "changes" ? `<span class="num sm">${N[mv.key]}</span> ` : "");
        out.push(paraHTML(n, pre, j === 0 && live && mode !== "original" ? `Moved ${f.paragraphs[0] < (frames[frames.indexOf(f) + 1]?.paragraphs[0] ?? 0) ? "up" : "down"}: ${esc(mv.m.why)}` : ""));
      });
      if (mode !== "original") for (const v of f.visuals) if (!v.continues && v !== over.v) out.push(figureHTML(k, f, v, N[visKey(k, f, v)]));
      // where a moved beat used to be
      if (k === "B" && mode === "changes") {
        for (const x of moves) {
          const b = R.beats.find((b) => b.paragraphs[0] === x.m.paragraphs[0]);
          if (!b || state(x.key) === "rejected") continue;
          const prev = original[original.indexOf(b.n) - 1];
          if (prev === f.beat) out.push(ghostHTML(x, N[x.key]));
        }
      }
    }
    if (k === "B" && mode === "changes") for (const x of moves) {
      const b = R.beats.find((b) => b.paragraphs[0] === x.m.paragraphs[0]);
      if (b && state(x.key) !== "rejected" && original.indexOf(b.n) === 0) out.unshift(ghostHTML(x, N[x.key]));
    }
    return out.join("");
  }
  function ghostHTML(x, n) {
    const st = state(x.key);
    return `<div class="ghost"><span><span class="num">${n}</span>¶${x.m.paragraphs[0]}${x.m.paragraphs.length > 1 ? "–" + x.m.paragraphs[x.m.paragraphs.length - 1] : ""} was here. ${esc(x.m.why)}.</span>${ro ? "" : `<span class="figbtns"><button data-dec="${x.key}" data-s="rejected">Reject move</button><button class="${st === "accepted" ? "accd" : "primary"}" data-dec="${x.key}" data-s="accepted">${st === "accepted" ? "Move accepted" : "Accept move"}</button></span>`}</div>`;
  }

  // ---- C: your text in its own order, a summary visual straight after the
  // opening, and a signpost back to its marker at each marked section
  function articleC() {
    const C = R.variations.C;
    if (C.offered === false) return `<div class="notoffered"><b>C isn't offered for this article.</b> ${esc(C.reason)}</div>${a.paragraphs.map((x) => paraHTML(x.n)).join("")}`;
    if (mode === "original") return a.paragraphs.map((x) => paraHTML(x.n)).join("");
    const P = C.plan;
    const ck = cKey();
    const N = num("C");
    const leadOn = state(ck.key) !== "rejected";
    const signs = leadOn ? Object.fromEntries(P.sections.map((x) => [x.before_paragraph, x])) : {};
    const lastOpen = P.opening[P.opening.length - 1];
    const out = [];
    let lastHeading = null;
    for (const f of C.frames) {
      const hParas = a.paragraphs.filter((x) => x.heading && x.n < f.paragraphs[0] && !a.paragraphs.some((y) => !y.heading && y.n > x.n && y.n < f.paragraphs[0]));
      for (const h of hParas) if (h.n !== lastHeading) { out.push(paraHTML(h.n)); lastHeading = h.n; }
      const over = overlaid("C", f);
      f.paragraphs.forEach((n, j) => {
        if (over.at[n] !== undefined) return void out.push(over.at[n]);
        const sg = signs[n];
        const pre = sg ? `<span class="mk" title="Marker ${sg.marker} on the summary">${sg.marker}</span>${seg(sg.signpost + " ", "ins")}${sg.signpost_status === "claude" && mode === "changes" ? `<span class="pill claude">Claude</span> ` : ""}` : "";
        out.push(paraHTML(n, pre, j === 0 && n === P.opening[0] && mode === "changes" ? "Your opening, kept as written" : ""));
        if (n === lastOpen) out.push(figureHTML("C", ck.f, ck.v, N[ck.key], { central: true }));
      });
      for (const v of f.visuals) if (!v.continues && !v.central && v !== over.v) out.push(figureHTML("C", f, v, N[visKey("C", f, v)]));
    }
    return out.join("");
  }
  function leadExtras() {
    const S = R.variations.C.plan.summary;
    return `<p class="leadcap">${seg(S.caption, "ins")}${S.caption_status === "claude" && mode === "changes" ? ` <span class="pill claude">Claude</span>` : ""}</p>
      <ol class="markers" aria-label="Markers on the summary">${R.variations.C.plan.sections.map((x) => `<li><span class="mk">${x.marker}</span>${esc(x.title)}</li>`).join("")}</ol>`;
  }

  function textLine(k) {
    if (k === "A") return "No changes to your text";
    if (k === "B") {
      const m = movesOf().length;
      const b = (R.variations.B.diff?.bridges || []).filter((x) => x.draft).length;
      return m ? `${m} move${m === 1 ? "" : "s"}${b ? ` and ${b} drafted bridge sentence${b === 1 ? "" : "s"}` : ""}; no other changes` : "No changes: B found no better order for this article";
    }
    const P = R.variations.C.plan;
    if (R.variations.C.offered === false) return "C isn't offered for this article";
    const n = P.sections.length;
    return `Your words and order kept; a drafted summary line under the lead visual and ${n} drafted signpost${n === 1 ? "" : "s"}, one per marked section`;
  }

  function aboutHTML() {
    const tn = R.tokens_needed?.missing || [];
    const probs = (k) => [...R.variations[k].check.repairs.map((r) => `${r.fix} (¶${r.paragraph})`), ...R.variations[k].check.problems.map((x) => x.note)];
    return `<details class="about noprint"><summary>About this analysis</summary>
      <p class="small">${a.words} words · ${a.paragraphs.length} paragraphs · ${R.beats.length} sections · story type <b>${esc(arch.main.replace(/-/g, " "))}</b>${arch.secondary ? ` (also ${esc(arch.secondary.replace(/-/g, " "))})` : ""}, ${arch.source === "model" ? `chosen by Claude (the rules said ${esc(arch.rules_main.replace(/-/g, " "))})` : arch.source ? "Claude and the rules agree" : `confidence ${arch.confidence}`}</p>
      <p class="small muted">Signals: ${esc(arch.signals.join("; "))}${a.locked_paragraphs?.length ? ` · locked: ¶${a.locked_paragraphs.join(", ¶")}` : ""}</p>
      <p class="small muted">Rule check for ${cur}: ${probs(cur).length ? esc(probs(cur).join("; ")) : "passed"}.</p>
      ${tn.length && !ro && !STATIC ? `<p class="small"><a href="#/queue">${tn.length} style tokens</a> still need a decision; sketches use neutral defaults.</p>` : ""}
      <h3>Audit</h3>${R.audit.length ? `<table><tr><th>Issue</th><th>Note</th></tr>${R.audit.map((x) => `<tr><td>${esc(x.tag)}</td><td>${esc(x.note)}</td></tr>`).join("")}</table>` : `<p class="small muted">No issues.</p>`}
      <h3>Closest reference articles</h3>
      <table><tr><th>Article</th><th>Models</th><th>Lesson</th></tr>${R.references.map((r) => `<tr><td><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.publisher)}: ${esc(r.title)}</a></td><td>${esc(r.models_variation)}</td><td>${esc(r.lesson)}</td></tr>`).join("")}</table>
    </details>`;
  }

  function visLine(k) {
    const ids = new Set(R.variations[k].frames.flatMap((f) => f.visuals.map((v) => v.id)));
    const lim = R.variations[k].limit;
    if (!ids.size) return `<span class="vcount">No visuals: nothing in this text needs one, so it reads best as written.</span>`;
    const cut = lim?.dropped?.length ? ` The ${lim.dropped.length} weaker one${lim.dropped.length === 1 ? " was" : "s were"} left out (the limit is ${lim.max}).` : "";
    return `<span class="vcount">${ids.size} visual${ids.size === 1 ? "" : "s"}.${cut}</span>`;
  }

  function versionHTML(k) {
    fits = fitsOf(k);
    const keys = suggestionKeys(k);
    const accN = keys.filter((x) => state(x) === "accepted").length, rejN = keys.filter((x) => state(x) === "rejected").length;
    return `<section class="version" data-var="${k}">
      <h2 class="printonly">${esc(VAR_NAMES[k])}</h2>
      <div class="vline noprint"><p class="reason">${esc(R.variations[k].reason)} ${visLine(k)}</p>
        <div class="counts"><b>Your text:</b> ${esc(textLine(k))} · ${keys.length} suggestion${keys.length === 1 ? "" : "s"}: ${accN} accepted, ${rejN} rejected, ${keys.length - accN - rejN} to decide
        ${mode === "changes" && k !== "A" ? `<span class="legend"><span class="ins">added text</span> <span class="del">cut text</span></span>` : ""}</div></div>
      <article class="paper">${opts.print || a.title ? `<h1 class="atitle">${esc(a.title || "Untitled article")}</h1>` : ""}${a.standfirst ? `<p class="stand">${esc(a.standfirst)}</p>` : ""}${k === "C" ? articleC() : articleAB(k)}</article>
    </section>`;
  }

  // ---- wide screens: the examples of the figure being read, beside the
  // article. The panel element outlives redraws so its clips don't reload.
  const side = document.createElement("aside");
  side.className = "side noprint";
  side.setAttribute("aria-label", "Examples from the reference library");
  side.innerHTML = `<div class="sidebox"></div>`;
  const sideBox = side.firstChild;
  let sideSig = null;
  let picked = null; // a figure the writer clicked: kept until they scroll on
  let queued = false;

  // The figure at the reading line, or the nearest one to it. The line sits
  // a little above the middle of the window and slides to the top and bottom
  // edges at the ends of the page, so the first and last figures get a turn.
  function currentFigure() {
    const figs = $$("#vars .fig");
    if (picked && Math.abs(scrollY - picked.y) > 80) picked = null;
    const own = picked && figs.find((f) => f.dataset.key === picked.key);
    if (own) return own;
    const h = innerHeight;
    const left = document.documentElement.scrollHeight - h - scrollY;
    let line = h * 0.45;
    if (scrollY < line) line = scrollY;
    else if (left < h - line) line = h - left;
    let best = null, gap = Infinity;
    for (const f of figs) {
      const b = f.getBoundingClientRect();
      const d = Math.max(b.top - line, line - b.bottom, 0);
      if (d < gap) { gap = d; best = f; }
    }
    return best;
  }
  function syncSide() {
    queued = false;
    if (!side.isConnected) return;
    const fig = beside() ? currentFigure() : null;
    $$("#vars .fig.current").forEach((f) => f !== fig && f.classList.remove("current"));
    fig?.classList.add("current");
    const key = fig?.dataset.key;
    const refs = lightboxSets[key] || [];
    const sig = !beside() ? "" : JSON.stringify([sideHidden, key, sideHeads[key], refs.map((r) => [r.url, r.shows])]);
    if (sig !== sideSig) fillSide(sig, fig, key, refs);
    // The column's number on the same line as the figure's number, leaving room below the last one for its examples.
    const top = side.getBoundingClientRect().top;
    const mark = $(".num", sideBox);
    const head = mark ? mark.getBoundingClientRect().top - sideBox.getBoundingClientRect().top + sideBox.scrollTop : 0;
    const levelAt = (f) => Math.max(0, $(".fighead .num", f).getBoundingClientRect().top - top - head);
    sideBox.style.marginTop = fig ? `${levelAt(fig)}px` : "";
    const last = beside() && $$("#vars .fig").pop();
    side.style.minHeight = last ? `${levelAt(last) + innerHeight - 68}px` : "";
  }
  // Hiding shrinks the pictures into the drop-down bar and showing grows them
  // back out. The article stays where it is.
  const MOVE = { duration: 450, easing: "cubic-bezier(.4,0,.2,1)" };
  let landing = []; // ends any move still running
  const pictures = () => $$(".exthumb,.exm", side).map((el) => ({ el, box: el.getBoundingClientRect() }));
  function fly(media, from, to) {
    const big = from.box.width > to.box.width ? from.box : to.box;
    const at = (b) => `translate(${b.left - big.left}px,${b.top - big.top}px) scale(${b.width / big.width})`;
    const ghost = document.createElement("div");
    ghost.className = "exfly noprint";
    ghost.style.cssText = `left:${big.left}px;top:${big.top}px;width:${big.width}px;height:${big.height}px`;
    if (media) ghost.appendChild(media);
    document.body.appendChild(ghost);
    to.el.style.visibility = "hidden";
    const end = () => { ghost.remove(); to.el.style.visibility = ""; };
    landing.push(end);
    ghost.animate([{ transform: at(from.box) }, { transform: at(to.box) }], { ...MOVE, fill: "forwards" }).finished.then(end, end);
  }
  // From a figure's button or the one in the column; focus stays on the one used.
  function toggleSide(e) {
    landing.forEach((end) => end());
    landing = [];
    const own = e.currentTarget.closest(".fig")?.dataset.key;
    // Another figure's button: its own pictures are the ones to fold away.
    if (own && side.dataset.for !== own) { picked = { key: own, y: scrollY }; syncSide(); }
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const before = still ? [] : pictures();
    sideHidden = !sideHidden;
    if (sideHidden) localStorage.setItem(SIDE_STORE, "1");
    else localStorage.removeItem(SIDE_STORE);
    redraw();
    syncSide();
    const home = own ? $$("#vars .fig").find((f) => f.dataset.key === own) : side;
    $(".sidetoggle", home)?.focus({ preventScroll: true });
    if (still) return;
    const after = pictures();
    before.forEach((b, i) => after[i] && fly($("img,video", b.el), b, after[i]));
    $$(".sidehead,.exc,.exmenu", side).forEach((x) => x.animate([{ opacity: 0 }, { opacity: 1 }], MOVE));
  }
  function fillSide(sig, fig, key, refs) {
    sideSig = sig;
    side.dataset.for = key || "";
    sideBox.innerHTML = !beside() ? "" : !fig
      ? `<div class="sidehead">${sideToggle()}</div><p class="small muted">Examples appear here next to each suggested visual. This view has none.</p>`
      : sideHidden ? exampleMenu(refs, key)
      : `<div class="sidehead"><span class="num">${sideHeads[key].n}</span><b>${esc(sideHeads[key].kind)}</b> <span class="muted">done well elsewhere</span>${sideToggle()}</div>
        ${refs.length ? `<div class="sidelist" style="--n:${refs.length}">${refs.map((r, i) => exampleHTML(r, i, "data-side")).join("")}</div>` : `<p class="small muted">${NO_EXAMPLES}</p>`}`;
    sideBox.scrollTop = 0;
    $(".sidetoggle", sideBox)?.addEventListener("click", toggleSide);
    $$(".exthumb", side).forEach((b) => b.addEventListener("click", () => lightbox(refs, +b.dataset.i)));
    // Clips stay still beside the text and play under the pointer or focus.
    $$(".ex", side).forEach((b) => {
      b.addEventListener("click", () => lightbox(refs, +b.dataset.i));
      const v = $("video", b);
      if (!v) return;
      const play = () => v.play().catch(() => {});
      const stop = () => v.pause();
      b.addEventListener("pointerenter", play);
      b.addEventListener("pointerleave", stop);
      b.addEventListener("focus", play);
      b.addEventListener("blur", stop);
    });
  }
  const queueSide = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(syncSide);
  };
  function watchSide() {
    const off = new AbortController();
    const on = (target, type, fn) => target.addEventListener(type, () => (side.isConnected ? fn() : off.abort()), { signal: off.signal });
    on(window, "scroll", queueSide);
    on(window, "resize", queueSide);
    on(wide, "change", () => redraw());
    // Late fonts or anything else that moves a figure: level again.
    new ResizeObserver(queueSide).observe(view());
  }

  function draw() {
    const chosen = dec.choice?.note;
    const offered = (k) => k !== "C" || R.variations.C.offered !== false;
    view().innerHTML = `
      ${ro ? `<div class="sharebar">Shared storyboard (read only).</div>` : ""}
      <div class="sbbar noprint">
        <div class="sbtitle"><b>${esc(a.title || "Untitled article")}</b> <span class="muted">· ${a.words} words</span></div>
        <div class="actions">
          ${ro || STATIC ? "" : `<button id="share">Share link</button>`}
          ${ro ? "" : `<a class="btn" href="/api/storyboards/${p.id}/export.json">JSON</a><a class="btn" href="/api/storyboards/${p.id}/export.html">HTML</a><a class="btn" href="/api/storyboards/${p.id}/export.node-cms.json" title="Versions A, B and C as a Node CMS project: open it there with Open project…">Node CMS</a><button id="cmsback" title="Open the project file you saved in Node CMS: what you built there becomes accepted, what you took out rejected">Read back from Node CMS…</button><input type="file" id="cmsfile" accept=".json,application/json" hidden>`}
          ${IN_CLAUDE ? "" : `<button id="pdf">PDF</button>`}
          ${ro ? "" : `<button id="del">Delete</button><button id="choose" class="primary">${chosen === cur ? `${cur} is the plan` : `Use ${cur} as the plan`}</button>`}
        </div>
      </div>
      <div id="sharebox"></div>
      <div class="controls noprint">
        <div><div class="ctl">Version</div><div class="seg" role="group" aria-label="Storyboard version">${["A", "B", "C"].map((k) => `<button data-v="${k}" aria-pressed="${k === cur}" class="${k === cur ? "on" : ""}" ${offered(k) ? "" : `disabled title="${esc(R.variations.C.reason)}"`}>${esc(VAR_NAMES[k])}${chosen === k ? `<span class="chosen">chosen</span>` : ""}</button>`).join("")}</div></div>
        <div><div class="ctl">Show</div><div class="seg" role="group" aria-label="Text view">${[["changes", "Changes"], ["proposed", "Proposed"], ["original", "My original"]].map(([m, l]) => `<button data-mode="${m}" aria-pressed="${m === mode}" class="${m === mode ? "on" : ""}">${l}</button>`).join("")}</div></div>
        ${STATIC && !ro ? `<div class="small"><a href="#/feedback">Send your accepts and rejects to the library</a></div>` : ""}
      </div>
      <div class="sbgrid"><div class="sbmain">
      <div id="vars">${opts.print ? ["A", "B", "C"].filter(offered).map(versionHTML).join("") : versionHTML(cur)}</div>
      ${opts.print ? "" : aboutHTML()}
      </div></div>`;
    if (!opts.print) $(".sbgrid").appendChild(side);
    $$(".printonly").forEach((h) => (h.hidden = !opts.print));
    wire();
    queueSide();
    syncDev();
  }

  function redraw() {
    const x = scrollX, y = scrollY;
    draw();
    scrollTo(x, y);
  }

  function wire() {
    // Capture phase: a figure's own buttons redraw the page and detach it.
    $("#vars").addEventListener("click", (e) => {
      const fig = e.target.closest(".fig");
      if (fig) { picked = { key: fig.dataset.key, y: scrollY }; queueSide(); }
    }, true);
    $$(".controls [data-v]").forEach((b) => b.addEventListener("click", () => { cur = b.dataset.v; history.replaceState(null, "", `${base}/${cur}`); draw(); }));
    $$(".controls [data-mode]").forEach((b) => b.addEventListener("click", () => { mode = b.dataset.mode; redraw(); }));
    $$("[data-det]").forEach((b) => b.addEventListener("click", () => { const k = b.dataset.det; openDetails.has(k) ? openDetails.delete(k) : openDetails.add(k); redraw(); }));
    $$("#vars .sidetoggle").forEach((b) => b.addEventListener("click", toggleSide));
    $$("[data-dec]").forEach((b) =>
      b.addEventListener("click", async () => {
        const key = b.dataset.dec;
        let s = b.dataset.s;
        if (s !== "open" && state(key) === s) s = "open";
        await decide(key, s, s === "accepted" ? b.dataset.note : "");
        redraw();
        if (s === "rejected" && key.includes(":v:")) askWhy(key);
      })
    );
    $$("[data-opt]").forEach((b) =>
      b.addEventListener("click", async () => {
        await decide(b.dataset.opt, "accepted", b.dataset.i);
        const acc = b.dataset.acc;
        if (state(acc) === "accepted") await decide(acc, "accepted", `option=${b.dataset.i}`);
        redraw();
      })
    );
    $$("[data-devsk]").forEach((b) => b.addEventListener("click", () => { b.dataset.on ? asSketch.delete(b.dataset.devsk) : asSketch.add(b.dataset.devsk); redraw(); }));
    $$("[data-lb]").forEach((b) => b.addEventListener("click", () => lightbox(lightboxSets[b.dataset.lb] || [], +b.dataset.i)));
    $("#choose")?.addEventListener("click", async () => {
      await decide("choice", "accepted", cur);
      toast(`${cur} is now the plan for this article.`);
      redraw();
    });
    $("#share")?.addEventListener("click", async () => {
      const r = await api(`/api/storyboards/${p.id}/share`, {});
      const url = `${location.origin}/#/s/${r.token}`;
      $("#sharebox").innerHTML = `<div class="sharebar">Anyone who can reach this app can open the read-only storyboard at <a href="${esc(url)}">${esc(url)}</a> <button class="sm" id="copy">Copy</button></div>`;
      $("#copy").addEventListener("click", () => navigator.clipboard?.writeText(url).then(() => toast("Link copied")));
    });
    $("#cmsback")?.addEventListener("click", () => $("#cmsfile").click());
    $("#cmsfile")?.addEventListener("change", async (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (!f) return;
      try {
        const r = await api(`/api/storyboards/${p.id}/cms-built`, { project: JSON.parse(await f.text()) });
        Object.keys(dec).forEach((k) => delete dec[k]);
        Object.assign(dec, r.decisions);
        const n = (s) => r.rows.filter((x) => x.status === s).length;
        redraw();
        toast(`From Node CMS: ${n("built")} built as suggested, ${n("changed")} built as another kind, ${n("removed")} taken out, ${n("added")} added by hand. ${r.changed ? `${r.changed} decision${r.changed === 1 ? "" : "s"} updated.` : "Your decisions already said so."}`);
      } catch (err) {
        toast(`Could not read it: ${err.message}`);
      }
    });
    $("#pdf")?.addEventListener("click", () => {
      if (opts.print) return window.print();
      if (opts.share) {
        opts.print = true;
        mode = "proposed";
        draw();
        setTimeout(() => window.print(), 300);
      } else location.hash = `#/sb/${p.id}/print`;
    });
    $("#del")?.addEventListener("click", async () => {
      // Two clicks, as in the list: a browser dialog does not open inside Claude.
      const b = $("#del");
      if (!b.classList.contains("confirm")) {
        b.classList.add("confirm");
        b.textContent = "Click again to delete";
        setTimeout(() => { b.classList.remove("confirm"); b.textContent = "Delete"; }, 4000);
        return;
      }
      await api(`/api/storyboards/${p.id}/delete`, {});
      location.hash = "#/";
    });
    $$(".fb").forEach((b) => b.addEventListener("click", () => feedbackDialog(p.id, b.dataset.fb, b.dataset.vtype)));
  }

  function askWhy(key) {
    const fig = $(`.figrej:has([data-dec="${CSS.escape(key)}"])`);
    if (!fig || ro) return;
    const sel = document.createElement("select");
    sel.className = "why";
    sel.setAttribute("aria-label", "Why rejected");
    sel.innerHTML = `<option value="">Why? (optional)</option>${REJECT_REASONS.map((r) => `<option>${esc(r)}</option>`).join("")}`;
    sel.addEventListener("change", async () => {
      await decide(key, "rejected", sel.value);
      toast("Reason saved");
      redraw();
    });
    fig.appendChild(sel);
  }

  draw();
  watchSide();
  const came = sessionStorage.getItem("sb.goto"); // back from developing a visual: show it
  sessionStorage.removeItem("sb.goto");
  if (came) $$("#vars .fig").find((f) => f.dataset.key === came)?.scrollIntoView({ block: "start" });
  if (opts.print) setTimeout(() => window.print(), 400);
}

// A full-size look at the library examples of one visual: the screenshot, or
// the clip playing on a loop, with what it shows, why it was picked and its
// lesson. Arrow keys move between the examples; Esc closes.
function lightbox(refs, start) {
  if (!refs.length) return;
  let i = start;
  const box = document.createElement("div");
  box.className = "lightbox";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");
  box.setAttribute("aria-label", "Example from the reference library");
  const before = document.activeElement;
  function show() {
    const r = refs[i];
    const media = r.media
      ? r.media.kind === "clip"
        ? `<video src="${esc(r.media.url)}" autoplay muted loop playsinline controls></video>`
        : `<img src="${esc(r.media.url)}" alt="${esc(r.shows)}">`
      : `<div class="nomedia big">No screenshot or clip for this one yet</div>`;
    box.innerHTML = `<div class="lbinner">
      <div class="lbmedia">${media}</div>
      <div class="lbtext">
        <div class="lbcount">${i + 1} of ${refs.length}</div>
        <div><b>${esc(r.publisher)}</b>: ${esc(r.title)}</div>
        <div>${esc((r.type || "").replace(/-/g, " "))}: ${esc(r.shows)}</div>
        ${r.why?.length ? `<div><b>Why this one:</b> ${esc(r.why.join(", "))}</div>` : ""}
        ${r.lesson ? `<div><b>Lesson:</b> ${esc(r.lesson)}</div>` : ""}
        ${r.media?.note ? `<div class="muted">${esc(r.media.note)}</div>` : ""}
        <div><a href="${esc(r.url)}" target="_blank" rel="noopener">Open the article</a></div>
        <div class="lbnav"><button data-go="-1" ${refs.length < 2 ? "disabled" : ""} aria-label="Previous example">‹ Previous</button><button data-go="1" ${refs.length < 2 ? "disabled" : ""} aria-label="Next example">Next ›</button><button data-close aria-label="Close">Close</button></div>
      </div></div>`;
    $$("[data-go]", box).forEach((b) => b.addEventListener("click", () => go(+b.dataset.go)));
    $("[data-close]", box).addEventListener("click", close);
    $("[data-close]", box).focus();
  }
  const go = (d) => { i = (i + d + refs.length) % refs.length; show(); };
  const key = (e) => {
    if (e.key === "Escape") close();
    else if (e.key === "ArrowRight") go(1);
    else if (e.key === "ArrowLeft") go(-1);
  };
  function close() {
    document.removeEventListener("keydown", key);
    box.remove();
    before?.focus?.();
  }
  box.addEventListener("click", (e) => e.target === box && close());
  document.addEventListener("keydown", key);
  document.body.appendChild(box);
  show();
}

const FEEDBACK_TOKENS = ["color.highlight", "color.categorical", "color.text", "color.text-muted", "color.gridline", "color.background", "map.land", "map.water", "type.family-chart", "type.size-chart-label", "chart.annotation-style", "sketch.stroke", "(no token yet)"];

function feedbackDialog(sid, visual, vtype) {
  const d = document.createElement("dialog");
  d.innerHTML = `<form method="dialog">
    <h3>Style feedback on this ${esc(vtype.replace(/-/g, " "))} sketch</h3>
    <p class="small muted">Say what's wrong with the style, e.g. "this blue is too light for small text" or "we need a colour for the opposition". It goes to the Tokens needing a decision queue.</p>
    <label>Which part <select name="token">${FEEDBACK_TOKENS.map((t) => `<option>${t}</option>`).join("")}</select></label>
    <p><textarea name="comment" style="min-height:90px" required></textarea></p>
    <div class="row"><button value="send" class="primary">Send</button><button value="cancel" formnovalidate>Cancel</button></div></form>`;
  document.body.appendChild(d);
  d.showModal();
  d.addEventListener("close", async () => {
    if (d.returnValue === "send") {
      const fd = new FormData($("form", d));
      const token = fd.get("token") === "(no token yet)" ? "" : fd.get("token");
      await api(`/api/storyboards/${sid}/feedback`, { visual, vtype, token, comment: fd.get("comment") });
      toast("Sent to the queue");
      refreshQueueCount();
    }
    d.remove();
  });
}

// ---------------------------------------------------------------- style page
function paletteFromImage(file) {
  // Colours estimated from pixels: downscale, bucket, count. Marked approximate.
  return new Promise((ok) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(1, 160 / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(img.width * s));
      c.height = Math.max(1, Math.round(img.height * s));
      const g = c.getContext("2d");
      g.drawImage(img, 0, 0, c.width, c.height);
      const px = g.getImageData(0, 0, c.width, c.height).data;
      const counts = new Map();
      for (let i = 0; i < px.length; i += 4) {
        if (px[i + 3] < 128) continue;
        const q = [px[i], px[i + 1], px[i + 2]].map((v) => Math.min(255, Math.round(v / 16) * 16));
        const h = "#" + q.map((v) => v.toString(16).padStart(2, "0")).join("").toUpperCase();
        counts.set(h, (counts.get(h) || 0) + 1);
      }
      const total = [...counts.values()].reduce((a, b) => a + b, 0) || 1;
      const colors = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 24).map(([hex, n]) => ({ hex, weight: n / total }));
      URL.revokeObjectURL(img.src);
      ok({ colors });
    };
    img.onerror = () => ok(null);
    img.src = URL.createObjectURL(file);
  });
}

const swatch = (v) => (typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v) ? `<span class="swatch" style="background:${v}"></span>` : "");
const showVal = (v) => (Array.isArray(v) ? v.map((x) => swatch(x) || esc(x)).join("") + ` <span class="small muted">${esc(v.join(", "))}</span>` : `${swatch(v)}${esc(v)}`);

stylePage.kind = "artifact";
async function stylePage() {
  const S = await api("/api/style");
  const ups = Object.fromEntries(S.uploads.map((u) => [u.id, u]));
  const thumb = (id) => {
    const u = ups[id];
    if (!u) return "";
    return u.url && /\.(png|jpe?g|gif|webp)$/i.test(u.url) ? `<img src="${esc(u.url)}" title="${esc(u.name)}" alt="">` : `<span class="ph" title="${esc(u.name)}">${esc(u.name.slice(0, 22))}</span>`;
  };
  const pending = S.board.filter((e) => !e.already_decided);
  view().innerHTML = `
    <h1>House style</h1>
    <p class="muted">Sketches use these tokens. While a token is undecided, sketches fall back to a neutral default. Add a style guide or past graphics and the app proposes tokens from them; you confirm, edit or reject each one.</p>
    <div class="panel">
      <h3>Add to the style</h3>
      <div class="tabs" id="ukind"><button data-k="artifact" class="on">Past graphics</button><button data-k="guide">Style guide</button></div>
      <div class="drop" id="drop">Drop files here or <label style="text-decoration:underline;cursor:pointer">choose files<input type="file" id="ufiles" multiple hidden accept=".png,.jpg,.jpeg,.gif,.webp,.svg,.pdf,.json,.html,.htm,.css,.txt,.md"></label><br>
        <span class="small">PNG, JPG, SVG or PDF exports, screenshots, chart-tool theme files (Datawrapper, Flourish JSON), or a style guide PDF.</span></div>
      <div class="row small">Optional tags:
        <select id="tvt"><option value="">visual type</option><option>chart</option><option>map</option><option>illustration</option><option>interactive</option><option>photo</option></select>
        <input type="text" id="tdate" size="10" placeholder="date">
        <input type="text" id="tdesk" size="12" placeholder="desk">
        <input type="url" id="tlink" size="30" placeholder="story link">
      </div>
      <div class="row"><input type="url" id="purl" size="60" placeholder="or the URL of a published story"><button id="paddurl">Add URL</button> <span id="umsg"></span></div>
    </div>
    <h2>Token board ${pending.length ? `<span class="pill">${pending.length}</span>` : ""}</h2>
    <p class="small muted">A value that recurs across uploads is proposed with its evidence. Values that conflict stay undecided and list each option. Newer uploads count more. Mark a one-off special project as an outlier so it doesn't skew the result.</p>
    <div class="board">${
      S.board.length
        ? S.board
            .map((e, i) => {
              const cur = e.current;
              return `<div class="tok" data-i="${i}">
                <div class="row" style="justify-content:space-between;margin:0"><b>${esc(e.token)}</b><span class="st ${e.already_decided ? "decided" : e.state}">${e.already_decided ? "decided" : e.state}</span></div>
                <div class="small muted">${esc(cur?.description || "New token")}${cur ? ` · now ${cur.status}: ${cur.value !== undefined && cur.value !== null ? "" : "fallback "}` : ""}${cur ? showVal(cur.value ?? cur.fallback) : ""}</div>
                ${e.options
                  .map(
                    (o, j) => `<div class="row" style="margin:6px 0 0"><label><input type="radio" name="o${i}" value="${j}" ${j === 0 ? "checked" : ""}> ${showVal(o.value)}</label>
                      <span class="small muted">${o.count} upload${o.count > 1 ? "s" : ""}, ${Math.round(o.share * 100)}%${o.exact ? ", exact" : ", approximate"}</span></div>
                      <div class="thumbs">${o.uploads.slice(0, 8).map(thumb).join("")}</div>`
                  )
                  .join("")}
                <div class="small muted">${esc(e.evidence_text)}</div>
                ${e.already_decided ? "" : `<div class="row"><button class="primary sm" data-act="confirm">Confirm</button><button class="sm" data-act="edit">Edit…</button><button class="sm" data-act="reject">Reject</button></div>`}
              </div>`;
            })
            .join("")
        : `<p class="muted">Nothing proposed yet. Add a style guide or past graphics above.</p>`
    }</div>
    <h2>Preview</h2>
    <p class="small muted">The sample storyboard's sketches, redrawn as if every proposed token above were confirmed. Nothing is saved until you confirm.</p>
    <div class="preview" id="preview"><span class="spinner"></span></div>
    <h2>Uploads (${S.uploads.length})</h2>
    <div class="uploads">${S.uploads
      .map(
        (u) => `<div class="up ${u.outlier ? "outlier" : ""}">
        ${u.url && /\.(png|jpe?g|gif|webp)$/i.test(u.url) ? `<img src="${esc(u.url)}" alt="">` : ""}
        <div><b>${esc(u.name)}</b></div>
        <div class="small muted">${u.kind === "guide" ? "style guide" : "past graphic"} · read from ${esc(u.method)} (${u.exact ? "exact" : "approximate"})${u.tags?.visual_type ? " · " + esc(u.tags.visual_type) : ""}</div>
        <div>${u.colors.map((c) => swatch(c.hex)).join("")}</div>
        <div class="small">${u.fonts.map((f) => esc(f.name)).join(", ")}</div>
        <div class="row"><button class="sm" data-out="${u.id}" data-v="${u.outlier ? 0 : 1}">${u.outlier ? "Not an outlier" : "Mark outlier"}</button><button class="sm" data-del="${u.id}">Remove</button></div>
      </div>`
      )
      .join("")}</div>
    <h2>All tokens</h2>
    <p><a class="btn" href="/api/tokens/export">Export the token file</a> <span class="small muted">to commit as tokens/design-tokens.json</span></p>
    <table><tr><th>Token</th><th>Status</th><th>Value</th><th>Fallback</th></tr>${S.tokens.map((t) => `<tr><td>${esc(t.token)}</td><td>${esc(t.status)}</td><td>${t.value !== undefined ? showVal(t.value) : ""}</td><td>${showVal(t.fallback)}</td></tr>`).join("")}</table>
    <h2>Change log</h2>
    ${S.log.length ? `<table><tr><th>When</th><th>Token</th><th>Change</th><th>From</th></tr>${S.log.map((l) => `<tr><td>${new Date(l.created * 1000).toLocaleString()}</td><td>${esc(l.token)}</td><td>${esc(l.status)} ${showVal(l.new)}</td><td class="small muted">${esc(l.source)}</td></tr>`).join("")}</table>` : `<p class="small muted">No changes yet. Earlier storyboards redraw in the new style whenever they are opened.</p>`}`;

  $$("#ukind button").forEach((b) => {
    b.classList.toggle("on", b.dataset.k === stylePage.kind);
    b.addEventListener("click", () => {
      stylePage.kind = b.dataset.k;
      $$("#ukind button").forEach((x) => x.classList.toggle("on", x === b));
    });
  });
  const ukind = () => stylePage.kind;
  const tags = () => Object.fromEntries(Object.entries({ visual_type: $("#tvt").value, date: $("#tdate").value, desk: $("#tdesk").value, story: $("#tlink").value }).filter(([, v]) => v));
  async function addFiles(files) {
    $("#umsg").innerHTML = `<span class="spinner"></span> Reading ${files.length} file${files.length > 1 ? "s" : ""}…`;
    try {
      for (const f of files) {
        const isImg = /^image\/(png|jpe?g|gif|webp)$/.test(f.type);
        const client = isImg ? await paletteFromImage(f) : null;
        await api("/api/style/uploads", { kind: ukind(), name: f.name, mime: f.type, data: await fileToBase64(f), client, tags: tags() });
      }
      toast("Added");
      stylePage();
    } catch (e) {
      $("#umsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  }
  $("#ufiles").addEventListener("change", (e) => addFiles([...e.target.files]));
  const drop = $("#drop");
  drop.addEventListener("dragover", (e) => (e.preventDefault(), drop.classList.add("over")));
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => (e.preventDefault(), drop.classList.remove("over"), addFiles([...e.dataTransfer.files])));
  $("#paddurl").addEventListener("click", async () => {
    const url = $("#purl").value.trim();
    if (!url) return;
    $("#umsg").innerHTML = `<span class="spinner"></span>`;
    try {
      await api("/api/style/uploads", { kind: ukind(), name: url, url, tags: tags() });
      stylePage();
    } catch (e) {
      $("#umsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  $$("[data-out]").forEach((b) => b.addEventListener("click", async () => (await api(`/api/style/uploads/${b.dataset.out}/outlier`, { outlier: b.dataset.v === "1" }), stylePage())));
  $$("[data-del]").forEach((b) => b.addEventListener("click", async () => (await api(`/api/style/uploads/${b.dataset.del}/delete`, {}), stylePage())));
  $$(".tok [data-act]").forEach((b) =>
    b.addEventListener("click", async () => {
      const card = b.closest(".tok");
      const e = S.board[+card.dataset.i];
      const pick = +($(`input[name=o${card.dataset.i}]:checked`, card)?.value || 0);
      const opt = e.options[pick];
      let value = opt.value;
      const act = b.dataset.act;
      if (act === "edit") {
        const v = prompt(`New value for ${e.token}`, Array.isArray(value) ? JSON.stringify(value) : value);
        if (v === null) return;
        value = v.trim().startsWith("[") ? JSON.parse(v) : v.trim();
      }
      const evidence = opt.uploads.map((id) => ({ source: ups[id]?.name || id, exact: !!ups[id]?.exact }));
      await api("/api/style/decide", { token: e.token, action: act === "reject" ? "reject" : "confirm", value, evidence, type: e.current?.type, description: e.current?.description });
      toast(act === "reject" ? "Rejected" : `${e.token} decided`);
      stylePage();
    })
  );
  const pv = await api("/api/style/preview?board=1");
  $("#preview").innerHTML = pv.sketches.map((s) => `<div class="pv"><span class="tag" style="background:${pv.role_colours[s.role]}">${esc(s.role)}</span>${esc(s.type.replace(/-/g, " "))}${s.svg}</div>`).join("");
}

// ---------------------------------------------------------------- queue
async function queuePage() {
  const Q = await api("/api/queue");
  const KIND = { missing: "Missing token", feedback: "Feedback", drift: "Drift from a decided token" };
  view().innerHTML = `
    <h1>Tokens needing a decision</h1>
    <p class="muted">Values sketches needed that no token covers, comments from the style feedback button on any sketch, and new uploads that differ from a decided token. Settle them in batches; every storyboard redraws in the new style.</p>
    ${
      Q.entries.length
        ? Q.entries
            .map(
              (e, i) => `<div class="q" data-i="${i}">
          <div class="kind">${KIND[e.kind]}</div>
          <div><b>${esc(e.token || "(no token named)")}</b> · needed for ${esc(e.needed_for)}${e.count > 1 ? ` · in ${e.count} storyboards` : ""}</div>
          ${e.comment ? `<div>“${esc(e.comment)}”</div>` : ""}
          <div class="small muted">Would change: ${esc(e.changes)}${e.where?.length ? ` · seen in ${e.where.map((w) => (w.storyboard ? `<a href="#/sb/${esc(w.storyboard)}">${esc(w.title || w.storyboard)}</a>` : "")).join(", ")}` : ""}</div>
          <div class="row"><label>Token <input type="text" name="token" value="${esc(e.token || "")}" size="24"></label>
            <label>Value ${swatch(e.suggested)}<input type="text" name="value" value="${esc(Array.isArray(e.suggested) ? JSON.stringify(e.suggested) : e.suggested ?? "")}" size="24"></label>
            ${/color/.test(e.type) && typeof e.suggested === "string" && e.suggested.startsWith("#") ? `<input type="color" name="pick" value="${esc(e.suggested)}">` : ""}
            <button class="primary sm" data-act="decide">Decide</button><button class="sm" data-act="dismiss">Dismiss</button></div>
        </div>`
            )
            .join("")
        : `<p class="muted">Nothing waiting. 🎉</p>`
    }`;
  $$(".q input[name=pick]").forEach((p) => p.addEventListener("input", () => ($("input[name=value]", p.closest(".q")).value = p.value.toUpperCase())));
  $$(".q [data-act]").forEach((b) =>
    b.addEventListener("click", async () => {
      const box = b.closest(".q");
      const e = Q.entries[+box.dataset.i];
      const token = $("input[name=token]", box).value.trim();
      let value = $("input[name=value]", box).value.trim();
      if (value.startsWith("[")) value = JSON.parse(value);
      if (b.dataset.act === "decide" && !token) return toast("Name the token first");
      await api("/api/queue/settle", { key: e.key, action: b.dataset.act, token, value, type: e.type, description: e.needed_for });
      toast(b.dataset.act === "decide" ? `${token} decided` : "Dismissed");
      queuePage();
      refreshQueueCount();
    })
  );
}

// ---------------------------------------------------------------- library (phase 4)
routes.push([/^#\/library$/, libraryPage], [/^#\/library\/draft\/(\w+)$/, draftPage], [/^#\/feedback$/, feedbackPage]);

const nice = (s) => String(s ?? "").replace(/-/g, " ");

async function libraryPage() {
  const L = await api("/api/library");
  const short = L.coverage.filter((c) => c.short);
  view().innerHTML = `
    <h1>Reference library</h1>
    <p class="muted">${L.records.length} records. Every storyboard draws its examples and its rules from these. Add an article by its link: the app captures the page, finds its visuals and drafts a record for you to review.</p>
    <div class="panel">
      <h3>Add a reference article</h3>
      <div class="tabs" id="addk"><button data-k="url" class="on">From a link</button><button data-k="upload">Upload instead</button></div>
      <div data-add="url">
        <div class="row"><input type="url" id="curl" size="70" placeholder="https://… a published visual story"><button class="primary" id="cgo" ${L.capture_available ? "" : "disabled"}>Capture</button></div>
        ${L.capture_available ? `<p class="small muted">Opens the page in headless Chrome, scrolls it in half-screen steps with a pause so scroll-driven graphics run, saves the text and screenshots, and crops each visual. Takes a minute or two.</p>` : `<p class="small err">Capture needs Node and Playwright on this computer (npm i -g playwright). Use "Upload instead" meanwhile.</p>`}
      </div>
      <div data-add="upload" hidden>
        <p class="small muted">For sites that block automated browsers (today the NYT and The Economist): paste the text or upload a PDF, and add screenshots of the visuals in reading order.</p>
        <div class="row"><input type="text" id="utitle" size="50" placeholder="Headline"><input type="url" id="uurl" size="45" placeholder="Link to the story"></div>
        <textarea id="utext" style="min-height:140px" placeholder="The article text"></textarea>
        <div class="row small">PDF <input type="file" id="updf" accept=".pdf"> Screenshots of the visuals <input type="file" id="uimgs" accept="image/*" multiple></div>
        <button class="primary" id="ugo">Draft the record</button>
      </div>
      <label class="small"><input type="checkbox" id="house"> One of our own past stories (shown first as "we did this before")</label>
      <span id="addmsg"></span>
    </div>
    ${L.drafts.length ? `<h2>Drafts waiting for review</h2><div class="list">${L.drafts.map((d) => `<a class="item" href="#/library/draft/${d.id}"><b>${esc(d.url || "Uploaded article")}</b><br><span class="small muted">${esc(d.method)} · ${d.status === "running" ? `<span class="spinner"></span> capturing…` : d.status === "failed" ? `<span class="err">failed: ${esc(d.error)}</span>` : "ready to review"}</span></a>`).join("")}</div>` : ""}
    <h2>Coverage</h2>
    <p class="small muted">The plan asks for at least three main examples per archetype before the app's suggestions for it can be trusted.${short.length ? ` Short now: ${short.map((c) => esc(nice(c.archetype))).join(", ")}.` : ""}</p>
    <table><tr><th>Archetype</th><th>Main examples</th></tr>${L.coverage.map((c) => `<tr><td>${esc(nice(c.archetype))}</td><td>${c.main}${c.short ? ` <span class="err small">needs ${3 - c.main} more</span>` : ""}</td></tr>`).join("")}</table>
    <h2>Records</h2>
    <table><tr><th>Article</th><th>Archetype</th><th>Beats</th><th>Visuals</th><th>Models</th><th>Status</th><th></th></tr>
      ${L.records.map((r) => `<tr><td><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.publisher)}: ${esc(r.title)}</a>${r.house_example ? ' <span class="pill" style="background:#2b8a3e">ours</span>' : ""}</td><td>${esc(nice(r.archetype))}</td><td>${r.beats}</td><td>${r.visuals}</td><td>${r.variation_model}</td><td>${esc(r.status)}</td><td><button class="sm" data-open="${esc(r.id)}">Review</button></td></tr>`).join("")}</table>
    <h2>Vocabulary</h2>
    <p class="small muted">When an article needs a new archetype, pattern or evidence type, add it here once. Older records are then listed for a re-check against it.</p>
    <div class="row"><select id="vlist">${Object.entries(L.vocab).map(([k, v]) => `<option value="${k}">${esc(v.label)} (${v.values.length})</option>`).join("")}</select>
      <input type="text" id="vval" placeholder="new value, e.g. split-screen" size="24"><input type="text" id="vnote" placeholder="why it's needed" size="34"><button id="vadd">Add</button> <span id="vmsg"></span></div>
    ${L.vocab_log.length ? L.vocab_log.map((c) => {
      const id = `${c.list}:${c.value}`;
      const rs = L.rechecks.filter((r) => r.change_id === id);
      const done = rs.filter((r) => r.done).length;
      return `<details class="panel"><summary><b>${esc(nice(c.value))}</b> added to ${esc(L.vocab[c.list]?.label || c.list)} on ${esc(c.date)} · re-checked ${done} of ${rs.length}</summary>
        <p class="small muted">${esc(c.note)}</p>${rs.map((r) => `<label class="small" style="display:block"><input type="checkbox" data-rc="${esc(id)}" data-rec="${esc(r.record)}" ${r.done ? "checked" : ""}> ${esc(r.record)}</label>`).join("")}</details>`;
    }).join("") : ""}`;
  $$("#addk button").forEach((b) => b.addEventListener("click", () => {
    $$("#addk button").forEach((x) => x.classList.toggle("on", x === b));
    $$("[data-add]").forEach((p) => (p.hidden = p.dataset.add !== b.dataset.k));
  }));
  $("#cgo").addEventListener("click", async () => {
    try {
      const r = await api("/api/library/capture", { url: $("#curl").value.trim(), house_example: $("#house").checked });
      location.hash = `#/library/draft/${r.id}`;
    } catch (e) {
      $("#addmsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  $("#ugo").addEventListener("click", async () => {
    $("#addmsg").innerHTML = `<span class="spinner"></span>`;
    try {
      const imgs = [];
      for (const f of $("#uimgs").files) imgs.push({ name: f.name, data: await fileToBase64(f) });
      const pdf = $("#updf").files[0] ? await fileToBase64($("#updf").files[0]) : undefined;
      const r = await api("/api/library/upload", { title: $("#utitle").value.trim(), url: $("#uurl").value.trim(), text: $("#utext").value, pdf, images: imgs, house_example: $("#house").checked });
      location.hash = `#/library/draft/${r.id}`;
    } catch (e) {
      $("#addmsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  $$("[data-open]").forEach((b) => b.addEventListener("click", async () => {
    const r = await api(`/api/library/records/${b.dataset.open}/open`, {});
    location.hash = `#/library/draft/${r.id}`;
  }));
  $("#vadd").addEventListener("click", async () => {
    try {
      const r = await api("/api/library/vocab", { list: $("#vlist").value, value: $("#vval").value, note: $("#vnote").value });
      toast(`Added ${r.entry.value}; ${r.entry.recheck.length} records to re-check`);
      libraryPage();
    } catch (e) {
      $("#vmsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  $$("[data-rc]").forEach((c) => c.addEventListener("change", () => api("/api/library/recheck", { change: c.dataset.rc, record: c.dataset.rec, done: c.checked })));
  if (L.drafts.some((d) => d.status === "running")) setTimeout(() => location.hash === "#/library" && libraryPage(), 3000);
}

async function draftPage(cid) {
  const D = await api(`/api/library/drafts/${cid}`);
  if (D.status === "running") {
    view().innerHTML = `<h1>Capturing</h1><p><span class="spinner"></span> ${esc(D.url)}</p><p class="small muted">Scrolling the page in half-screen steps and cropping each visual. This page updates by itself.</p>`;
    setTimeout(() => location.hash === `#/library/draft/${cid}` && draftPage(cid), 2500);
    return;
  }
  if (D.status === "failed") {
    view().innerHTML = `<h1>Capture failed</h1><p class="err">${esc(D.error)}</p><p>Go back to the <a href="#/library">library</a> and use "Upload instead" with the text, a PDF or screenshots.</p>`;
    return;
  }
  const R = D.draft;
  const V = D.vocab;
  const opt = (list, cur) => list.map((x) => `<option value="${esc(x)}" ${x === cur ? "selected" : ""}>${esc(nice(x))}</option>`).join("");
  const draw = (problems = D.problems) => {
    view().innerHTML = `
      <div class="head"><div><h1>${D.status === "saved" ? "Saved: " : "Review: "}${esc(R.source.title)}</h1>
        <div class="small muted">${esc(D.method === "edit" ? "Editing a library record" : `Drafted from ${D.method === "upload" ? "an upload" : "a headless-Chrome capture"}`)}. Check every role, type and beat against the screenshots, then save. Fields marked (draft) need writing.</div></div>
        <div class="actions"><button id="dsave" class="primary">Save to the library</button><button id="ddiscard">Discard</button></div></div>
      <div id="probs">${problems.length ? `<div class="sharebar" style="background:#fff3f3;border-color:#f0c5c5"><b>Fix before saving:</b><ul>${problems.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></div>` : ""}</div>
      <div class="panel" style="max-width:1200px">
        <div class="row"><label>Id <input type="text" data-f="id" value="${esc(R.id)}" size="40"></label><label>Status <select data-f="status">${opt(D.defs.status, R.status)}</select></label>
          <label><input type="checkbox" data-f="house_example" ${R.house_example ? "checked" : ""}> our own story</label></div>
        <div class="row"><label>Title <input type="text" data-f="source.title" value="${esc(R.source.title)}" size="50"></label><label>Publisher <input type="text" data-f="source.publisher" value="${esc(R.source.publisher)}" size="20"></label><label>Published <input type="text" data-f="source.published" value="${esc(R.source.published || "")}" size="10" placeholder="YYYY-MM"></label></div>
        <div class="row"><label>Link <input type="url" data-f="source.url" value="${esc(R.source.url)}" size="70"></label></div>
        <div class="row"><label>Archetype <select data-f="archetype.main">${opt(V.archetype.values, R.archetype.main)}</select></label>
          <label>also <select data-f="archetype.secondary"><option value="">none</option>${opt(V.archetype.values, R.archetype.secondary)}</select></label>
          <label>Format <select data-f="format">${opt(V.format.values, R.format)}</select></label>
          <label>Best models <select data-f="variation_model">${opt(["A", "B", "C"], R.variation_model)}</select></label></div>
        <div class="row"><label>Subject tags <input type="text" data-f="subject_tags" value="${esc(R.subject_tags.join(", "))}" size="60"></label></div>
        <div class="row"><label>Reader's question <input type="text" data-f="reader_question" value="${esc(R.reader_question)}" size="90"></label></div>
        <div class="row"><label>Lesson for the tool <input type="text" data-f="lesson" value="${esc(R.lesson)}" size="100"></label></div>
        <div class="row small"><b>Patterns:</b> ${V.pattern.values.map((p) => `<label><input type="checkbox" data-pat="${esc(p)}" ${R.patterns.includes(p) ? "checked" : ""}> ${esc(nice(p))}</label>`).join(" ")}</div>
      </div>
      <h2>Beats and visuals</h2>
      <p class="small muted">One card per beat in reading order, with the visuals placed in it. Move a visual to another beat with its beat menu.</p>
      <div class="strip">${R.beats.map((b) => `<div class="frame" data-beat="${b.n}">
          <div class="fh"><b>Beat ${b.n}</b><button class="sm" data-delbeat="${b.n}" title="Merge into the previous beat">merge up</button></div>
          <div class="row small"><select data-bf="function">${opt(V.beat_function.values, b.function)}</select>
            <select data-bf="evidence" multiple size="3">${opt(V.evidence_type.values, null).replace(/<option value="([^"]+)"/g, (m, v) => (b.evidence.includes(v.replace(/&amp;/g, "&")) ? `<option selected value="${v}"` : m))}</select></div>
          <textarea data-bf="summary" style="min-height:50px;font-size:13px">${esc(b.summary)}</textarea>
          <div class="small muted">Key sentence</div><textarea data-bf="key_sentence" style="min-height:50px;font-size:12px">${esc(b.key_sentence || "")}</textarea>
          ${R.visuals.filter((v) => v.beat === b.n).map((v) => `<div class="vis" data-vid="${esc(v.id)}">
            ${v._img ? `<img src="${esc(v._img)}" style="width:100%;border:1px solid #eee;border-radius:3px" alt="">` : `<div class="nov">no crop</div>`}
            <div class="row small" style="margin:4px 0"><b>${esc(v.id)}</b>
              <select data-vf="role">${opt(D.roles, v.role)}</select>
              <select data-vf="type">${opt(V.visual_type.values, v.type)}</select></div>
            <div class="row small" style="margin:4px 0"><select data-vf="form">${opt(D.defs.form, v.form)}</select>
              <select data-vf="anchor_timing">${opt(D.defs.anchor_timing, v.anchor_timing)}</select>
              <select data-vf="build_size">${opt(D.defs.build_size, v.build_size)}</select>
              beat <select data-vf="beat">${R.beats.map((x) => `<option ${x.n === v.beat ? "selected" : ""}>${x.n}</option>`).join("")}</select>
              <button class="sm" data-delvis="${esc(v.id)}">remove</button></div>
            <input type="text" data-vf="shows" value="${esc(v.shows)}" style="width:100%;font-size:12px">
          </div>`).join("")}
          <button class="sm" data-addvis="${b.n}">+ visual</button>
        </div>`).join("")}</div>
      ${D.shots.length ? `<h2>Capture screenshots</h2><div class="strip">${D.shots.map((s) => `<img src="${esc(s)}" style="height:220px;border:1px solid #ddd" loading="lazy" alt="">`).join("")}</div>` : ""}`;
    wire();
  };
  const collect = () => {
    const get = (f) => $(`[data-f="${f}"]`);
    R.id = get("id").value.trim();
    R.status = get("status").value;
    if (get("house_example").checked) R.house_example = true; else delete R.house_example;
    R.source.title = get("source.title").value.trim();
    R.source.publisher = get("source.publisher").value.trim();
    R.source.url = get("source.url").value.trim();
    const pub = get("source.published").value.trim();
    if (pub) R.source.published = pub; else delete R.source.published;
    R.archetype = { main: get("archetype.main").value };
    if (get("archetype.secondary").value) R.archetype.secondary = get("archetype.secondary").value;
    R.format = get("format").value;
    R.variation_model = get("variation_model").value;
    R.subject_tags = get("subject_tags").value.split(",").map((s) => s.trim()).filter(Boolean);
    R.reader_question = get("reader_question").value.trim();
    R.lesson = get("lesson").value.trim();
    R.patterns = $$("[data-pat]:checked").map((c) => c.dataset.pat);
    $$("[data-beat]").forEach((card) => {
      const b = R.beats.find((x) => x.n === +card.dataset.beat);
      b.function = $('[data-bf="function"]', card).value;
      const ev = [...$('[data-bf="evidence"]', card).selectedOptions].map((o) => o.value);
      b.evidence = ev.length ? ev : ["background"];
      b.summary = $('[data-bf="summary"]', card).value.trim();
      const ks = $('[data-bf="key_sentence"]', card).value.trim();
      if (ks) b.key_sentence = ks; else delete b.key_sentence;
    });
    $$("[data-vid]").forEach((el) => {
      const v = R.visuals.find((x) => x.id === el.dataset.vid);
      for (const f of ["role", "type", "form", "anchor_timing", "build_size", "shows"]) v[f] = $(`[data-vf="${f}"]`, el).value;
      v.beat = +$('[data-vf="beat"]', el).value;
    });
    R.beats.forEach((b) => (b.visual_ids = R.visuals.filter((v) => v.beat === b.n).map((v) => v.id)));
  };
  const wire = () => {
    $("#dsave").addEventListener("click", async () => {
      collect();
      const r = await api(`/api/library/drafts/${cid}/save`, { record: R });
      if (r.saved) {
        toast(`Saved ${r.record}`);
        location.hash = "#/library";
      } else {
        draw(r.problems);
        scrollTo(0, 0);
      }
    });
    $("#ddiscard").addEventListener("click", async () => {
      await api(`/api/library/drafts/${cid}/discard`, {});
      location.hash = "#/library";
    });
    $$("[data-vf=beat]").forEach((s) => s.addEventListener("change", () => (collect(), draw([]))));
    $$("[data-delvis]").forEach((b) => b.addEventListener("click", () => {
      collect();
      R.visuals = R.visuals.filter((v) => v.id !== b.dataset.delvis);
      draw([]);
    }));
    $$("[data-addvis]").forEach((b) => b.addEventListener("click", () => {
      collect();
      const n = Math.max(0, ...R.visuals.map((v) => +v.id.slice(1))) + 1;
      R.visuals.push({ id: `v${n}`, beat: +b.dataset.addvis, role: "scene", type: "photo", form: "static", shows: "", anchor_timing: "at", build_size: "photo" });
      draw([]);
    }));
    $$("[data-delbeat]").forEach((b) => b.addEventListener("click", () => {
      collect();
      const n = +b.dataset.delbeat;
      if (n === 1 || R.beats.length <= 3) return toast("A record needs at least three beats");
      const prev = R.beats.find((x) => x.n === n - 1);
      const cur = R.beats.find((x) => x.n === n);
      prev.summary = `${prev.summary} ${cur.summary}`.trim();
      R.visuals.forEach((v) => v.beat === n && (v.beat = n - 1));
      R.beats = R.beats.filter((x) => x.n !== n);
      const map = Object.fromEntries(R.beats.map((x, i) => [x.n, i + 1]));
      R.visuals.forEach((v) => (v.beat = map[v.beat] || 1));
      R.beats.forEach((x, i) => (x.n = i + 1));
      draw([]);
    }));
  };
  draw();
}

// ---------------------------------------------------------------- feedback (phase 4)
async function feedbackPage() {
  const F = await api("/api/feedback");
  const k = F.by_kind;
  const rate = (o) => {
    const a = o?.accepted || 0, r = o?.rejected || 0;
    return a + r ? `${a} accepted, ${r} rejected (${Math.round((100 * a) / (a + r))}% accepted)` : "none yet";
  };
  view().innerHTML = `
    <h1>Writers' feedback</h1>
    <p class="muted">Every accept and reject is logged with what it was about. The engine reads the current decisions back: kinds of visual that writers keep accepting are suggested a little more often, and kinds they reject a little less. The log is also the data for tuning the rules later.</p>
    ${STATIC ? `<div class="panel"><h3>Send your feedback to the library</h3>
      <p class="small">Your accepts and rejects are kept in this browser only. To help the suggestions improve for every writer, download them and send the file to the library editor (or attach it in the project). They are folded into the library, and the site learns from them on its next update.${F.shared ? ` It already learns from ${F.shared} decisions other writers sent in.` : ""}</p>
      <p><a class="btn primary" href="/api/feedback/export.jsonl">Download my feedback (${F.events} decision${F.events === 1 ? "" : "s"})</a></p></div>` : ""}
    <p>${STATIC ? "" : `<a class="btn" href="/api/feedback/export.jsonl">Download the log (JSONL)</a>`} <span class="small muted">${F.events} events from ${F.storyboards} storyboard${F.storyboards === 1 ? "" : "s"}</span></p>
    <table><tr><th>Suggestion</th><th>Decisions</th></tr>
      <tr><td>Visuals</td><td>${rate(k.visual)}</td></tr><tr><td>Text changes</td><td>${rate(k.text)}</td></tr>
      <tr><td>Moves (B)</td><td>${rate(k.move)}</td></tr><tr><td>Drafted bridges</td><td>${rate(k.bridge)}</td></tr><tr><td>Cut to caption (C)</td><td>${rate(k.caption)}</td></tr>
      <tr><td>Storyboard chosen as the plan</td><td>${Object.entries(F.chosen_variation).map(([v, n]) => `${esc(v)}: ${n}`).join(", ") || "none yet"}</td></tr></table>
    <h2>By kind of visual</h2>
    ${F.by_suggestion.length ? `<table><tr><th>Role · type</th><th>Accepted</th><th>Rejected</th></tr>${F.by_suggestion.map((r) => `<tr><td>${esc(r.suggestion)}</td><td>${r.accepted}</td><td>${r.rejected}</td></tr>`).join("")}</table>` : `<p class="small muted">No decisions on visuals yet.</p>`}
    ${Object.keys(F.reject_reasons).length ? `<h2>Why visuals were rejected</h2><table>${Object.entries(F.reject_reasons).map(([r, n]) => `<tr><td>${esc(r)}</td><td>${n}</td></tr>`).join("")}</table>` : ""}
    <h2>What the engine has learned</h2>
    ${F.learned.length ? `<table><tr><th>When it suggests</th><th>Type</th><th>Net accepts</th></tr>${F.learned.map((l) => `<tr><td>${esc(l.when)}</td><td>${esc(nice(l.type))}</td><td>${l.net > 0 ? "+" : ""}${l.net}</td></tr>`).join("")}</table>` : `<p class="small muted">Nothing yet.</p>`}`;
}
