"""Step 13: re-run zizmor FRESH (no cache) on the 200 human-labeled test files and score it.

Why: step 3 reuses cached zizmor results, which may come from an older zizmor version. The numbers in the
report must come from one known version, so we run it again here and record the version.

Usage:  python3 scripts/13_zizmor_fresh_test.py
Output: results/zizmor_fresh_test.csv (per-file findings), results/zizmor_version.txt, prints TP/FP/FN/TN per label
"""
import os, json, subprocess, pandas as pd

TYPES = {"script_injection": "template-injection", "unsafe_trigger": "dangerous-triggers",
         "unpinned_action": "unpinned-uses", "excess_permissions": "excessive-permissions"}
ver = subprocess.run(["zizmor", "--version"], capture_output=True, text=True).stdout.strip()
test = pd.read_csv("data/manual_labels.csv")
rows = []
for f in test["file"]:
    p = subprocess.run(["zizmor", "--format", "json", "--offline", os.path.join("data/workflows", f)],
                       capture_output=True, text=True)
    ok = p.stdout.strip().startswith("[")
    idents = {x["ident"] for x in json.loads(p.stdout)} if ok else set()
    rows.append({"file": f, "scan_failed": int(not ok), **{t: int(r in idents) for t, r in TYPES.items()}})
z = pd.DataFrame(rows); os.makedirs("results", exist_ok=True)
z.to_csv("results/zizmor_fresh_test.csv", index=False)
open("results/zizmor_version.txt", "w").write(ver + "\n")
print(f"{ver}; scan failures: {int(z['scan_failed'].sum())} ({', '.join(z[z.scan_failed==1]['file']) or 'none'})")
print(f"{'type':20s} TP  FP  FN  TN  precision recall   (scan failures count as 'not flagged')")
for t in TYPES:
    y, q = test[t].values, z[t].values
    tp = int(((y == 1) & (q == 1)).sum()); fp = int(((y == 0) & (q == 1)).sum())
    fn = int(((y == 1) & (q == 0)).sum()); tn = int(((y == 0) & (q == 0)).sum())
    pr = f"{tp/(tp+fp):.2f}" if tp + fp else "n/a"; rc = f"{tp/(tp+fn):.2f}" if tp + fn else "n/a"
    print(f"{t:20s} {tp:3d} {fp:3d} {fn:3d} {tn:3d}  {pr:9s} {rc}")
