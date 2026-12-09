"""Step 12a: bundle everything CodeBERT needs into one zip to upload to Google Colab.

Usage:  python3 scripts/12_pack_for_colab.py
Output: colab_bundle.zip  (CSV splits + only the workflow files that are used + mutated test copies)
Do NOT include data/manual_sample_key.csv or any token: this script never touches them.
"""
import os, zipfile, pandas as pd

csvs = ["data/train.csv", "data/val.csv", "data/manual_labels.csv"]
files = set()
for c in csvs:
    files |= set(pd.read_csv(c)["file"])
n = 0
with zipfile.ZipFile("colab_bundle.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for c in csvs:
        z.write(c, c)
    for f in sorted(files):
        p = os.path.join("data/workflows", f)
        if os.path.exists(p):
            z.write(p, p); n += 1
    if os.path.isdir("data/mutated"):
        for f in sorted(os.listdir("data/mutated")):
            z.write(os.path.join("data/mutated", f), os.path.join("data/mutated", f))
print(f"colab_bundle.zip: {n} workflow files, size {os.path.getsize('colab_bundle.zip')/1e6:.1f} MB")
