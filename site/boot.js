// Boots the writer's app on GitHub Pages: loads Python (Pyodide), the engine,
// the web app's Python code and the library from engine.json, keeps the
// app's SQLite data in IndexedDB, then hands control to the normal app.js.
(async () => {
  const bar = document.getElementById("bootbar");
  const msg = document.getElementById("bootmsg");
  const step = (pct, text) => { bar.style.width = pct + "%"; if (text) msg.textContent = text; };
  try {
    const [py, bundle] = await Promise.all([window.SB_CLAUDE ? window.SB_CLAUDE.python() : loadPyodide(), fetch("engine.json").then((r) => r.json())]);
    step(55, "Loading the database…");
    if (!window.SB_CLAUDE) await py.loadPackage("sqlite3");
    step(70, "Loading the reference library…");
    for (const [path, text] of Object.entries(bundle.files)) {
      const full = "/repo/" + path;
      py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
      py.FS.writeFile(full, text);
    }
    // Media files are served by Pages; the app only checks that they exist.
    for (const rel of bundle.media) {
      const full = "/media/" + rel;
      py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
      py.FS.writeFile(full, "");
    }
    py.FS.mkdirTree("/data");
    let keeps = true;
    try {
      py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
      await new Promise((ok, no) => py.FS.syncfs(true, (e) => (e ? no(e) : ok())));
    } catch (e) {
      // Inside Claude the browser may block storage: work without it, and say so.
      if (!window.SB_CLAUDE) throw e;
      keeps = false;
      try { py.FS.unmount("/data"); } catch (_) {}
    }
    step(85, "Starting the app…");
    py.runPython(`
import sys, json
sys.path.insert(0, "/repo")
from webapp.server import App, call
APP = App("/data", media_dir="/media", lib_root="/repo")
APP.media_url = "media/"
def sb_call(method, url, body_json):
    r = call(APP, method, url, json.loads(body_json) if body_json else None)
    return json.dumps({"code": r.code, "text": r.text(), "ctype": r.ctype, "headers": r.headers})
`);
    const fn = py.globals.get("sb_call");
    let saving = Promise.resolve();
    window.SB = {
      claude: window.SB_CLAUDE,
      async call(path, body) {
        const post = body !== undefined;
        const out = JSON.parse(fn(post ? "POST" : "GET", path, post ? JSON.stringify(body) : ""));
        if (post && keeps) saving = saving.then(() => new Promise((ok) => py.FS.syncfs(false, () => ok())));
        try { out.json = JSON.parse(out.text); } catch (_) { out.json = {}; }
        return out;
      },
    };
    step(100);
    await new Promise((ok, no) => {
      const s = document.createElement("script");
      s.src = "develop.js";
      s.onload = ok;
      s.onerror = () => no(new Error("develop.js did not load"));
      document.body.appendChild(s);
    });
    const s = document.createElement("script");
    s.src = "app.js";
    s.onload = async () => {
      await route();
      if (!keeps) toast("This browser blocks storage here, so storyboards last only until you close the page. Export any you want to keep.");
    };
    document.body.appendChild(s);
  } catch (e) {
    msg.innerHTML = `<span class="err">The app failed to load: ${String(e.message || e)}</span>`;
    console.error(e);
  }
})();
