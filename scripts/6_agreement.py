"""Agreement between two labelers on the files both of you labeled (the first 20 rows).
Each person exports their own copy of the sheet as CSV. Columns needed: file, script_injection,
unsafe_trigger, unpinned_action, excess_permissions (other columns are ignored).

Usage:  python3 scripts/6_agreement.py data/labels_akhil.csv data/labels_trisha.csv
Needs:  pip install pandas
"""
import sys
import pandas as pd

TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]


def load(path):
    df = pd.read_csv(path)
    missing = [c for c in ["file"] + TYPES if c not in df.columns]
    if missing:
        sys.exit(f"{path}: missing columns {missing}")
    return df.set_index("file")[TYPES]


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    if pe == 1:
        return po, None          # no variation, kappa is undefined
    return po, (po - pe) / (1 - pe)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    a, b = load(sys.argv[1]), load(sys.argv[2])
    common = [f for f in a.index if f in b.index]
    a, b = a.loc[common], b.loc[common]
    # keep only rows where both people filled every label
    done = a.notna().all(axis=1) & b.notna().all(axis=1)
    a, b = a[done].astype(int), b[done].astype(int)
    bad = [t for t in TYPES if not set(a[t]) | set(b[t]) <= {0, 1}]
    if bad:
        sys.exit(f"Labels must be 0 or 1. Problem in: {bad}")
    n = len(a)
    if n == 0:
        sys.exit("No files were labeled by both of you yet.")
    print(f"Files labeled by both: {n}\n")
    print(f"{'label':20s} {'agree %':>8s} {'kappa':>8s}   reading")
    worst = []
    for t in TYPES:
        po, k = kappa(list(a[t]), list(b[t]))
        if k is None:
            kt, note = "n/a", "no variation (all same), rely on % agreement"
        else:
            kt = f"{k:.2f}"
            note = "strong" if k >= 0.8 else "acceptable" if k >= 0.6 else "FIX THE GUIDE"
            if k < 0.6:
                worst.append(t)
        print(f"{t:20s} {po * 100:7.0f}% {kt:>8s}   {note}")
    print("\nDisagreements to discuss (open the file, point to the line, decide together):")
    any_dis = False
    for t in TYPES:
        diff = [f for f in a.index if a.at[f, t] != b.at[f, t]]
        for f in diff:
            any_dis = True
            print(f"  {t:20s} {f}   (first person: {a.at[f, t]}, second: {b.at[f, t]})")
    if not any_dis:
        print("  none")
    if worst:
        print(f"\nBelow 0.6 for: {', '.join(worst)}. Revise those rules in the guide and label"
              " 10 more files for that type before continuing.")
    print("\nWith about 20 files and few positives, kappa is unstable. Report % agreement too.")


if __name__ == "__main__":
    main()
