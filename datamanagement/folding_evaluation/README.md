# Folding evaluation analysis

Statistics, tables and figures for the robot folding trials (hybrid vs fold models), plus a small GUI for browsing the figures and combining them into one image for the report.

| File | What it does |
|---|---|
| `analyze.py` | Reads the results CSV, prints Markdown tables, writes every figure separately and as one overview figure |
| `viewer.py` | GUI: browse figures, pick and order some, combine them into one PNG/PDF, or rerun the analysis on a new CSV |
| `second_opinion/` | Blinded Google Form so a second person can rate the end images; see its own README |

## Requirements

System `python3` with `numpy`, `scipy`, `matplotlib`, `Pillow` and `tkinter`. If scipy is missing:

```bash
python3 -m pip install --user --break-system-packages scipy
```

## Running the analysis

```bash
python3 datamanagement/folding_evaluation/analyze.py
```

With no argument it reads `Results(Folding).csv` in this folder. To analyse another file, pass its path as the first argument.

| Option | Default | Meaning |
|---|---|---|
| `--out` | `datamanagement/folding_evaluation/figures` | Output folder for the figures |
| `--tables` | `datamanagement/folding_evaluation/tables` | Output folder for the tables |
| `--images` | `datamanagement/folding_evaluation/pictures from result` | Start and end images used by the image figures |
| `--format` | `png,pdf` | Figure formats |

Everything is written into this folder:

| Folder | Content |
|---|---|
| `figures/` | Every figure as PNG and PDF, plus `00_overview` with all panels |
| `tables/` | `all_tables.md` with every table, plus each table on its own as `NN_name.md` (paste into the report) and `NN_name.csv` (open in Excel or LibreOffice), `report_statistics.md` with the statistics written as in the report, and `statistics.md` / `statistics.csv`: one thorough table with every test (see *Statistics* below) |

The tables are also printed to the terminal.

## Using the GUI

```bash
python3 datamanagement/folding_evaluation/viewer.py
```

It opens `figures/` in this folder by default; pass another folder as an argument or use **Open folder…**.

1. Click a figure on the left to preview it. Double-click (or **Add →**) to add it to the combine list on the right.
2. Reorder with **↑ / ↓**, remove with **Remove** or the Delete key.
3. Set the number of columns, an optional title, panel letters, and whether wide figures (like the trial breakdown) get a full row.
4. **Preview combined** shows the result; **Save combined…** writes PNG, PDF or JPEG.

**Run analysis on CSV…** reruns `analyze.py` on a chosen CSV, writes into the open folder and reloads the list.

All figures are scaled to the same cell width when combined, so figures saved at the same size line up.

## Input CSV

Semicolon separated, Windows-1252 or UTF-8, decimal commas allowed. One row per trial, columns by position:

| # | Column | Notes |
|---|---|---|
| 1 | Model | e.g. `hybrid_4000`, `fold_3000` |
| 2 | Trial index | Run order |
| 3 | Shirt formation index | Starting configuration |
| 4 | Time of last interaction (s) | Exactly 200 may be capped at the 200 s limit (see Statistics) |
| 5 | Stopping condition reached | `TRUE` / `FALSE`. **Empty = trial not run yet; the row is skipped** |
| 6 | Stopping condition time (s) | `200+` = the stop never fired and the run was ended at 200 s; read as 200 |
| 7 | Grab right sleeve (0–2) | |
| 8 | Grab right bottom (0–2) | |
| 9 | Grab bottom and fold up (0–2) | |
| 10 | Fold score (0–6) | Must equal the sum of columns 7–9 (a warning is printed otherwise) |
| 11 | Finished area ratio | Mask area / area of the flat reference shirt at the final reading |
| 12 | Moved-away ratio | Area ratio after the arm moved out of view |
| 13 | Comment | |

## Statistics

The figure titles carry no statistics; every test is in `tables/statistics.md` (also `statistics.csv` and `10_statistics.md`). It has one row per test with the columns: section, the figure it belongs to, the question in plain words, test, groups with n and medians, test statistic, p, Bonferroni p within its family (×n), effect size with a bootstrap 95% CI and a magnitude label, role (main / follow-up / check) and the result in words. The notes under the table explain each column.

The fold score is ordinal (0–6), so scores are summarised with medians and IQRs and every score test is non-parametric. All p-values are two-sided.

| Question | Test | Effect size |
|---|---|---|
| Two groups (e.g. model A vs B) | Mann-Whitney U (`scipy.stats.mannwhitneyu`), permutation p (exact when all relabelings fit in 20 000) | Rank-biserial r (−1…1) |
| Three or more groups (formations) | Kruskal-Wallis H (`scipy.stats.kruskal`), permutation p | ε² = H / (N − 1) |
| Monotonic relation (time, area, run order) | Spearman ρ, permutation p | ρ |
| Success rates (a step scored 2), stop vs fold done | Chi-square test (`scipy.stats.chi2_contingency`, 2 × 2 with Yates correction), Wilson 95% CI | Difference in percentage points |
| Uncertainty of a median | Percentile bootstrap 95% CI | |
| Times with a time limit (check) | Log-rank test (`scipy.stats.logrank`), possibly capped runs right-censored | Kaplan–Meier median |

Permutation p-values are used because the samples are small and the scores have many ties, where the usual normal approximations are unreliable. The random seed is fixed, so reruns give identical numbers.

**All trials are used in every score table and figure.**

**Timing**: times are continuous, but skewed and from small samples, so they are compared with Mann–Whitney. Each run had a 200 s limit (`TIMEOUT_S` in `analyze.py`). A last interaction of exactly 200 s may have been capped at the limit, so these runs are also tested as censored (log-rank, "at least 200 s") and with them removed (Mann–Whitney); times above 200 s are real measurements. `200+` in the stop-time column means the stop never fired; those runs have no stop time. The time until the stop fired is also compared over all runs with log-rank, with runs that did not stop within 200 s censored at 200 s.

**Model comparison** is done pooled over all formations and stratified by formation (model labels permuted only within each formation, so formation differences cannot show up as a model difference), plus per formation.

**Formation difficulty**: formations are ranked by mean score (median as tie-break). Kruskal-Wallis tests the formation effect on the total score and on each step score (0–2); all formation pairs are compared with Mann-Whitney and Bonferroni-adjusted p-values (p × number of pairs).

**Start pose descriptors** come from the start images: the shirt is segmented by colour (blue pixels plus the print inside their convex hull), giving its area, centre and its mean overlap (IoU) with the other start poses. A low overlap means a pose unlike the others.

**Stop condition as a detector**: a stop counts as correct when the fold-up step scored 2. Precision = correct stops / all stops, recall = correct stops / all runs with the fold done; a chi-square test checks whether stopping is related to the fold being done at all. Trend lines in the stop-time figure are least-squares lines for the eye; the test is Spearman.

**Run-order drift** is checked with Spearman between a trial's position in its 5-trial block (same model and formation) and its score, so formation differences do not look like drift.

## Statistics explained (for writing the report)

This section explains each method in plain words: what it does, why it fits this data, and how to read and report the result. The numbers for the current results are in *Results as reported* at the end of this README and in `tables/statistics.md`.

### The data and why the tests are non-parametric

- **Fold score (0–6)** is *ordinal*: a 4 is better than a 2, but not "twice as good", and the steps between scores are not guaranteed to be equal. Means and t-tests assume equal steps, so the score is described with the **median** and **IQR** and tested with rank-based tests.
- **Small samples**: 5 trials per model and formation, 25 per model, 10 per formation. With so few values normality cannot be checked reliably, and one odd trial can move a mean a lot.
- **Many ties**: 50 trials share only 7 possible scores. Ties make the usual normal-approximation p-values unreliable, so the p-values are **permutation p-values** (see below).
- **Times** are continuous, but skewed (a few very slow runs), they fail a Shapiro–Wilk normality test, and there are only 11–12 stop times per model. They are therefore also compared with rank tests.

### Descriptive statistics

| Term | Meaning | How to write it |
|---|---|---|
| Median | The middle value when the trials are sorted. Not pulled by single extreme trials. | "median score 4" |
| IQR (interquartile range) | The range of the middle 50 % of trials (25th to 75th percentile). The box in the box plots. | "median 80 s (IQR 63–123 s)" |
| Mean | Average. Shown in some figures for orientation, but not used for testing the ordinal score. | "mean 3.6" |
| Bootstrap 95 % CI of a median | Resample the trials with replacement 10 000 times and take the median each time; the middle 95 % of those medians is the interval. Shows how uncertain the median is with n = 25. | "median 4 (95 % CI 3–5)" |
| Wilson 95 % CI of a proportion | Confidence interval for a success rate that behaves well with small n and rates near 0 % or 100 %. | "18/25 (72 %, 95 % CI 52–86 %)" |

### Mann–Whitney U (two groups)

- **Question:** Do two groups (e.g. hybrid vs fold model) tend to have different values?
- **How it works:** All values from both groups are ranked together. If one group mostly has the higher ranks, U becomes large (or small). U counts, over all pairs with one trial from each group, how often the first group's value is higher (ties count half).
- **Why here:** It only uses the order of the values, so it works for ordinal scores, skewed times, small samples and outliers. It is the rank-based alternative to the two-sample t-test.
- **Assumption:** Independent trials. The test is two-sided: it says whether the groups differ, not which is better; the medians show the direction.
- **Effect size, rank-biserial r** (−1 to 1): the share of pairs where group 1 is higher minus the share where group 2 is higher. r = +0.24 means group 1 wins 24 percentage points more of the pairwise comparisons. Rough guide: |r| ≈ 0.1 small, 0.3 medium, 0.5 large.
- **Report as:** "Mann–Whitney U = 386.5, p = 0.145, r = 0.24".

**Stratified version** ("within formation"): the model labels are only shuffled inside each formation. A model difference can then not come from one model happening to get easier formations. In this experiment each model ran every formation equally often, so both versions agree.

### Kruskal–Wallis H (three or more groups)

- **Question:** Does the formation (F1–F5) affect the score?
- **How it works:** The rank-based version of one-way ANOVA. All 50 scores are ranked; H measures how far the average rank of each formation is from the overall average rank.
- **Result tells you:** a significant H means *at least one* formation differs from the others, not which one. That is what the pairwise tests are for.
- **Effect size, ε² = H / (N − 1)** (0 to 1): the share of the rank variation explained by the formation. Rough guide: 0.01 small, 0.08 medium, 0.26 large. ε² = 0.20 is a medium-to-large effect.
- **Report as:** "Kruskal–Wallis H = 10.00, p = 0.034, ε² = 0.20". Note: ε² (epsilon squared), not ε.

### Pairwise comparisons and Bonferroni correction

- After a significant Kruskal–Wallis, every pair of formations is compared with Mann–Whitney (5 formations give 10 pairs).
- **Why correct:** each test has a 5 % chance of a false positive. With 10 tests, the chance of at least one false positive is about 40 %. **Bonferroni** multiplies each p-value by the number of tests (here 10, capped at 1), which keeps the overall false-positive risk at 5 %.
- **Trade-off:** Bonferroni is conservative. With small samples it can hide real differences, which is why "the formations differ overall" (Kruskal–Wallis) and "no single pair differs significantly" (pairwise) can both be true at the same time. It is not a contradiction: the overall test pools the evidence from all formations, the pairwise tests split it up.
- **Report as:** "pairwise Mann–Whitney comparisons with Bonferroni correction found no single formation significantly harder than another (all adjusted p ≥ 0.18)".

### Chi-square test (yes/no counts)

- **Question:** Are two yes/no variables related, e.g. "did the stop fire" and "was the fold done"; or does a step succeed more often for one model?
- **How it works:** The counts are put in a 2 × 2 table. The test calculates the counts you would *expect* in each cell if the two variables were unrelated (row total × column total / N) and measures how far the observed counts are from them. χ² is the sum of (observed − expected)² / expected; a large χ² means the variables are related. With a 2 × 2 table there is 1 degree of freedom, written χ²(1).
- **Yates correction:** for 2 × 2 tables the script uses Yates' continuity correction (the default in SciPy and R), which makes the test a little more cautious with small samples.
- **Validity:** the chi-square test is an approximation that needs every *expected* count to be at least 5. Here the smallest expected count is 5.5 (stop vs fold done) and at least 6 for the step-success tables, so the condition is met. The *observed* counts can be smaller than 5; that does not matter. If an expected count drops below 5 in a future run, the table notes it ("min. expected … < 5"), and Fisher's exact test would be the safer choice.
- **Effect size:** the difference in percentage points (pp) between the two success rates.
- **Report as:** "χ²(1) = 0.00, p = 1.000" (the value is not exactly zero but rounds to 0.00 with the Yates correction).

### Spearman's ρ (monotonic relation)

- **Question:** Do two measurements rise or fall together, e.g. stop time and fold score, or run order and score (a drift check)?
- **How it works:** Pearson correlation calculated on the ranks instead of the values. It detects any steadily increasing or decreasing relation, not only straight lines, and is not thrown off by outliers.
- **Range:** −1 (perfectly opposite) to +1 (perfectly together); 0 = no monotonic relation. Rough guide: |ρ| ≈ 0.1 weak, 0.3 moderate, 0.5 strong.
- **Drift check:** each trial's position (1–5) inside its block of five identical trials is compared with its score. A positive ρ would mean later trials scored better, for example because the shirt or the robot changed over time. ρ = +0.21, p = 0.15: no clear drift.

### Permutation p-values

- **Idea:** if the group labels did not matter, shuffling them should give results as extreme as the real one fairly often. The script shuffles the labels 20 000 times (or tries every possible arrangement when there are fewer) and the p-value is the share of shuffles with a result at least as extreme as the observed one.
- **Why here:** it makes no assumption about the shape of the distribution and handles small samples and ties correctly, where the textbook approximations for Mann–Whitney and Kruskal–Wallis can be off.
- **Reproducible:** the random seed is fixed, so rerunning gives the same p-values.
- **Report as:** "p-values were obtained by permutation (20 000 resamples)".

### Censored times and the log-rank test

- **Right-censored** means only a lower bound is known: "at least 200 s". Two cases in this data:
  - **Stop time `200+`**: the stop never fired and the run was ended at 200 s. These runs have no stop time; they are not in the stop-time plot.
  - **Last interaction of exactly 200 s** (3 runs): the run may have been ended at the limit while the robot was still moving, so the true time may be longer. Times above 200 s (204 s) are real.
- **Kaplan–Meier** estimates, at every time point, the share of runs that have not yet finished (or stopped), using the censored runs for as long as they were observed. The **Kaplan–Meier median** is the time at which half of the runs have finished; "not reached" means fewer than half did within the limit.
- **Log-rank test** compares the Kaplan–Meier curves of two groups. It is the standard test for time-to-event data with a time limit. The result is a χ² value and a p-value.
- **Why both tests:** Mann–Whitney is the main test; the log-rank test and the test with the 200 s runs removed are *checks* that the possibly capped runs do not change the conclusion. They do not.
- **Removing runs** after seeing the data biases the result (the removed runs are the slow or failed ones), so the version with runs removed is only reported as a check, never as the main result.
- **References:** Gehan, E. A. (1965), "A generalized Wilcoxon test for comparing arbitrarily singly-censored samples", *Biometrika* 52, 203–224 (Mann–Whitney/Wilcoxon for censored data). Schober, P. & Vetter, T. R. (2018), "Survival Analysis and Interpretation of Time-to-Event Data", *Anesthesia & Analgesia* 127(3), 792–798 (censoring, Kaplan–Meier, log-rank).

### Stop condition as a detector

The stop condition is treated like a classifier that should say "the fold is done":

| | Fold done (fold-up = 2) | Fold not done |
|---|---|---|
| **Stop fired** | correct stop (true positive) | premature stop (false positive) |
| **No stop** | missed (false negative) | correct no-stop (true negative) |

- **Precision** = correct stops / all stops: when the stop fires, how often is the fold actually done? (6/23 = 26 %)
- **Recall** = correct stops / all runs with the fold done: of the finished folds, how many were detected? (6/12 = 50 %)
- **A chi-square test** on the same table checks whether stopping is related to the fold being done at all (χ²(1) = 0.00, p = 1.0: no relation).

### Reading p-values and effect sizes together

- **p < 0.05** is called significant: a result this extreme would be unlikely (under 5 %) if there were no real difference.
- **p ≥ 0.05 does not mean "no difference"**. With 5–25 trials per group the tests have low *power*: a real but moderate difference can easily give p > 0.05. Write "no significant difference was found", not "the models are equal".
- **Effect sizes** show how large a difference looks regardless of sample size. A large effect with a non-significant p (for example premature vs correct stop times: r = 0.51, p = 0.07) suggests a real pattern that the sample is too small to confirm.
- All tests are two-sided.

### Limitations to mention

- Small samples: 5 trials per model and formation give low power, especially for the per-formation model comparisons.
- One shirt, one setup, fixed start poses: the results may not carry over to other garments or poses.
- Scoring was done by one person from the end images; a second, blinded rating (`second_opinion/`) can show whether the scores are reliable.
- The trials were run in blocks (all five trials of one model and formation in a row); the drift check found no clear trend within the blocks.
- Several outcomes were tested; only the pairwise formation comparisons are corrected for multiple testing, so single p-values just under 0.05 elsewhere should be read with care.

## Stopping condition classification

The stop rule (`robot_integration/robot_integration/camera/folding_stop_condition.py`) fires when the area ratio ≤ 0.65 and rectangularity ≥ 0.75 for 5 frames in a row. A trial counts as "fold done" when the fold-up step scored 2.

| Class | Rule |
|---|---|
| Stopped, fold done | Stopped and fold-up = 2 |
| Stopped too early | Stopped and fold-up < 2 |
| No stop: arm over shirt | Area ratio > 1, or the moved-away ratio is more than 0.1 below the area ratio (the arm inflated the mask) |
| No stop: area OK, shape check failed | Area ratio ≤ 0.65 but no stop, so rectangularity must have failed (it is not logged) |
| No stop: area > 0.65 | 0.65 < area ratio ≤ 1 without the arm in view |

## Trial images

`pictures from result/` holds the camera images (RGB and 16-bit depth, 1280×720) from the trials:

| Name | Content |
|---|---|
| `start_F<f>.png`, `start_F<f>_depth.png` | Starting configuration of shirt formation `f` |
| `<model>_F<f>_trial<NN>_end.png`, `..._end_depth.png` | Final state of trial `NN` (the trial index in the results CSV) |


Two trials have no end image: trial 39 (fold_3000, formation 5) and, assumed, trial 2 (hybrid_4000, formation 1). Only four formation-1 hybrid images existed for trials 1–5. They were assigned as image 1 → trial 1, 2 → 3, 3 → 4, 4 → 5. Image 4 is trial 5 with good confidence: it is the only non-stopped formation-1 trial, and every non-stopped trial ends with the arm over the shirt. The rest is a best guess. `rename_log.csv` maps every original file name to its new name; `duplicates/` holds two byte-identical copies.

## Output figures

Written to `figures/` as PNG and PDF:

| File | Shows |
|---|---|
| `00_overview` | Panels 01–27 in one figure |
| `01_start_poses` | Start image of every formation with the detected shirt and its results |
| `02_score_by_model` | Score per trial with median and bootstrap CI, model tests |
| `03_score_distribution` | Count of each score per model |
| `04_score_by_formation` | Box plots per model and formation, Kruskal-Wallis across formations |
| `05_formation_ranking` | Score distribution per formation, easiest first |
| `06_formation_pairwise` | Bonferroni-adjusted p and effect size for every pair of formations |
| `07_formation_model_heatmap` | Median and mean score per formation and model |
| `08_shirt_outlines` | Outlines of all start poses on top of each other |
| `09_step_success_by_model` | Full and partial success per step and model |
| `10_step_success_per_formation` | Full and partial success per formation and step |
| `11_trial_breakdown` | Every trial's score stacked by step |
| `12_step_transitions` | Outcome of a step given the previous step's outcome |
| `13_stop_outcomes` | Stopping-condition classes per formation and model |
| `14_stop_outcomes_models` | Stopping-condition classes per model only |
| `15_stop_outcomes_formations` | Stopping-condition classes per formation only |
| `16_stop_vs_fold_done` | 2 × 2 table: stopped or not vs fold done or not, precision, recall |
| `17_steps_at_stop` | Step outcomes of the stopped runs: what was finished when the stop fired |
| `18_stop_time_by_outcome` | Stop time of correct vs premature stops |
| `19_stop_delay` | Stop time minus time of last interaction, per model |
| `20_area_vs_score` | Area ratio vs score for runs without the arm in view |
| `21_nonstop_occlusion` | Area ratio before and after the arm moved away, non-stopped runs |
| `22_time_vs_score` | Time of last interaction vs score |
| `23_stop_time_vs_score` | Stop time vs score with linear trend per model and for both models |
| `24_timing` | Last-interaction and stop times per model |
| `25_timing_per_formation` | Last-interaction time per formation and model |
| `26_cumulative_stops` | Share of runs stopped over time, all stops and correct stops |
| `27_score_vs_order` | Score over run order, drift check |
| `28_end_images` | Grid of every end image (row = formation) with trial number and score; not in the overview |
| `29_example_end_states` | End images of the example trials in `EXAMPLE_TRIALS` (top of the image section in `analyze.py`), best score first; not in the overview |

Old numbered figures and tables are deleted on each run, so the folders always match the current version.

The section *Results as reported* at the end of this README is rewritten by `analyze.py` every time it runs on the default CSV, so the numbers there always match the tables.

## Results as reported

<!-- REPORT-STATS:START (written by analyze.py, do not edit by hand) -->
Computed from 50 trials (hybrid_4000: n = 25, fold_3000: n = 25). Regenerated on every run of `analyze.py`.

### Fold score

Since the fold score is ordinal and each condition was tested only five times, non-parametric tests were used. A Kruskal–Wallis test was used to determine whether the shirt formation affected the fold score. Across both models, the formations differed significantly (H = 10.00, p = 0.034, ε² = 0.20). Pairwise Mann–Whitney comparisons with Bonferroni correction found no single formation significantly harder than another (all adjusted p ≥ 0.18). A Mann–Whitney U test was used to determine whether the two models differed in performance. The difference was not significant (U = 386.5, p = 0.145, r = +0.24). The median score was 4 for hybrid_4000 and 3 for fold_3000 across 25 and 25 trials.

Per step, the formation effect (Kruskal–Wallis): right sleeve: H = 18.77, p < 0.001; right bottom: H = 17.61, p < 0.001; bottom + fold up: H = 7.38, p = 0.113.

### Stopping condition

The stopping condition fired in 23 of 50 runs, but the fold was finished (fold-up step scored 2) in only 6 of these (26%). A chi-square test found no relation between the stop firing and the fold being done (χ²(1) = 0.00, p = 1.000). In 21 runs the stop did not fire because the robot arm covered the shirt in the camera image.

### Timing

Each run had a limit of 200 s. In 27 runs the stopping condition never fired, and the run was ended at the limit ("200+" in the stop-time column); these runs have no stop time and are not in the stop-time row of the timing figure. The stop times that are shown are all real measurements. For the last interaction, 3 runs (2 hybrid_4000, 1 fold_3000) were recorded as exactly 200 s and may have been capped at the limit, so the last interaction time was also tested with these runs censored or removed.

Although completion time is continuous, a Mann–Whitney U test was used because the times were skewed and not normally distributed, and the samples were small. The median last interaction time was 80 s for hybrid_4000 and 88 s for fold_3000 (U = 304.5, p = 0.884, r = -0.03), and the median stop time of the stopped runs was 64 s (n = 11) and 103 s (n = 12) (U = 55.0, p = 0.523, r = -0.17).

**Checks.** Treating the 200 s last interactions as censored (log-rank test) gave χ² = 0.05, p = 0.822; removing them gave a median of 80 s vs 86 s (U = 257.5, p = 0.708, r = -0.07). Comparing how quickly the stop fired over all runs, with runs that did not stop within 200 s censored (log-rank), gave χ² = 0.07, p = 0.784.

No version shows a significant timing difference between the models.

### Which test, and why

| Data | Test | Why |
|---|---|---|
| Fold score, 2 groups (models) | Mann–Whitney U | Ordinal 0–6 score, small samples, many ties |
| Fold score, 5 groups (formations) | Kruskal–Wallis H | Same, for more than two groups |
| Formation pairs | Mann–Whitney, Bonferroni-adjusted | 10 comparisons at once; p × 10 controls false positives |
| Stop fired vs fold done, step success per model | Chi-square test (2 × 2, Yates correction) | Standard test for two yes/no variables; approximate when expected counts are below 5 |
| Times | Mann–Whitney U | Continuous, but skewed and not normal, and small samples |
| Times, check | Log-rank (Kaplan–Meier) | Treats the possibly capped 200 s runs as censored ("at least 200 s"), the standard method for time-to-event data with a time limit |
| Times, check | Mann–Whitney U, 200 s runs removed | Shows whether the possibly capped runs change the result |

All p-values are two-sided. Mann–Whitney and Kruskal–Wallis p-values are permutation p-values (fixed seed).
<!-- REPORT-STATS:END -->
