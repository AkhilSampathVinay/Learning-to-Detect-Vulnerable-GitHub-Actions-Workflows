"""Step 8: build leakage-safe train/validation sets from the weak zizmor labels.

Removes: the 200 manual test files, every file from a test repository, and any file that is a
near-duplicate (MinHash Jaccard >= 0.9) of a test file. Splits the rest 80/20 BY REPOSITORY.

Usage:  python3 scripts/8_build_training_set.py
Needs:  data/labels.csv, data/manual_labels.csv, data/workflows/
Output: data/train.csv, data/val.csv
"""
import os, sys, pandas as pd
from sklearn.model_selection import GroupShuffleSplit
from datasketch import MinHash
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf_features import read_text, normalise

WF = "data/workflows"
TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]


def mh(text):
    toks = normalise(text).split()
    m = MinHash(num_perm=128)
    for i in range(max(1, len(toks) - 4)):
        m.update(" ".join(toks[i:i + 5]).encode())
    return m


labels = pd.read_csv("data/labels.csv")
test = pd.read_csv("data/manual_labels.csv")
n0 = len(labels)
labels = labels[~labels["file"].isin(test["file"])]
labels = labels[~labels["repo"].isin(set(test["repo"]))]
print(f"Removed test files and their repos: {n0} -> {len(labels)}")

test_hashes = [mh(read_text(os.path.join(WF, f))) for f in test["file"]]
keep = []
for f in labels["file"]:
    m = mh(read_text(os.path.join(WF, f)))
    keep.append(not any(m.jaccard(t) >= 0.9 for t in test_hashes))
dropped = len(keep) - sum(keep)
labels = labels[keep].reset_index(drop=True)
print(f"Removed {dropped} near-duplicates of test files -> {len(labels)} files, {labels['repo'].nunique()} repos")

gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
tr, va = next(gss.split(labels, groups=labels["repo"]))
cols = ["file", "repo"] + TYPES
labels.iloc[tr][cols].to_csv("data/train.csv", index=False)
labels.iloc[va][cols].to_csv("data/val.csv", index=False)
print(f"train {len(tr)} files / val {len(va)} files (no repo appears in both)")
for name, idx in (("train", tr), ("val", va)):
    print(name, labels.iloc[idx][TYPES].sum().to_dict())
