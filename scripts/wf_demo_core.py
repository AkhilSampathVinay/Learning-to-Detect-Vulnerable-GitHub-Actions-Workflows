"""Logic behind the demo app (no Streamlit code here, so it can be tested on its own)."""
import copy, json, os, re, subprocess, tempfile
import joblib, pandas as pd, yaml
from wf_features import features, feature_names, normalise, UNTRUSTED, SHA40, load_yaml, triggers_of

TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"]
ZIZ = {"script_injection": "template-injection", "unsafe_trigger": "dangerous-triggers",
       "unpinned_action": "unpinned-uses", "excess_permissions": "excessive-permissions"}
NICE = {"script_injection": "Script injection", "unsafe_trigger": "Unsafe privileged trigger",
        "unpinned_action": "Unpinned third-party action", "excess_permissions": "Excess permissions"}
RELIABLE = {"script_injection": "Not verified: 0 positives in the human-labeled test set",
            "unsafe_trigger": "Not verified: 1 positive in the human-labeled test set",
            "unpinned_action": "Evaluated on 25 positives", "excess_permissions": "Evaluated on 25 positives"}
MAX_BYTES = 400_000          # refuse very large inputs (protects the demo from slow or hostile YAML)
RF, TF = "Random Forest", "TF-IDF + LogReg"


def load_models(model_dir="models"):
    m = {}
    for t in TYPES:
        for name, suf in ((RF, "rf"), (TF, "tfidf")):
            p = os.path.join(model_dir, f"{t}__{suf}.joblib")
            if os.path.exists(p):
                m[(t, name)] = joblib.load(p)
    return m


def check_input(text):
    """Return (ok, message). Rejects empty, oversized, non-YAML or non-workflow input."""
    if not text or not text.strip(): return False, "Nothing to check yet."
    if len(text.encode("utf-8", errors="ignore")) > MAX_BYTES:
        return False, f"File is larger than {MAX_BYTES // 1000} KB. This demo only accepts normal-sized workflow files."
    if len(re.findall(r"(?<![\w$*])\*[A-Za-z_][\w-]*", text)) > 100:      # YAML alias "bombs" expand exponentially
        return False, "Too many YAML aliases (*name). Workflows rarely use them, and the demo refuses them for safety."
    doc = load_yaml(text)
    if doc is None: return False, "This does not parse as a YAML mapping, so it is not a workflow file."
    if not isinstance(doc.get("jobs"), dict) or not doc.get("jobs"):
        return False, "This YAML has no `jobs:` section, so it does not look like a GitHub Actions workflow."
    return True, ""


def score(models, text):
    X = pd.DataFrame([features(text)])[feature_names()]; T = [normalise(text)]
    out = {}
    for (t, name), mdl in models.items():
        out[(t, name)] = float(mdl.predict_proba(X if name == RF else T)[0][1])
    return out


def run_zizmor(text):
    """(set of rule ids or None, message). A failure is reported, never silently treated as 'clean'."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "workflow.yml")
        with open(path, "w", encoding="utf-8") as fh: fh.write(text)
        try:
            p = subprocess.run(["zizmor", "--format", "json", "--offline", path], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:
            return None, "zizmor is not installed (pip install zizmor), so its column is blank."
        except subprocess.TimeoutExpired:
            return None, "zizmor timed out on this file."
    if not p.stdout.strip().startswith("["):
        return None, "zizmor aborted while scanning this file, so its column is blank (it fails loudly on some valid files)."
    try: return {f["ident"] for f in json.loads(p.stdout)}, ""
    except Exception: return None, "zizmor output could not be read."


def verdict(rf, tf, zz):
    votes = [rf is not None and rf >= 0.5, tf is not None and tf >= 0.5, zz == "flagged"]
    n = sum(votes)
    if n >= 2: return "Likely vulnerable", "p-red", "⚠"
    if n == 1: return "Detectors disagree", "p-amber", "~"
    return "No signal", "p-green", "✓"


def table(models, text):
    sc = score(models, text); ziz, zerr = run_zizmor(text); rows = []
    for t in TYPES:
        rows.append({"key": t, "Vulnerability": NICE[t], RF: sc.get((t, RF)), TF: sc.get((t, TF)),
                     "zizmor": ("flagged" if ZIZ[t] in ziz else "clean") if ziz is not None else "n/a",
                     "How trustworthy": RELIABLE[t]})
    return rows, zerr


def _jobs(doc): return {k: v for k, v in (doc.get("jobs") or {}).items() if isinstance(v, dict)}


def facts(text):
    """Plain-language evidence read straight from the YAML (not from the models)."""
    doc = load_yaml(text); out = {t: [] for t in TYPES}
    if doc is None: return out
    jobs = _jobs(doc); f = features(text); trig = triggers_of(doc)
    uses = []
    for j in jobs.values():
        if "uses" in j: uses.append(str(j["uses"]))
        for s in j.get("steps") or []:
            if isinstance(s, dict) and "uses" in s: uses.append(str(s["uses"]))
    seen = set()
    for u in uses:
        if u in seen or u.startswith("./"): continue
        seen.add(u)
        if u.startswith("docker://"):
            if "@sha256:" not in u: out["unpinned_action"].append(f"`{u}` is a Docker image not pinned to a digest")
            continue
        owner = u.split("/")[0].lower(); ref = u.rsplit("@", 1)[1] if "@" in u else ""
        if SHA40.match(ref): continue
        if owner in ("actions", "github"):
            out["unpinned_action"].append(f"`{u}` is first-party and not SHA-pinned (zizmor counts this, our label rule does not)")
        else:
            out["unpinned_action"].append(f"`{u}` is third-party and not pinned to a 40-character commit SHA")
    top = doc.get("permissions", None); noperm = [k for k, j in jobs.items() if "permissions" not in j]
    only_call = trig == {"workflow_call"}
    if top is None and jobs and len(noperm) == len(jobs):
        out["excess_permissions"].append("No `permissions:` block at workflow or job level, so the token gets the repository default"
                                         + (" (reusable workflow: it inherits the caller's token scope)" if only_call else ""))
    elif top is None and noperm:
        out["excess_permissions"].append(f"No workflow-level permissions; jobs without their own block: {', '.join(map(str, noperm[:5]))}")
    if isinstance(top, str) and top == "write-all": out["excess_permissions"].append("Workflow grants `write-all`")
    if isinstance(top, dict):
        w = [k for k, v in top.items() if str(v) == "write"]
        if w and len(jobs) > 1: out["excess_permissions"].append(f"Workflow-level write scopes ({', '.join(w)}) apply to all {len(jobs)} jobs")
    priv = sorted({"pull_request_target", "workflow_run"} & trig)
    if priv: out["unsafe_trigger"].append(f"Privileged trigger(s): {', '.join(priv)} (these run with write access and secrets)")
    if priv and f["checkout_ref_override"]:
        out["unsafe_trigger"].append("A checkout step overrides `ref`/`repository`: untrusted code may be checked out under a privileged trigger")
    if {"issue_comment", "issues"} & trig and f["checkout_ref_override"]:
        out["unsafe_trigger"].append("A comment/issue trigger checks out a non-default ref: make sure it is a pinned SHA and the commenter is verified")
    if f["n_expr_untrusted_in_run"]:
        out["script_injection"].append(f"{f['n_expr_untrusted_in_run']} outsider-controllable expression(s) (PR title/body, head ref, commit message...) are interpolated into a script")
    if f["has_env_untrusted"]: out["script_injection"].append("Outsider-controllable values are passed through `env:` (the safe pattern if used as \"$VAR\")")
    if f["has_eval"]: out["script_injection"].append("A script uses `eval` / `bash -c` / `sh -c`")
    return out


# ---- meaning-preserving edits for the robustness tab -------------------------------------------
def canon(doc):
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


def _names(t):
    n = iter(range(1, 10**6)); return re.sub(r"(?m)^(\s*- name:\s*).*$", lambda m: f"{m.group(1)}step {next(n)}", t)


MUT = {
    "pad_comments (300 comment lines on top)": lambda t, d: "".join(f"# build note {i}: routine maintenance\n" for i in range(300)) + t,
    "strip_comments": lambda t, d: re.sub(r"(?m)^(\s*-?\s*uses:\s*\S+)[ \t]+#.*$", r"\1", re.sub(r"(?m)^\s*#.*\n", "", t)),
    "rename_steps": lambda t, d: _names(t),
    "quote_uses": lambda t, d: re.sub(r"(?m)^(\s*-?\s*uses:\s*)([^\s#'\"][^\s#]*)([ \t]*(#.*)?)$", r'\1"\2"\3', t),
    "reformat_yaml (4-space re-dump)": lambda t, d: dump(d, indent=4),
    "reorder_keys (reverse top-level order)": lambda t, d: dump(d, reverse=True),
}


def mutate(text, choice):
    """(mutated_text, ok, reason). An edit is accepted only if the parsed workflow is unchanged apart from names."""
    doc = load_yaml(text)
    if doc is None: return text, False, "input does not parse"
    try:
        m = MUT[choice](text, doc); md = load_yaml(m)
    except Exception as e:
        return text, False, f"edit failed: {e}"
    if md is None or canon(md) != canon(doc):
        return text, False, "this edit would change the parsed workflow for this file (for example a shell comment inside a script)"
    return m, True, ""
