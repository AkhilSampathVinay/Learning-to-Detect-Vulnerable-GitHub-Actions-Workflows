"""Step 9: train the two baselines on the WEAK zizmor labels.

Random Forest on handcrafted features, and TF-IDF + logistic regression on normalised YAML text.
One model per vulnerability type. Hyper-parameters are chosen on the validation split only.

Usage:  python3 scripts/9_train_baselines.py
Output: models/<type>__rf.joblib, models/<type>__tfidf.joblib, results/val_scores.csv
"""
import os, sys, joblib, pandas as pd, numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.pipeline import make_pipeline
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_features import read_text, features, feature_names, normalise

WF = "data/workflows"
TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
os.makedirs("models", exist_ok=True); os.makedirs("results", exist_ok=True)
train, val = pd.read_csv("data/train.csv"), pd.read_csv("data/val.csv")


def load(df):
    texts = [read_text(os.path.join(WF, f)) for f in df["file"]]
    X = pd.DataFrame([features(t) for t in texts])[feature_names()]
    return X, [normalise(t) for t in texts]


Xtr, Ttr = load(train); Xva, Tva = load(val)
rows = []
for t in TYPES:
    ytr, yva = train[t].values, val[t].values
    if ytr.sum() < 5 or yva.sum() < 2:
        print(f"{t}: too few weak positives (train {ytr.sum()}, val {yva.sum()}), skipped"); continue
    best_rf = None
    for depth in (None, 8, 16):
        rf = RandomForestClassifier(n_estimators=300, max_depth=depth, class_weight="balanced_subsample",
                                    random_state=42, n_jobs=-1).fit(Xtr, ytr)
        s = f1_score(yva, rf.predict(Xva), zero_division=0)
        if best_rf is None or s > best_rf[0]: best_rf = (s, rf, depth)
    best_lr = None
    for C in (0.3, 1, 3, 10):
        lr = make_pipeline(TfidfVectorizer(token_pattern=r"[A-Za-z_][A-Za-z0-9_.\-/@]+", ngram_range=(1, 2),
                                           min_df=3, max_features=50000, sublinear_tf=True),
                           LogisticRegression(C=C, class_weight="balanced", max_iter=2000)).fit(Ttr, ytr)
        s = f1_score(yva, lr.predict(Tva), zero_division=0)
        if best_lr is None or s > best_lr[0]: best_lr = (s, lr, C)
    joblib.dump(best_rf[1], f"models/{t}__rf.joblib"); joblib.dump(best_lr[1], f"models/{t}__tfidf.joblib")
    rows += [dict(label=t, model="random_forest", val_f1_vs_weak=round(best_rf[0], 3), setting=f"max_depth={best_rf[2]}"),
             dict(label=t, model="tfidf_logreg", val_f1_vs_weak=round(best_lr[0], 3), setting=f"C={best_lr[2]}")]
    print(f"{t}: RF val F1 {best_rf[0]:.3f} | TF-IDF+LR val F1 {best_lr[0]:.3f}  (scored against WEAK labels)")
pd.DataFrame(rows).to_csv("results/val_scores.csv", index=False)
