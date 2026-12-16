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

Spacing in the measured library: median words between visuals is 17 in short pieces (under 1,500 words), 68 in medium and 128 in long. Summary visuals are marked on 6 visuals (5 of 33 pieces), too few yet to learn a rule for long pieces.

Stage 4 (map, choice and opening-image candidates) is neutral: the rules have reached their limit on this set. The largest remaining gaps are story type on unseen articles (5/13) and maps and diagrams the publisher used that the engine places in the wrong section or role.
