"""Review card for manual labeling. It shows FACTS from a workflow file, never verdicts.
You still read the file and decide, using the labeling guide.

Usage (run from the repo's main folder):
  python3 scripts/5_label_helper.py 12          # row 12 of data/manual_sample.csv (1 = first row)
  python3 scripts/5_label_helper.py 12 20       # rows 12 to 20
  python3 scripts/5_label_helper.py --file data/manual_review/some_file.yml
Needs: pip install pyyaml pandas
It never opens data/manual_sample_key.csv (zizmor's answers).
"""
import os, re, sys
import yaml

PRIV = {"pull_request_target", "workflow_run"}
OUTSIDER = {"pull_request", "pull_request_target", "issues", "issue_comment", "discussion",
            "discussion_comment", "pull_request_review", "pull_request_review_comment",
            "workflow_run", "fork"}
UNTRUSTED = [
    r"github\.event\.(issue|pull_request|comment|review|review_comment|discussion)\.(title|body)",
    r"github\.event\.pull_request\.head\.(ref|label)",
    r"github\.event\.pull_request\.head\.repo\.(default_branch|full_name)",
    r"github\.head_ref",
    r"github\.event\.(commits|head_commit)",
    r"github\.event\.workflow_run\.(head_branch|head_commit|pull_requests)",
    r"github\.event\.pages",
    r"github\.event\.(review|comment|review_comment)\.body",
]
EXPR = re.compile(r"\$\{\{(.*?)\}\}", re.S)


def untrusted(expr):
    return any(re.search(p, expr) for p in UNTRUSTED)


def classify_uses(u):
    if u.startswith("./"):
        return "local action"
    if u.startswith("docker://"):
        return "docker, pinned by digest" if "@sha256:" in u else "docker, NOT pinned by digest"
    if "@" not in u:
        return "no @ref"
    path, ref = u.rsplit("@", 1)
    owner = path.split("/")[0].lower()
    who = "official" if owner in ("actions", "github") else "third-party"
    if re.fullmatch(r"[0-9a-f]{40}", ref):
        pin = "full SHA (pinned)"
    elif re.fullmatch(r"[0-9a-f]{7,39}", ref):
        pin = "SHORT SHA"
    else:
        pin = f"tag/branch '{ref}'"
    return f"{who}, {pin}"


def triggers(doc):
    on = doc.get("on", doc.get(True))          # YAML reads the key 'on' as True
    if on is None:
        return {}
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return {k: None for k in on}
    return on


def show_exprs(label, text, indent="    "):
    for m in EXPR.finditer(str(text)):
        e = " ".join(m.group(1).split())
        tag = "  <-- outsider-controllable" if untrusted(e) else ""
        if e.startswith("inputs.") or e.startswith("steps."):
            tag = "  <-- trace where this value comes from"
        print(f"{indent}{label}: ${{{{ {e} }}}}{tag}")


def card(path, row_info=""):
    print("=" * 72)
    print(f"FILE: {os.path.basename(path)}  {row_info}")
    print("=" * 72)
    text = open(path, encoding="utf-8", errors="ignore").read()
    try:
        doc = yaml.safe_load(text)
        assert isinstance(doc, dict)
    except Exception as ex:
        print(f"Could not parse as a workflow ({type(ex).__name__}). Read it by hand;"
              " if it is not a real workflow, label all 0 and note 'not-a-workflow'.")
        print("\n".join(text.splitlines()[:15]))
        return
    t = triggers(doc)
    print("TRIGGERS:", ", ".join(t) or "(none found)")
    print("  privileged triggers:", ", ".join(sorted(set(t) & PRIV)) or "none")
    print("  outsider-triggerable:", ", ".join(sorted(set(t) & OUTSIDER)) or "none")
    top = doc.get("permissions", "MISSING")
    print("PERMISSIONS (top level):", top)
    jobs = doc.get("jobs") or {}
    for jn, job in jobs.items():
        if isinstance(job, dict):
            print(f"  job '{jn}' permissions:", job.get("permissions", "-"))
    print("ACTIONS USED:")
    n_secrets = len(re.findall(r"secrets\.", text))
    flags = []
    for jn, job in jobs.items():
        if not isinstance(job, dict):
            continue
        if "uses" in job:
            print(f"  [{jn}] reusable workflow: {job['uses']}  ->  {classify_uses(str(job['uses']))}")
        for scope, envs in ((f"[{jn}] job", job.get("env")), ("[workflow]", doc.get("env"))):
            if isinstance(envs, dict):
                for k, v in envs.items():
                    for m in EXPR.finditer(str(v)):
                        e = " ".join(m.group(1).split())
                        if untrusted(e):
                            print(f"  {scope} env {k} <- ${{{{ {e} }}}}  (outsider-controllable)")
        for i, st in enumerate(job.get("steps") or []):
            if not isinstance(st, dict):
                continue
            where = f"[{jn} step {i + 1}]"
            if "uses" in st:
                u = str(st["uses"])
                print(f"  {where} {u}  ->  {classify_uses(u)}")
                w = st.get("with") or {}
                if u.lower().startswith("actions/checkout") and isinstance(w, dict):
                    for k in ("ref", "repository"):
                        if k in w:
                            print(f"      checkout override: {k} = {w[k]}")
                if u.lower().startswith("actions/github-script") and isinstance(w, dict) and "script" in w:
                    flags.append((where, "github-script script", w["script"]))
            if "run" in st:
                flags.append((where, "run", st["run"]))
                if re.search(r"\b(eval|bash -c|sh -c)\b", str(st["run"])):
                    print(f"  {where} NOTE: this run block uses eval / bash -c / sh -c")
            env = st.get("env") or {}
            if isinstance(env, dict):
                for k, v in env.items():
                    for m in EXPR.finditer(str(v)):
                        e = " ".join(m.group(1).split())
                        if untrusted(e):
                            print(f"  {where} env {k} <- ${{{{ {e} }}}}  (outsider-controllable)")
    print("EXPRESSIONS INSIDE run: / github-script script:")
    found = False
    for where, kind, body in flags:
        if EXPR.search(str(body)):
            found = True
            print(f"  {where} ({kind})")
            show_exprs("expr", body)
    if not found:
        print("  none")
    print(f"SECRETS referenced: {n_secrets} time(s)")
    print("-" * 72)
    print("Facts only. Decide each label from the whole file and the guide, then note unsure cases.\n")


def main(argv):
    if not argv:
        sys.exit(__doc__)
    if argv[0] == "--file":
        card(argv[1])
        return
    import pandas as pd
    sheet = pd.read_csv("data/manual_sample.csv")
    a = int(argv[0])
    b = int(argv[1]) if len(argv) > 1 else a
    for n in range(a, b + 1):
        row = sheet.iloc[n - 1]
        card(os.path.join("data/manual_review", row["file"]), f"(row {n}, labeler: {row['labeler']})")


if __name__ == "__main__":
    main(sys.argv[1:])
