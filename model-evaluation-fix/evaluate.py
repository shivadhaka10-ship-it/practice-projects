"""Find out why a model's test score was too good, and measure it properly.

    python evaluate.py

Data: patients.csv, 442 diabetes patients from Efron et al. (2004).
Task: flag the quarter of patients whose disease progressed the most in a year.
Only the Python standard library is needed.
"""

import csv
import math
import random
from pathlib import Path
from statistics import mean, pstdev, quantiles

SPLITS = 20  # random splits used to measure the original method


def load():
    with open(Path(__file__).with_name("patients.csv"), newline="") as f:
        rows = [[float(value) for value in row] for row in list(csv.reader(f))[1:]]
    cutoff = quantiles([row[-1] for row in rows], n=4)[2]
    return [row[:-1] for row in rows], [int(row[-1] >= cutoff) for row in rows]


def f1_score(truth, predicted):
    hits = sum(t and p for t, p in zip(truth, predicted))
    return 2 * hits / ((sum(truth) + sum(predicted)) or 1)


def split(rows, y, seed, parts=4):
    """Hold back 1/parts of the rows, keeping the class balance."""
    rng, kept, held = random.Random(seed), [], []
    for label in (0, 1):
        group = [r for r in rows if y[r] == label]
        rng.shuffle(group)
        size = round(len(group) / parts)
        held += group[:size]
        kept += group[size:]
    return kept, held


def oversample(rows, y, seed):
    """Repeat random minority rows until both classes are the same size."""
    minority = [r for r in rows if y[r] == 1]
    missing = len(rows) - 2 * len(minority)
    return rows + random.Random(seed).choices(minority, k=missing)


def make_scaler(X, rows):
    """Put every column on the same scale, using the training rows only."""
    columns = list(zip(*(X[r] for r in rows)))
    centre, spread = [mean(c) for c in columns], [pstdev(c) for c in columns]
    return lambda x: [(v - m) / s for v, m, s in zip(x, centre, spread)]


# Each trainer takes the data and training rows, and returns a predict(x) function.

def always_flag(X, y, rows):
    return lambda x: 1


def nearest_neighbours(k):
    """Flag a patient when the k most similar ones lean that way.

    Votes are weighted by class size, so no rows need copying.
    """
    def train(X, y, rows):
        scale = make_scaler(X, rows)
        known = [(scale(X[r]), y[r]) for r in rows]
        share = sum(y[r] for r in rows) / len(rows)

        def predict(x):
            point = scale(x)
            nearest = sorted((math.dist(point, p), label) for p, label in known)[:k]
            return int(sum(label for _, label in nearest) / k > share)
        return predict
    return train


def logistic_regression(X, y, rows, steps=300, rate=0.5):
    """Weighted logistic regression, fitted by gradient descent."""
    scale = make_scaler(X, rows)
    share = sum(y[r] for r in rows) / len(rows)
    data = [([1.0] + scale(X[r]), y[r], 0.5 / (share if y[r] else 1 - share)) for r in rows]
    weights = [0.0] * len(data[0][0])

    def score(x):
        return sum(w * v for w, v in zip(weights, x))

    for _ in range(steps):
        gradient = [0.0] * len(weights)
        for x, label, importance in data:
            error = importance * (1 / (1 + math.exp(-score(x))) - label)
            for i, value in enumerate(x):
                gradient[i] += error * value
        weights = [w - rate * g / len(data) for w, g in zip(weights, gradient)]
    return lambda x: int(score([1.0] + scale(x)) > 0)


CANDIDATES = {
    "always flag (baseline)": always_flag,
    "1 nearest neighbour": nearest_neighbours(1),
    "15 nearest neighbours": nearest_neighbours(15),
    "logistic regression": logistic_regression,
}


def test_f1(predict, X, y, rows):
    return f1_score([y[r] for r in rows], [predict(X[r]) for r in rows])


def leaky_run(X, y, development, seed):
    """The original method: balance the classes first, then split.

    Returns the model, the score it reports, and the share of its test rows
    that are copies of rows it trained on.
    """
    train, test = split(oversample(development, y, seed), y, seed)
    predict = nearest_neighbours(1)(X, y, train)
    seen = set(train)
    return predict, test_f1(predict, X, y, test), mean(r in seen for r in test)


def cross_validate(trainer, X, y, rows, repeats=3, folds=5):
    """Score a model on parts of the development set it wasn't trained on."""
    scores = []
    for repeat in range(repeats):
        remaining, parts = rows, []
        for left in range(folds, 1, -1):
            remaining, part = split(remaining, y, seed=repeat, parts=left)
            parts.append(part)
        parts.append(remaining)
        for part in parts:
            held = set(part)
            predict = trainer(X, y, [r for r in rows if r not in held])
            scores.append(test_f1(predict, X, y, part))
    return scores


def main():
    X, y = load()
    everyone = list(range(len(y)))
    print(f"{len(y)} patients, {sum(y)} to flag ({mean(y):.0%})\n")

    reported, actual, copied = [], [], []
    for seed in range(SPLITS):
        development, holdout = split(everyone, y, seed)
        predict, score, share = leaky_run(X, y, development, seed)
        reported.append(score)
        actual.append(test_f1(predict, X, y, holdout))
        copied.append(share)
    print(f"1. Original method, average of {SPLITS} random splits")
    print(f"   F1 it reports:                     {mean(reported):.2f}")
    print(f"   F1 on patients it never saw:       {mean(actual):.2f}")
    print(f"   Test rows copied from its training: {mean(copied):.0%}\n")

    development, holdout = split(everyone, y, seed=0)
    print("2. Candidates, cross-validated on the development set only")
    results = {}
    for name, trainer in CANDIDATES.items():
        scores = cross_validate(trainer, X, y, development)
        results[name] = mean(scores)
        print(f"   {name:<24} F1 {mean(scores):.2f} (spread {pstdev(scores):.2f})")

    best = max(results, key=results.get)
    predict = CANDIDATES[best](X, y, development)
    pairs = [(y[r], predict(X[r])) for r in holdout]
    rng = random.Random(0)
    resampled = sorted(f1_score(*zip(*rng.choices(pairs, k=len(pairs)))) for _ in range(2000))
    hits = sum(t and p for t, p in pairs)
    print(f"\n3. Chosen model on the holdout: {best}")
    print(f"   F1        {f1_score(*zip(*pairs)):.2f} "
          f"(95% interval {resampled[50]:.2f} to {resampled[1949]:.2f})")
    print(f"   Precision {hits / sum(p for _, p in pairs):.2f}  ({hits} of the "
          f"{sum(p for _, p in pairs)} flagged were right)")
    print(f"   Recall    {hits / sum(t for t, _ in pairs):.2f}  ({hits} of the "
          f"{sum(t for t, _ in pairs)} to flag were found)")


if __name__ == "__main__":
    main()
