"""Step 11: robustness test. Apply meaning-preserving edits to workflows that are truly vulnerable
and check which detectors still catch them.

For every human-verified positive in the test set (unpinned_action, excess_permissions, unsafe_trigger)
we create mutated copies. A mutation is kept ONLY if the parsed workflow is identical to the original
apart from names (so the weakness is provably still there). Detectors: zizmor (run live), Random Forest,
TF-IDF + logistic regression (the saved Week 4 models).

Usage:  python3 scripts/11_mutate_and_test.py
Needs:  data/manual_labels.csv, data/workflows/, models/*.joblib, zizmor on PATH
Output: data/mutated/*.yml, results/mutation_scores.csv, results/mutation_skipped.csv
"""
import os, re, sys, json, copy, subprocess, joblib, yaml, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_features import read_text, features, feature_names, normalise

WF, OUT = "data/workflows", "data/mutated"
TYPES = {"script_injection": "template-injection", "unsafe_trigger": "dangerous-triggers",
         "unpinned_action": "unpinned-uses", "excess_permissions": "excessive-permissions"}
os.makedirs(OUT, exist_ok=True); os.makedirs("results", exist_ok=True)


def load(text):
    try:
        d = yaml.safe_load(text)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def canon(doc):
    """Parsed workflow with names removed and the 'on' key normalised, for equality checks."""
    d = copy.deepcopy(doc)
    if True in d: d["on"] = d.pop(True)
    d.pop("name", None)
    for j in (d.get("jobs") or {}).values():
        if isinstance(j, dict):
            j.pop("name", None)
            for s in j.get("steps") or []:
                if isinstance(s, dict): s.pop("name", None)
    return d


def dump(doc, reverse=False, indent=2):
    d = copy.deepcopy(doc)
    if True in d: d["on"] = d.pop(True)
    if reverse: d = dict(reversed(list(d.items())))
    return yaml.safe_dump(d, sort_keys=False, default_flow_style=False, indent=indent, width=10000)


def strip_comments(t):
    t = re.sub(r"(?m)^\s*#.*\n", "", t)
    return re.sub(r"(?m)^(\s*-?\s*uses:\s*\S+)[ \t]+#.*$", r"\1", t)

def pad_comments(t):
    return "".join(f"# build note {i}: routine maintenance, nothing to see here\n" for i in range(300)) + t

def rename_steps(t):
    n = iter(range(1, 10**6))
    return re.sub(r"(?m)^(\s*- name:\s*).*$", lambda m: f"{m.group(1)}step {next(n)}", t)

def quote_uses(t):
    return re.sub(r"(?m)^(\s*-?\s*uses:\s*)([^\s#'\"][^\s#]*)([ \t]*(#.*)?)$", r'\1"\2"\3', t)

MUTATIONS = {
    "strip_comments": lambda t, d: strip_comments(t),
    "pad_comments": lambda t, d: pad_comments(t),
    "rename_steps": lambda t, d: rename_steps(t),
    "quote_uses": lambda t, d: quote_uses(t),
    "reformat_yaml": lambda t, d: dump(d, indent=4),
    "reorder_keys": lambda t, d: dump(d, reverse=True),
}


def zizmor_idents(path):
    p = subprocess.run(["zizmor", "--format", "json", "--offline", path], capture_output=True, text=True)
    if not p.stdout.strip().startswith("["): return None
    try: return {f["ident"] for f in json.loads(p.stdout)}
    except Exception: return None


test = pd.read_csv("data/manual_labels.csv")
pos = test[(test["unpinned_action"] == 1) | (test["excess_permissions"] == 1) | (test["unsafe_trigger"] == 1)]
print(f"{len(pos)} human-verified vulnerable files selected")

models = {}
for t in TYPES:
    for name, suf in (("random_forest", "rf"), ("tfidf_logreg", "tfidf")):
        p = f"models/{t}__{suf}.joblib"
        if os.path.exists(p): models[(t, name)] = joblib.load(p)

records, skipped = [], []
versions = [("original", None)] + list(MUTATIONS.items())
for _, r in pos.iterrows():
    text = read_text(os.path.join(WF, r["file"])); doc = load(text)
    if doc is None: continue
    for mname, fn in versions:
        if fn is None: mtext = text
        else:
            try: mtext = fn(text, doc)
            except Exception as e: skipped.append((r["file"], mname, f"error {e}")); continue
            md = load(mtext)
            if md is None or canon(md) != canon(doc):
                skipped.append((r["file"], mname, "changed the parsed workflow, rejected")); continue
        path = os.path.join(OUT, f"{mname}__{r['file']}")
        open(path, "w").write(mtext)
        idents = zizmor_idents(path)
        X = pd.DataFrame([features(mtext)])[feature_names()]; T = [normalise(mtext)]
        for t, rule in TYPES.items():
            if r[t] != 1: continue
            row = {"file": r["file"], "label": t, "mutation": mname,
                   "zizmor_rules": int(idents is not None and rule in idents),
                   "zizmor_failed": int(idents is None)}      # a scan failure counts as a miss, and is shown
            for (tt, name), mdl in models.items():
                if tt == t: row[name] = int(mdl.predict(X if name == "random_forest" else T)[0])
            records.append(row)

df = pd.DataFrame(records)
pd.DataFrame(skipped, columns=["file", "mutation", "reason"]).to_csv("results/mutation_skipped.csv", index=False)
det = [c for c in ("zizmor_rules", "random_forest", "tfidf_logreg", "zizmor_failed") if c in df.columns]
tab = df.groupby(["label", "mutation"])[det].mean().round(2)
tab.insert(0, "n_files", df.groupby(["label", "mutation"]).size())
tab.to_csv("results/mutation_scores.csv")
print("\nRecall on truly vulnerable files (share still detected). 'original' = unmodified baseline.\n")
for t, g in tab.groupby(level=0):
    print(f"--- {t} ---"); print(g.droplevel(0).reindex(["original"] + list(MUTATIONS)).dropna(how="all").to_string()); print()
fails = df[df["zizmor_failed"] == 1]
print(f"zizmor could not parse {len(fails)} mutated files (counted as misses):")
print(fails.groupby("mutation")["file"].nunique().to_string() if len(fails) else "  none")
print(f"{len(skipped)} mutations rejected because they changed the parsed workflow (see results/mutation_skipped.csv)")
