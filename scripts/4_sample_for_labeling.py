"""Step 4 (Week 3 start): pick ~200 files for MANUAL labeling, without showing zizmor's answers.
Usage:  python3 scripts/4_sample_for_labeling.py
Output: data/manual_review/            copies of the files to read
        data/manual_sample.csv         blank labeling sheet (upload to Google Sheets)
        data/manual_sample_key.csv     zizmor's labels for these files (DO NOT LOOK while labeling)
"""
import os, shutil, pandas as pd

SEED, TYPES = 42, ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
df = pd.read_csv("data/labels.csv")
df = df.sample(frac=1, random_state=SEED)
df = df.drop_duplicates("repo")                      # one file per repo: independent samples

picks = []
for t in TYPES:                                      # 15 flagged files per type
    pool = df[(df[t] == 1) & ~df["file"].isin([p for g in picks for p in g["file"]])]
    g = pool.head(15).copy(); g["group"] = "flagged_" + t; picks.append(g)
used = set(pd.concat(picks)["file"])
rest = df[~df["file"].isin(used)]
g = rest[rest["any_vulnerable"] == 0].head(90).copy(); g["group"] = "unflagged"; picks.append(g)
used |= set(g["file"]); rest = df[~df["file"].isin(used)]
# borderline: zizmor flagged other issues, but none of our four types
b = df[(~df["file"].isin(used)) & (df["any_vulnerable"] == 0) & (df["all_findings"].notna())].head(50).copy()
b["group"] = "borderline_other_findings"; picks.append(b)

s = pd.concat(picks).sample(frac=1, random_state=SEED).reset_index(drop=True)
s["labeler"] = ["both"] * 20 + ["akhil" if i % 2 == 0 else "trisha" for i in range(len(s) - 20)]
os.makedirs("data/manual_review", exist_ok=True)
for f in s["file"]: shutil.copy(os.path.join("data/workflows", f), os.path.join("data/manual_review", f))
s[["file", "repo", "labeler"]].assign(**{t: "" for t in TYPES}, notes="").to_csv("data/manual_sample.csv", index=False)
s[["file", "group"] + TYPES].to_csv("data/manual_sample_key.csv", index=False)
print(f"Sampled {len(s)} files from {s['repo'].nunique()} repos.")
print(s["group"].value_counts().to_string())
