"""Step 2: remove exact and near-duplicate workflow files.
Needs:  pip install datasketch pandas
Usage:  python3 scripts/2_dedupe.py
Output: data/dedup_index.csv  (kept files, with a duplicate-group id)
"""
import os, re, hashlib, pandas as pd
from datasketch import MinHash, MinHashLSH

DIR, THRESH = "data/workflows", 0.9
idx = pd.read_csv("data/collected_index.csv")
idx = idx.sort_values("stars", ascending=False).reset_index(drop=True)   # keep the most-starred copy

def normalize(text):
    text = re.sub(r"#.*", "", text)                  # drop comments
    return re.sub(r"\s+", " ", text).strip().lower()

def shingles(text, k=5):
    t = text.split()
    return {" ".join(t[i:i + k]) for i in range(max(len(t) - k + 1, 1))}

lsh = MinHashLSH(threshold=THRESH, num_perm=128)
kept, group_of, seen_exact = [], {}, {}
for i, row in idx.iterrows():
    path = os.path.join(DIR, row["file"])
    if not os.path.exists(path): continue
    norm = normalize(open(path, encoding="utf-8", errors="ignore").read())
    if len(norm) < 20: continue
    h = hashlib.sha256(norm.encode()).hexdigest()
    if h in seen_exact:                              # exact duplicate
        group_of[row["file"]] = seen_exact[h]; continue
    m = MinHash(num_perm=128)
    for s in shingles(norm): m.update(s.encode())
    near = lsh.query(m)
    if near:                                         # near duplicate of a kept file
        group_of[row["file"]] = near[0]; seen_exact[h] = near[0]; continue
    lsh.insert(row["file"], m); seen_exact[h] = row["file"]
    kept.append(i)

out = idx.loc[kept].copy()
out["dup_group"] = out["file"]
out.to_csv("data/dedup_index.csv", index=False)
print(f"Started with {len(idx)} files, kept {len(out)} after removing "
      f"{len(idx) - len(out)} duplicates from {out['repo'].nunique()} repositories.")
