# storyboard-assist

A tool that helps writers storyboard a visual article. A writer uploads an article and gets up to three storyboards: **A** keeps the text as written, **B** re-orders it, and **C** rebuilds it around one central visual. Each frame shows a rough sketch of the visual, what the text around it should do, and real reference articles that did it well.

The full plan lives in the project's plan doc ("Storyboard assist: app plan and reference-article inputs"). This repo is at **phase 1: the reference library**.

## Layout

| Path | What it holds |
| --- | --- |
| `schema/reference-record.schema.json` | The record format for one reference article: article level, beats in reading order, visuals, patterns, weaknesses and a lesson. All vocabularies (7 archetypes, 5 visual roles, beat functions, evidence types, visual types, pattern and weakness tags) are enums here. |
| `library/records/*.json` | One record per reference article. 17 records, all `status: draft`. |
| `library/awaiting-upload.json` | The 3 articles left out because their sites block automated browsers (NYT, two Economist pieces). Each joins once screenshots, a PDF or the text are uploaded. |
| `library/pending.json` | 31 articles added to the reference list on 15 Dec 2026 but not started: no capture or record yet. |
| `schema/design-tokens.schema.json` | The format for the house style: every token is `undecided`, `proposed` or `decided`, with a neutral `fallback` and optional `evidence`. |
| `tokens/design-tokens.json` | The house style, started with neutral fallbacks. Every token is `undecided` until the style is added. |
| `scripts/validate.py` | Checks every record and the token file against the schemas, plus cross-references (beat numbering, visual ids). |
| `scripts/summary.py` | Prints coverage: records per archetype, each record's beat order, and visual-role counts. |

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

## Gaps to fill next

`scripts/summary.py` flags archetypes with fewer than 3 main examples. On the current 17 records these are: economic or technical explainer (1), chronology or reference (1), character or place feature (2), and visual or forensic investigation (2).

## Adding a record

1. Capture the page (headless Chrome, scrolling in half-screen steps with a 2-second pause) or upload screenshots or a PDF.
2. Fill a new `library/records/<id>.json` using only the schema's enums. Add a vocabulary value to the schema only when an article fits none of the existing ones.
3. Run `python3 scripts/validate.py` and keep `status: draft` until a person has reviewed it.
