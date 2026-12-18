# Second-opinion ratings: analysis

10 raters (SL, JSL, WV, AF, CSL, IMSF, RB, RRJ, EPB, Sbm), 48 trials rated by everyone, scale 0–100. Consensus = mean of the raters' ratings of a trial.


## Raters

| Rater | Mean | Median | SD | Range | Distinct values | Spearman vs your total (p) | Spearman vs mean of other raters (p) | Agrees most with (ρ) | Agrees least with (ρ) | Repeat: mean abs. difference |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SL | 64.9 | 72 | 28.0 | 0–100 | 14 | +0.33 (0.026) | +0.80 (<0.001) | EPB (+0.75) | RB (+0.60) | 15.0 (n=3) |
| JSL | 61.5 | 65 | 20.2 | 0–95 | 14 | +0.29 (0.044) | +0.71 (<0.001) | Sbm (+0.72) | RB (+0.41) | 1.7 (n=3) |
| WV | 51.4 | 58 | 29.0 | 0–95 | 23 | +0.32 (0.028) | +0.77 (<0.001) | RRJ (+0.77) | CSL (+0.48) | 11.3 (n=3) |
| AF | 55.0 | 55 | 22.7 | 0–96 | 20 | +0.63 (<0.001) | +0.83 (<0.001) | IMSF (+0.76) | JSL (+0.59) | 8.7 (n=3) |
| CSL | 58.0 | 50 | 28.3 | 0–100 | 16 | +0.48 (<0.001) | +0.65 (<0.001) | IMSF (+0.69) | JSL (+0.41) | 18.7 (n=3) |
| IMSF | 51.0 | 50 | 20.7 | 0–100 | 12 | +0.47 (<0.001) | +0.81 (<0.001) | AF (+0.76) | JSL (+0.58) | 8.3 (n=3) |
| RB | 50.0 | 50 | 19.2 | 0–90 | 15 | +0.45 (0.002) | +0.74 (<0.001) | AF (+0.73) | JSL (+0.41) | 1.7 (n=3) |
| RRJ | 26.6 | 25 | 20.1 | 0–65 | 13 | +0.24 (0.106) | +0.80 (<0.001) | Sbm (+0.77) | CSL (+0.45) | 11.7 (n=3) |
| EPB | 25.4 | 25 | 14.3 | 0–65 | 13 | +0.39 (0.006) | +0.85 (<0.001) | SL (+0.75) | JSL (+0.65) | 10.0 (n=3) |
| Sbm | 21.1 | 15 | 17.6 | 0–60 | 19 | +0.48 (0.001) | +0.84 (<0.001) | RRJ (+0.77) | CSL (+0.53) | 12.0 (n=3) |

Agrees most / least with: the other rater with the highest / lowest Spearman ρ (same ranking of the trials). All pairs are listed in *Rater pairs*, strongest agreement first.

Do raters differ in level? Friedman χ² = 242.7, p < 0.001 (a significant result means some raters are generally stricter or more lenient).


## Inter-rater reliability

| Measure | Meaning | Value | 95% CI (bootstrap) | Interpretation (Koo & Li) |
|:---|---:|---:|---:|---:|
| ICC(2,1) | single rater, absolute agreement | 0.40 | 0.28–0.50 | poor |
| ICC(2,k) | mean of 10 raters, absolute agreement | 0.87 | 0.80–0.91 | good |
| ICC(3,1) | single rater, consistency | 0.61 | 0.48–0.70 | moderate |
| ICC(3,k) | mean of 10 raters, consistency | 0.94 | 0.90–0.96 | excellent |
| Kendall's W | rank agreement of 10 raters (p <0.001) | 0.68 | 0.57–0.77 |  |

Absolute agreement penalises a rater who is generally stricter; consistency only asks whether the raters order the trials the same way. The k-rater ICC is the reliability of the consensus score.


## Rater pairs

| Rater A | Rater B | Spearman ρ | p (permutation) | p (analytic) | Bonferroni p (analytic, ×45) | Mean abs. difference (points) |
|:---|---:|---:|---:|---:|---:|---:|
| WV | RRJ | +0.77 | <0.001 | 1.8 × 10⁻¹⁰ | 8.3 × 10⁻⁹ | 26.7 |
| RRJ | Sbm | +0.77 | <0.001 | 1.3 × 10⁻¹⁰ | 5.9 × 10⁻⁹ | 11.6 |
| AF | IMSF | +0.76 | <0.001 | 2.5 × 10⁻¹⁰ | 1.1 × 10⁻⁸ | 11.4 |
| SL | EPB | +0.75 | <0.001 | 1.1 × 10⁻⁹ | 5.0 × 10⁻⁸ | 39.5 |
| WV | EPB | +0.74 | <0.001 | 1.9 × 10⁻⁹ | 8.4 × 10⁻⁸ | 29.3 |
| AF | RB | +0.73 | <0.001 | 3.4 × 10⁻⁹ | 1.5 × 10⁻⁷ | 13.3 |
| RRJ | EPB | +0.73 | <0.001 | 3.5 × 10⁻⁹ | 1.6 × 10⁻⁷ | 11.6 |
| SL | IMSF | +0.72 | <0.001 | 6.8 × 10⁻⁹ | 3.0 × 10⁻⁷ | 18.4 |
| JSL | Sbm | +0.72 | <0.001 | 5.8 × 10⁻⁹ | 2.6 × 10⁻⁷ | 40.4 |
| SL | WV | +0.71 | <0.001 | 1.9 × 10⁻⁸ | 8.4 × 10⁻⁷ | 17.7 |
| EPB | Sbm | +0.71 | <0.001 | 1.8 × 10⁻⁸ | 7.9 × 10⁻⁷ | 11.1 |
| WV | Sbm | +0.70 | <0.001 | 3.7 × 10⁻⁸ | 1.7 × 10⁻⁶ | 30.7 |
| AF | Sbm | +0.70 | <0.001 | 2.7 × 10⁻⁸ | 1.2 × 10⁻⁶ | 33.9 |
| RB | EPB | +0.70 | <0.001 | 3.0 × 10⁻⁸ | 1.4 × 10⁻⁶ | 26.9 |
| SL | JSL | +0.69 | <0.001 | 5.0 × 10⁻⁸ | 2.3 × 10⁻⁶ | 13.9 |
| SL | RRJ | +0.69 | <0.001 | 5.8 × 10⁻⁸ | 2.6 × 10⁻⁶ | 38.3 |
| CSL | IMSF | +0.69 | <0.001 | 5.7 × 10⁻⁸ | 2.6 × 10⁻⁶ | 15.5 |
| AF | EPB | +0.68 | <0.001 | 1.2 × 10⁻⁷ | 5.5 × 10⁻⁶ | 30.2 |
| CSL | EPB | +0.68 | <0.001 | 1.2 × 10⁻⁷ | 5.3 × 10⁻⁶ | 32.6 |
| IMSF | RRJ | +0.68 | <0.001 | 1.0 × 10⁻⁷ | 4.6 × 10⁻⁶ | 24.7 |
| JSL | RRJ | +0.67 | <0.001 | 2.1 × 10⁻⁷ | 9.2 × 10⁻⁶ | 35.8 |
| SL | CSL | +0.66 | <0.001 | 3.4 × 10⁻⁷ | 1.5 × 10⁻⁵ | 20.2 |
| SL | Sbm | +0.66 | <0.001 | 3.0 × 10⁻⁷ | 1.4 × 10⁻⁵ | 43.8 |
| AF | CSL | +0.66 | <0.001 | 3.3 × 10⁻⁷ | 1.5 × 10⁻⁵ | 17.8 |
| AF | RRJ | +0.66 | <0.001 | 2.5 × 10⁻⁷ | 1.1 × 10⁻⁵ | 29.0 |
| IMSF | RB | +0.66 | <0.001 | 3.8 × 10⁻⁷ | 1.7 × 10⁻⁵ | 12.7 |
| IMSF | Sbm | +0.66 | <0.001 | 4.0 × 10⁻⁷ | 1.8 × 10⁻⁵ | 30.4 |
| SL | AF | +0.65 | <0.001 | 4.7 × 10⁻⁷ | 2.1 × 10⁻⁵ | 18.0 |
| JSL | EPB | +0.65 | <0.001 | 5.8 × 10⁻⁷ | 2.6 × 10⁻⁵ | 36.1 |
| WV | AF | +0.65 | <0.001 | 7.1 × 10⁻⁷ | 3.2 × 10⁻⁵ | 18.1 |
| IMSF | EPB | +0.65 | <0.001 | 5.0 × 10⁻⁷ | 2.2 × 10⁻⁵ | 26.0 |
| CSL | RB | +0.63 | <0.001 | 1.8 × 10⁻⁶ | 8.0 × 10⁻⁵ | 19.3 |
| SL | RB | +0.60 | <0.001 | 6.9 × 10⁻⁶ | 3.1 × 10⁻⁴ | 21.1 |
| JSL | WV | +0.60 | <0.001 | 7.2 × 10⁻⁶ | 3.2 × 10⁻⁴ | 19.6 |
| JSL | AF | +0.59 | <0.001 | 1.2 × 10⁻⁵ | 5.5 × 10⁻⁴ | 16.2 |
| WV | IMSF | +0.59 | <0.001 | 1.0 × 10⁻⁵ | 4.6 × 10⁻⁴ | 18.6 |
| WV | RB | +0.59 | <0.001 | 9.6 × 10⁻⁶ | 4.3 × 10⁻⁴ | 21.1 |
| JSL | IMSF | +0.58 | <0.001 | 1.5 × 10⁻⁵ | 6.6 × 10⁻⁴ | 16.6 |
| RB | RRJ | +0.58 | <0.001 | 1.3 × 10⁻⁵ | 6.1 × 10⁻⁴ | 24.9 |
| RB | Sbm | +0.57 | <0.001 | 2.4 × 10⁻⁵ | 0.0011 | 30.6 |
| CSL | Sbm | +0.53 | <0.001 | 1.0 × 10⁻⁴ | 0.0046 | 37.4 |
| WV | CSL | +0.48 | <0.001 | 5.8 × 10⁻⁴ | 0.0262 | 24.1 |
| CSL | RRJ | +0.45 | 0.002 | 0.0014 | 0.0628 | 32.7 |
| JSL | CSL | +0.41 | 0.004 | 0.0039 | 0.1750 | 23.0 |
| JSL | RB | +0.41 | 0.004 | 0.0040 | 0.1784 | 18.2 |

Strongest agreement first. The permutation p cannot go below 1/20 001 (≈ 0.00005), so it shows <0.001; the analytic p (t-approximation for Spearman ρ, scipy.stats.spearmanr) gives the full resolution, e.g. 3.2 × 10⁻⁹. Bonferroni multiplies it by the number of pairs.


## Agreement ranking per rater

| Rater | Most | 2. | 3. | 4. | 5. | 6. | 7. | 8. | Least |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SL | EPB (+0.75) | IMSF (+0.72) | WV (+0.71) | JSL (+0.69) | RRJ (+0.69) | Sbm (+0.66) | CSL (+0.66) | AF (+0.65) | RB (+0.60) |
| JSL | Sbm (+0.72) | SL (+0.69) | RRJ (+0.67) | EPB (+0.65) | WV (+0.60) | AF (+0.59) | IMSF (+0.58) | CSL (+0.41) | RB (+0.41) |
| WV | RRJ (+0.77) | EPB (+0.74) | SL (+0.71) | Sbm (+0.70) | AF (+0.65) | JSL (+0.60) | RB (+0.59) | IMSF (+0.59) | CSL (+0.48) |
| AF | IMSF (+0.76) | RB (+0.73) | Sbm (+0.70) | EPB (+0.68) | RRJ (+0.66) | CSL (+0.66) | SL (+0.65) | WV (+0.65) | JSL (+0.59) |
| CSL | IMSF (+0.69) | EPB (+0.68) | AF (+0.66) | SL (+0.66) | RB (+0.63) | Sbm (+0.53) | WV (+0.48) | RRJ (+0.45) | JSL (+0.41) |
| IMSF | AF (+0.76) | SL (+0.72) | CSL (+0.69) | RRJ (+0.68) | RB (+0.66) | Sbm (+0.66) | EPB (+0.65) | WV (+0.59) | JSL (+0.58) |
| RB | AF (+0.73) | EPB (+0.70) | IMSF (+0.66) | CSL (+0.63) | SL (+0.60) | WV (+0.59) | RRJ (+0.58) | Sbm (+0.57) | JSL (+0.41) |
| RRJ | Sbm (+0.77) | WV (+0.77) | EPB (+0.73) | SL (+0.69) | IMSF (+0.68) | JSL (+0.67) | AF (+0.66) | RB (+0.58) | CSL (+0.45) |
| EPB | SL (+0.75) | WV (+0.74) | RRJ (+0.73) | Sbm (+0.71) | RB (+0.70) | CSL (+0.68) | AF (+0.68) | IMSF (+0.65) | JSL (+0.65) |
| Sbm | RRJ (+0.77) | JSL (+0.72) | EPB (+0.71) | AF (+0.70) | WV (+0.70) | SL (+0.66) | IMSF (+0.66) | RB (+0.57) | CSL (+0.53) |

For each rater, the other raters from most to least agreement (Spearman ρ: same ranking of the trials).


## Consensus vs your scores

| Your score | Spearman ρ with consensus | p |
|:---|---:|---:|
| Total (0–6) | +0.51 | <0.001 |
| Right sleeve (0–2) | +0.52 | <0.001 |
| Right bottom (0–2) | +0.34 | 0.018 |
| Bottom + fold up (0–2) | +0.24 | 0.097 |


### Which step do the raters react to? (linear model)

| Term | Consensus points | 95% CI (bootstrap) |
|:---|---:|---:|
| Intercept (all steps 0) | 16.6 | 5.1–35.0 |
| +1 point on Right sleeve | +15.5 | +3.3 to +24.0 |
| +1 point on Right bottom | +1.1 | -4.9 to +6.9 |
| +1 point on Bottom + fold up | +4.9 | +0.2 to +9.2 |

Consensus = intercept + coefficient × step score; R² = 0.32. A CI that excludes 0 means the raters' judgement moves with that step.


## Model and formation, judged by the consensus

| Model | n | Median consensus | Mean consensus |
|:---|---:|---:|---:|
| hybrid_4000 | 24 | 43.5 | 41.8 |
| fold_3000 | 24 | 49.7 | 51.2 |


### Tests on the consensus

| Test | Groups | Method | p | Effect size |
|:---|---:|---:|---:|---:|
| Model (all trials) | hybrid_4000 vs fold_3000 | Mann-Whitney | 0.066 | r = -0.31 |
| Model (within formation) | hybrid_4000 vs fold_3000 | Stratified Mann-Whitney | 0.010 | r = -0.45 |
| Formation | F1, F2, F3, F4, F5 | Kruskal-Wallis | <0.001 | ε² = 0.44 |
| Stopped vs not stopped | median 56 vs 40 | Mann-Whitney | 0.001 | r = +0.54 |


### Formation ranking: you vs the raters

| Formation | Mean consensus | Rank (raters) | Your mean score | Rank (you) |
|:---|---:|---:|---:|---:|
| F1 | 58.8 | 1 | 4.56 | 1 |
| F2 | 44.0 | 3 | 3.10 | 3 |
| F3 | 58.6 | 2 | 3.50 | 2 |
| F4 | 37.8 | 4 | 3.00 | 4 |
| F5 | 33.3 | 5 | 2.44 | 5 |


### Consensus by stopping-condition outcome

| Outcome | n | Median consensus | Mean consensus |
|:---|---:|---:|---:|
| Stopped, fold done | 6 | 75 | 65.5 |
| Stopped too early | 15 | 54 | 51.5 |
| No stop: arm over shirt | 21 | 40 | 40.3 |
| No stop: area OK, shape check failed | 3 | 37 | 34.0 |
| No stop: area > 0.65 | 3 | 40 | 39.4 |


## Biggest disagreements: point scale vs subjective rating

| Trial | Model | Formation | Your total | Steps | Consensus | Each rater (SL JSL WV AF CSL IMSF RB RRJ EPB Sbm) | Direction |
|---:|:---|:---|---:|:---|---:|:---|:---|
| 50 | hybrid_4000 | F5 | 5 | 2/2/1 | 17 | 10 35 0 30 30 30 20 0 10 5 | raters lower |
| 13 | hybrid_4000 | F3 | 2 | 1/0/1 | 78 | 100 95 90 85 100 90 70 65 45 45 | raters higher |
| 44 | hybrid_4000 | F4 | 5 | 2/1/2 | 34 | 30 50 5 60 80 50 30 15 10 5 | raters lower |
| 47 | hybrid_4000 | F5 | 4 | 2/1/1 | 21 | 20 50 10 30 20 20 40 10 0 9 | raters lower |
| 37 | fold_3000 | F5 | 1 | 1/0/0 | 46 | 75 75 40 50 40 60 35 25 25 35 | raters higher |
| 29 | fold_3000 | F3 | 3 | 2/0/1 | 66 | 100 40 80 80 100 75 60 60 30 35 | raters higher |
| 22 | fold_3000 | F2 | 1 | 1/0/0 | 44 | 75 65 65 30 40 50 50 25 30 15 | raters higher |
| 24 | fold_3000 | F2 | 2 | 2/0/0 | 52 | 85 85 90 55 40 50 50 30 20 11 | raters higher |

Ranked by the difference in percentile rank between the consensus and your total.


### Rater comments

| Rater | Trial | Comment |
|:---|---:|:---|
| WV | 1 | Somewhat folded |
| WV | 3 | Pretty good |
| WV | 4 | Decently folded, better than nothing but not much more than that |
| WV | 5 | Looks okay |
| WV | 6 | Somewhat folded but more a clump |
| WV | 7 | Half folded, half tossed |
| WV | 8 | Looks like it was folded only once, maybe twice |
| WV | 9 | Looks more bundled up, than folded |
| WV | 10 | Looks partly folded, but done wrong on the end |
| WV | 11 | Looks neat |
| WV | 12 | Folded but not in a way I would do it |
| WV | 13 | Looks great, but the finish is missing |
| WV | 14 | Looks pretty good. Only the finish is off |
| WV | 15 | Look like it came far and gave up |
| WV | 16 | Looks okay so far |
| WV | 17 | Looks good so far |
| WV | 18 | Looks decent, but the last is missing |
| WV | 19 | Great fold |
| WV | 20 | Decent fold, but also kinda clumped |
| WV | 21 | Looks pretty unevenly folded |
| WV | 22 | Looks kinda messy but folded |
| WV | 23 | Little more than partly folded, yet still done weird |
| WV | 24 | Best fold yet. Clear folds and seemingly done right |
| WV | 24 | Looks neat |
| WV | 25 | Neat fold, yet only done once |
| WV | 26 | Folded but done very unevenly |
| WV | 26 | Missing the finish |
| WV | 27 | Haven't begun folding in this one |
| WV | 28 | I guess it's folded but hard to see if it's just in a big clump |
| WV | 29 | Looks good but hard to see how far it is with the process |
| WV | 30 | Great fold, just missing the last bit |
| WV | 31 | Bundled up |
| WV | 32 | Folded, but not very well |
| WV | 33 | Very hard to see |
| WV | 34 | Partly folded, partly bundeld up |
| WV | 35 | Looks tossed |
| WV | 36 | Looks okay |
| WV | 37 | Looks like one side is folded and the other is not |
| WV | 38 | Straight 50 answer. Folded, yet not at the same time |
| WV | 40 | Looks okay |
| WV | 41 | More tossed than folded |
| WV | 41 | That's a tossed shirt |
| WV | 42 | Big clump |
| WV | 43 | Looks more bundled up |
| WV | 44 | That's bundled up |
| WV | 45 | Looks pretty folded, but a bit sloppy on the finish. Hard to see clearly, so no higher score |
| WV | 46 | Looks like my shirts when i stuff them in my drawer instead of folding it |
| WV | 47 | Barely folded at all |
| WV | 48 | That's tossed |
| WV | 49 | Doesn't look folded at all |
| AF | 33 | Cannot see |
| CSL | 33 | mega svær at se |
| EPB | 23 | 10 |
| EPB | 41 | 25 |
| Sbm | 19 | Not completely visable |
| Sbm | 33 | Invisible |


## Per-trial ratings

| Trial | Model | Formation | Your total | Steps | SL | JSL | WV | AF | CSL | IMSF | RB | RRJ | EPB | Sbm | Consensus | SD between raters |
|:---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | hybrid_4000 | F1 | 5 | 2/2/1 | 90 | 65 | 60 | 80 | 85 | 50 | 75 | 25 | 30 | 18 | 57.8 | 26.1 |
| 3 | hybrid_4000 | F1 | 4 | 2/2/0 | 85 | 80 | 70 | 75 | 45 | 50 | 50 | 35 | 30 | 15 | 53.5 | 23.3 |
| 4 | hybrid_4000 | F1 | 4 | 2/2/0 | 75 | 75 | 65 | 60 | 35 | 50 | 60 | 40 | 25 | 15 | 50.0 | 20.7 |
| 5 | hybrid_4000 | F1 | 5 | 2/2/1 | 65 | 55 | 70 | 70 | 40 | 60 | 50 | 45 | 30 | 15 | 50.0 | 18.0 |
| 6 | hybrid_4000 | F2 | 3 | 2/1/0 | 40 | 50 | 20 | 35 | 30 | 30 | 45 | 0 | 10 | 5 | 26.5 | 17.2 |
| 7 | hybrid_4000 | F2 | 4 | 2/0/2 | 60 | 45 | 47 | 20 | 60 | 50 | 50 | 10 | 20 | 5 | 36.7 | 20.8 |
| 8 | hybrid_4000 | F2 | 2 | 2/0/0 | 75 | 65 | 40 | 50 | 35 | 50 | 45 | 35 | 15 | 15 | 42.5 | 19.2 |
| 9 | hybrid_4000 | F2 | 5 | 2/1/2 | 60 | 45 | 59 | 70 | 90 | 50 | 70 | 10 | 40 | 35 | 52.9 | 22.2 |
| 10 | hybrid_4000 | F2 | 5 | 2/2/1 | 90 | 75 | 45 | 80 | 60 | 50 | 65 | 10 | 20 | 25 | 52.0 | 27.0 |
| 11 | hybrid_4000 | F3 | 6 | 2/2/2 | 75 | 75 | 95 | 82 | 95 | 50 | 55 | 25 | 40 | 50 | 64.2 | 23.7 |
| 12 | hybrid_4000 | F3 | 3 | 2/0/1 | 60 | 65 | 30 | 45 | 90 | 60 | 60 | 15 | 15 | 18 | 45.8 | 25.5 |
| 13 | hybrid_4000 | F3 | 2 | 1/0/1 | 100 | 95 | 90 | 85 | 100 | 90 | 70 | 65 | 45 | 45 | 78.5 | 21.1 |
| 14 | hybrid_4000 | F3 | 3 | 2/1/0 | 60 | 60 | 80 | 75 | 40 | 50 | 65 | 50 | 35 | 20 | 53.5 | 18.4 |
| 15 | hybrid_4000 | F3 | 4 | 2/2/0 | 75 | 45 | 62 | 70 | 50 | 50 | 50 | 15 | 20 | 8 | 44.5 | 23.0 |
| 16 | fold_3000 | F1 | 4 | 2/2/0 | 70 | 80 | 75 | 60 | 50 | 60 | 50 | 50 | 25 | 50 | 57.0 | 15.8 |
| 17 | fold_3000 | F1 | 4 | 2/2/0 | 90 | 85 | 80 | 60 | 50 | 50 | 50 | 50 | 30 | 45 | 59.0 | 19.6 |
| 18 | fold_3000 | F1 | 4 | 2/2/0 | 75 | 65 | 75 | 70 | 40 | 60 | 70 | 40 | 25 | 40 | 56.0 | 18.1 |
| 19 | fold_3000 | F1 | 5 | 2/2/1 | 100 | 75 | 95 | 80 | 100 | 80 | 50 | 65 | 30 | 50 | 72.5 | 23.6 |
| 20 | fold_3000 | F1 | 6 | 2/2/2 | 100 | 89 | 65 | 84 | 100 | 90 | 75 | 35 | 55 | 40 | 73.3 | 23.7 |
| 21 | fold_3000 | F2 | 3 | 1/0/2 | 75 | 75 | 50 | 40 | 85 | 20 | 0 | 20 | 30 | 30 | 42.5 | 28.1 |
| 22 | fold_3000 | F2 | 1 | 1/0/0 | 75 | 65 | 65 | 30 | 40 | 50 | 50 | 25 | 30 | 15 | 44.5 | 19.8 |
| 23 | fold_3000 | F2 | 3 | 2/0/1 | 45 | 60 | 57 | 55 | 30 | 50 | 35 | 5 | 10 | 3 | 35.0 | 22.1 |
| 24 | fold_3000 | F2 | 2 | 2/0/0 | 85 | 85 | 90 | 55 | 40 | 50 | 50 | 30 | 20 | 11 | 51.6 | 27.8 |
| 25 | fold_3000 | F2 | 3 | 2/1/0 | 90 | 75 | 70 | 50 | 45 | 50 | 55 | 50 | 30 | 40 | 55.5 | 17.9 |
| 26 | fold_3000 | F3 | 4 | 2/0/2 | 90 | 85 | 90 | 85 | 100 | 90 | 80 | 50 | 60 | 30 | 76.0 | 22.1 |
| 27 | fold_3000 | F3 | 0 | 0/0/0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0.0 | 0.0 |
| 28 | fold_3000 | F3 | 4 | 2/0/2 | 100 | 95 | 50 | 96 | 100 | 70 | 90 | 60 | 65 | 45 | 77.1 | 21.5 |
| 29 | fold_3000 | F3 | 3 | 2/0/1 | 100 | 40 | 80 | 80 | 100 | 75 | 60 | 60 | 30 | 35 | 66.0 | 25.4 |
| 30 | fold_3000 | F3 | 6 | 2/2/2 | 100 | 85 | 90 | 95 | 95 | 100 | 75 | 60 | 50 | 50 | 80.0 | 20.0 |
| 31 | fold_3000 | F4 | 2 | 1/0/1 | 20 | 45 | 40 | 40 | 40 | 30 | 50 | 15 | 15 | 5 | 30.0 | 15.3 |
| 32 | fold_3000 | F4 | 3 | 1/0/2 | 50 | 40 | 60 | 40 | 70 | 30 | 55 | 5 | 20 | 2 | 37.2 | 22.9 |
| 33 | fold_3000 | F4 | 2 | 1/1/0 | 100 | 65 | 50 | 20 | 60 | 50 | 0 | 0 | 25 | 0 | 37.0 | 33.6 |
| 34 | fold_3000 | F4 | 1 | 1/0/0 | 60 | 65 | 52 | 40 | 40 | 40 | 45 | 25 | 15 | 20 | 40.2 | 16.5 |
| 35 | fold_3000 | F4 | 4 | 1/1/2 | 85 | 35 | 30 | 52 | 90 | 70 | 65 | 20 | 20 | 10 | 47.7 | 28.7 |
| 36 | fold_3000 | F5 | 5 | 2/2/1 | 85 | 85 | 85 | 75 | 100 | 90 | 65 | 45 | 45 | 45 | 72.0 | 20.7 |
| 37 | fold_3000 | F5 | 1 | 1/0/0 | 75 | 75 | 40 | 50 | 40 | 60 | 35 | 25 | 25 | 35 | 46.0 | 18.5 |
| 38 | fold_3000 | F5 | 1 | 1/0/0 | 45 | 40 | 50 | 40 | 35 | 30 | 50 | 10 | 10 | 8 | 31.8 | 16.7 |
| 40 | fold_3000 | F5 | 1 | 1/0/0 | 70 | 45 | 70 | 20 | 45 | 30 | 50 | 35 | 30 | 10 | 40.5 | 19.6 |
| 41 | hybrid_4000 | F4 | 3 | 1/1/1 | 40 | 45 | 5 | 29 | 20 | 35 | 45 | 5 | 20 | 4 | 24.8 | 16.4 |
| 42 | hybrid_4000 | F4 | 3 | 1/1/1 | 20 | 23 | 5 | 60 | 75 | 50 | 45 | 0 | 10 | 3 | 29.1 | 26.6 |
| 43 | hybrid_4000 | F4 | 2 | 1/0/1 | 60 | 60 | 20 | 50 | 75 | 50 | 55 | 15 | 30 | 3 | 41.8 | 23.4 |
| 44 | hybrid_4000 | F4 | 5 | 2/1/2 | 30 | 50 | 5 | 60 | 80 | 50 | 30 | 15 | 10 | 5 | 33.5 | 25.7 |
| 45 | hybrid_4000 | F4 | 5 | 2/1/2 | 70 | 85 | 60 | 70 | 50 | 60 | 50 | 30 | 30 | 60 | 56.5 | 17.3 |
| 46 | hybrid_4000 | F5 | 1 | 1/0/0 | 40 | 65 | 15 | 40 | 35 | 40 | 45 | 40 | 20 | 5 | 34.5 | 17.1 |
| 47 | hybrid_4000 | F5 | 4 | 2/1/1 | 20 | 50 | 10 | 30 | 20 | 20 | 40 | 10 | 0 | 9 | 20.9 | 15.3 |
| 48 | hybrid_4000 | F5 | 2 | 1/0/1 | 20 | 50 | 1 | 26 | 40 | 30 | 25 | 0 | 10 | 5 | 20.7 | 16.8 |
| 49 | hybrid_4000 | F5 | 2 | 1/1/0 | 10 | 40 | 5 | 30 | 10 | 20 | 30 | 0 | 10 | 5 | 16.0 | 13.3 |
| 50 | hybrid_4000 | F5 | 5 | 2/2/1 | 10 | 35 | 0 | 30 | 30 | 30 | 20 | 0 | 10 | 5 | 17.0 | 13.6 |


## Statistics

| Section | Figure | Question | Test | Groups (n) | Statistic | p | Bonferroni p (family) | Effect size | Effect 95% CI | Magnitude | Role | Result |
|:---|:---|:---|:---|:---|:---|---:|---:|:---|:---|:---|:---|:---|
| Reliability | 04 | How reliable is one rater, absolute agreement? | ICC(2,1), two-way random | 10 raters × 48 trials | F(47, 423) = 16.38 | <0.001 | – | ICC = 0.40 | 0.28 to 0.50 | poor | check | significant |
| Reliability | 04 | How reliable is mean of 10 raters, absolute agreement? | ICC(2,k), two-way random | 10 raters × 48 trials | F(47, 423) = 16.38 | <0.001 | <0.001 (×3) | ICC = 0.87 | 0.80 to 0.91 | good | main | significant |
| Reliability | 04 | How reliable is one rater, consistency? | ICC(3,1), two-way random | 10 raters × 48 trials | F(47, 423) = 16.38 | <0.001 | – | ICC = 0.61 | 0.48 to 0.70 | moderate | check | significant |
| Reliability | 04 | How reliable is mean of 10 raters, consistency? | ICC(3,k), two-way random | 10 raters × 48 trials | F(47, 423) = 16.38 | <0.001 | – | ICC = 0.94 | 0.90 to 0.96 | excellent | check | significant |
| Reliability | 04 | Do the raters rank the trials the same way? | Kendall's W (chi-square) | 10 raters × 48 trials | χ²(47) = 321.0 | <0.001 | <0.001 (×3) | W = 0.68 | 0.57 to 0.77 | strong | main | significant |
| Reliability | 03 | Are some raters generally stricter or more lenient? | Friedman test | SL (median 72), JSL (median 65), WV (median 58), AF (median 55), CSL (median 50), IMSF (median 50), RB (median 50), RRJ (median 25), EPB (median 25), Sbm (median 15) | χ²(9) = 242.71 | <0.001 | <0.001 (×3) | W = 0.56 | – | moderate | main | significant |
| Reliability | 04 | Do SL and JSL agree? | Spearman rank correlation (perm.) | SL vs JSL (n=48) | ρ = +0.69 | <0.001 | 0.002 (×45) | ρ = +0.69 | +0.46 to +0.86 | large | follow-up | significant |
| Reliability | 04 | Do SL and WV agree? | Spearman rank correlation (perm.) | SL vs WV (n=48) | ρ = +0.71 | <0.001 | 0.002 (×45) | ρ = +0.71 | +0.50 to +0.85 | large | follow-up | significant |
| Reliability | 04 | Do SL and AF agree? | Spearman rank correlation (perm.) | SL vs AF (n=48) | ρ = +0.65 | <0.001 | 0.002 (×45) | ρ = +0.65 | +0.41 to +0.83 | large | follow-up | significant |
| Reliability | 04 | Do SL and CSL agree? | Spearman rank correlation (perm.) | SL vs CSL (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.43 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do SL and IMSF agree? | Spearman rank correlation (perm.) | SL vs IMSF (n=48) | ρ = +0.72 | <0.001 | 0.002 (×45) | ρ = +0.72 | +0.55 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Do SL and RB agree? | Spearman rank correlation (perm.) | SL vs RB (n=48) | ρ = +0.60 | <0.001 | 0.002 (×45) | ρ = +0.60 | +0.33 to +0.79 | large | follow-up | significant |
| Reliability | 04 | Do SL and RRJ agree? | Spearman rank correlation (perm.) | SL vs RRJ (n=48) | ρ = +0.69 | <0.001 | 0.002 (×45) | ρ = +0.69 | +0.44 to +0.87 | large | follow-up | significant |
| Reliability | 04 | Do SL and EPB agree? | Spearman rank correlation (perm.) | SL vs EPB (n=48) | ρ = +0.75 | <0.001 | 0.002 (×45) | ρ = +0.75 | +0.55 to +0.86 | large | follow-up | significant |
| Reliability | 04 | Do SL and Sbm agree? | Spearman rank correlation (perm.) | SL vs Sbm (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.42 to +0.82 | large | follow-up | significant |
| Reliability | 04 | Do JSL and WV agree? | Spearman rank correlation (perm.) | JSL vs WV (n=48) | ρ = +0.60 | <0.001 | 0.002 (×45) | ρ = +0.60 | +0.37 to +0.77 | large | follow-up | significant |
| Reliability | 04 | Do JSL and AF agree? | Spearman rank correlation (perm.) | JSL vs AF (n=48) | ρ = +0.59 | <0.001 | 0.002 (×45) | ρ = +0.59 | +0.35 to +0.75 | large | follow-up | significant |
| Reliability | 04 | Do JSL and CSL agree? | Spearman rank correlation (perm.) | JSL vs CSL (n=48) | ρ = +0.41 | 0.004 | 0.187 (×45) | ρ = +0.41 | +0.12 to +0.67 | medium | follow-up | p < 0.05 before correction only |
| Reliability | 04 | Do JSL and IMSF agree? | Spearman rank correlation (perm.) | JSL vs IMSF (n=48) | ρ = +0.58 | <0.001 | 0.004 (×45) | ρ = +0.58 | +0.32 to +0.78 | large | follow-up | significant |
| Reliability | 04 | Do JSL and RB agree? | Spearman rank correlation (perm.) | JSL vs RB (n=48) | ρ = +0.41 | 0.004 | 0.200 (×45) | ρ = +0.41 | +0.13 to +0.63 | medium | follow-up | p < 0.05 before correction only |
| Reliability | 04 | Do JSL and RRJ agree? | Spearman rank correlation (perm.) | JSL vs RRJ (n=48) | ρ = +0.67 | <0.001 | 0.002 (×45) | ρ = +0.67 | +0.45 to +0.83 | large | follow-up | significant |
| Reliability | 04 | Do JSL and EPB agree? | Spearman rank correlation (perm.) | JSL vs EPB (n=48) | ρ = +0.65 | <0.001 | 0.002 (×45) | ρ = +0.65 | +0.43 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do JSL and Sbm agree? | Spearman rank correlation (perm.) | JSL vs Sbm (n=48) | ρ = +0.72 | <0.001 | 0.002 (×45) | ρ = +0.72 | +0.55 to +0.83 | large | follow-up | significant |
| Reliability | 04 | Do WV and AF agree? | Spearman rank correlation (perm.) | WV vs AF (n=48) | ρ = +0.65 | <0.001 | 0.002 (×45) | ρ = +0.65 | +0.43 to +0.80 | large | follow-up | significant |
| Reliability | 04 | Do WV and CSL agree? | Spearman rank correlation (perm.) | WV vs CSL (n=48) | ρ = +0.48 | <0.001 | 0.045 (×45) | ρ = +0.48 | +0.19 to +0.71 | medium | follow-up | significant |
| Reliability | 04 | Do WV and IMSF agree? | Spearman rank correlation (perm.) | WV vs IMSF (n=48) | ρ = +0.59 | <0.001 | 0.002 (×45) | ρ = +0.59 | +0.37 to +0.76 | large | follow-up | significant |
| Reliability | 04 | Do WV and RB agree? | Spearman rank correlation (perm.) | WV vs RB (n=48) | ρ = +0.59 | <0.001 | 0.002 (×45) | ρ = +0.59 | +0.36 to +0.75 | large | follow-up | significant |
| Reliability | 04 | Do WV and RRJ agree? | Spearman rank correlation (perm.) | WV vs RRJ (n=48) | ρ = +0.77 | <0.001 | 0.002 (×45) | ρ = +0.77 | +0.61 to +0.88 | large | follow-up | significant |
| Reliability | 04 | Do WV and EPB agree? | Spearman rank correlation (perm.) | WV vs EPB (n=48) | ρ = +0.74 | <0.001 | 0.002 (×45) | ρ = +0.74 | +0.57 to +0.86 | large | follow-up | significant |
| Reliability | 04 | Do WV and Sbm agree? | Spearman rank correlation (perm.) | WV vs Sbm (n=48) | ρ = +0.70 | <0.001 | 0.002 (×45) | ρ = +0.70 | +0.52 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do AF and CSL agree? | Spearman rank correlation (perm.) | AF vs CSL (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.44 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do AF and IMSF agree? | Spearman rank correlation (perm.) | AF vs IMSF (n=48) | ρ = +0.76 | <0.001 | 0.002 (×45) | ρ = +0.76 | +0.62 to +0.86 | large | follow-up | significant |
| Reliability | 04 | Do AF and RB agree? | Spearman rank correlation (perm.) | AF vs RB (n=48) | ρ = +0.73 | <0.001 | 0.002 (×45) | ρ = +0.73 | +0.56 to +0.85 | large | follow-up | significant |
| Reliability | 04 | Do AF and RRJ agree? | Spearman rank correlation (perm.) | AF vs RRJ (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.46 to +0.82 | large | follow-up | significant |
| Reliability | 04 | Do AF and EPB agree? | Spearman rank correlation (perm.) | AF vs EPB (n=48) | ρ = +0.68 | <0.001 | 0.002 (×45) | ρ = +0.68 | +0.46 to +0.83 | large | follow-up | significant |
| Reliability | 04 | Do AF and Sbm agree? | Spearman rank correlation (perm.) | AF vs Sbm (n=48) | ρ = +0.70 | <0.001 | 0.002 (×45) | ρ = +0.70 | +0.54 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do CSL and IMSF agree? | Spearman rank correlation (perm.) | CSL vs IMSF (n=48) | ρ = +0.69 | <0.001 | 0.002 (×45) | ρ = +0.69 | +0.46 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Do CSL and RB agree? | Spearman rank correlation (perm.) | CSL vs RB (n=48) | ρ = +0.63 | <0.001 | 0.002 (×45) | ρ = +0.63 | +0.39 to +0.80 | large | follow-up | significant |
| Reliability | 04 | Do CSL and RRJ agree? | Spearman rank correlation (perm.) | CSL vs RRJ (n=48) | ρ = +0.45 | 0.002 | 0.072 (×45) | ρ = +0.45 | +0.15 to +0.68 | medium | follow-up | p < 0.05 before correction only |
| Reliability | 04 | Do CSL and EPB agree? | Spearman rank correlation (perm.) | CSL vs EPB (n=48) | ρ = +0.68 | <0.001 | 0.002 (×45) | ρ = +0.68 | +0.46 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Do CSL and Sbm agree? | Spearman rank correlation (perm.) | CSL vs Sbm (n=48) | ρ = +0.53 | <0.001 | 0.011 (×45) | ρ = +0.53 | +0.28 to +0.73 | large | follow-up | significant |
| Reliability | 04 | Do IMSF and RB agree? | Spearman rank correlation (perm.) | IMSF vs RB (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.46 to +0.80 | large | follow-up | significant |
| Reliability | 04 | Do IMSF and RRJ agree? | Spearman rank correlation (perm.) | IMSF vs RRJ (n=48) | ρ = +0.68 | <0.001 | 0.002 (×45) | ρ = +0.68 | +0.50 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Do IMSF and EPB agree? | Spearman rank correlation (perm.) | IMSF vs EPB (n=48) | ρ = +0.65 | <0.001 | 0.002 (×45) | ρ = +0.65 | +0.43 to +0.82 | large | follow-up | significant |
| Reliability | 04 | Do IMSF and Sbm agree? | Spearman rank correlation (perm.) | IMSF vs Sbm (n=48) | ρ = +0.66 | <0.001 | 0.002 (×45) | ρ = +0.66 | +0.47 to +0.77 | large | follow-up | significant |
| Reliability | 04 | Do RB and RRJ agree? | Spearman rank correlation (perm.) | RB vs RRJ (n=48) | ρ = +0.58 | <0.001 | 0.002 (×45) | ρ = +0.58 | +0.34 to +0.76 | large | follow-up | significant |
| Reliability | 04 | Do RB and EPB agree? | Spearman rank correlation (perm.) | RB vs EPB (n=48) | ρ = +0.70 | <0.001 | 0.002 (×45) | ρ = +0.70 | +0.49 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Do RB and Sbm agree? | Spearman rank correlation (perm.) | RB vs Sbm (n=48) | ρ = +0.57 | <0.001 | 0.004 (×45) | ρ = +0.57 | +0.34 to +0.75 | large | follow-up | significant |
| Reliability | 04 | Do RRJ and EPB agree? | Spearman rank correlation (perm.) | RRJ vs EPB (n=48) | ρ = +0.73 | <0.001 | 0.002 (×45) | ρ = +0.73 | +0.55 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Do RRJ and Sbm agree? | Spearman rank correlation (perm.) | RRJ vs Sbm (n=48) | ρ = +0.77 | <0.001 | 0.002 (×45) | ρ = +0.77 | +0.62 to +0.87 | large | follow-up | significant |
| Reliability | 04 | Do EPB and Sbm agree? | Spearman rank correlation (perm.) | EPB vs Sbm (n=48) | ρ = +0.71 | <0.001 | 0.002 (×45) | ρ = +0.71 | +0.55 to +0.81 | large | follow-up | significant |
| Reliability | 04 | Does SL agree with the other raters' mean? | Spearman rank correlation (perm.) | SL vs mean of the others (n=48) | ρ = +0.80 | <0.001 | <0.001 (×10) | ρ = +0.80 | +0.61 to +0.93 | large | follow-up | significant |
| Reliability | 04 | Does JSL agree with the other raters' mean? | Spearman rank correlation (perm.) | JSL vs mean of the others (n=48) | ρ = +0.71 | <0.001 | <0.001 (×10) | ρ = +0.71 | +0.50 to +0.85 | large | follow-up | significant |
| Reliability | 04 | Does WV agree with the other raters' mean? | Spearman rank correlation (perm.) | WV vs mean of the others (n=48) | ρ = +0.77 | <0.001 | <0.001 (×10) | ρ = +0.77 | +0.60 to +0.87 | large | follow-up | significant |
| Reliability | 04 | Does AF agree with the other raters' mean? | Spearman rank correlation (perm.) | AF vs mean of the others (n=48) | ρ = +0.83 | <0.001 | <0.001 (×10) | ρ = +0.83 | +0.70 to +0.91 | large | follow-up | significant |
| Reliability | 04 | Does CSL agree with the other raters' mean? | Spearman rank correlation (perm.) | CSL vs mean of the others (n=48) | ρ = +0.65 | <0.001 | <0.001 (×10) | ρ = +0.65 | +0.40 to +0.82 | large | follow-up | significant |
| Reliability | 04 | Does IMSF agree with the other raters' mean? | Spearman rank correlation (perm.) | IMSF vs mean of the others (n=48) | ρ = +0.81 | <0.001 | <0.001 (×10) | ρ = +0.81 | +0.66 to +0.89 | large | follow-up | significant |
| Reliability | 04 | Does RB agree with the other raters' mean? | Spearman rank correlation (perm.) | RB vs mean of the others (n=48) | ρ = +0.74 | <0.001 | <0.001 (×10) | ρ = +0.74 | +0.58 to +0.84 | large | follow-up | significant |
| Reliability | 04 | Does RRJ agree with the other raters' mean? | Spearman rank correlation (perm.) | RRJ vs mean of the others (n=48) | ρ = +0.80 | <0.001 | <0.001 (×10) | ρ = +0.80 | +0.64 to +0.89 | large | follow-up | significant |
| Reliability | 04 | Does EPB agree with the other raters' mean? | Spearman rank correlation (perm.) | EPB vs mean of the others (n=48) | ρ = +0.85 | <0.001 | <0.001 (×10) | ρ = +0.85 | +0.74 to +0.92 | large | follow-up | significant |
| Reliability | 04 | Does Sbm agree with the other raters' mean? | Spearman rank correlation (perm.) | Sbm vs mean of the others (n=48) | ρ = +0.84 | <0.001 | <0.001 (×10) | ρ = +0.84 | +0.74 to +0.89 | large | follow-up | significant |
| Point scale vs subjective | 01 | Does the consensus follow your 0–6 point scale? | Spearman rank correlation (perm.) | consensus vs your total (n=48) | ρ = +0.51 | <0.001 | <0.001 (×1) | ρ = +0.51 | +0.25 to +0.71 | large | main | significant |
| Point scale vs subjective | 02, 04 | Does SL follow your 0–6 point scale? | Spearman rank correlation (perm.) | SL vs your total (n=48) | ρ = +0.33 | 0.026 | 0.260 (×10) | ρ = +0.33 | +0.05 to +0.57 | medium | follow-up | p < 0.05 before correction only |
| Point scale vs subjective | 02, 04 | Does JSL follow your 0–6 point scale? | Spearman rank correlation (perm.) | JSL vs your total (n=48) | ρ = +0.29 | 0.044 | 0.437 (×10) | ρ = +0.29 | +0.01 to +0.54 | small | follow-up | p < 0.05 before correction only |
| Point scale vs subjective | 02, 04 | Does WV follow your 0–6 point scale? | Spearman rank correlation (perm.) | WV vs your total (n=48) | ρ = +0.32 | 0.028 | 0.276 (×10) | ρ = +0.32 | +0.03 to +0.57 | medium | follow-up | p < 0.05 before correction only |
| Point scale vs subjective | 02, 04 | Does AF follow your 0–6 point scale? | Spearman rank correlation (perm.) | AF vs your total (n=48) | ρ = +0.63 | <0.001 | <0.001 (×10) | ρ = +0.63 | +0.40 to +0.81 | large | follow-up | significant |
| Point scale vs subjective | 02, 04 | Does CSL follow your 0–6 point scale? | Spearman rank correlation (perm.) | CSL vs your total (n=48) | ρ = +0.48 | <0.001 | 0.007 (×10) | ρ = +0.48 | +0.22 to +0.69 | medium | follow-up | significant |
| Point scale vs subjective | 02, 04 | Does IMSF follow your 0–6 point scale? | Spearman rank correlation (perm.) | IMSF vs your total (n=48) | ρ = +0.47 | <0.001 | 0.008 (×10) | ρ = +0.47 | +0.22 to +0.68 | medium | follow-up | significant |
| Point scale vs subjective | 02, 04 | Does RB follow your 0–6 point scale? | Spearman rank correlation (perm.) | RB vs your total (n=48) | ρ = +0.45 | 0.002 | 0.022 (×10) | ρ = +0.45 | +0.19 to +0.66 | medium | follow-up | significant |
| Point scale vs subjective | 02, 04 | Does RRJ follow your 0–6 point scale? | Spearman rank correlation (perm.) | RRJ vs your total (n=48) | ρ = +0.24 | 0.106 | 1.000 (×10) | ρ = +0.24 | -0.02 to +0.48 | small | follow-up | not significant |
| Point scale vs subjective | 02, 04 | Does EPB follow your 0–6 point scale? | Spearman rank correlation (perm.) | EPB vs your total (n=48) | ρ = +0.39 | 0.006 | 0.064 (×10) | ρ = +0.39 | +0.12 to +0.63 | medium | follow-up | p < 0.05 before correction only |
| Point scale vs subjective | 02, 04 | Does Sbm follow your 0–6 point scale? | Spearman rank correlation (perm.) | Sbm vs your total (n=48) | ρ = +0.48 | 0.001 | 0.010 (×10) | ρ = +0.48 | +0.23 to +0.67 | medium | follow-up | significant |
| Point scale vs subjective | 05 | Does the consensus follow the 'Right sleeve' step score? | Spearman rank correlation (perm.) | consensus vs Right sleeve (0–2) (n=48) | ρ = +0.52 | <0.001 | <0.001 (×3) | ρ = +0.52 | +0.25 to +0.73 | large | main | significant |
| Point scale vs subjective | 05 | Does the consensus follow the 'Right bottom' step score? | Spearman rank correlation (perm.) | consensus vs Right bottom (0–2) (n=48) | ρ = +0.34 | 0.018 | 0.053 (×3) | ρ = +0.34 | +0.06 to +0.60 | medium | main | p < 0.05 before correction only |
| Point scale vs subjective | 05 | Does the consensus follow the 'Bottom + fold up' step score? | Spearman rank correlation (perm.) | consensus vs Bottom + fold up (0–2) (n=48) | ρ = +0.24 | 0.097 | 0.290 (×3) | ρ = +0.24 | -0.04 to +0.48 | small | main | not significant |
| Point scale vs subjective | 05 | How much does +1 on 'Right sleeve' raise the consensus (other steps fixed)? | Linear model, consensus ~ 3 step scores (R² = 0.32) | 48 trials | – | – | – | b = +15.5 points | +3.3 to +24.0 |  | estimate | CI excludes 0 |
| Point scale vs subjective | 05 | How much does +1 on 'Right bottom' raise the consensus (other steps fixed)? | Linear model, consensus ~ 3 step scores (R² = 0.32) | 48 trials | – | – | – | b = +1.1 points | -4.9 to +6.9 |  | estimate | CI includes 0 |
| Point scale vs subjective | 05 | How much does +1 on 'Bottom + fold up' raise the consensus (other steps fixed)? | Linear model, consensus ~ 3 step scores (R² = 0.32) | 48 trials | – | – | – | b = +4.9 points | +0.2 to +9.2 |  | estimate | CI excludes 0 |
| Model and formation | 06 | Do the raters see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (n=24, median 44) vs fold_3000 (n=24, median 50) | U = 200.0 | 0.066 | 0.199 (×3) | r = -0.31 | -0.61 to +0.01 | medium | main | not significant |
| Model and formation | 06 | Same, compared within each formation | Stratified Mann-Whitney (labels permuted within formation) | hybrid_4000 vs fold_3000 | – | 0.010 | – | r = -0.45 | -0.75 to -0.15 | medium | check | significant: fold_3000 higher |
| Model and formation | 06 | Does SL see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 60) vs fold_3000 (median 80) | U = 162.5 | 0.008 | 0.085 (×10) | r = -0.44 | -0.70 to -0.15 | medium | follow-up | p < 0.05 before correction only (fold_3000 higher) |
| Model and formation | 06 | Does JSL see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 58) vs fold_3000 (median 70) | U = 221.5 | 0.165 | 1.000 (×10) | r = -0.23 | -0.54 to +0.10 | small | follow-up | not significant |
| Model and formation | 06 | Does WV see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 42) vs fold_3000 (median 65) | U = 167.0 | 0.012 | 0.124 (×10) | r = -0.42 | -0.70 to -0.12 | medium | follow-up | p < 0.05 before correction only (fold_3000 higher) |
| Model and formation | 06 | Does AF see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 60) vs fold_3000 (median 54) | U = 283.5 | 0.920 | 1.000 (×10) | r = -0.02 | -0.35 to +0.33 | negligible | follow-up | not significant |
| Model and formation | 06 | Does CSL see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 48) vs fold_3000 (median 50) | U = 224.5 | 0.188 | 1.000 (×10) | r = -0.22 | -0.52 to +0.12 | small | follow-up | not significant |
| Model and formation | 06 | Does IMSF see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 50) vs fold_3000 (median 50) | U = 222.5 | 0.161 | 1.000 (×10) | r = -0.23 | -0.54 to +0.10 | small | follow-up | not significant |
| Model and formation | 06 | Does RB see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 50) vs fold_3000 (median 50) | U = 253.5 | 0.480 | 1.000 (×10) | r = -0.12 | -0.44 to +0.21 | small | follow-up | not significant |
| Model and formation | 06 | Does RRJ see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 15) vs fold_3000 (median 32) | U = 190.5 | 0.042 | 0.421 (×10) | r = -0.34 | -0.64 to -0.02 | medium | follow-up | p < 0.05 before correction only (fold_3000 higher) |
| Model and formation | 06 | Does EPB see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 20) vs fold_3000 (median 28) | U = 217.0 | 0.136 | 1.000 (×10) | r = -0.25 | -0.55 to +0.08 | small | follow-up | not significant |
| Model and formation | 06 | Does Sbm see a difference between the models? | Mann-Whitney U (perm.) | hybrid_4000 (median 12) vs fold_3000 (median 30) | U = 213.5 | 0.122 | 1.000 (×10) | r = -0.26 | -0.59 to +0.09 | small | follow-up | not significant |
| Model and formation | 06 | Do the raters see a difference between the formations? | Kruskal-Wallis H (perm.) | F1 (n=9, median 57), F2 (n=10, median 44), F3 (n=10, median 65), F4 (n=10, median 37), F5 (n=9, median 32) | H(4) = 20.65 | <0.001 | <0.001 (×3) | ε² = 0.44 | 0.27 to 0.74 | large | main | significant |
| Model and formation | 08 | Are stopped runs rated higher? | Mann-Whitney U (perm.) | stopped (n=21, median 56) vs not stopped (n=27, median 40) | U = 436.0 | 0.001 | 0.004 (×3) | r = +0.54 | +0.24 to +0.80 | large | main | significant: stopped higher |

**How to read this table.** One row per test; *Figure* refers to the figures in this folder. *Role*: main = answers the question; follow-up = the same question per rater or per pair; check = another method for the same question. *Bonferroni p (family)* multiplies p by the number of tests in the family (×n); checks and estimates without a p are not corrected.

**Measures.** ICC = intraclass correlation (two-way random; (2,·) absolute agreement, (3,·) consistency; ·,1 = one rater, ·,k = mean of all raters); p from the F-test of ICC = 0; magnitude after Koo & Li (2016): <0.5 poor, <0.75 moderate, <0.9 good, else excellent. W = Kendall's coefficient of concordance (chi-square p; <0.1 very weak, <0.3 weak, <0.6 moderate, else strong). ρ = Spearman rank correlation, r = rank-biserial correlation, ε² = Kruskal-Wallis effect size, b = linear-model coefficient in consensus points per step point. 95% CIs are percentile bootstrap intervals over trials (fixed seed). All p-values are two-sided; Spearman, Mann-Whitney and Kruskal-Wallis p-values are permutation p-values.
