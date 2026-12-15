/* Storyboard assist web app. No framework: hash routes, fetch, template strings. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const view = () => $("#view");

async function api(path, body) {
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
  toast._t = setTimeout(() => t.classList.remove("show"), 2200);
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
const VAR_NAMES = { A: "A: keep the text", B: "B: re-order", C: "C: rebuild around one visual" };

// ---------------------------------------------------------------- router
const routes = [
  [/^#\/?$/, home],
  [/^#\/new$/, newStoryboard],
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
window.addEventListener("DOMContentLoaded", route);

async function refreshQueueCount() {
  try {
    const q = await api("/api/queue");
    const el = $("#qcount");
    el.hidden = !q.entries.length;
    el.textContent = q.entries.length;
  } catch (_) {}
}

// ---------------------------------------------------------------- home
async function home() {
  const list = await api("/api/storyboards");
  view().innerHTML = `
    <h1>Storyboards</h1>
    <p class="muted">Upload an article and get three storyboards: A keeps the text as written, B re-orders it, C rebuilds it around one central visual.</p>
    <p><a class="btn primary" href="#/new">New storyboard</a></p>
    <div class="list">${
      list.length
        ? list.map((s) => `<a class="item" href="#/sb/${s.id}"><b>${esc(s.title)}</b><br><span class="small muted">${new Date(s.created * 1000).toLocaleString()} · from ${esc(s.source)}</span></a>`).join("")
        : `<p class="muted">No storyboards yet.</p>`
    }</div>`;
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
        <button data-k="url">From a link</button>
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
      <h3>2. Check the paragraphs and lock any that must stay put</h3>
      <p class="small muted">Click a paragraph to lock it. Variations B and C never move locked text. Every frame points back to these numbers.</p>
      <div class="paras" id="paras"></div>
      <h3>3. What you already have (optional)</h3>
      <p class="small muted">Photos, video, audio, data or maps on hand. Frames that can use them say so; the rest are marked as needing new material. Nothing here limits the storyboards.</p>
      <div id="assets"></div>
      <div class="row">
        <select id="akind"><option value="asset">Photo, video or audio</option><option value="data">Data or map</option></select>
        <input type="text" id="adesc" size="50" placeholder="e.g. portrait of Aminah at the jetty">
        <button id="aadd">Add</button>
      </div>
      <div class="row"><label>Platform priority <select id="platform"><option value="">No preference</option><option>mobile</option><option>desktop</option><option>print</option></select></label></div>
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
      $("#step2").scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      $("#parsemsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
  $("#make").addEventListener("click", async () => {
    $("#make").disabled = true;
    $("#makemsg").innerHTML = `<span class="spinner"></span> Building storyboards…`;
    try {
      // The text the writer checked is what gets storyboarded.
      const body = {
        kind: "text",
        text: st.parsed.text,
        title: $("#title").value.trim() || st.parsed.title || undefined,
        standfirst: $("#standfirst").value.trim() || undefined,
        locks: [...st.locks],
        assets: st.assets,
        platform: $("#platform").value || undefined,
        source_kind: st.body.kind,
        url: st.body.url,
        name: st.body.name,
      };
      const r = await api("/api/storyboards", body);
      location.hash = `#/sb/${r.id}`;
    } catch (e) {
      $("#make").disabled = false;
      $("#makemsg").innerHTML = `<span class="err">${esc(e.message)}</span>`;
    }
  });
}

// ---------------------------------------------------------------- storyboard
const visKey = (v, f, vis) => `${v}:v:${vis.id}@${f.beat}`;
const textKey = (v, f) => `${v}:t:${f.beat}`;

async function storyboard(id, opts = {}) {
  const p = opts.share ? await api(`/api/share/${opts.share}`) : await api(`/api/storyboards/${id}`);
  const ro = !!opts.share;
  const R = p.result;
  const dec = p.decisions;
  let cur = opts.variation || dec.choice?.note || "A";
  const base = opts.share ? `#/s/${opts.share}` : `#/sb/${p.id}`;

  const a = R.article;
  const arch = R.archetype;
  const tag = (role) => `<span class="tag" style="background:${p.role_colours[role] || "#777"}" title="${esc(ROLE_HELP[role] || "")}">${esc(role)}</span>`;
  const paras = Object.fromEntries(a.paragraphs.map((x) => [x.n, x]));

  const exPicked = {}; // keeps each open example open when the page redraws

  function counts() {
    let acc = 0, rej = 0, open = 0;
    for (const k of ["A", "B", "C"]) {
      for (const f of R.variations[k].frames) {
        for (const vis of f.visuals) {
          const s = dec[visKey(k, f, vis)]?.state;
          s === "accepted" ? acc++ : s === "rejected" ? rej++ : open++;
        }
      }
    }
    return { acc, rej, open };
  }

  function frameHTML(k, f) {
    const pr = `¶${f.paragraphs[0]}${f.paragraphs.length > 1 ? "–" + f.paragraphs[f.paragraphs.length - 1] : ""}`;
    const first = paras[f.paragraphs[0]]?.text || "";
    const rest = f.paragraphs.slice(1).map((n) => paras[n]?.text || "").join(" ");
    const vis = f.visuals.length
      ? f.visuals
          .map((v) => {
            const key = visKey(k, f, v);
            const st = dec[key]?.state || "";
            const sk = p.sketches[`${v.id}@${f.beat}`] || "";
            const refs = examplesHTML(v.references || [], key);
            const nd = v.needs || {};
            return `<div class="vis ${st}">
              <div>${tag(v.role)}<b>${esc(v.type.replace(/-/g, " "))}</b> <span class="small muted">${esc(v.form)}${v.steps > 1 ? `, step ${v.step} of ${v.steps}` : ""}${v.central ? " · central visual" : ""}${v.continues ? " · continues" : ""}</span></div>
              <div class="sk">${sk}${ro ? "" : `<button class="fb" data-fb="${esc(v.id)}" data-vtype="${esc(v.type)}">style feedback</button>`}</div>
              <div class="small">${esc(v.shows)}</div>
              <div class="small"><b>Supports:</b> ${esc((v.claim || "").slice(0, 180))}</div>
              <div class="small"><b>Needs (${esc(nd.kind)}):</b> ${esc(nd.detail)}${nd.on_hand ? ` <b>On hand:</b> ${esc(nd.on_hand)}` : ""}</div>
              ${v.layout_note ? `<div class="small"><b>Layout:</b> ${esc(v.layout_note)}</div>` : ""}
              ${refs}
              ${ro ? (st ? `<div class="small"><b>${st}</b></div>` : "") : `<div class="dec"><button class="acc ${st === "accepted" ? "on" : ""}" data-key="${esc(key)}" data-s="accepted">Accept</button><button class="rej ${st === "rejected" ? "on" : ""}" data-key="${esc(key)}" data-s="rejected">Reject</button></div>`}
            </div>`;
          })
          .join("")
      : `<div class="nov">text only</div>`;
    const tk = textKey(k, f);
    const ts = dec[tk]?.state || "";
    return `<div class="frame" data-frame="${f.frame}">
      <div class="fh"><b>Frame ${f.frame}</b><span class="small muted">${pr} <span class="fn">${esc(f.function)}</span></span></div>
      ${f.heading ? `<div class="small"><b>${esc(f.heading)}</b></div>` : ""}
      ${vis}
      <div class="excerpt" title="Click to show the whole beat">${esc(first)}${rest ? " " + esc(rest) : ""}</div>
      <div class="guide ${ts}"><b>Text:</b> ${esc(f.text_guidance)}</div>
      ${ro ? "" : `<div class="dec"><button class="acc ${ts === "accepted" ? "on" : ""}" data-key="${esc(tk)}" data-s="accepted">Accept text change</button><button class="rej ${ts === "rejected" ? "on" : ""}" data-key="${esc(tk)}" data-s="rejected">Reject</button></div>`}
    </div>`;
  }

  function diffHTML(k) {
    const d = R.variations[k].diff;
    if (!d || (!d.moved.length && !d.bridges.length && !d.cut_to_caption.length)) return k === "A" ? `<p class="small muted">A moves no text.</p>` : `<p class="small muted">No text moves in ${k}.</p>`;
    const row = (key, what, detail) => {
      const s = dec[key]?.state || "";
      return `<tr class="${s}"><td>${what}</td><td>${detail}</td><td>${ro ? esc(s) : `<span class="dec"><button class="acc ${s === "accepted" ? "on" : ""}" data-key="${key}" data-s="accepted">Accept</button><button class="rej ${s === "rejected" ? "on" : ""}" data-key="${key}" data-s="rejected">Reject</button></span>`}</td></tr>`;
    };
    return `<table><tr><th>Change</th><th>Detail</th><th></th></tr>
      ${d.moved.map((m, i) => row(`${k}:m:${i}`, `Move ¶${m.paragraphs[0]}–${m.paragraphs[m.paragraphs.length - 1]}`, `frame ${m.from_frame} → ${m.to_frame}: ${esc(m.why)}`)).join("")}
      ${d.bridges.map((b, i) => row(`${k}:b:${i}`, `Bridge after ¶${b.between_paragraphs[0]}`, `${esc(b.draft)} <span class="small muted">(${esc(b.status)})</span>`)).join("")}
      ${d.cut_to_caption.map((c, i) => row(`${k}:c:${i}`, `Cut ¶${c.paragraphs[0]}–${c.paragraphs[c.paragraphs.length - 1]} to a caption`, esc(c.caption_from))).join("")}
    </table>`;
  }

  function varBlock(k) {
    const v = R.variations[k];
    const probs = [...v.check.repairs.map((r) => `${r.fix} (¶${r.paragraph})`), ...v.check.problems.map((x) => x.note)];
    return `<div class="varblock" data-var="${k}">
      <h2 class="printonly">${esc(VAR_NAMES[k])}</h2>
      <p class="reason">${esc(v.reason)}</p>
      <div class="strip">${v.frames.map((f) => frameHTML(k, f)).join("")}</div>
      <h3>Text-order diff</h3>${diffHTML(k)}
      ${probs.length ? `<p class="small muted">Rule check: ${esc(probs.join("; "))}</p>` : `<p class="small muted">Rule check passed: ${k === "A" ? "no text moved, " : ""}locked text stayed, every paragraph appears once, every numeric claim has a visual or a reason.</p>`}
    </div>`;
  }

  function draw() {
    const c = counts();
    const chosen = dec.choice?.note;
    const tn = R.tokens_needed?.missing || [];
    view().innerHTML = `
      ${ro ? `<div class="sharebar">Shared storyboard (read only).</div>` : ""}
      <div class="head">
        <div>
          <h1>${esc(a.title || "Untitled article")}</h1>
          ${a.standfirst ? `<p>${esc(a.standfirst)}</p>` : ""}
          <div class="small muted">${a.words} words · ${a.paragraphs.length} paragraphs · ${R.beats.length} beats · archetype <b>${esc(arch.main.replace(/-/g, " "))}</b>${arch.secondary ? ` (also ${esc(arch.secondary.replace(/-/g, " "))})` : ""}, confidence ${arch.confidence}</div>
          <div class="small muted">Signals: ${esc(arch.signals.join("; "))}${a.locked_paragraphs?.length ? ` · locked: ¶${a.locked_paragraphs.join(", ¶")}` : ""}</div>
        </div>
        <div class="actions noprint">
          ${ro ? "" : `<button id="share">Share link</button>`}
          <a class="btn" href="${ro ? "#" : `/api/storyboards/${p.id}/export.json`}" ${ro ? "hidden" : ""}>JSON</a>
          <a class="btn" href="${ro ? "#" : `/api/storyboards/${p.id}/export.html`}" ${ro ? "hidden" : ""}>HTML</a>
          <button id="pdf">PDF</button>
          ${ro ? "" : `<button id="del">Delete</button>`}
        </div>
      </div>
      <div id="sharebox"></div>
      <div class="summary noprint"><span>Visuals: ${c.acc} accepted, ${c.rej} rejected, ${c.open} open</span>${chosen ? `<span>Chosen storyboard: <b>${esc(chosen)}</b></span>` : ""}${tn.length && !ro ? `<span><a href="#/queue">${tn.length} style tokens</a> still need a decision; sketches use neutral defaults.</span>` : ""}</div>
      <div class="vartabs noprint">${["A", "B", "C"].map((k) => `<button data-v="${k}" class="${k === cur ? "on" : ""}">${esc(VAR_NAMES[k])}${chosen === k ? `<span class="chosen">chosen</span>` : ""}</button>`).join("")}
        ${ro ? "" : `<button id="choose" class="primary">Use ${cur} as the plan</button>`}</div>
      <div id="vars">${opts.print ? ["A", "B", "C"].map(varBlock).join("") : varBlock(cur)}</div>
      <h2>Audit (shared by all three)</h2>
      ${R.audit.length ? `<table><tr><th>Issue</th><th>Note</th></tr>${R.audit.map((x) => `<tr><td>${esc(x.tag)}</td><td>${esc(x.note)}</td></tr>`).join("")}</table>` : `<p class="small muted">No issues.</p>`}
      <h2>Closest reference articles</h2>
      <table><tr><th>Article</th><th>Models</th><th>Lesson</th></tr>${R.references.map((r) => `<tr><td><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.publisher)}: ${esc(r.title)}</a></td><td>${esc(r.models_variation)}</td><td>${esc(r.lesson)}</td></tr>`).join("")}</table>`;
    if (opts.print) {
      $$(".printonly").forEach((h) => (h.hidden = false));
      $$(".expanel").forEach((p) => (p.hidden = false));
    } else $$(".printonly").forEach((h) => (h.hidden = true));
    wire();
  }

  function wire() {
    $$(".vartabs [data-v]").forEach((b) =>
      b.addEventListener("click", () => {
        cur = b.dataset.v;
        history.replaceState(null, "", `${base}/${cur}`);
        draw();
      })
    );
    $$("#view .dec button").forEach((b) =>
      b.addEventListener("click", async () => {
        const key = b.dataset.key;
        const state = dec[key]?.state === b.dataset.s ? "open" : b.dataset.s;
        const r = await api(`/api/storyboards/${p.id}/decisions`, { key, state });
        Object.keys(dec).forEach((k) => delete dec[k]);
        Object.assign(dec, r.decisions);
        const x = scrollX, y = scrollY, strip = $(".strip")?.scrollLeft;
        draw();
        scrollTo(x, y);
        if ($(".strip") && strip) $(".strip").scrollLeft = strip;
      })
    );
    $$(".excerpt").forEach((e) => e.addEventListener("click", () => e.classList.toggle("open")));
    $$(".exsel").forEach((sel) => {
      const box = sel.closest(".examples");
      const pick = exPicked[box.dataset.for];
      if (pick !== undefined) sel.value = pick;
      const show = () => {
        exPicked[box.dataset.for] = sel.value;
        $$(".expanel", box).forEach((p) => (p.hidden = p.dataset.ex !== sel.value));
      };
      sel.addEventListener("change", show);
      show();
    });
    $("#choose")?.addEventListener("click", async () => {
      const r = await api(`/api/storyboards/${p.id}/decisions`, { key: "choice", state: "accepted", note: cur });
      Object.assign(dec, r.decisions);
      toast(`${cur} is now the plan for this article.`);
      draw();
    });
    $("#share")?.addEventListener("click", async () => {
      const r = await api(`/api/storyboards/${p.id}/share`, {});
      const url = `${location.origin}/#/s/${r.token}`;
      $("#sharebox").innerHTML = `<div class="sharebar">Anyone who can reach this app can open the read-only storyboard at <a href="${esc(url)}">${esc(url)}</a> <button class="sm" id="copy">Copy</button></div>`;
      $("#copy").addEventListener("click", () => navigator.clipboard?.writeText(url).then(() => toast("Link copied")));
    });
    $("#pdf")?.addEventListener("click", () => {
      if (opts.print) return window.print();
      const w = opts.share ? `#/s/${opts.share}` : `#/sb/${p.id}/print`;
      if (opts.share) {
        opts.print = true;
        draw();
        setTimeout(() => window.print(), 300);
      } else location.hash = w;
    });
    $("#del")?.addEventListener("click", async () => {
      if (!confirm("Delete this storyboard?")) return;
      await api(`/api/storyboards/${p.id}/delete`, {});
      location.hash = "#/";
    });
    $$(".fb").forEach((b) => b.addEventListener("click", () => feedbackDialog(p.id, b.dataset.fb, b.dataset.vtype)));
  }

  draw();
  if (opts.print) setTimeout(() => window.print(), 400);
}

// Reference examples for one suggested visual: a dropdown, and the chosen
// example's clip or screenshot with what it shows and why it was picked.
function examplesHTML(refs, key) {
  if (!refs.length) return `<div class="small muted">No close example in the library yet.</div>`;
  const opts = refs.map((r, i) => `<option value="${i}">${i + 1}. ${esc(r.publisher)}: ${esc(r.type.replace(/-/g, " "))}</option>`).join("");
  const panels = refs
    .map((r, i) => {
      const media = r.media
        ? r.media.kind === "clip"
          ? `<video src="${esc(r.media.url)}" muted loop playsinline controls preload="metadata"></video>`
          : `<a href="${esc(r.media.url)}" target="_blank" rel="noopener"><img loading="lazy" src="${esc(r.media.url)}" alt="${esc(r.shows)}"></a>`
        : `<div class="nomedia">No screenshot or clip for this one yet</div>`;
      return `<div class="expanel" data-ex="${i}" hidden>
        ${media}
        <div><a href="${esc(r.url)}" target="_blank" rel="noopener"><b>${esc(r.publisher)}</b>: ${esc(r.title)}</a></div>
        <div><span class="tag" style="background:#777">${esc(r.role)}</span>${esc(r.type.replace(/-/g, " "))}: ${esc(r.shows)}</div>
        ${r.why?.length ? `<div><b>Why this one:</b> ${esc(r.why.join(", "))}</div>` : ""}
        ${r.lesson ? `<div><b>Lesson:</b> ${esc(r.lesson)}</div>` : ""}
        ${r.media?.note ? `<div class="muted">${esc(r.media.note)}</div>` : ""}
      </div>`;
    })
    .join("");
  return `<div class="examples" data-for="${esc(key)}">
    <select class="exsel" aria-label="Examples from the reference library"><option value="">Examples from the library (${refs.length}) ▾</option>${opts}</select>
    ${panels}
  </div>`;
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
