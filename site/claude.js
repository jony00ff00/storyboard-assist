// For the builds that open inside Claude as private pages (scripts/build_site.py --claude
// and --claude-visual). The app asks Claude through the page's `sample` capability: the reader's own
// Claude account answers, so there is no API key. Files are saved through `downloads`.
// boot.js hands SB_CLAUDE to app.js as SB.claude; the single-visual app uses it directly.
(() => {
  try {
    localStorage.getItem("sb.settings");
  } catch (_) {
    // Browser storage is blocked here: keep settings for this visit only.
    const m = new Map();
    Object.defineProperty(window, "localStorage", { value: { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, String(v)), removeItem: (k) => void m.delete(k) } });
  }
  const use = async (name) => (window.claude ? window.claude.use(name) : null);
  const WHY = {
    not_granted: "permission to use Claude was not given",
    sampling_disabled: "Claude is not available for this account",
    rate_limited: "your Claude usage limit was reached, try again later",
    session_expired: "sign in to Claude again",
    refused: "Claude declined this article",
    prompt_too_large: "the article is too long",
    invalid_json: "the answer could not be read, try again",
  };

  // Python reads its standard library from one zip file, and the page can't
  // hold archives: pack the plain files (name -> text) into an uncompressed zip here.
  const CRC = Array.from({ length: 256 }, (_, n) => {
    for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
    return n >>> 0;
  });
  function zip(files) {
    const enc = new TextEncoder(), parts = [], index = [];
    let at = 0, indexSize = 0;
    const record = (sig, nums) => {
      // nums: [value, bytes] pairs, little-endian, after the signature
      const b = new DataView(new ArrayBuffer(4 + nums.reduce((n, x) => n + x[1], 0)));
      b.setUint32(0, sig, true);
      let o = 4;
      for (const [v, n] of nums) { n === 4 ? b.setUint32(o, v, true) : b.setUint16(o, v, true); o += n; }
      return new Uint8Array(b.buffer);
    };
    for (const [name, text] of Object.entries(files)) {
      const n = enc.encode(name), d = enc.encode(text);
      let c = 0xffffffff;
      for (let i = 0; i < d.length; i++) c = CRC[(c ^ d[i]) & 255] ^ (c >>> 8);
      c = ~c >>> 0;
      // version, flags (UTF-8 names), stored, time, date (1980-01-01), crc, sizes, name length, extra length
      const same = [[20, 2], [0x800, 2], [0, 2], [0, 2], [33, 2], [c, 4], [d.length, 4], [d.length, 4], [n.length, 2], [0, 2]];
      const head = record(0x04034b50, same);
      index.push(record(0x02014b50, [[20, 2], ...same, [0, 2], [0, 2], [0, 2], [0, 4], [at, 4]]), n);
      indexSize += 46 + n.length;
      parts.push(head, n, d);
      at += head.length + n.length + d.length;
    }
    const count = index.length / 2;
    return new Blob([...parts, ...index, record(0x06054b50, [[0, 2], [0, 2], [count, 2], [count, 2], [indexSize, 4], [at, 4], [0, 2]])]);
  }

  window.SB_CLAUDE = {
    async python() {
      const files = await fetch("pyodide/python-files.json").then((r) => r.json());
      const binaries = await Promise.all(Object.entries(files.binaries).map(async ([path, name]) => [path, new Uint8Array(await (await fetch(`pyodide/${name}`)).arrayBuffer())]));
      const stdLibURL = URL.createObjectURL(zip(files.stdlib));
      const py = await loadPyodide({ stdLibURL });
      URL.revokeObjectURL(stdLibURL);
      for (const [path, data] of [...Object.entries(files.packages), ...binaries]) {
        const full = "/lib/python3.12/site-packages/" + path;
        py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
        py.FS.writeFile(full, data);
      }
      return py;
    },
    // spec is what storyboard/hints.py makes for the API call: system, user, schema.
    async ask(spec) {
      const sample = await use("sample");
      if (!sample) throw new Error("Claude is not available in this view");
      const prompt = `${spec.system}\n\nReply with only one JSON object that fits this JSON schema:\n${JSON.stringify(spec.schema)}\n\n${spec.user}`;
      try {
        return await sample.json(prompt, { modelTier: "complex" });
      } catch (e) {
        throw new Error(WHY[e.code] || "Claude did not answer, try again");
      }
    },
    // request is what single_visual/draft.py makes for the Messages API. Its rules
    // and any answer format go in a first turn, because a page has no system prompt.
    async chat(request, { onText, signal }) {
      const sample = await use("sample");
      if (!sample) throw new Error("Claude is not available in this view.");
      const { format } = request.output_config;
      const rules = request.system.map((s) => s.text).join("\n\n") + (format ? `\n\nReply with only one JSON object that fits this JSON schema:\n${JSON.stringify(format.schema)}` : "");
      let answer;
      try {
        answer = await sample([{ role: "user", content: rules }, ...request.messages], { modelTier: "complex", signal, onText: ({ text }) => onText(text) });
      } catch (e) {
        if (e.code === "cancelled") throw new Error("Stopped.");
        const why = WHY[e.code] || "Claude did not answer, try again";
        throw new Error(why[0].toUpperCase() + why.slice(1) + ".");
      }
      if (answer.truncated) throw new Error("Claude’s answer was cut off. Try again, or pick a shorter passage.");
      if (!format) return answer.text;
      const json = answer.text.slice(answer.text.indexOf("{"), answer.text.lastIndexOf("}") + 1);
      try { JSON.parse(json); } catch { throw new Error("Claude’s answer could not be read. Try again."); }
      return json;
    },
    async save(filename, data) {
      const downloads = await use("downloads");
      if (!downloads) throw new Error("downloads are not available in this view");
      await downloads.save({ filename, data });
    },
  };
})();
