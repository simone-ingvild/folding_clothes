# Second opinion: blinded rating of the end images

A second person rates every end image on a 0–10 scale in a Google Form. They never see the model, formation or trial; a private key maps the answers back to the trials.

**New to this? Follow [TUTORIAL.md](TUTORIAL.md)** for click-by-click steps.

| File | What it does |
|---|---|
| `make_rating_set.py` | Copies the end images as `NN_CODE.jpg` in random order and writes the private `key.csv` |
| `create_form.gs` | Google Apps Script that builds the form from the uploaded images |
| `import_ratings.py` | Joins the downloaded responses with the key and compares them with your own scores |
| `output/upload/` | The images to upload (already generated: 48 trials + 3 repeats) |
| `output/key.csv` | **Private.** Code → trial mapping. Do not upload it or send it to anyone rating |

## 1. Make the image set (already done)

```bash
python3 datamanagement/folding_evaluation/second_opinion/make_rating_set.py
```

Each image gets a random 4-character code and a random position. Three images are shown twice under different codes, at least 8 pages apart, to check the rater's consistency (`--repeats`). The script refuses to overwrite an existing key, because responses collected with the old key would no longer match. Use `--force` only before anyone has rated.

## 2. Build the Google Form

1. In Google Drive, make a new folder and upload **only the files in `output/upload/`**.
2. Open the folder and copy its ID from the URL: `drive.google.com/drive/folders/<THIS PART>`.
3. Go to <https://script.google.com>, click **New project**, delete the template code and paste in all of `create_form.gs`.
4. Set `FOLDER_ID` at the top to the folder ID. Optional switches:
   - `ASK_COMMENT` (default on): an optional comment box per image.
   - `ASK_STEP_QUESTIONS` (default off): a No / Partly / Yes grid per image for "right sleeve folded in", "right bottom corner folded" and "bottom folded up". These map to your 0–2 step scores.
5. Select the function `createRatingForm` and click **Run**. Google asks for permission to manage Forms, Drive and Sheets in your account; allow it.
6. Open **Execution log**. It prints the link to send, the edit link and the responses spreadsheet.
7. Open the edit link and check that the form is **Published** (top right). Click through it once yourself, then delete your test response under **Responses**.

The form shows one image per page in the random order, with a required score on a 0–10 linear scale (one click). The instructions at the top define the scale: 0 = not folded, 5 = partly folded, 10 = neatly folded. Edit `DESCRIPTION` in the script if you want other wording. Each rater types their initials first, so several people can use the same link.

## 3. Import the responses

In the responses spreadsheet: **File → Download → Comma-separated values**. Then:

```bash
python3 datamanagement/folding_evaluation/second_opinion/import_ratings.py ~/Downloads/responses.csv
```

It prints Markdown tables and writes `output/ratings_merged.csv` (one row per rating, with the trial and your own scores). Your results CSV defaults to `../Results(Folding).csv`; use `--results` for another one.

Several response files can be passed at once. Answers from the older 0–100 form are detected (any answer above 10) and converted to the nearest 0–10 value; `rating_raw` keeps the original. `--scale 0-10|0-100|1-10` sets the scale explicitly.

| Measure | Meaning |
|---|---|
| Spearman ρ vs your 0–6 total | Do you and the rater rank the folds the same way? Main result; needs no cut-offs |
| Weighted κ (0–2) | Agreement after converting both to 0–2: rating 0–3 / 4–6 / 7–10 and your total 0–1 / 2–4 / 5–6. The cut-offs are a choice; state them with the κ |
| Repeat: mean abs. difference | How much the rater's two ratings of the same image differ |
| Median rating, fold-up done vs not | Whether the rater sees the difference your fold-up score records (Mann-Whitney) |
| Model comparison by rater | hybrid vs fold on formations 1–3, using the rater's scores |
| Agreement between raters | Spearman between each pair of raters, if more than one person rated |

Common rough guide for κ: < 0.2 slight, 0.2–0.4 fair, 0.4–0.6 moderate, 0.6–0.8 substantial, > 0.8 almost perfect agreement.

Trials without scores in your results CSV (e.g. trials still marked pending) are rated but left out of the comparison.

## 4. Deeper analysis

```bash
python3 datamanagement/folding_evaluation/second_opinion/analyze_ratings.py
```

Reads `output/responses_raw.csv` on its original scale (all raters must have used the same form) and writes tables to `tables/` and figures to `figures/` in this folder:

- inter-rater reliability: ICC (absolute agreement and consistency) and Kendall's W, with bootstrap CIs
- each rater compared with the others and with your scores
- a consensus score (mean of the raters) compared with your total and each step, plus a linear model showing which step the raters react to
- model, formation and stopping-condition outcome judged by the consensus
- the biggest disagreements, with images (`09_disagreements`)
- `tables/statistics.md` / `.csv`: every test in one table (question, test, n, statistic, p, Bonferroni p, effect size with 95% CI, magnitude, result); the figure titles carry no statistics

`--exclude AF` leaves a rater out (e.g. someone who was not blind). `--anonymise` labels raters R1, R2, … for the report.
