# Folding evaluation results

50 completed trials, 0 pending, all used in every table and figure. Scores are ordinal (0–6), so medians and non-parametric tests are used throughout.


## Trials per model and formation

| Model | F1 | F2 | F3 | F4 | F5 | Total |
|:---|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 5 | 5 | 5 | 5 | 5 | 25 |
| fold_3000 | 5 | 5 | 5 | 5 | 5 | 25 |


## Fold score summary (0–6)

| Model | n | Median | Median 95% CI | IQR | Mean | Range | Score ≥5 | Score 6 |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 25 | 4.0 | 3.0–5.0 | 3.0–5.0 | 3.60 | 1–6 | 8 | 1 |
| fold_3000 | 25 | 3.0 | 2.0–4.0 | 2.0–4.0 | 2.96 | 0–6 | 4 | 2 |
| Both models | 50 | 3.0 | 3.0–4.0 | 2.0–4.0 | 3.28 | 0–6 | 12 | 3 |


## Score distribution

| Model | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|:---|---:|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 0 | 1 | 5 | 6 | 5 | 7 | 1 |
| fold_3000 | 1 | 5 | 4 | 5 | 6 | 2 | 2 |
| Both models | 1 | 6 | 9 | 11 | 11 | 9 | 3 |


## Scores per model and formation

| Formation | Model | n | Median | Mean | Scores | Stops |
|:---|:---|---:|---:|---:|:---|---:|
| F1 | hybrid_4000 | 5 | 4.0 | 4.20 | 5, 3, 4, 4, 5 | 4 |
| F1 | fold_3000 | 5 | 4.0 | 4.60 | 4, 4, 4, 5, 6 | 4 |
| F2 | hybrid_4000 | 5 | 4.0 | 3.80 | 3, 4, 2, 5, 5 | 2 |
| F2 | fold_3000 | 5 | 3.0 | 2.40 | 3, 1, 3, 2, 3 | 3 |
| F3 | hybrid_4000 | 5 | 3.0 | 3.60 | 6, 3, 2, 3, 4 | 3 |
| F3 | fold_3000 | 5 | 4.0 | 3.40 | 4, 0, 4, 3, 6 | 3 |
| F4 | hybrid_4000 | 5 | 3.0 | 3.60 | 3, 3, 2, 5, 5 | 1 |
| F4 | fold_3000 | 5 | 2.0 | 2.40 | 2, 3, 2, 1, 4 | 0 |
| F5 | hybrid_4000 | 5 | 2.0 | 2.80 | 1, 4, 2, 2, 5 | 1 |
| F5 | fold_3000 | 5 | 1.0 | 2.00 | 5, 1, 1, 2, 1 | 2 |


## Formation difficulty, easiest first (both models pooled)

| Rank | Formation | n | Median | Mean | IQR | Median hybrid_4000 | Median fold_3000 | Right sleeve full | Right bottom full | Bottom + fold up full | Score ≥5 | Stopped |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | F1 | 10 | 4.0 | 4.40 | 4.0–5.0 | 4.0 | 4.0 | 10/10 (100%) | 9/10 (90%) | 1/10 (10%) | 4 | 8/10 (80%) |
| 2 | F3 | 10 | 3.5 | 3.50 | 3.0–4.0 | 3.0 | 4.0 | 8/10 (80%) | 3/10 (30%) | 4/10 (40%) | 2 | 6/10 (60%) |
| 3 | F2 | 10 | 3.0 | 3.10 | 2.2–3.8 | 4.0 | 3.0 | 8/10 (80%) | 1/10 (10%) | 3/10 (30%) | 2 | 5/10 (50%) |
| 4 | F4 | 10 | 3.0 | 3.00 | 2.0–3.8 | 3.0 | 2.0 | 2/10 (20%) | 0/10 (0%) | 4/10 (40%) | 2 | 1/10 (10%) |
| 5 | F5 | 10 | 2.0 | 2.40 | 1.0–3.5 | 2.0 | 1.0 | 3/10 (30%) | 2/10 (20%) | 0/10 (0%) | 2 | 3/10 (30%) |


## Pairwise formation comparisons (both models pooled)

| Pair | Medians | Mann-Whitney U | p | Bonferroni-adjusted p | r |
|:---|---:|---:|---:|---:|---:|
| F1 vs F2 | 4.0 vs 3.0 | 79.5 | 0.028 | 0.285 | +0.59 |
| F1 vs F3 | 4.0 vs 3.5 | 69.0 | 0.148 | 1.000 | +0.38 |
| F1 vs F4 | 4.0 vs 3.0 | 80.0 | 0.023 | 0.229 | +0.60 |
| F1 vs F5 | 4.0 vs 2.0 | 81.5 | 0.018 | 0.182 | +0.63 |
| F2 vs F3 | 3.0 vs 3.5 | 40.5 | 0.480 | 1.000 | -0.19 |
| F2 vs F4 | 3.0 vs 3.0 | 53.0 | 0.879 | 1.000 | +0.06 |
| F2 vs F5 | 3.0 vs 2.0 | 66.5 | 0.206 | 1.000 | +0.33 |
| F3 vs F4 | 3.5 vs 3.0 | 61.5 | 0.394 | 1.000 | +0.23 |
| F3 vs F5 | 3.5 vs 2.0 | 69.0 | 0.161 | 1.000 | +0.38 |
| F4 vs F5 | 3.0 vs 2.0 | 65.0 | 0.282 | 1.000 | +0.30 |

r > 0: the first formation scores higher. Bonferroni adjustment (p × number of pairs) controls the family-wise error over all pairs.


## Start pose of the shirt (from the start images)

| Formation | Shirt area (of mattress crop) | Centre x (px) | Centre y (px) | Mean overlap with other poses (IoU) | Mean score |
|:---|---:|---:|---:|---:|---:|
| F1 | 18.1% | 589 | 342 | 0.60 | 4.40 |
| F2 | 17.5% | 591 | 338 | 0.57 | 3.10 |
| F3 | 18.3% | 589 | 294 | 0.55 | 3.50 |
| F4 | 18.4% | 559 | 346 | 0.54 | 3.00 |
| F5 | 20.3% | 483 | 371 | 0.41 | 2.40 |

Shirt found by colour segmentation of start_F*.png. Low overlap = a pose unlike the others.


## Step success by model

| Model | Step | Full (2) | Partial (1) | Fail (0) | Full success (95% CI) |
|:---|:---|---:|---:|---:|---:|
| hybrid_4000 | Right sleeve | 18 | 7 | 0 | 18/25 (72%, CI 52–86%) |
| hybrid_4000 | Right bottom | 8 | 10 | 7 | 8/25 (32%, CI 17–52%) |
| hybrid_4000 | Bottom + fold up | 5 | 11 | 9 | 5/25 (20%, CI 9–39%) |
| fold_3000 | Right sleeve | 13 | 11 | 1 | 13/25 (52%, CI 33–70%) |
| fold_3000 | Right bottom | 7 | 4 | 14 | 7/25 (28%, CI 14–48%) |
| fold_3000 | Bottom + fold up | 7 | 5 | 13 | 7/25 (28%, CI 14–48%) |


## Step outcome per formation (both models pooled, full / partial / fail)

| Formation | n | Right sleeve | Right bottom | Bottom + fold up |
|:---|---:|---:|---:|---:|
| F1 | 10 | 10 / 0 / 0 | 9 / 1 / 0 | 1 / 3 / 6 |
| F2 | 10 | 8 / 2 / 0 | 1 / 3 / 6 | 3 / 2 / 5 |
| F3 | 10 | 8 / 1 / 1 | 3 / 1 / 6 | 4 / 3 / 3 |
| F4 | 10 | 2 / 8 / 0 | 0 / 6 / 4 | 4 / 4 / 2 |
| F5 | 10 | 3 / 7 / 0 | 2 / 3 / 5 | 0 / 4 / 6 |


## Statistics

| Section | Figure | Question | Test | Groups (n) | Statistic | p | Bonferroni p (family) | Effect size | Effect 95% CI | Magnitude | Role | Result |
|:---|:---|:---|:---|:---|:---|---:|---:|:---|:---|:---|:---|:---|
| Model | 02, 03 | Do the models differ in fold score? | Mann-Whitney U (perm.) | hybrid_4000 (n=25, median 4.0) vs fold_3000 (n=25, median 3.0) | U = 386.5 | 0.145 | 0.145 (×1) | r = +0.24 | -0.08 to +0.52 | small | main | not significant |
| Model | 02, 07 | Do the models differ when compared only within each formation? | Stratified Mann-Whitney (labels permuted within formation) | hybrid_4000 vs fold_3000, 5 formations × 5 trials | – | 0.150 | – | r = +0.24 | -0.05 to +0.52 | small | check | not significant |
| Model | 07 | Do the models differ on formation F1? | Mann-Whitney U (exact perm.) | hybrid_4000 (n=5, median 4.0) vs fold_3000 (n=5, median 4.0) | U = 10.0 | 0.722 | 1.000 (×5) | r = -0.20 | -0.76 to +0.44 | small | follow-up | not significant |
| Model | 07 | Do the models differ on formation F2? | Mann-Whitney U (exact perm.) | hybrid_4000 (n=5, median 4.0) vs fold_3000 (n=5, median 3.0) | U = 20.0 | 0.143 | 0.714 (×5) | r = +0.60 | -0.08 to +1.00 | large | follow-up | not significant |
| Model | 07 | Do the models differ on formation F3? | Mann-Whitney U (exact perm.) | hybrid_4000 (n=5, median 3.0) vs fold_3000 (n=5, median 4.0) | U = 11.5 | 0.976 | 1.000 (×5) | r = -0.08 | -0.80 to +0.64 | negligible | follow-up | not significant |
| Model | 07 | Do the models differ on formation F4? | Mann-Whitney U (exact perm.) | hybrid_4000 (n=5, median 3.0) vs fold_3000 (n=5, median 2.0) | U = 19.0 | 0.214 | 1.000 (×5) | r = +0.52 | -0.16 to +1.00 | large | follow-up | not significant |
| Model | 07 | Do the models differ on formation F5? | Mann-Whitney U (exact perm.) | hybrid_4000 (n=5, median 2.0) vs fold_3000 (n=5, median 1.0) | U = 17.0 | 0.476 | 1.000 (×5) | r = +0.36 | -0.32 to +1.00 | medium | follow-up | not significant |
| Model | 09 | Do the models differ in full success on 'Right sleeve'? | Chi-square, 2 × 2, Yates | hybrid_4000 18/25 vs fold_3000 13/25 full | χ²(1) = 1.36 | 0.244 | 0.732 (×3) | Δ = +20 pp | -7 to +43 pp | medium | main | not significant |
| Model | 09 | Do the models differ in full success on 'Right bottom'? | Chi-square, 2 × 2, Yates | hybrid_4000 8/25 vs fold_3000 7/25 full | χ²(1) = 0.00 | 1.000 | 1.000 (×3) | Δ = +4 pp | -21 to +28 pp | negligible | main | not significant |
| Model | 09 | Do the models differ in full success on 'Bottom + fold up'? | Chi-square, 2 × 2, Yates | hybrid_4000 5/25 vs fold_3000 7/25 full | χ²(1) = 0.11 | 0.741 | 1.000 (×3) | Δ = -8 pp | -31 to +16 pp | small | main | not significant |
| Formation | 04, 05 | Does the formation affect the fold score (both models)? | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=10), F4 (n=10), F5 (n=10) | H(4) = 10.00 | 0.034 | 0.034 (×1) | ε² = 0.20 | 0.10 to 0.50 | medium | main | significant |
| Formation | 04 | Does the formation affect the fold score for hybrid_4000? | Kruskal-Wallis H (perm.) | F1 (n=5), F2 (n=5), F3 (n=5), F4 (n=5), F5 (n=5) | H(4) = 2.75 | 0.633 | 1.000 (×2) | ε² = 0.11 | 0.05 to 0.57 | medium | follow-up | not significant |
| Formation | 04 | Does the formation affect the fold score for fold_3000? | Kruskal-Wallis H (perm.) | F1 (n=5), F2 (n=5), F3 (n=5), F4 (n=5), F5 (n=5) | H(4) = 8.94 | 0.049 | 0.099 (×2) | ε² = 0.37 | 0.25 to 0.83 | large | follow-up | p < 0.05 before correction only |
| Formation | 10 | Does the formation affect the 'Right sleeve' step score (0–2)? | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=10), F4 (n=10), F5 (n=10) | H(4) = 18.77 | <0.001 | 0.001 (×3) | ε² = 0.38 | 0.23 to 0.70 | large | main | significant |
| Formation | 10 | Does the formation affect the 'Right bottom' step score (0–2)? | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=10), F4 (n=10), F5 (n=10) | H(4) = 17.61 | <0.001 | 0.001 (×3) | ε² = 0.36 | 0.27 to 0.57 | large | main | significant |
| Formation | 10 | Does the formation affect the 'Bottom + fold up' step score (0–2)? | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=10), F4 (n=10), F5 (n=10) | H(4) = 7.38 | 0.113 | 0.338 (×3) | ε² = 0.15 | 0.06 to 0.43 | medium | main | not significant |
| Formation pairs | 06 | Does F1 differ from F2? | Mann-Whitney U (perm.) | F1 (n=10, median 4.0) vs F2 (n=10, median 3.0) | U = 79.5 | 0.028 | 0.285 (×10) | r = +0.59 | +0.14 to +0.94 | large | main | p < 0.05 before correction only (F1 higher) |
| Formation pairs | 06 | Does F1 differ from F3? | Mann-Whitney U (perm.) | F1 (n=10, median 4.0) vs F3 (n=10, median 3.5) | U = 69.0 | 0.148 | 1.000 (×10) | r = +0.38 | -0.11 to +0.81 | medium | main | not significant |
| Formation pairs | 06 | Does F1 differ from F4? | Mann-Whitney U (perm.) | F1 (n=10, median 4.0) vs F4 (n=10, median 3.0) | U = 80.0 | 0.023 | 0.229 (×10) | r = +0.60 | +0.17 to +0.94 | large | main | p < 0.05 before correction only (F1 higher) |
| Formation pairs | 06 | Does F1 differ from F5? | Mann-Whitney U (perm.) | F1 (n=10, median 4.0) vs F5 (n=10, median 2.0) | U = 81.5 | 0.018 | 0.182 (×10) | r = +0.63 | +0.18 to +0.96 | large | main | p < 0.05 before correction only (F1 higher) |
| Formation pairs | 06 | Does F2 differ from F3? | Mann-Whitney U (perm.) | F2 (n=10, median 3.0) vs F3 (n=10, median 3.5) | U = 40.5 | 0.480 | 1.000 (×10) | r = -0.19 | -0.69 to +0.32 | small | main | not significant |
| Formation pairs | 06 | Does F2 differ from F4? | Mann-Whitney U (perm.) | F2 (n=10, median 3.0) vs F4 (n=10, median 3.0) | U = 53.0 | 0.879 | 1.000 (×10) | r = +0.06 | -0.44 to +0.54 | negligible | main | not significant |
| Formation pairs | 06 | Does F2 differ from F5? | Mann-Whitney U (perm.) | F2 (n=10, median 3.0) vs F5 (n=10, median 2.0) | U = 66.5 | 0.206 | 1.000 (×10) | r = +0.33 | -0.19 to +0.79 | medium | main | not significant |
| Formation pairs | 06 | Does F3 differ from F4? | Mann-Whitney U (perm.) | F3 (n=10, median 3.5) vs F4 (n=10, median 3.0) | U = 61.5 | 0.394 | 1.000 (×10) | r = +0.23 | -0.24 to +0.69 | small | main | not significant |
| Formation pairs | 06 | Does F3 differ from F5? | Mann-Whitney U (perm.) | F3 (n=10, median 3.5) vs F5 (n=10, median 2.0) | U = 69.0 | 0.161 | 1.000 (×10) | r = +0.38 | -0.16 to +0.84 | medium | main | not significant |
| Formation pairs | 06 | Does F4 differ from F5? | Mann-Whitney U (perm.) | F4 (n=10, median 3.0) vs F5 (n=10, median 2.0) | U = 65.0 | 0.282 | 1.000 (×10) | r = +0.30 | -0.22 to +0.77 | medium | main | not significant |
| Steps | 12 | Does success on 'Right sleeve' go with success on 'Right bottom'? | Spearman rank correlation (perm.) | all trials, step scores 0–2 (n=50) | ρ = +0.52 | <0.001 | <0.001 (×2) | ρ = +0.52 | +0.31 to +0.70 | large | main | significant |
| Steps | 12 | Does success on 'Right bottom' go with success on 'Bottom + fold up'? | Spearman rank correlation (perm.) | all trials, step scores 0–2 (n=50) | ρ = -0.00 | 0.986 | 1.000 (×2) | ρ = -0.00 | -0.27 to +0.26 | negligible | main | not significant |
| Stopping condition | 16 | Is the fold more often done when the stop fires? | Chi-square, 2 × 2, Yates | stopped 6/23 vs not stopped 6/27 with fold done | χ²(1) = 0.00 | 1.000 | 1.000 (×8) | Δ = +4 pp | -19 to +27 pp | negligible | main | not significant |
| Stopping condition | 13 | Do stopped runs have a higher fold score? | Mann-Whitney U (perm.) | stopped (n=23, median 4.0) vs not stopped (n=27, median 3.0) | U = 419.5 | 0.026 | 0.211 (×8) | r = +0.35 | +0.05 to +0.63 | medium | main | p < 0.05 before correction only (stopped higher) |
| Stopping condition | 14 | Does the stop fire equally often for both models? | Chi-square, 2 × 2, Yates | hybrid_4000 11/25 vs fold_3000 12/25 stopped | χ²(1) = 0.00 | 1.000 | 1.000 (×8) | Δ = -4 pp | -29 to +22 pp | negligible | main | not significant |
| Stopping condition | 14 | Are stops equally often premature for both models? | Chi-square, 2 × 2, Yates (min. expected 2.9 < 5) | hybrid_4000 9/11 vs fold_3000 8/12 premature | χ²(1) = 0.12 | 0.725 | 1.000 (×8) | Δ = +15 pp | -20 to +46 pp | medium | main | not significant |
| Stopping condition | 15 | Does the stop rate differ between formations? | Chi-square, 2 × 5 (min. expected 4.6 < 5) | stopped / not stopped per group — F1: 8/2; F2: 5/5; F3: 6/4; F4: 1/9; F5: 3/7 | χ²(4) = 11.76 | 0.019 | 0.154 (×8) | V = +0.48 | – | medium | main | p < 0.05 before correction only |
| Stopping condition | 18 | Do premature stops fire earlier than correct stops? | Mann-Whitney U (perm.) | fold done (n=6, median 130.8 s) vs premature (n=17, median 63.4 s) | U = 77.0 | 0.070 | 0.563 (×8) | r = +0.51 | +0.10 to +0.86 | large | main | not significant |
| Stopping condition | 19 | Does the stop come after the robot's last action? | Wilcoxon signed-rank (stop time − last interaction vs 0) | stopped runs (n=23, median delay +2.1 s, 4 > 20 s) | W = 43.0 | 0.004 | 0.031 (×8) | r = +0.48 | – | medium | main | significant: the stop usually comes after the last action |
| Stopping condition | 20 | Does the final area ratio predict the fold score (stopped runs)? | Spearman rank correlation (perm.) | stopped runs (n=23) | ρ = -0.03 | 0.886 | 1.000 (×8) | ρ = -0.03 | -0.51 to +0.42 | negligible | main | not significant |
| Timing | 22 | Do longer runs fold better? | Spearman rank correlation (perm.) | all runs, last interaction (n=50) | ρ = +0.11 | 0.445 | 1.000 (×6) | ρ = +0.11 | -0.18 to +0.38 | small | main | not significant |
| Timing | 23 | Do later stops go with better folds (both models)? | Spearman rank correlation (perm.) | stopped runs (n=23) | ρ = +0.31 | 0.153 | 0.916 (×6) | ρ = +0.31 | -0.11 to +0.64 | medium | main | not significant |
| Timing | 23 | Do later stops go with better folds (hybrid_4000)? | Spearman rank correlation (perm.) | stopped runs, hybrid_4000 (n=11) | ρ = +0.13 | 0.693 | 1.000 (×2) | ρ = +0.13 | -0.44 to +0.65 | small | follow-up | not significant |
| Timing | 23 | Do later stops go with better folds (fold_3000)? | Spearman rank correlation (perm.) | stopped runs, fold_3000 (n=12) | ρ = +0.44 | 0.158 | 0.317 (×2) | ρ = +0.44 | -0.16 to +0.86 | medium | follow-up | not significant |
| Timing | 24 | Do the models differ in last interaction time? | Mann-Whitney U (perm.) | hybrid_4000 (n=25, median 80.0 s) vs fold_3000 (n=25, median 88.0 s) | U = 304.5 | 0.884 | 1.000 (×6) | r = -0.03 | -0.33 to +0.29 | negligible | main | not significant |
| Timing | 24 | Same, runs at 200 s removed | Mann-Whitney U (perm.) | hybrid_4000 (n=23, median 80.0 s) vs fold_3000 (n=24, median 85.5 s) | U = 257.5 | 0.708 | – | r = -0.07 | -0.39 to +0.28 | negligible | check | not significant |
| Timing | 24, 26 | Same, runs at 200 s censored | Log-rank (Kaplan-Meier) | hybrid_4000 (23/25 finished) vs fold_3000 (24/25 finished) | χ²(1) = 0.05 | 0.822 | – | KM median 80 s vs 88 s | – |  | check | not significant |
| Timing | 24, 26 | Do the models differ in time to stop (no stop within 200 s censored)? | Log-rank (Kaplan-Meier) | hybrid_4000 (11/25 stopped) vs fold_3000 (10/25 stopped) | χ²(1) = 0.07 | 0.784 | 1.000 (×6) | KM median not reached vs not reached | – |  | main | not significant |
| Timing | 24 | Do the models differ in stop time (stopped runs)? | Mann-Whitney U (perm.) | hybrid_4000 (n=11, median 63.9 s) vs fold_3000 (n=12, median 103.4 s) | U = 55.0 | 0.523 | 1.000 (×6) | r = -0.17 | -0.64 to +0.33 | small | main | not significant |
| Timing | 25 | Does the last interaction time differ between formations? | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=10), F4 (n=10), F5 (n=10) | H(4) = 8.00 | 0.090 | 0.538 (×6) | ε² = 0.16 | 0.06 to 0.43 | medium | main | not significant |
| Timing | 25 | Same, runs at 200 s removed | Kruskal-Wallis H (perm.) | F1 (n=10), F2 (n=10), F3 (n=9), F4 (n=9), F5 (n=9) | H(4) = 6.93 | 0.134 | – | ε² = 0.15 | 0.06 to 0.44 | medium | check | not significant |
| Drift | 27 | Does the score change within each block of 5 trials (learning or wear)? | Spearman rank correlation (perm.) | all trials, position 1–5 within model × formation (n=50) | ρ = +0.21 | 0.154 | 0.154 (×1) | ρ = +0.21 | -0.11 to +0.50 | small | main | not significant |

**How to read this table.** One row per test. *Figure* is the figure the test belongs to. *Role*: main = the test that answers the question; follow-up = the same question split into subgroups; check = the same question with another method or with the possibly capped runs handled differently. *Bonferroni p (family)* multiplies p by the number of main/follow-up tests in the same family (shown as ×n), so a family of related tests keeps a 5% overall false-positive rate; checks are not corrected. Formation pairs use their own family of 10. *Result* uses the corrected p when there is one.

**Effect sizes.** r = rank-biserial correlation (share of pairs where the first group ranks higher minus the share where it ranks lower; −1 to 1). ε² = share of rank variance explained by the grouping. ρ = Spearman rank correlation. Δ = difference in proportions in percentage points, CI by Newcombe's hybrid score method. V = Cramér's V. KM median = Kaplan-Meier median time ('not reached' when under half the runs had the event). Effect 95% CIs for r, ε² and ρ are percentile bootstrap intervals (2000 resamples, fixed seed). Magnitude labels: r, ρ, V: <0.1 negligible, <0.3 small, <0.5 medium, else large; ε²: <0.01, <0.08, <0.26; Δ: <5, <15, <30 pp.

**p-values** are two-sided. Mann-Whitney, Kruskal-Wallis and Spearman p-values are permutation p-values (20000 resamples or exact). Chi-square tests on 2 × 2 tables use Yates' correction; with expected counts below 5 (noted in the Test column) the chi-square p-value is approximate.


## Stopping condition outcomes

| Group | n | Stopped, fold done | Stopped too early | No stop: arm over shirt | No stop: area OK, shape check failed | No stop: area > 0.65 | Premature share of stops |
|:---|---:|---:|---:|---:|---:|---:|---:|
| F1 | 10 | 1 | 7 | 2 | 0 | 0 | 7/8 (88%, CI 53–98%) |
| F2 | 10 | 1 | 4 | 5 | 0 | 0 | 4/5 (80%, CI 38–96%) |
| F3 | 10 | 3 | 3 | 4 | 0 | 0 | 3/6 (50%, CI 19–81%) |
| F4 | 10 | 1 | 0 | 7 | 2 | 0 | 0/1 (0%, CI 0–79%) |
| F5 | 10 | 0 | 3 | 3 | 1 | 3 | 3/3 (100%, CI 44–100%) |
| hybrid_4000 | 25 | 2 | 9 | 13 | 1 | 0 | 9/11 (82%, CI 52–95%) |
| fold_3000 | 25 | 4 | 8 | 8 | 2 | 3 | 8/12 (67%, CI 39–86%) |
| All | 50 | 6 | 17 | 21 | 3 | 3 | 17/23 (74%, CI 54–87%) |


### Stop condition as a detector of a finished fold

| Group | n | Stopped, fold done | Stopped, not done (premature) | Not stopped, fold done (missed) | Not stopped, not done | Precision (done when stopped) | Recall (stopped when done) |
|:---|---:|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 25 | 2 | 9 | 3 | 11 | 2/11 (18%, CI 5–48%) | 2/5 (40%, CI 12–77%) |
| fold_3000 | 25 | 4 | 8 | 3 | 10 | 4/12 (33%, CI 14–61%) | 4/7 (57%, CI 25–84%) |
| All | 50 | 6 | 17 | 6 | 21 | 6/23 (26%, CI 13–46%) | 6/12 (50%, CI 25–75%) |


### Premature stops

| Model | Trial | Formation | Score | Steps (sleeve/bottom/fold-up) | Stop time (s) | Last interaction (s) | Delay (s) | Area ratio |
|:---|---:|:---|---:|:---|---:|---:|---:|---:|
| hybrid_4000 | 1 | F1 | 5 | 2/2/1 | 59.4 | 59 | +0.4 | 0.610 |
| hybrid_4000 | 2 | F1 | 3 | 2/1/0 | 38.0 | 44 | -6.0 | 0.548 |
| hybrid_4000 | 3 | F1 | 4 | 2/2/0 | 41.3 | 40 | +1.3 | 0.290 |
| hybrid_4000 | 4 | F1 | 4 | 2/2/0 | 36.1 | 37 | -0.9 | 0.429 |
| hybrid_4000 | 6 | F2 | 3 | 2/1/0 | 182.7 | 136 | +46.7 | 0.340 |
| hybrid_4000 | 12 | F3 | 3 | 2/0/1 | 63.4 | 56 | +7.4 | 0.403 |
| hybrid_4000 | 13 | F3 | 2 | 1/0/1 | 63.9 | 64 | -0.1 | 0.318 |
| hybrid_4000 | 15 | F3 | 4 | 2/2/0 | 80.7 | 80 | +0.7 | 0.262 |
| fold_3000 | 16 | F1 | 4 | 2/2/0 | 58.3 | 54 | +4.3 | 0.261 |
| fold_3000 | 17 | F1 | 4 | 2/2/0 | 53.2 | 51 | +2.2 | 0.289 |
| fold_3000 | 18 | F1 | 4 | 2/2/0 | 121.0 | 120 | +1.0 | 0.305 |
| fold_3000 | 22 | F2 | 1 | 1/0/0 | 94.3 | 88 | +6.3 | 0.248 |
| fold_3000 | 24 | F2 | 2 | 2/0/0 | 37.5 | 37 | +0.5 | 0.617 |
| fold_3000 | 25 | F2 | 3 | 2/1/0 | 37.6 | 41 | -3.4 | 0.546 |
| fold_3000 | 36 | F5 | 5 | 2/2/1 | 203.4 | 204 | -0.6 | 0.355 |
| fold_3000 | 39 | F5 | 2 | 1/1/0 | 123.0 | 56 | +67.0 | 0.225 |
| hybrid_4000 | 47 | F5 | 4 | 2/1/1 | 183.3 | 112 | +71.3 | 0.349 |


### Non-stopped runs

| Model | Trial | Formation | Score | Fold-up | Area ratio | Moved-away ratio | Class | Comment |
|:---|---:|:---|---:|---:|---:|---:|:---|:---|
| hybrid_4000 | 5 | F1 | 5 | 1 | 2.796 | 0.303 | No stop: arm over shirt | Moved away ratio |
| hybrid_4000 | 7 | F2 | 4 | 2 | 3.518 | 0.279 | No stop: arm over shirt |  |
| hybrid_4000 | 8 | F2 | 2 | 0 | 2.388 | 0.453 | No stop: arm over shirt |  |
| hybrid_4000 | 10 | F2 | 5 | 1 | 3.363 | 0.324 | No stop: arm over shirt |  |
| hybrid_4000 | 11 | F3 | 6 | 2 | 2.189 | 0.359 | No stop: arm over shirt |  |
| hybrid_4000 | 14 | F3 | 3 | 0 | 1.503 | 0.404 | No stop: arm over shirt |  |
| fold_3000 | 19 | F1 | 5 | 1 | 3.287 | 0.314 | No stop: arm over shirt |  |
| fold_3000 | 21 | F2 | 3 | 2 | 2.742 | 0.260 | No stop: arm over shirt |  |
| fold_3000 | 23 | F2 | 3 | 1 | 2.710 | 0.307 | No stop: arm over shirt |  |
| fold_3000 | 27 | F3 | 0 | 0 | 2.089 | 0.931 | No stop: arm over shirt |  |
| fold_3000 | 29 | F3 | 3 | 1 | 2.579 | 0.400 | No stop: arm over shirt |  |
| fold_3000 | 31 | F4 | 2 | 1 | 2.626 | – | No stop: arm over shirt | Grapped the matress. Forgot to move away |
| fold_3000 | 32 | F4 | 3 | 2 | 0.407 | – | No stop: area OK, shape check failed |  |
| fold_3000 | 33 | F4 | 2 | 0 | 2.021 | – | No stop: arm over shirt | forgot to add other numbers |
| fold_3000 | 34 | F4 | 1 | 0 | 0.880 | 0.409 | No stop: arm over shirt |  |
| fold_3000 | 35 | F4 | 4 | 2 | 0.549 | – | No stop: area OK, shape check failed |  |
| fold_3000 | 37 | F5 | 1 | 0 | 0.720 | 0.675 | No stop: area > 0.65 |  |
| fold_3000 | 38 | F5 | 1 | 0 | 0.656 | 0.664 | No stop: area > 0.65 |  |
| fold_3000 | 40 | F5 | 1 | 0 | 0.651 | 0.672 | No stop: area > 0.65 |  |
| hybrid_4000 | 41 | F4 | 3 | 1 | 3.891 | 2.467 | No stop: arm over shirt |  |
| hybrid_4000 | 42 | F4 | 3 | 1 | 2.413 | 0.378 | No stop: arm over shirt |  |
| hybrid_4000 | 43 | F4 | 2 | 1 | 0.684 | 0.411 | No stop: arm over shirt |  |
| hybrid_4000 | 45 | F4 | 5 | 2 | 3.306 | 0.280 | No stop: arm over shirt |  |
| hybrid_4000 | 46 | F5 | 1 | 0 | 0.673 | 0.486 | No stop: arm over shirt |  |
| hybrid_4000 | 48 | F5 | 2 | 1 | 3.601 | 1.904 | No stop: arm over shirt |  |
| hybrid_4000 | 49 | F5 | 2 | 0 | 1.839 | 0.626 | No stop: arm over shirt |  |
| hybrid_4000 | 50 | F5 | 5 | 1 | 0.338 | 0.597 | No stop: area OK, shape check failed |  |


## Timing (seconds), all runs

| Model | n | Last interaction at 200 s (possibly capped) | Median last interaction | IQR last interaction | Stops | Median stop time | Stop time range | Median last interaction (score ≥5) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 25 | 2 | 80 | 63–123 | 11 | 64 | 36–183 | 99 |
| fold_3000 | 25 | 1 | 88 | 63–130 | 12 | 103 | 38–203 | 152 |


## Timing (seconds), runs with last interaction at 200 s removed

| Model | n | Last interaction at 200 s (possibly capped) | Median last interaction | IQR last interaction | Stops | Median stop time | Stop time range | Median last interaction (score ≥5) |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|
| hybrid_4000 | 23 | 2 | 80 | 61–116 | 11 | 64 | 36–183 | 99 |
| fold_3000 | 24 | 1 | 86 | 62–122 | 12 | 103 | 38–203 | 152 |

Removing the runs at 200 s drops the slowest runs, so these medians are biased towards faster times.


## Timing per formation (seconds)

| Formation | Median last interaction hybrid_4000 | Median stop time hybrid_4000 | Median last interaction fold_3000 | Median stop time fold_3000 |
|:---|---:|---:|---:|---:|
| F1 | 44 | 40 (n=4) | 72 | 69 (n=4) |
| F2 | 80 | 132 (n=2) | 88 | 38 (n=3) |
| F3 | 80 | 64 (n=3) | 165 | 164 (n=3) |
| F4 | 125 | 149 (n=1) | 71 | – |
| F5 | 112 | 183 (n=1) | 67 | 163 (n=2) |
