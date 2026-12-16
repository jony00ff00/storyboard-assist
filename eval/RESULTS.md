# Leave-one-out results

Run: `SB_RECORDS=<records with measurements> python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads`
(2026-12-16, 33 articles: 20 tuning, 13 frozen holdout; records from the capture branch with size and spacing measured.)

Pass = story type right, top-5 recall >= 0.6, precision >= 0.5. Holdout rows are only read as totals.

| Set | Stage | Pass | Story type | Top-5 recall | Precision | Kind in options | Spacing ok | Old test |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| tuning (20) | baseline | 5 | 14 | 0.40 | 0.60 | 0.29 | 16/20 | 4 |
| tuning (20) | stages 1-3 | 6 | 14 | 0.45 | 0.60 | 0.25 | 15/20 | 5 |
| tuning (20) | + stage 4 cues | 6 | 14 | 0.45 | 0.59 | 0.22 | 16/20 | 5 |
| holdout (13) | baseline | 1 | 4 | 0.31 | 0.41 | 0.12 | 11/13 | 1 |
| holdout (13) | stages 1-3 | 1 | 5 | 0.35 | 0.39 | 0.21 | 12/13 | 1 |
| holdout (13) | + stage 4 cues | 1 | 5 | 0.35 | 0.38 | 0.25 | 12/13 | 1 |
| tuning (22) | stage 5: +2 new articles, 38-record library | 6 | 15 | 0.45 | 0.59 | 0.24 | 18/22 | 5 |
| holdout (13) | stage 5: 38-record library | 1 | 6 | 0.33 | 0.35 | 0.26 | 11/13 | 1 |
| tuning (22) | stage 6: + Claude hints | 10 | 18 | 0.56 | 0.70 | 0.42 | 16/22 | 8 |
| holdout (13) | stage 6: + Claude hints | 5 | 12 | 0.52 | 0.47 | 0.42 | 12/13 | 5 |
| tuning (20) | ceiling: story type always right (no visual hints) | 7 | 20 | 0.45 | 0.60 | 0.25 | 16/20 | 7 |
| holdout (13) | ceiling: story type always right (no visual hints) | 2 | 13 | 0.37 | 0.40 | 0.25 | 12/13 | 2 |

Spacing in the measured library: median words between visuals is 17 in short pieces (under 1,500 words), 68 in medium and 128 in long. Summary visuals are marked on 6 visuals (5 of 33 pieces), too few yet to learn a rule for long pieces.

Stage 4 (map, choice and opening-image candidates) is neutral: the rules have reached their limit on this set. The largest remaining gaps are story type on unseen articles (5/13) and maps and diagrams the publisher used that the engine places in the wrong section or role.

## Stage 5: growing the set

`scripts/grow_testset.py` adds every record with a saved text capture that is not in the set yet; one in three goes to the frozen holdout by a hash of the id. On 2026-12-16 it added ABC stage-three tax cuts and CSIS China blockade (both to tuning by the hash). The library behind the run also grew from 35 to 38 records. Run it again as the hourly queue finishes its last articles.

## Stage 6: Claude model pass

Measured 2026-12-16 on the 35-article set, with hints in /mnt/project-files/eval-model-hints/ (one per article, same prompt and schema as the app). The hints were produced by a Claude session following the app's prompt, not through the API call itself, so the live app's answers may differ a little. Unseen articles: 1 -> 5 of 13 pass, story type 6 -> 12 of 13, top-5 recall 0.33 -> 0.52, precision 0.35 -> 0.47. Spacing on tuning dropped (18 -> 16 of 22).

Earlier note:

The app can now ask Claude (the writer's own API key, in the browser) for the story type and up to five visual hints before the rules run; see `storyboard/hints.py`. It has not been scored because the test machine has no API key. To measure it:

    python3 scripts/model_eval.py fetch --captures /mnt/project-files/article-reads --out /tmp/hints
    python3 scripts/leave_one_out.py --captures /mnt/project-files/article-reads --hints /tmp/hints

The "ceiling" rows above feed each record's true story type in as a hint, with no visual hints: a perfect story type alone lifts the pass count by one on each set (7/20, 2/13). The rest of any gain has to come from the visual hints (which section, role and kind).
