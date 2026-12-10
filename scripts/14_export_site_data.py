"""Step 14: export everything the static website needs into docs/data/*.json.

Run from the repo root (same place you run the other scripts):
    python3 scripts/14_export_site_data.py
Options:
    --max-trees N     keep only the first N trees of each Random Forest (default: all). Use it if models.json is too big.
    --parity PATH     also write Python's feature vectors and probabilities for the test files (used by tests/parity.js)

Reads:   data/manual_labels.csv, data/workflows/*, models/*.joblib, results/*.csv
         (CodeBERT result files are looked for in results/, results/codebert/ and out/)
Writes:  docs/data/results.json   numbers for the Results and Robustness sections
         docs/data/examples.json  the 200 test files with labels, tool verdicts and model scores
         docs/data/models.json    Random Forest trees and TF-IDF + logistic regression weights for the browser
"""
import argparse, glob, json, os, re, subprocess, sys, datetime
import joblib, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_features import read_text, features, feature_names, normalise

TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
ap = argparse.ArgumentParser()
ap.add_argument("--max-trees", type=int, default=0)
ap.add_argument("--parity", default="")
ap.add_argument("--out", default="docs/data")
args = ap.parse_args()
os.makedirs(args.out, exist_ok=True)


def find(name):
    for d in ("results", "results/codebert", "out", "."):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def dump(obj, name):
    p = os.path.join(args.out, name)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)
    print(f"wrote {p}  ({os.path.getsize(p) / 1e6:.2f} MB)")


# ---------------------------------------------------------------- models
def tree_json(est):
    t = est.tree_
    v = t.value[:, 0, :]
    p1 = v[:, 1] / np.maximum(v.sum(axis=1), 1e-12) if v.shape[1] > 1 else np.zeros(len(v))
    leaf = t.children_left == -1
    return {"f": [int(x) if not leaf[i] else -1 for i, x in enumerate(t.feature)],
            "t": [round(float(x), 6) if not leaf[i] else 0 for i, x in enumerate(t.threshold)],
            "l": [int(x) for x in t.children_left], "r": [int(x) for x in t.children_right],
            "v": [round(float(x), 4) if leaf[i] else 0 for i, x in enumerate(p1)]}


models = {"feature_names": feature_names(), "rf": {}, "tfidf": {"labels": {}}}
rf_obj, tf_obj = {}, {}
for t in TYPES:
    p = f"models/{t}__rf.joblib"
    if os.path.exists(p):
        rf = joblib.load(p)
        if len(rf.classes_) < 2:
            continue
        trees = rf.estimators_[:args.max_trees] if args.max_trees else rf.estimators_
        models["rf"][t] = [tree_json(e) for e in trees]
        rf_obj[t] = rf
    p = f"models/{t}__tfidf.joblib"
    if os.path.exists(p):
        pipe = joblib.load(p)
        tf_obj[t] = pipe
vecs = {t: pipe.steps[0][1] for t, pipe in tf_obj.items()}
if vecs:
    first = next(iter(vecs.values()))
    same = all(v.vocabulary_ == first.vocabulary_ and np.allclose(v.idf_, first.idf_) for v in vecs.values())
    if not same:
        sys.exit("The TF-IDF vocabularies differ between labels; this exporter expects one shared vocabulary.")
    terms = [None] * len(first.vocabulary_)
    for w, i in first.vocabulary_.items():
        terms[i] = w
    models["tfidf"].update({"terms": terms, "idf": [round(float(x), 5) for x in first.idf_],
                            "token_pattern": first.token_pattern, "ngram_range": list(first.ngram_range),
                            "sublinear_tf": bool(first.sublinear_tf), "lowercase": bool(first.lowercase)})
    for t, pipe in tf_obj.items():
        lr = pipe.steps[-1][1]
        models["tfidf"]["labels"][t] = {"coef": [round(float(x), 5) for x in lr.coef_[0]],
                                        "intercept": round(float(lr.intercept_[0]), 5)}
dump(models, "models.json")
if os.path.getsize(os.path.join(args.out, "models.json")) > 25e6:
    print("WARNING: models.json is over 25 MB, so the live checker will load slowly. Re-run with --max-trees 100 to shrink it.")

# ---------------------------------------------------------------- test examples
test = pd.read_csv("data/manual_labels.csv")
texts = {f: read_text(os.path.join("data/workflows", f)) for f in test["file"]}
Xall = pd.DataFrame([features(texts[f]) for f in test["file"]])[feature_names()]
Tall = [normalise(texts[f]) for f in test["file"]]
py = {}
for t in TYPES:
    if t in rf_obj:
        py[(t, "rf")] = rf_obj[t].predict_proba(Xall)[:, 1]
    if t in tf_obj:
        py[(t, "tfidf")] = tf_obj[t].predict_proba(Tall)[:, 1]

ziz = None
zp = find("zizmor_fresh_test.csv")
if zp:
    ziz = pd.read_csv(zp).set_index("file")
cb = None
cp = find("codebert_test_predictions.csv")
if cp:
    cb = pd.read_csv(cp).set_index("file")


def opt(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else v


examples = []
for i, row in test.iterrows():
    f = row["file"]
    ex = {"file": f, "repo": row.get("repo", ""), "text": texts[f],
          "human": {t: int(row[t]) for t in TYPES},
          "note": str(row.get("notes", "")) if isinstance(row.get("notes", ""), str) else "",
          "source": str(row.get("label_source", "")),
          "rf": {t: round(float(py[(t, "rf")][i]), 4) for t in TYPES if (t, "rf") in py},
          "tfidf": {t: round(float(py[(t, "tfidf")][i]), 4) for t in TYPES if (t, "tfidf") in py}}
    if ziz is not None and f in ziz.index:
        z = ziz.loc[f]
        ex["zizmor"] = {t: int(z[t]) for t in TYPES if t in z and opt(z[t]) is not None}
        ex["zizmor_failed"] = int(z.get("scan_failed", 0) or 0)
    if cb is not None and f in cb.index:
        ex["codebert"] = {t: int(cb.loc[f, f"{t}__codebert"]) for t in TYPES if f"{t}__codebert" in cb.columns}
    examples.append(ex)
dump(examples, "examples.json")

if args.parity:
    os.makedirs(os.path.dirname(args.parity) or ".", exist_ok=True)
    par = [{"file": f, "features": {k: int(v) for k, v in Xall.iloc[i].items()},
            "rf": {t: float(py[(t, "rf")][i]) for t in TYPES if (t, "rf") in py},
            "tfidf": {t: float(py[(t, "tfidf")][i]) for t in TYPES if (t, "tfidf") in py}}
           for i, f in enumerate(test["file"])]
    json.dump(par, open(args.parity, "w"))
    print("wrote", args.parity)


# ---------------------------------------------------------------- results
def parse_cell(s):
    s = str(s)
    m = re.match(r"^\s*([0-9.]+)\s*\[([0-9.]+)-([0-9.]+)\]\s*$", s)
    return {"v": float(m.group(1)), "lo": float(m.group(2)), "hi": float(m.group(3))} if m else None


def score_rows(path):
    rows = []
    if not path:
        return rows
    for _, r in pd.read_csv(path).iterrows():
        rows.append({"label": r["label"], "model": r["model"], "positives": int(r["positives"]),
                     "precision": parse_cell(r["precision"]), "recall": parse_cell(r["recall"]), "f1": parse_cell(r["f1"])})
    return rows


scores = score_rows(find("test_scores.csv")) + score_rows(find("codebert_test_scores.csv"))
# zizmor from the fresh run is already inside test_scores.csv when 10_evaluate.py found results/zizmor_fresh_test.csv

mut = []
mp = find("mutation_scores.csv")
if mp:
    m = pd.read_csv(mp)
    for _, r in m.iterrows():
        mut.append({"label": r["label"], "mutation": r["mutation"], "n_files": int(r["n_files"]),
                    "zizmor_rules": opt(float(r["zizmor_rules"])), "random_forest": opt(float(r["random_forest"])),
                    "tfidf_logreg": opt(float(r["tfidf_logreg"])),
                    "zizmor_failed": float(r["zizmor_failed"]) if "zizmor_failed" in m.columns and not pd.isna(r["zizmor_failed"]) else 0.0})   # share of files zizmor aborted on
cmp_ = find("codebert_mutation_scores.csv")
if cmp_:
    c = pd.read_csv(cmp_)
    idx = {(x["label"], x["mutation"]): x for x in mut}
    for _, r in c.iterrows():
        k = (r["label"], r["mutation"])
        if k not in idx:
            idx[k] = {"label": r["label"], "mutation": r["mutation"], "n_files": int(r["n_files"])}
            mut.append(idx[k])
        idx[k]["codebert"] = opt(float(r["codebert"]))

# confusion counts of every tool vs the human labels
conf = {}
y = {t: test[t].values for t in TYPES}


def add_conf(name, t, p):
    p = np.asarray(p).astype(int); yy = y[t]
    conf.setdefault(t, {})[name] = {"tp": int(((yy == 1) & (p == 1)).sum()), "fp": int(((yy == 0) & (p == 1)).sum()),
                                    "fn": int(((yy == 1) & (p == 0)).sum()), "tn": int(((yy == 0) & (p == 0)).sum())}


for t in TYPES:
    if ziz is not None:
        add_conf("zizmor_rules", t, ziz.loc[test["file"], t].fillna(0).values)
    if (t, "rf") in py:
        add_conf("random_forest", t, py[(t, "rf")] > 0.5)
    if (t, "tfidf") in py:
        add_conf("tfidf_logreg", t, py[(t, "tfidf")] > 0.5)
    if cb is not None and f"{t}__codebert" in cb.columns:
        add_conf("codebert", t, cb.loc[test["file"], f"{t}__codebert"].values)

try:
    zv = subprocess.run(["zizmor", "--version"], capture_output=True, text=True, timeout=20).stdout.strip()
except Exception:
    zv = "unknown"
thr = None
tp = find("codebert_thresholds.csv")
if tp:
    thr = {str(k): float(v) for k, v in pd.read_csv(tp, index_col=0).iloc[:, 0].items()}
meta = {"generated": datetime.date.today().isoformat(), "zizmor_version": zv, "n_test": int(len(test)),
        "positives": {t: int(y[t].sum()) for t in TYPES}, "official_only": int(test["notes"].astype(str).str.contains("official-only").sum()) if "notes" in test else None,
        "codebert_thresholds": thr, "has_codebert": bool(cb is not None), "has_fresh_zizmor": bool(ziz is not None),
        "n_zizmor_failed": int(ziz["scan_failed"].sum()) if ziz is not None and "scan_failed" in ziz else None,
        "rf_trees": {t: len(v) for t, v in models["rf"].items()}}
dump({"meta": meta, "scores": scores, "mutation": mut, "confusion": conf}, "results.json")
print("done. Commit docs/ and turn on GitHub Pages (Settings > Pages > Deploy from a branch > main /docs).")
