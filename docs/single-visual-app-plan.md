# Single-visual storyboarding app: plan

> Replaced on 2026-12-28 for how writers get to a visual: it is now developed from a suggestion in Storyboard assist (see "Developing one visual in detail" in the README). The rules for the mock-up below still hold.

Status, 23 Dec 2026: Jon gave the go-ahead to build. Stages 1 to 3 are built; stage 4 is not. The output is a **detailed
mock-up for a graphics desk**, not a publishable graphic (Jon's decision). The readable version, with the before and after picture, is the
project's plan doc: https://claude.ai/artifact/2Nc8sK7RNbRSBksDJpk3M4. This copy adds what a builder needs.

## What it does

The writer picks one passage (1 to 6 paragraphs) and gets a detailed mock-up of one visual for the graphics desk, with
the passage rewritten sentence by sentence to work with it. Storyboard assist decides where visuals go across an
article; this app works one of them out fully, so the desk can build it without guessing.
It is a separate app in this repo and shares `library/` and `media/`.

## What the mock-up settles

| Part | The mock-up settles | The desk decides |
| --- | --- | --- |
| Content | The point, every figure, all wording, sources | Nothing, unless a fact turns out wrong |
| Layout | Composition, order of attention, what sits beside what | Fine spacing and the grid |
| Data | The kind of visual, true scale, what each mark stands for | A better chart form that makes the same point |
| Steps | What stays, changes, fades in and fades out at each step, and the sentence beside it | Timing, movement, richer transitions |
| Phone | What stacks, shrinks or drops out | Exact sizes |
| Style | One highlight and a neutral palette | Final type, colour and illustration |
| Build | Nothing | Tools and code |

**Handoff pack:** for a scroll-driven visual, a working scroll page with simple fades and its step sheet; editable SVG plus a PDF (desktop, phone, one still per step); the rewritten passage with changes shown
and each sentence tied to its step; a CSV of the data with sources; lettered notes for the desk (what must stay, what is
open); open questions; reference clips, each with what it lends and a link.

## Worked example

From `examples/sample-article.txt`: "the boat carried 112 passengers on a typical Saturday in 2010. Last Saturday it
carried nine." Today `storyboard/sketch.py` draws this as a line chart from 112 to 9, which implies a trend the article
does not report. The mock-up is a working scroll page:
[`single-visual/ferry/index.html`](single-visual/ferry/index.html) (open it in a browser). One boat holds still while the
text scrolls, and parts of it only fade in or out.

| Step | Original sentence | Move | New text | Stays | Changes or fades |
| --- | --- | --- | --- | --- | --- |
| before | Captain Lim Boon Hock ... keeps a notebook of every crossing. | keep | unchanged | | graphic not on screen yet |
| 1 | (none) | add, teach | Each dot is a passenger. | | boat, source, first dot and its label fade in |
| 2 | His entries show the boat carried 112 passengers on a typical Saturday in 2010. | trim, reorder | On a typical Saturday in 2010, his entries show, the boat carried 112. | boat, source, first dot | 111 dots and "112" fade in; label changes |
| 3 | Last Saturday it carried nine. | keep | unchanged | boat, source | nine dots turn blue, 103 become empty outlines, 112 becomes 9 |
| 4 (the ending) | Aminah boards with eight other passengers. | keep, call back | unchanged | boat, source, 103 outlines, "9" | eight dots pale; Aminah's ring and name fade in; label changes |

Notes for the desk: one mark per passenger; the same 112 places at every step, so the loss is visible; the nine are the
only highlight; the notebook is named as the source of the Saturday counts.

Question it must raise: a typical Saturday is compared with one particular Saturday. It must also avoid a claim: the
article does not say the ending is last Saturday's crossing, so step 4 says "aboard, with Aminah", not "last Saturday".

## Scroll-driven mock-ups

Made only when the chosen treatment is scroll-driven. Other visuals stay as still frames.

- One scene carries across the steps. If a step would replace nearly everything, propose separate visuals instead.
- Every part has a state at every step (`parts` in the description). Stays, changes, fades in and fades out are worked
  out by comparing a step with the one before, never written by hand, so notes and graphic cannot disagree.
- Opacity fades only, in place. Nothing moves, grows or zooms. Scrolling back reverses the step.
- Desk notes sit under the graphic. "Hide notes" removes them, to show what the reader sees.
- A step sheet shows every step side by side. Reduced-motion settings swap states with no fade.

## Reference images and clips

269 of the 287 visuals have a screenshot or clip in `media/reference-media/`.

- Choosing a visual: each option shows its reference, a looping clip if it moves, a screenshot if not.
- With the mock-up: in a side column only, as in Storyboard assist, never under the text or inside the visual. Up to three
  references, or one per step of a scroll-driven visual, cut to the matching moment and changing with the step.
- The column's heading sits level with the visual's title. Hide folds it to its heading; the visual and text stay put.
- With no room at the side (under 1,100 px in the ferry page), a "Reference for step N" button opens it in the larger view.
- Every reference says what it lends. One with nothing specific to lend is left out.
- Like for like: scroll-driven suggestions show scroll-driven references (the rule in `plan.references_for`).
- Tapping opens it larger with its note, publisher and link. Clips play only on screen, and not with reduced motion.
- References hide with the desk notes and never appear in the reader's view. No clip: give the link and a description.

The ferry page shows this (clips in `single-visual/ferry/refs/`): 1 `straitstimes-bus-waits` v1, 2 and 4
`ft-emperors-men` v2, 3 `straitstimes-mamak-shops` v5, cut and slowed to 1.6 times their length.

## Prose moves (first list)

Edits: keep, split, trim, move, add, cut. Purposes: teach the visual, build the unit first, one sentence per step,
point don't describe, pick out extremes, return to the argument, hand over, call back.

Depths, for the same visual: **Light** (sentences stay; title, labels, caption, at most one lead-in), **Stepped** (split
into steps, starting target about 28 words a step), **Visual-led** (facts move to the visual; prose keeps cause, voice
and doubt).

Rules: every fact has a listed home; quotes are never reworded; a number on a label is not repeated without a reason.

The studies bear the 28 out: over the 45 steps in the 10 stepped visuals studied, the median is 30 words, from 4 to 111.
The change itself often gets the fewest words ("Today, only about 250 remain."). `python3 scripts/studies.py` prints this.

The full list is now `library/prose-moves.json`: 6 edits and 14 purposes. The studies added "use the text as the key" (a word
wears the colour of its mark), "name the places", "keep the doubt", "name the source", "state the finding" and "let the
visual speak". "Pick out extremes" has not been seen in a study yet.

## Showing how the text changed

- The full comparison comes last, on the page and in the PDF: the whole article, original beside proposed, with added words
  green and underlined and cut words red and struck through (Jon's decision).
- In the proposed text a new line starts wherever the visual separates sentences, marked with its step.
- The mock-up itself opens on the proposed text, unmarked. A **Proposed / Changes / My original** switch shows a sentence's
  changes in place. "Hide notes" removes labels, notes and references, to show what a reader sees.
- Moved words show as cut in the old place and added in the new one; the list of changes names them as one move.
- Each step is labelled with what happened to its sentence: added, reordered, trimmed, unchanged.
- With the comparison: every change with its reason, and every fact in the original with where it now lives (sentence,
  number, label, source line).
- Accept or reject each change. If a step depends on a rejected change, the app says so and offers to redraw it.
- All three views are drawn from one list of edits (`sentences` in the description), so they cannot disagree.
- The pack carries the marked-up passage, the reasons and the fact list.

## Data shapes

**Visual study**, `library/studies/<record>--<visual>.json`, checked against `schema/visual-study.schema.json`. Links to a
record; the record itself does not change.

- `record`, `visual`, `point` (one sentence)
- `encodings[]`: `channel`, `means`, `taught_at_step` (or null)
- `steps[]`: `on_screen`, `change`, `words`, `purposes`, `quote` (short)
- `labels`: title, notes, highlight, source, `facts_only_here[]`
- `clip_moments[]`: `step`, `start`, `end`, `lends`
- `lead_in`, `pick_up`, `phone`

The repo is public: short quotes and structure only. Full article text stays in the project files.

**Visual description**, one file per piece of work, shared by the text and the drawing.

The shape is `schema/visual-description.schema.json`; the worked example is `single-visual/ferry/description.json`.
`single_visual/check.py` catches what a schema cannot: a number or quote that is not in the article, a reworded quote, a cut
number with no new home, a fact missing from where it is said to be, and marks that do not add up to the figure.

Claude writes the description; code draws the mock-up as SVG from it. Claude does not draw charts freehand. A checker compares
every drawn value and printed number with `facts`.

## What each kind of mock-up shows

| Family | Library | Text and media held | Mock-up |
| --- | --- | --- | --- |
| Photos, video and audio | 99 | 78 | grey frames at size and crop, what each must show, caption, shot list |
| Charts | 77 | 66 | true-scale marks, axes, labels, highlight, notes |
| Maps | 38 | 34 | simple base map, real places, routes and labels; unknown positions flagged |
| Text cards | 37 | 29 | final words at real size |
| Diagrams and illustration | 26 | 22 | composition in simple shapes, parts named, notes for the illustrator |
| Interactive | 10 | 8 | one frame per state: before, during, after |

## Stages

1. **Studies and the pack format.** *Built 2026-12-23; waiting for a designer to read the ferry pack.* 14 studies in
   `library/studies/` (two per family, plus two the ferry example borrows from), the two schemas, and `single_visual/`,
   which makes the pack: `python3 -m single_visual docs/single-visual/ferry`. Test: `python3 scripts/test_single_visual.py`.
   The plan was: schema plus 12 studies, two per family, from the `dev` articles in
   `eval/captures.json`; the 13 `holdout` articles stay unread for testing. Done when the list of moves covers all 12 and
   a designer has read the ferry pack and said what is missing.
2. **Three passages, end to end.** *Built 2026-12-23.* A still bar chart (`docs/single-visual/suez-ships`), a map that
   scrolls (`two-routes`) and a diagram that scrolls (`gatun-locks`), each to a full pack at the ferry's detail. Each
   kind of drawing is a module in `single_visual/draw/`. The checks also cover column heights, rulers, sea routes that
   cross land, guessed places and missing looks. `--draft` asks Claude for the description and sends problems back up to
   three times. It has only been run against a stand-in, never the real model, because no API key was available.
   The three descriptions were written by hand. Only column charts exist so far; lines and scatters are not drawn yet.
3. **The app.** *Built 2026-12-23, on the branch only. Drafting has only run against a stand-in for Claude.* `single_visual/app/`, built into `visual/` beside Storyboard assist. Text beside visual, linked highlights, step strip, three depths, fact list, pack export.
4. **The rest.** Photo, text card and interactive mock-ups; the remaining 28 studies (40 in all); "Develop this visual"
   in Storyboard assist; learning from accepts and rejects.

Out of scope: finished styling, animation beyond simple fades, publishable code.

Tests: a designer given only the pack has no questions about content, wording or data; 100% of drawn values trace to a
fact; rebuild a held-out reference from its plain passage.

## Assumptions to confirm

- The desk opens an editable SVG (Figma, Illustrator) and a PDF.
- One designer Jon chooses does the desk test.
- Claude is part of the core app, run in the browser with the writer's own key.
- Neutral look, so nobody mistakes the mock-up for final design.
- Separate app, same repo.
