# storyboard-assist

A tool that helps writers storyboard a visual article. A writer uploads an article and gets up to three storyboards: **A** keeps the text as written, **B** re-orders it, and **C** leads with one summary visual that the rest of the story flows from. Each frame shows a rough sketch of the visual, what the text around it should do, and real reference articles that did it well.

The full plan lives in the project's plan doc ("Storyboard assist: app plan and reference-article inputs"). This repo holds **phase 1, the reference library**, **phase 2, the engine prototype** (a command-line tool that turns article text into the three storyboards), **phase 3, the web app** around it, and **phase 4, library growth and feedback** (add reference articles by link from the app, and learn from writers' accept/reject decisions).

## For writers: the app on GitHub Pages

Writers use https://jony00ff00.github.io/storyboard-assist/ and install nothing. It is the same app as `python3 -m webapp`, limited to the writer's pages: new storyboard (paste text or upload .docx, .txt, .md or .html), the storyboard strip with sketches, examples from the library with their screenshots and clips, accept/reject, and JSON, HTML and PDF export. The Python app runs in the browser through Pyodide. Articles, storyboards and decisions stay in that browser (IndexedDB), so there are no share links and no fetching from a link.

**Feedback.** The Feedback page has "Download my feedback": a JSONL file of the writer's accepts and rejects with reasons and context. Writers send it to the library editor, who runs `python3 scripts/import_feedback.py storyboard-feedback.jsonl --writer NAME`. That adds the new lines to `library/feedback/writers.jsonl`. The engine learns from that file on the site's next build, the same way it learns from local decisions. A shared form that posts straight to a collecting sheet could replace the emailed file later; the JSONL format stays the same.

**Library and style.** Adding articles (capture by link, review, vocabulary) and the house style stay with the editor, in the local app or through Claude. Records, tokens and feedback are committed to `main`.

**Publishing.** `.github/workflows/pages.yml` runs on every push to `main`: self-test, `scripts/build_site.py`, deploy. The build bundles the engine, `webapp/*.py`, the records, shared feedback, schema and tokens into `engine.json`, and copies `webapp/static/app.js` and `app.css`, `site/` (boot page) and `media/`.

`media/reference-media/<record>/` holds the screenshots and clips of reference visuals (copied from the project files) so the site can show them. Test: `node webapp/tests/e2e_pages.js` builds the site, serves it and drives it in headless Chromium (needs the Pyodide CDN).

## Inside Claude, with no API key

`python3 scripts/build_site.py --claude _claude` builds the same writer's app to publish as a private page (an artifact) in Claude. There the "Ask Claude" step runs on the reader's own Claude account through the page's `sample` capability, so there is no key to paste; Claude asks permission the first time and it counts towards that person's plan. `site/claude.js` holds the differences. Such a page may not load from other sites or hold archives, so the build carries Python itself: the Pyodide files are downloaded from the CDN and checked against the SHA-256 values in the script, and the standard library goes in as plain text. The page must declare the `sample` and `downloads` capabilities. It leaves out the PDF button (printing is blocked there; use the HTML export) and the kit. Test: `node webapp/tests/e2e_claude.js`.

`python3 scripts/build_site.py --claude-visual _visual` does the same for the One visual app, as a page of its own with the clips its studies use. Add `--link URL` to either build to lead to the other app's page. Test: `node scripts/test_visual_claude.js`.

## Developing one visual in detail

"Develop this visual" on a suggested bar chart, line chart or map opens it as a detailed mock-up for the graphics desk. The other kinds are not ready yet.

1. **Check the facts.** The figures or places come from the whole article (`storyboard/figures.py`), each beside its sentence. The writer corrects, adds or unticks them, and the drawing follows (`single_visual/develop.py`). It is there before Claude is asked.
2. **Finish it with Claude.** Words, routes, step labels and the desk's list are drafted one part at a time (`single_visual/parts.py`). Each answer is checked and saved as it arrives, so a part that fails is left out, says why, and can be tried again.
3. **Fit the text.** Version A never changes a word. In B and C, Claude proposes sentence changes only when the writer asks, and the writer decides on each one.

"Use it" puts the drawing in the storyboard and its HTML export in place of the rough sketch; a scroll really scrolls there. "Download desk pack" saves the page, drawings, data, text and references. `webapp/develop.py` and `webapp/static/develop.js` hold the screen. `library/basemap/places.json` (Natural Earth, public domain) gives the positions; `scripts/make_places.py` makes it.

Tests: `python3 scripts/test_develop.py` (`--captures FOLDER` adds the dev articles) and `node webapp/tests/e2e_develop.js` (`--claude` for the build that opens inside Claude). Claude is faked in both.

## Layout

| Path | What it holds |
| --- | --- |
| `schema/reference-record.schema.json` | The record format for one reference article: article level, beats in reading order, visuals, patterns, weaknesses and a lesson. All vocabularies (7 archetypes, 5 visual roles, beat functions, evidence types, visual types, pattern and weakness tags) are enums here. |
| `library/records/*.json` | One record per reference article. 17 records, all `status: draft`. |
| `library/awaiting-upload.json` | The 3 articles left out because their sites block automated browsers (NYT, two Economist pieces). Each joins once screenshots, a PDF or the text are uploaded. |
| `library/pending.json` | 31 articles added to the reference list on 15 Dec 2026 but not started: no capture or record yet. |
| `schema/design-tokens.schema.json` | The format for the house style: every token is `undecided`, `proposed` or `decided`, with a neutral `fallback` and optional `evidence`. |
| `kit/` | The kit: the engine's tuning values (most visuals, weights, option margins, which kinds count as maps) and the kinds of visual with the desk's on/off defaults, shared with Node CMS. Change them here by pull request, not in the code. `SB_KIT` points the engine at another kit folder. `kit/snippets.json` is a Node CMS snippet library with a placeholder figure per family of visual (each kind names its snippet as `cms_snippet`), version C's summary and detail figures and signposts, and B's bridges; `kit/tokens.css` is the house style as CSS custom properties. Both are made by `python3 scripts/make_kit.py` from the token file and the kinds (the self-test fails when they are out of date). `python3 scripts/cms/check_kit.py --cms <CMS-test checkout>` opens a project using every snippet with Node CMS's own loader and engine; `node webapp/tests/e2e_cms.js <CMS dist> <project>:<figures>` opens projects in the built Node CMS app. The Pages site publishes the kit at `kit/`. Plan: `docs/node-cms-integration-plan.md`. |
| `storyboard/cms_export.py`, `storyboard/cms_project.py`, `scripts/cms/` | **Node CMS export.** The storyboard page's "Node CMS" button (and `python3 -m storyboard … --cms`) writes `<title>.node-cms.json`: the article as a Document Source, then for versions A, B and C a row of Selector + kit Snippet nodes that put each kept suggestion after its paragraph (C: the summary visual after the opening, signposts before marked sections, details of the summary; B: first each kept move, as a Selector that picks the paragraphs, an Insert that takes them out, a Selector for the new place and an Insert that puts them there, then the drafted bridges), ending in a page per version. Rejected suggestions are left out and chosen options used. Each Selector expects one match, so a paragraph the writer later rewrites shows as a problem in Node CMS. Open the file in Node CMS with **Open project…**; choose the writer's new file in its Document Source to update. `python3 scripts/cms/check_export.py --cms <CMS-test> --captures /mnt/project-files/article-reads` exports the sample and every captured article and runs them in Node CMS's engine, checking every placement and that B's pages read in B's order. |
| `storyboard/cms_feedback.py` | **Read back from Node CMS.** The storyboard page's "Read back from Node CMS…" opens the project as saved in Node CMS and compares it with the export: suggestions built there become accepted, ones taken out rejected, a visual built as another of its options chooses that option; added kit snippets are listed. Each change is logged like a writer's decision (`"source": "node-cms"`), so it feeds the library's learning. Node CMS's **Load snippets…** reads `kit/snippets.json` from the Pages site. |
| `tokens/design-tokens.json` | The house style, started with neutral fallbacks. Every token is `undecided` until the style is added. |
| `single_visual/`, `library/studies/`, `library/prose-moves.json` | **Single-visual app (stages 1 to 3).** Works one visual and its passage into a mock-up for a graphics desk: a dot count, bar chart, map or diagram, as a scroll or a still. `python3 -m single_visual docs/single-visual/ferry` checks `description.json` and writes the handoff pack beside it: a page, SVGs, PDF, rewritten passage and data. The other examples are `suez-ships`, `two-routes` and `gatun-locks`. `python3 -m single_visual FOLDER --draft ARTICLE.txt --passage "First words"` asks Claude for the description first (`pip install anthropic`, then `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart`). `library/basemap/` is Natural Earth land, public domain. `library/studies/` holds step-by-step readings of published visuals; `python3 scripts/studies.py` checks and sums them up. The app screen is `single_visual/app/` (`scripts/build_site.py` puts it in `visual/` on the site): the same Python runs in the browser through `single_visual/screen.py`, and Claude is called with the writer's own key. To try it: `python3 scripts/build_site.py`, then `python3 -m http.server -d _site` and open `http://localhost:8000/visual/`. Tests: `python3 scripts/test_single_visual.py` and `node scripts/test_visual_app.js` (needs the Pyodide CDN). Plan: `docs/single-visual-app-plan.md`. |
| `scripts/validate.py` | Checks every record and the token file against the schemas, plus cross-references (beat numbering, visual ids). |
| `scripts/summary.py` | Prints coverage: records per archetype, each record's beat order, and visual-role counts. |
| `scripts/media/` | Captures a clip or screenshot of every visual with headless Chrome and links it from the records (see below). |
| `storyboard/` | The engine prototype (phase 2). Run with `python3 -m storyboard`. |
| `examples/` | An invented sample article and the engine's output for it. |
| `eval/` | Leave-one-out test manifest and results. |
| `scripts/leave_one_out.py`, `scripts/selftest.py` | The reconstruction test and a quick self-test. |
| `webapp/` | The web app (phases 3 and 4). Run with `python3 -m webapp`. |
| `site/`, `scripts/build_site.py`, `media/` | The writers' app on GitHub Pages and the reference screenshots and clips it shows. |
| `library/feedback/`, `scripts/import_feedback.py` | Writers' accepts and rejects sent in from the Pages site. |

## Running the web app (phase 3)

```
python3 -m webapp                     # http://127.0.0.1:8765
python3 -m webapp --media /mnt/project-files   # also show reference screenshots and clips on frame cards
```

Python 3.10 or later, standard library only: no install step. Data (an SQLite file, style uploads and the app's working token file) goes in `data/`, which git ignores; `--data` moves it.

What a writer does:

1. **New storyboard.** Paste the text, upload a .docx, .txt, .md or .html file, or give a link (a published page, or a Google Doc shared as "anyone with the link"). Check the numbered paragraphs and click any that must stay put to lock them. Optionally list the photos, video, audio or data already on hand, and a platform priority.
2. **The storyboard.** The article reads top to bottom in one column, with each suggested visual as a figure where it would appear. A version switch picks **A** (keeps every word; adds visuals only), **B** (moves text, plus drafted bridge sentences; nothing else changes) or **C** (leads with one summary visual: the opening stays as written and is followed at once by one visual that shows the whole story, with a numbered marker for each section it covers and a drafted one-line summary under it. The rest of the article keeps its words and order and flows from that visual: each marked section opens with a drafted signpost back to its marker and takes a detail of the summary, its part zoomed in, as its visual, with the section's own kinds of visual as options. Sections the summary does not cover keep their own visuals. C is not offered when no single visual could lead into at least two later sections). A view switch shows **Changes** (added text green, cut text red, each tied to a numbered suggestion), **Proposed** or **My original**. Each figure shows its sketch, what it shows and needs, and chips for the other kinds of visual that fit the same spot (the first is recommended). In a window at least 1,240 px wide, up to three library examples of the visual being read sit to the right of the article, their number on the same line as the visual's number, and change as the writer scrolls (clips play under the pointer); "Why here" gives the reason. "Hide examples", on every visual and above the pictures, folds the pictures into a drop-down bar in the same column (as thumbnails that still open full size) while the article stays put; "Show examples", on the bar and on every visual, opens it again, and the browser remembers the choice. In a narrower window "Why and examples" opens both under the figure. Clicking an example opens it full size in a lightbox (screenshot, or the clip on a loop, with why it was picked, its lesson and the article link; arrow keys move, Esc closes). One Accept or Reject per suggestion covers the visual and its text; a move in B is accepted or rejected where the text used to be. Article type, signals, the audit and the closest reference articles are under "About this analysis". "Use C as the plan" records the chosen version.
3. **Share and export.** "Share link" makes a read-only link that opens on the chosen plan. JSON export carries the storyboards (with each visual's options and C's steps) and every decision; HTML export is a standalone strip; PDF opens a print view of the proposed text of each version, visuals inline, for the browser's "Save as PDF".

What an editor does:

- **Style** page: drop in past graphics (PNG, JPG, SVG or PDF exports, screenshots, chart-tool theme files, or a published story's URL) or a style guide. Values read from SVG, HTML, CSS, JSON or PDF drawing commands are marked exact; colours from PNG or JPG are measured in the browser and marked approximate. The token board shows each proposed or undecided token with the uploads it came from, newer uploads counting more. Mark a one-off as an outlier, preview the sample storyboard in the proposed style, then confirm, edit or reject each token. Confirmed tokens are written to the working token file with their evidence and a change-log line; "Export the token file" gives the file to commit as `tokens/design-tokens.json`. Every storyboard redraws in the current style when opened.
- **Tokens needing a decision**: values sketches needed that no token covers (role tag colours, map markers), comments from the "style feedback" button on any sketch, and later uploads that drift from a decided token. Each shows where it was needed, how often, a suggested value and what it would change. Decide or dismiss.

The style extraction uses rules, not a model. The plan's model pass for reading style guides can replace `webapp/style.py:extract` later.

## Growing the library and learning from writers (phase 4)

```
python3 -m webapp --media /mnt/project-files   # saved records' crops go to <media>/reference-media/<record>/
```

- **Library** page, "Add a reference article": paste a link and the app captures it the same way the first 20 were read (headless Chrome, half-screen scroll steps with a pause so scroll-driven graphics run). It saves the text, a screenshot per step and a crop of every image, video, canvas, SVG, iframe and audio element with its caption and nearby paragraphs (`webapp/capture.js`; needs Node and Playwright). Sites that block automated browsers answer 403: the app says so and does not try to get around it. Use "Upload instead" with the text or a PDF plus screenshots of the visuals.
- The engine then **drafts a record**: beats and their functions and evidence, the archetype, and each visual placed on the beat its neighbouring paragraphs belong to, with a guessed role and type from its tag, caption and beat. The reader's question and the lesson are left as "(draft)" placeholders.
- **Review**: the draft page shows the record next to the capture's screenshots. Change any role, type, form, beat or status; add, remove or move visuals; merge beats. Saving checks the record against the schema; a record marked reviewed or verified can't keep a placeholder, and an existing id is never overwritten by accident. Saved records go to `library/records/<id>.json`, ready to commit. "Review" on any existing record opens it in the same editor. Tick "one of our own past stories" for the newsroom's own work.
- **Vocabulary**: add a value to any list except the five roles. It goes into the schema's enum and `library/vocabulary-log.json` with a date and reason, and the page lists every existing record to re-check against it, with ticks that are kept.
- **Feedback**: every accept and reject is logged (with an optional reason on rejects: wrong kind of visual, wrong place, not needed, can't get the material, the text already does it). The engine reads the current decisions back on each run: a kind of visual writers keep accepting for a given role and kind of evidence is chosen a little more often, and one they reject a little less. Frame cards say how writers decided on that kind of visual in other storyboards. The **Feedback** page shows acceptance rates, reject reasons and what has been learned, and downloads the full log as JSONL for tuning the rules later.

Records the app saves are files in the working copy; nothing is committed or pushed by the app. `library/pending.json` is not touched.

Tests, all in headless Chromium with Playwright except the first:

- `python3 -m unittest webapp.tests.test_api`: the API, no browser, including the upload-a-reference, save, vocabulary and feedback paths.
- `node webapp/tests/e2e.js`: the writer and editor flow. Upload a .docx through to a shared, exported storyboard, then build the style and work the queue. Set `SB_MEDIA=/mnt/project-files` to also check the example screenshots and clips.
- `node webapp/tests/e2e_library.js`: capture an invented local article, review and save it, add a vocabulary value, then reject a suggestion and see it on the Feedback page. It works on a temporary copy of `schema/` and `library/`.

The fixtures in `webapp/tests/fixtures/` are invented.

## Running the engine (phase 2)

Python 3.10 or later; the engine itself has no dependencies.

```
python3 -m storyboard examples/sample-article.txt --out out/
open out/storyboards.html
```

Options: `--title`, `--standfirst`, `--lock 1 2` (paragraphs B and C must not move), `--assets assets.json` (what is already on hand, as `[{"kind": "asset", "description": "portrait of Aminah"}]`), `--platform mobile|desktop|print`, `--exclude <record-id>` (leave a record out of the library), `--from-capture` (strip a raw page capture to prose first).

The input is plain text: paragraphs separated by blank lines. A short line with no end punctuation is read as a section heading, and the first such line as the headline. `examples/sample-output/` shows the result for an invented sample article.

### What comes out

`storyboards.json` holds the archetype with its signals, the beats, the order flags, the shared audit, the closest reference articles, the tokens needing a decision, and the three variations. Each variation has a one-line reason, its frames, a text-order diff (B and C) and its rule-check result. Each frame gives its paragraphs, beat function and evidence, its visuals and the guidance for the writer on how the text should change. Each visual gives its role, type, form, what it shows, the claim it supports, the data or asset it needs, and one or two "done well in" references from the library.

`storyboards.html` is the strip: one row per variation, one card per frame, with a rough sketch of each visual drawn from the article's own labels (years, figures, places, names, quotes). Line and bar shapes are placeholders; the labels are real. Sketches use the design tokens and fall back to neutral values while the house style is undecided.

### The seven steps

| Step | Module | What it does |
| --- | --- | --- |
| 1 Ingest | `storyboard/ingest.py` | Numbered paragraphs and headings; people, places, dates, numbers, quotes, scenarios, acronyms |
| 2 Classify | `storyboard/analyse.py` | Main and secondary archetype with a confidence and the signals behind it: keyword and feature rates, the library's evidence and beat mix per archetype, nearest records by subject |
| 3 Tag | `storyboard/analyse.py` | Beat function and evidence type per paragraph, then grouped into section-sized beats (the grain the records use) |
| 4 Order check | `storyboard/analyse.py` | Weak hook, jargon before it is explained, consequence before cause, key number past the midpoint, no return to the opening |
| 5 Visual audit | `storyboard/visuals.py`, `plan.py` | Which beats need a visual, its role and type, from library statistics for the same function and evidence, plus rules; numeric claims with no visual |
| 6 Retrieve | `storyboard/plan.py` | Two closest library visuals per frame, by type, role, evidence, archetype and subject |
| 7 Write and check | `storyboard/plan.py`, `pipeline.py` | A, B and C; a plain-code rule checker (A moved nothing, locked text stayed, every paragraph appears once, every numeric claim has a visual or a reason) with one repair pass |

The engine uses rules plus statistics learned from the library on each run. An optional Claude pass (stage 6) runs before it in the app: with the writer's own Anthropic API key, the browser asks Claude (`claude-opus-5-5`, adaptive thinking, medium effort, JSON schema output, server-side refusal fallbacks) for the story type and up to five visual hints, and `run(..., hints=...)` takes Claude's story type and boosts, re-types or adds those visuals before the 5-visual selection. Prompt and schema: `storyboard/hints.py` (served at `POST /api/model-request`). The key is kept in the browser only if the writer ticks "remember", and goes only to api.anthropic.com. The SDK is bundled for plain browser JS in `webapp/static/vendor/` (rebuild with `scripts/build_sdk_bundle.sh`). After the engine runs, a second Claude call rewrites C's drafted summary line and signposts and B's bridge sentences from the writer's own paragraphs (`wording_spec` / `apply_wording` in hints.py); the rule drafts stay when there is no key. Test harness: `scripts/model_eval.py` (needs a key); browser test with the API faked: `node webapp/tests/e2e_model.js`.

### Testing

```
python3 scripts/selftest.py                      # sample article, rule checks, no captures needed
python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads
```

The leave-one-out test and its latest results are written up in [`eval/RESULTS.md`](eval/RESULTS.md). Captures stay in the project files, not in this public repo; `eval/captures.json` maps records to captures.

## Checking the library

```
pip install jsonschema
python3 scripts/validate.py
python3 scripts/summary.py
```

## Record status

- **draft**: filled by Claude from the analysis doc and, for 7 articles, from headless-Chrome captures (scrolled screenshots and page text). Beat boundaries and anchor sentences are approximate.
- **reviewed**: a person has checked the record against the captures.
- **verified**: checked against the live page.

Raw captures (text and screenshot contact sheets) are kept in the project files under `article-reads/`, not in this repo; each record's `capture.files` points to them.

## Clips and screenshots of each visual

Every visual in a record can point at media kept in the project files under `reference-media/<record id>/` (not in this repo, to keep it small):

- `screenshot`: a 1280x800 JPEG of a static visual in place on the page.
- `clip`: a short MP4 (H.264, no sound) of a scroll-driven, animated, video, audio or interactive visual. Scroll clips step the page a few pixels per frame so scroll-scrubbed graphics have time to draw; they are not real time. Live and interactive clips are real-time screen recordings, with scripted clicks, drags or mouse sweeps for the interactives.
- `media_note` says how each one was made, and `capture.media` gives the record's status (`captured`, `partial` or `blocked`).

To capture again or add a record:

```
node scripts/media/survey.js <id> <url> /tmp/cap/<id>              # page map + labelled screenshots every 800 px
# write scripts/media/plans/<id>.json: one entry per visual (still / scroll / live / interact, with page positions)
node scripts/media/capture.js scripts/media/plans/<id>.json <project-files>/reference-media/<id>
python3 scripts/media/link_records.py                                # writes the links into the records
```

Needs Node with Playwright, Google Chrome at `/usr/bin/google-chrome` (or `CHROME=`), and ffmpeg. Sites that block automated browsers are listed in `scripts/media/blocked.json`; on 2026-12-15 these were Bloomberg, The Jakarta Post and ProPublica.

## Gaps to fill next

`scripts/summary.py` flags archetypes with fewer than 3 main examples. On the current 17 records these are: economic or technical explainer (1), chronology or reference (1), character or place feature (2), and visual or forensic investigation (2).

## Adding a record

In the web app: Library, "Add a reference article" (see phase 4 above). By hand:

1. Capture the page (headless Chrome, scrolling in half-screen steps with a 2-second pause) or upload screenshots or a PDF.
2. Fill a new `library/records/<id>.json` using only the schema's enums. Add a vocabulary value to the schema only when an article fits none of the existing ones.
3. Run `python3 scripts/validate.py` and keep `status: draft` until a person has reviewed it.
