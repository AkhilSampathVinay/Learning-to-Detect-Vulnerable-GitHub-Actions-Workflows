"""Step 10: score zizmor and both baselines against the HUMAN-verified test set.

Reports precision / recall / F1 with 95% bootstrap confidence intervals. Labels with fewer than
5 positives in the test set are reported as n/a: there is not enough data for a fair comparison.

Usage:  python3 scripts/10_evaluate.py
Output: results/test_scores.csv, results/test_predictions.csv
"""
import os, sys, joblib, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_features import read_text, features, feature_names, normalise

WF = "data/workflows"
TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
test = pd.read_csv("data/manual_labels.csv")
weak = pd.read_csv("data/labels.csv").set_index("file")
# Prefer a FRESH zizmor run (scripts/13_zizmor_fresh_test.py): the weak labels in data/labels.csv may come from cached,
# older zizmor results, so they are not a fair "zizmor" baseline on the test set.
if os.path.exists("results/zizmor_fresh_test.csv"):
    weak = pd.read_csv("results/zizmor_fresh_test.csv").set_index("file")
    print("Using fresh zizmor results from results/zizmor_fresh_test.csv")
else:
    print("WARNING: using cached weak labels for zizmor; run scripts/13_zizmor_fresh_test.py for a fair comparison")
texts = [read_text(os.path.join(WF, f)) for f in test["file"]]
X = pd.DataFrame([features(t) for t in texts])[feature_names()]
T = [normalise(t) for t in texts]
rng = np.random.default_rng(42)


def prf(y, p):
    tp = int(((y == 1) & (p == 1)).sum()); fp = int(((y == 0) & (p == 1)).sum()); fn = int(((y == 1) & (p == 0)).sum())
    pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
    return pr, rc, (2 * pr * rc / (pr + rc) if pr + rc else 0.0)


def ci(y, p):
    vals = []
    for _ in range(1000):
        i = rng.integers(0, len(y), len(y)); vals.append(prf(y[i], p[i]))
    a = np.array(vals); return np.percentile(a, 2.5, axis=0), np.percentile(a, 97.5, axis=0)


preds = test[["file"]].copy(); rows = []
for t in TYPES:
    y = test[t].values
    cand = {"zizmor_rules": weak.loc[test["file"], t].fillna(0).astype(int).values}
    for name, suffix, data in (("random_forest", "rf", X), ("tfidf_logreg", "tfidf", T)):
        path = f"models/{t}__{suffix}.joblib"
        if os.path.exists(path): cand[name] = joblib.load(path).predict(data)
    for name, p in cand.items():
        p = np.asarray(p).astype(int); preds[f"{t}__{name}"] = p
        if y.sum() < 5:
            rows.append(dict(label=t, model=name, positives=int(y.sum()), precision="n/a", recall="n/a", f1="n/a")); continue
        pr, rc, f1 = prf(y, p); lo, hi = ci(y, p)
        rows.append(dict(label=t, model=name, positives=int(y.sum()), precision=f"{pr:.2f} [{lo[0]:.2f}-{hi[0]:.2f}]",
                         recall=f"{rc:.2f} [{lo[1]:.2f}-{hi[1]:.2f}]", f1=f"{f1:.2f} [{lo[2]:.2f}-{hi[2]:.2f}]"))
os.makedirs("results", exist_ok=True)
out = pd.DataFrame(rows); out.to_csv("results/test_scores.csv", index=False)
preds.to_csv("results/test_predictions.csv", index=False)
print(out.to_string(index=False))
