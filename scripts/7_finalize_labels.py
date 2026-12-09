"""Check the finished labeling sheet and write the locked test set.
Download the finished Google Sheet as CSV, save it as data/manual_labels_filled.csv, then run:

  python3 scripts/7_finalize_labels.py data/manual_labels_filled.csv
Optional, ONLY after all labeling is done and the guide is final:
  python3 scripts/7_finalize_labels.py data/manual_labels_filled.csv --compare-key
  (compares your labels with zizmor's answers in data/manual_sample_key.csv)

Output: data/manual_labels.csv  (the trusted test set: never train on it)
Needs:  pip install pandas
"""
import sys
import pandas as pd

TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
TAGS = ["unsure", "trigger-only", "official-only", "no-permissions-block", "low-impact",
        "read-all", "short-sha", "not-a-workflow"]


def check(df):
    problems = []
    for c in ["file", "repo", "labeler"] + TYPES:
        if c not in df.columns:
            problems.append(f"missing column: {c}")
    if problems:
        return problems
    if df["file"].duplicated().any():
        problems.append("duplicate files: " + ", ".join(df.loc[df["file"].duplicated(), "file"]))
    for t in TYPES:
        blank = df[df[t].isna()]["file"].tolist()
        if blank:
            problems.append(f"{t}: {len(blank)} blank cells, e.g. {blank[0]}")
        vals = pd.to_numeric(df[t], errors="coerce")
        wrong = df[vals.notna() & ~vals.isin([0, 1])]["file"].tolist()
        if wrong:
            problems.append(f"{t}: values other than 0/1, e.g. {wrong[0]}")
    return problems


def compare(df):
    key = pd.read_csv("data/manual_sample_key.csv")
    m = df.merge(key, on="file", suffixes=("", "_zizmor"))
    print("\nHUMAN LABELS vs ZIZMOR (zizmor's answer treated as a prediction, yours as truth)")
    print("Sample is stratified (flagged and unflagged on purpose), so these are counts, not")
    print("rates for all workflows.\n")
    print(f"{'type':20s} {'TP':>4s} {'FP':>4s} {'FN':>4s} {'TN':>4s}  {'precision':>9s} {'recall':>7s}")
    for t in TYPES:
        h, z = m[t].astype(int), m[t + "_zizmor"].astype(int)
        tp = int(((h == 1) & (z == 1)).sum()); fp = int(((h == 0) & (z == 1)).sum())
        fn = int(((h == 1) & (z == 0)).sum()); tn = int(((h == 0) & (z == 0)).sum())
        p = f"{tp / (tp + fp):.2f}" if tp + fp else "n/a"
        r = f"{tp / (tp + fn):.2f}" if tp + fn else "n/a"
        print(f"{t:20s} {tp:4d} {fp:4d} {fn:4d} {tn:4d}  {p:>9s} {r:>7s}")
    print("\nFN = you said vulnerable but zizmor did not flag it (what rules miss).")
    print("FP = zizmor flagged it but you said not vulnerable (noise).")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    df = pd.read_csv(sys.argv[1])
    problems = check(df)
    if problems:
        print("Fix these in the sheet, then run again:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    for t in TYPES:
        df[t] = df[t].astype(int)
    df.to_csv("data/manual_labels.csv", index=False)
    print(f"OK: {len(df)} files from {df['repo'].nunique()} repositories saved to data/manual_labels.csv\n")
    print("Positives per label (your test set power):")
    for t in TYPES:
        n = int(df[t].sum())
        warn = "   <-- few positives, confidence intervals will be wide" if n < 20 else ""
        print(f"  {t:20s} {n:4d} of {len(df)}{warn}")
    if "notes" in df.columns:
        notes = df["notes"].fillna("").str.lower()
        print("\nNote tags used:")
        for tag in TAGS:
            c = int(notes.str.contains(tag, regex=False).sum())
            if c:
                print(f"  {tag:22s} {c}")
    if "--compare-key" in sys.argv:
        compare(df)
    print("\nLock this file: commit it, and never train on these files.")


if __name__ == "__main__":
    main()
