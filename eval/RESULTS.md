# Leave-one-out reconstruction test: results, 15 Dec 2026

**Result: 6 of 14 articles pass; the bar is 5.** The rules were also frozen once and run on 7 articles they had not seen before tuning went further: there, the archetype step got 2 of 7 right. That is the weakest step.

## How the test works

For each reference article that has a page capture:

1. The capture is stripped to plain prose and headings (`storyboard/strip.py`). Navigation, bylines, credits, captions and the short labels that charts leave in the page text are dropped, so the engine can't read the publisher's visuals back out of its input.
2. The article's own record is removed from the library. Everything the engine learns from the library is recomputed without it.
3. The engine runs and its storyboard is compared with the record:
   - **Archetype:** does its main archetype equal the record's?
   - **Visual recall:** for each of the publisher's visuals, is there a suggestion with the same role (scene, humanise, explain, prove, participate) within one beat of the same place? Matching is one to one. A step of a scroll-driven visual counts as its own suggestion.
   - **Extras:** how many suggested visuals have no real counterpart. These are reported but don't count against the score, because the plan asks whether an editor would still find them useful, and only a person can judge that.
4. The variation compared is the one the record says the publisher's piece best models (A, B or C).

An article **passes** when the archetype is right and recall is at least 0.6.

Record beats carry no paragraph numbers. Where a beat's quoted key sentence is found in the text, the beat is placed there. The other beats are spread evenly between found ones, so "within one beat" is approximate for records with few key sentences.

Run it with:

```
python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads
```

The captures are not in this repo, because the repo is public and they are the publishers' full text. They live in the project files under `article-reads/`. `eval/captures.json` maps records to captures.

## Two sets of articles

- **dev (7):** the captures that existed before this work. The rules were written and tuned while looking at these, so their scores are optimistic.
- **holdout (7):** captured during this work (cfr, conversation, eluniversal, hcn, malaysiakini, uq, urbanj) and not read while the rules were written. The rules were frozen at commit `ac4f4e6` and run once on these.

After that frozen run, a few more fixes were made: number parsing, recognising people and places, requiring the central visual to cover at least two beats, and not opening B on an expert. These came from running the engine on the sample article, but they were made after the holdout scores had been seen. So the holdout is no longer completely clean, and the frozen column below is the fairer guide to how the engine does on unseen articles.

3 records have no capture because their sites returned a bot check (Bloomberg, Jakarta Post, ProPublica). They are not tested.

## Results

| Record | Set | Archetype (record) | Archetype (engine) | Var. | Recall | Suggested | No counterpart | Final | Frozen run (recall) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| airwars-year-of-the-shahed | dev | visual-forensic-investigation | visual-forensic-investigation | C | 6/9 = 0.67 | 10 | 6 | pass | pass (0.78) |
| guardian-bird-migration | dev | concept-science-explainer | concept-science-explainer | C | 6/8 = 0.75 | 5 | 2 | pass | pass (0.75) |
| guardian-coalition-builder | dev | participatory-model | participatory-model | C | 1/3 = 0.33 | 2 | 1 | fail | fail (0.33) |
| nikkei-north-korea-daughter | dev | visual-forensic-investigation | visual-forensic-investigation | C | 4/9 = 0.44 | 5 | 2 | fail | pass (0.67) |
| sihang-passport-mobility | dev | participatory-model | participatory-model | C | 3/3 = 1.00 | 6 | 4 | pass | pass (0.67) |
| straitstimes-light-pollution | dev | concept-science-explainer | concept-science-explainer | C | 4/8 = 0.50 | 7 | 5 | fail | pass (0.62) |
| straitstimes-mamak-shops | dev | character-place-feature | character-place-feature | C | 5/8 = 0.62 | 6 | 3 | pass | pass (0.62) |
| cfr-us-iran-relations | holdout | chronology-reference | human-impact-investigation ✗ | A | 2/3 = 0.67 | 16 | 14 | fail | fail (0.67) |
| conversation-beautiful-buildings | holdout | concept-science-explainer | character-place-feature ✗ | C | 2/6 = 0.33 | 3 | 2 | fail | fail (0.17) |
| eluniversal-interoceanic-corridor | holdout | human-impact-investigation | economic-technical-explainer ✗ | B | 1/4 = 0.25 | 7 | 6 | fail | fail (0.25) |
| hcn-rural-power | holdout | human-impact-investigation | human-impact-investigation | C | 6/6 = 1.00 | 10 | 8 | pass | pass (1.00) |
| malaysiakini-green-wave | holdout | participatory-model | participatory-model | C | 3/4 = 0.75 | 6 | 4 | pass | fail (0.50) |
| uq-great-court-race | holdout | character-place-feature | human-impact-investigation ✗ | A | 2/5 = 0.40 | 4 | 2 | fail | fail (0.40) |
| urbanjournalism-housing-games | holdout | participatory-model | human-impact-investigation ✗ | B | 0/2 = 0.00 | 5 | 5 | fail | fail (0.00) |
| | Final | Frozen run |
| --- | --- | --- |
| Pass, all 14 | **6** | 7 |
| Pass, dev | 4 / 7 | 6 / 7 |
| Pass, holdout | 2 / 7 | 1 / 7 |
| Archetype right, dev | 7 / 7 | 7 / 7 |
| Archetype right, holdout | 2 / 7 | 2 / 7 |
| Mean recall, holdout | 0.49 | 0.43 |

## What this says

- **When the archetype is right, visual placement holds up on new articles.** The two holdout articles classified correctly scored 1.00 (High Country News) and 0.75 (Malaysiakini). Of the five classified wrongly, only CFR reached 0.6 recall. So the archetype step is the bottleneck.
- **The archetype step leans toward "human-impact investigation".** Any article with many quotes scores high on it. That happened with CFR's chronology, UQ's place feature and the Urban Journalism housing games. Each archetype has only 1 to 4 records, so the library signals (the mix of evidence, nearest records) are still too thin to correct this. This is the step where the plan expected a Claude model pass, and it is the first place to add one.
- **Short or tool-first pages are out of reach for a text-only engine.** The Guardian coalition builder has 40 words of prose, and El Universal is a 545-word series hub. Their visuals are the article, and the text says little about them.
- **Extras are high on long pieces.** CFR's 3,900-word timeline got 16 suggested visuals against 3 real ones. The engine never limits suggestions by effort (as the plan decided), so long pieces get a frame card on every beat that has evidence.

## Next steps this points to

1. Add a model pass for the archetype step (and later, the beat tags), keeping the rule result as a fallback and a check.
2. Add records for the thin archetypes, as the plan's coverage section already says: chronology, economic explainer, place feature and forensic investigation.
3. Get a clean holdout again: capture some of the 31 pending articles and build their records before the engine is run on them.
