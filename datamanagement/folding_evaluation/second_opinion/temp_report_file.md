unfolding (offline): the three experiments (background masking, geometric scoring, depth). Give the 18-image and 50-image datasets, the share of valid predictions, and the share of grasp points judged suitable.

Major tests were performed on xx images. Here the model was trained [\TODO no ai in this paragraph] 

Due to the complexity of the unfolding task, two models were trained: one on a hybrid dataset consisting of both folding and unfolding examples, and one trained only on unfolding. Both models were tested on crumpled shirts in random configurations as well as on configurations "as seen in the training set". The models were able to unfold the shirts that looked close to the dataset, though even this was inconsistent. However, on truly random configurations the models were never able to unfold the shirts, and therefore a randomized trial similar to the one used for the folding configurations was never conducted.

___
Training: Fig. 6 loss curves, and why checkpoints 4000 and 3000 were chosen.

When training the models we quickly encountered the problem of the validation loss increasing from the beginning. (Note to self: is this a known issue for VLA/shirts?) Various tests were performed on models ranging from 1000 to 20,000 steps. Here overfitting seemed to occur rather quickly. Looking at \cref{}, it is clear that the validation loss increases quickly, however some steps were needed for the models to be able to complete the tasks. Here the models were tested with manual observation to gauge the models in increments of 1000 steps, as well as by looking at the change in the loss curves. The fold 3000 model was chosen due to the inflection point with a big increase in validation loss at 4000 steps, along with visual inspection. The hybrid 4000 model was chosen due to the favorable small dip in validation loss as well as visual inspection. Further tests would need to be conducted to find the best model, however this was not possible due to time constraints.

___
Chi-square p = 1.0: no relation to the fold being done.
In 21 runs it didn't fire because the arm covered the shirt.

In 21 out of the 50 runs performed, the stopping condition failed because the robot arm covered the shirt. This means that either the mechanism was not sensitive enough or the move-away mechanism was too fast, moving away for too short a window to let the mechanism finish.
When the stopping condition triggered, 6/23 folds were done, versus 6/27 when the stopping condition was not triggered. A chi-square test was used, since both variables are yes/no and all expected counts are above 5, and it gave χ²(1) = 0.00, p = 1, which indicates that there is no correlation between whether the fold is done and whether the stopping condition is triggered.

___
Timing (Fig. 9): your second paragraph, plus the sentence that the possibly capped 200 s runs don't change the result.
Examples (Fig. 10).


Although the time is continuous, a Mann-Whitney test was used. This is due to the times being skewed and the samples being small, and a Shapiro-Wilk test was performed where normality was not observed (p < 0.05).
The Mann-Whitney test did not show a significant result for either (p = 0.88 for last interaction and p = 0.52 for stopping condition).
Three of the last interaction times were recorded as exactly 200 s, and these might have been capped at the time limit while the robot was still moving. To check if this changed the result, the test was also done with these runs treated as censored, meaning the time is at least 200 s, using a log-rank test (p = 0.82), and with the three runs removed (Mann-Whitney, p = 0.71). Neither changed the result.

___
Why the last step fails: the fold-up is the hardest step. It has the fewest clean demonstrations, the arm blocks the camera, and the oscillation suggests the policy is unsure whether it has grasped.

In (xx out of 50 trials) the final step never finishes. This might be due to a variety of reasons, but one of the primary ones is the complexity of dealing with cloth. By the time the shirt reaches the final step of folding the bottom up, the shirt has been through an entropic process, and the cumulative error means the final shirt position doesn't resemble the dataset. A much larger dataset would be needed to derive a model able to determine the behavior and unpredictability of the cloth, in itself having a "cloth simulation".


___
reminders:
Pigerne/Rikke har lavet nogle tests ift stopping condition. 
