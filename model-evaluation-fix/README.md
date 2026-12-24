# Fixing a model score that was too good to be true

A practice project. A model that flags patients whose diabetes is likely to
progress reported an F1 score of 0.88. On patients it had never seen, it scored
0.52. This finds the cause and replaces the test with one you can trust.

F1 combines two things: how many flags were right, and how many of the patients
who needed a flag got one. 1.0 is perfect.

## The cause

Only a quarter of the patients need flagging, so the original method copied
those patients until the two groups were the same size. It then split the data
into training and test sets. Copies of the same patient landed in both, so 44%
of the test was patients the model had already memorised.

## The fix

1. Set a quarter of the patients aside before doing anything else.
2. Handle the uneven groups with weights, so no patient is copied.
3. Compare models with cross-validation on the remaining patients only.
4. Score the chosen model on the patients set aside.

## Results

| | F1 |
|---|---|
| Original method, score it reported (average of 20 splits) | 0.88 |
| Original method, on unseen patients (average of 20 splits) | 0.52 |
| Baseline: flag everyone (cross-validated) | 0.40 |
| Chosen model, logistic regression (cross-validated) | 0.63 |
| **Chosen model, on the patients set aside** | **0.66** (95% interval 0.51 to 0.78) |

It found 22 of the 28 patients who needed flagging, and 22 of its 39 flags were
right. The interval is wide because only 111 patients were set aside.

## Try it

Tested on Python 3.12. No packages needed.

```bash
python evaluate.py        # prints the results above in a few seconds
python -m unittest -v     # 7 tests
```

The models are written out in plain Python so each step can be read. On a client
project I'd normally use scikit-learn.

## Limits

- 442 patients is a small dataset, and these scores aren't good enough for
  medical use. The project is about measuring honestly.
- The original method was written for this exercise. The mistake is a common one.

## Data

`patients.csv` is the diabetes dataset from Efron, Hastie, Johnstone and
Tibshirani, "Least Angle Regression", *Annals of Statistics* (2004), in the copy
distributed with scikit-learn (BSD 3-Clause, see `DATA-LICENSE.txt`). The patients are anonymous.
