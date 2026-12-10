"""Step 3: run zizmor on every kept file and build weak labels.
Needs:  pip install zizmor pandas
Usage:  python3 scripts/3_run_zizmor.py
Output: data/zizmor_raw/*.json (raw results) and data/labels.csv (the weak labels)
"""
import os, json, subprocess, pandas as pd
from concurrent.futures import ThreadPoolExecutor

DIR, RAW = "data/workflows", "data/zizmor_raw"
os.makedirs(RAW, exist_ok=True)
# Our vulnerability types <- zizmor rule names
TYPES = {"script_injection": "template-injection",
         "unsafe_trigger": "dangerous-triggers",
         "unpinned_action": "unpinned-uses",
         "excess_permissions": "excessive-permissions"}

def run(fn):
    out = os.path.join(RAW, fn + ".json")
    if not os.path.exists(out):
        # zizmor exits non-zero when it finds problems, so do not treat that as an error
        p = subprocess.run(["zizmor", "--format", "json", "--offline", os.path.join(DIR, fn)],
                           capture_output=True, text=True)
        if p.stdout.strip().startswith("["):
            open(out, "w").write(p.stdout)
        else:
            return fn, None                          # zizmor could not parse this file
    try:
        idents = [f["ident"] for f in json.load(open(out))]
    except Exception:
        return fn, None
    return fn, idents

idx = pd.read_csv("data/dedup_index.csv")
with ThreadPoolExecutor(max_workers=4) as ex:
    results = dict(ex.map(run, idx["file"]))

rows = []
for _, r in idx.iterrows():
    idents = results.get(r["file"])
    if idents is None: continue                      # skip unparsable files
    row = {"file": r["file"], "repo": r["repo"], "created_at": r["created_at"],
           "all_findings": ";".join(sorted(set(idents)))}
    for t, rule in TYPES.items(): row[t] = int(rule in idents)
    row["any_vulnerable"] = int(any(row[t] for t in TYPES))
    rows.append(row)
df = pd.DataFrame(rows); df.to_csv("data/labels.csv", index=False)
print(f"Labeled {len(df)} files ({len(idx) - len(df)} skipped as unparsable)")
print(df[list(TYPES) + ["any_vulnerable"]].sum().to_string())
