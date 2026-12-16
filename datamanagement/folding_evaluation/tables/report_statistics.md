## Results as reported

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
