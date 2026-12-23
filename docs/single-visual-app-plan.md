# Single-visual storyboarding app: plan

Status: plan only, 23 Dec 2026. Nothing is built. The readable version, with the before and after picture, is the
project's plan doc: https://claude.ai/artifact/2Nc8sK7RNbRSBksDJpk3M4. This copy adds what a builder needs.

## What it does

The writer picks one passage (1 to 6 paragraphs) and gets one finished visual, with the passage rewritten sentence by
sentence to work with it. Storyboard assist decides where visuals go across an article; this app develops one of them.
It is a separate app in this repo and shares `library/`, `media/`, `tokens/` and `kit/`.

## Worked example

From `examples/sample-article.txt`: "the boat carried 112 passengers on a typical Saturday in 2010. Last Saturday it
carried nine." Today `storyboard/sketch.py` draws this as a line chart from 112 to 9, which implies a trend the article
does not report. The target, drawn by hand:

![Two boats, one with 112 dots and one with 9](single-visual/ferry-example.svg)

| Original sentence | Move | New text | On screen |
| --- | --- | --- | --- |
| Captain Lim Boon Hock ... keeps a notebook of every crossing. | keep | unchanged | nothing yet |
| His entries show the boat carried 112 passengers on a typical Saturday in 2010. | split, teach | Each dot is a passenger. On a typical Saturday in 2010, his entries show, the boat carried 112. | full boat |
| Last Saturday it carried nine. | keep, own step | unchanged | 103 empty, 9 lit |
| Aminah boards with eight other passengers. (the ending) | call back, if confirmed | unchanged | the nine return, one marked |

Questions it must raise: a typical Saturday is compared with one particular Saturday; and are the nine at the ending
the same nine?

## Prose moves (first list)

Edits: keep, split, trim, move, add, cut. Purposes: teach the visual, build the unit first, one sentence per step,
point don't describe, pick out extremes, return to the argument, hand over, call back.

Depths, for the same visual: **Light** (sentences stay; title, labels, caption, at most one lead-in), **Stepped** (split
into steps, starting target about 28 words a step), **Visual-led** (facts move to the visual; prose keeps cause, voice
and doubt).

Rules: every fact has a listed home; quotes are never reworded; a number on a label is not repeated without a reason.

The 28 is the median of beat `word_count` / visual `size.steps` over the 51 scroll-driven visuals with more than one
step and a measured beat. It counts all text in the beat, so it is a rough figure. Visual studies should replace it.

## Data shapes

**Visual study**, `library/studies/<record>--<visual>.json`. Links to a record; the record itself does not change.

- `record`, `visual`, `point` (one sentence)
- `encodings[]`: `channel`, `means`, `taught_at_step` (or null)
- `steps[]`: `on_screen`, `change`, `words`, `move`, `quote` (short)
- `labels`: title, notes, highlight, source, `facts_only_here[]`
- `lead_in`, `pick_up`, `phone`

The repo is public: short quotes and structure only. Full article text stays in the project files.

**Visual description**, one file per piece of work, shared by the text and the drawing.

- `facts[]`: `id`, `value`, `unit`, `source` (paragraph and sentence, or data file cell), `home` (text, label, caption, note)
- `point`, `kind`, `reference` (study id)
- `data[]`: values as fact ids, never bare numbers
- `steps[]`: `state`, `sentence_ids`
- `sentences[]`: `original`, `edit`, `purpose`, `text`
- `labels`, `questions[]`, `phone`

Claude writes the description; tested code draws SVG from it. Claude does not draw charts freehand. A checker compares
every drawn value and printed number with `facts`.

## What each family can reach

| Family | Library | Text and media held | Output |
| --- | --- | --- | --- |
| Charts | 77 | 66 | finished when the figures exist |
| Maps | 38 | 34 | finished when places can be located; routes need coordinates |
| Text cards | 37 | 29 | finished |
| Diagrams and illustration | 26 | 22 | clean labelled diagram; illustration goes out as a brief |
| Interactive | 10 | 8 | simple working version |
| Photos, video and audio | 99 | 78 | layout, crop, caption and shot list; no invented photos |

## Stages

1. **Visual studies.** Schema plus 40 studies: 14 charts, 8 maps, 8 diagrams, 6 text cards, 4 interactives, all from the
   `dev` articles in `eval/captures.json`. The 13 `holdout` articles stay unread for testing. Done when the list of moves
   covers all 40 without a catch-all.
2. **One passage, end to end.** Command line, charts only. Done when it produces the ferry example at this quality.
3. **The app.** Text beside visual, linked highlights, step strip, three depths, fact list.
4. **More kinds.** Maps, then diagrams and text cards, then simple interactives, then photo layouts and shot lists.
5. **Connections.** "Develop this visual" in Storyboard assist, Node CMS export, learning from accepts and rejects.

Tests: rebuild a held-out reference from its plain passage; 100% of drawn values trace to a fact; Jon compares output
with today's sketch and the published piece.

## Assumptions to confirm

- "Higher fidelity" means publishable for charts, maps and cards, and a detailed brief for illustration and photos.
- Claude is part of the core app, run in the browser with the writer's own key.
- Neutral defaults from `tokens/design-tokens.json` until the house style is decided.
- Separate app, same repo.
