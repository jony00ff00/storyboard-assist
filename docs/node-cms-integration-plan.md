# Storyboard assist + Node CMS: integration plan

Branch: `claude/project-thread-8j2qld` (storyboard-assist). Status: revised 20 Dec 2026 after PR 5 (new version C, version B fix) merged; phases run one an hour apart.

"Node CMS" here is [`jony00ff00/CMS-test`](https://github.com/jony00ff00/CMS-test) (package name `node-cms`, last
pushed 9 Dec 2026, live at https://jony00ff00.github.io/CMS-test/). `CMS-test-23Nov26` is an older copy of the same
app and is left alone.

## The idea in one paragraph

Storyboard assist decides **what** visuals an article needs and **where** they go. Node CMS decides **how** a page is
built: its templates, styles and code. Today each app keeps its own settings in its own way, and the storyboard ends
as a JSON/HTML/PDF export that nobody builds from. The integrated version keeps the newsroom's configuration as files
in git that both apps read (a **kit**), and turns a storyboard into a **Node CMS project**, so the accepted plan
becomes a working page that keeps up with the writer's later edits.

## Where configuration lives today

| What | Where now | Problem |
| --- | --- | --- |
| Kinds of visual on/off, paragraph lock | Settings panel, browser `localStorage` (`sb.settings`, `webapp/static/app.js:113`) | Per browser. A desk can't set a default for its writers. |
| House style | `tokens/design-tokens.json`, edited on the Style page, exported and committed by hand | Only the storyboard's sketches use it. Pages built later don't. |
| Vocabulary (roles, visual types, patterns) | Enums in `schema/reference-record.schema.json` + `library/vocabulary-log.json` | Fine as is. |
| Engine tuning | Constants in code: `MAX_VISUALS`, `MIN_IMPACT`, `BUDGET_WEIGHT`, `SPREAD_WEIGHT`, `SUMMARY_BONUS`, `CALLBACK_BONUS` (C's details), `SPINE_PRIOR`, `MAP_TYPES`, `MOTION_FORMS` in `storyboard/plan.py`; `OPTION_MARGIN`, `MAX_OPTIONS` in `storyboard/visuals.py` | Changing "at most 5 visuals" needs a code change and a redeploy. |
| How each visual looks | Hard-coded SVG drawers in `storyboard/sketch.py` and `pictograms.py` | A sketch only. Nothing a designer can build from. |
| Output | JSON, standalone HTML strip, print-to-PDF | Ends the workflow. No link to the page that gets built. |

## What Node CMS already gives us

- A **project file** in git-friendly JSON (`format: node-cms-project`, `version: 1`): the node graph, the files it
  uses (embedded, text or base64) and a **snippet library** (`src/store/project.ts`).
- **Versioned snippets**: Handlebars template + parameters + CSS + JS, with `id@version` refs and outdated/missing
  checks (`src/engine/library.ts`). This is the natural home for "how a bar chart frame / map frame / scrolly step
  looks in our house style".
- **Document Source** reads .docx, .html, .pptx, .json, the same inputs writers already give storyboard assist.
- **Selector** (heading, text pattern, CSS, hand-picked text) and **anchors that follow the text** when the
  document changes; **Insert** with `items` (one placement per selector); **Fill template** (repeat rows, used by the
  scrolly example); **Output variants**; **problems** that block download until fixed.
- **Update from new version** and a **Simple view** (Documents / Additions / Pages) for non-technical editors.
- Runs in the browser and deploys to GitHub Pages, like storyboard assist.

## The plan: three pieces

### 1. A shared kit (configuration as files in git)

A `kit/` folder in storyboard-assist, published with the Pages site at
`https://jony00ff00.github.io/storyboard-assist/kit/`, so Node CMS can load it by URL:

| File | Holds | Read by |
| --- | --- | --- |
| `kit/engine.json` | The tuning constants above, with today's values as defaults, plus a schema | `storyboard/plan.py`, `visuals.py` |
| `kit/visual-kinds.json` | Each kind of visual: label, group, on by default or not, its sketch, and the CMS snippet (`id@version`) that builds it | Settings panel (desk defaults; a writer's own changes still sit on top in the browser), engine, exporter |
| `kit/snippets.json` | A Node CMS snippet library: a figure placeholder per role, caption and source line, chart frame, map frame, photo/video frame, and for version C a summary figure with numbered markers, a detail figure tied to a marker, and a signpost line. Same format as `library` in a project file | Exporter; Node CMS ("Load kit") |
| `tokens/design-tokens.json` (stays) | House style. The build also writes `kit/tokens.css` (CSS custom properties, `--sb-…`) | Storyboard sketches; kit snippets' CSS |

Changing a default is a pull request to `main`; both apps pick it up on the next Pages build. That is the "better
configuration": one reviewed place, history in git, no code change for a tuning value.

### 2. Storyboard → Node CMS project (the main feature)

A new export, **"Open in Node CMS"** (plus `python3 -m storyboard … --cms out.node-cms.json` on the command line),
writes a project file for the version the writer chose:

- **Files**: the writer's original document (the .docx itself when uploaded, else the text as .html).
- **Document Source** node for it.
- **Version A** (text as written, visuals added): one **Insert** node with one item per accepted visual. The item's
  selector is a text pattern for the paragraph it follows (with `expect: {min: 1, max: 1}`, so a paragraph the writer
  later rewrites shows as a problem instead of silently moving); its content is the kit snippet for that kind of
  visual, filled with what the storyboard knows: role, type, what it shows, the claim, the data or material needed,
  the sketch as a placeholder image and the "done well in" references as notes for the designer.
- **Version C** (leads with one summary visual; since PR 4/5 it keeps the writer's words and order): the same
  **Insert** node shape as A. One item puts the summary figure (numbered markers, drafted one-line summary) after the
  opening; for each marked section, one item puts the drafted signpost at the start of the section and one puts the
  detail figure for its marker. Faces, voices and reader controls stay their own figures, as in A. No moves, so C
  ships with A.
- **Version B** (text moved, drafted bridges): Insert "content from another node" at the new place, then Insert with
  nothing connected to remove the old one, plus text items for the bridge sentences. B goes last because moves are
  the fiddliest part.
- **Output**: one page per version offered, as Output variants, so a desk can compare A and C side by side. Download
  is not blocked by default; "needs material" placeholders are listed as problems.
- **Library**: the kit snippets, so the project opens the same anywhere.

Then the usual Node CMS flow takes over: the designer swaps placeholders for real graphics, the writer keeps editing
in Word, and **Update from new version** or a re-chosen file keeps the page current.

### 3. Back from Node CMS (phase 5, done)

- Node CMS has **Load snippets…** (CMS-test PR 2): an address, by default this repo's `kit/snippets.json` on Pages, or a
  file. New snippets and newer versions are added; saved versions never change. So a kit change reaches the CMS on the
  next load, and Snippet nodes offer the update.
- **Read back from Node CMS…** in the storyboard (`storyboard/cms_feedback.py`, route `cms-built`): open the project as
  saved in the CMS. Each placement carries its storyboard key (Snippet parameter `suggestion`; B's moves in their node
  ids, `b-move0-pick` for `B:m:0`), so the app can tell what was built (accepted), taken out (rejected, "Taken out in
  Node CMS") or built as another of the visual's options (that option chosen). These are logged like a writer's
  decisions, with `"source": "node-cms"`, so they feed the library's learning.
- Not done: drawing figures with their kit snippet in the storyboard preview. The sketches say more about the visual
  than the kit's placeholder frames do, so this was left out.

## Phases

Each phase ends in something to try. Python stays standard-library only, so the Pyodide site keeps working.

| Phase | Work | Done when |
| --- | --- | --- |
| 0 | Branch and this plan | This file is on the branch |
| 1. Kit extraction (done) | `kit/engine.json` + schema + loader; `kit/visual-kinds.json`; settings panel takes its defaults from the kit; build publishes `kit/` | `scripts/selftest.py` passes and `examples/sample-output/` and leave-one-out scores are unchanged (same defaults, same output) |
| 2. Kit snippets (done) | Write `kit/snippets.json` in Node CMS library format; a Python check of its shape (fields, unique `id@version`, params) in `scripts/validate.py` | Opening a project that holds only the library in Node CMS shows every snippet, no errors |
| 3. Export versions A and C (done) | `storyboard/cms_export.py`, CLI flag, webapp button | A Playwright test builds the export for the sample article, opens it in a local build of CMS-test, and finds each placeholder (and C's signposts) at the right paragraph with no problems |
| 4. Version B (done) | Move, remove and bridge items for B | Same test for B on the sample and on two library articles |
| 5. Round trip (done) | "Load snippets…" in CMS-test (PR 2); built-vs-suggested feedback ("Read back from Node CMS…") | A kit change on `main` shows in both apps after their Pages builds (once both PRs are merged) |

Phases 1 to 4 change only storyboard-assist. Phase 5 also changes CMS-test.

## Risks and open questions

- **Which CMS repo.** Assumed `CMS-test` (newest). Say if it's another one.
- **Format coupling.** The export targets project `version: 1`, engine `0.13.0`. CMS-test upgrades some older node types
  when it loads a project (`parseProject`), and the format will keep moving, so the export test should run against the CMS's current build, and the
  exporter should write the oldest node shapes that work.
- **Paragraph matching.** Storyboard assist and Node CMS (mammoth) can split a .docx into paragraphs a little
  differently. Phase 3's test covers it with the existing .docx fixture; hand-picked anchors in Node CMS's own format
  are the fallback.
- **Where the kit lives.** In storyboard-assist is simplest (one PR, one Pages build). A separate `newsroom-kit` repo
  is cleaner if more apps will use it. Recommended: start in storyboard-assist and move it later if needed.
- **Access.** CMS-test was added with push access for phase 5.
