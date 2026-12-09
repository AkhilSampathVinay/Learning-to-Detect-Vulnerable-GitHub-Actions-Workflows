"""Shared helpers for Week 4: reading workflows, handcrafted features, text normalisation.
Never uses zizmor output as a feature (that would leak the weak label)."""
import re, yaml

TRIGGERS = ["pull_request", "pull_request_target", "workflow_run", "issue_comment", "issues",
            "push", "schedule", "workflow_dispatch", "workflow_call", "release", "pull_request_review"]
UNTRUSTED = re.compile(
    r"github\.event\.(issue|pull_request|comment|review|review_comment|discussion)\.(title|body)"
    r"|github\.head_ref|github\.event\.pull_request\.head\.(ref|label)"
    r"|github\.event\.(commits|head_commit)|github\.event\.workflow_run\.(head_branch|head_commit|display_title)")
EXPR = re.compile(r"\$\{\{(.*?)\}\}", re.S)
SHA40 = re.compile(r"^[0-9a-f]{40}$")
BRANCHY = {"main", "master", "latest", "develop", "dev", "head", "stable", "release"}


def read_text(path):
    try:
        return open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return ""


def load_yaml(text):
    try:
        doc = yaml.safe_load(text)
        return doc if isinstance(doc, dict) else None
    except Exception:
        return None


def triggers_of(doc):
    on = doc.get("on", doc.get(True))
    if isinstance(on, str):
        return {on}
    if isinstance(on, list):
        return set(map(str, on))
    if isinstance(on, dict):
        return set(map(str, on))
    return set()


def feature_names():
    return (["n_lines", "n_jobs", "n_steps", "parse_ok"] + ["on_" + t for t in TRIGGERS] +
            ["has_top_perms", "top_perms_write_count", "top_write_all", "top_perms_empty", "n_jobs_with_perms",
             "all_jobs_have_perms", "n_uses", "n_uses_official", "n_uses_third", "n_uses_third_sha",
             "n_uses_third_tag", "n_uses_third_branchy", "n_uses_local", "n_uses_docker",
             "n_expr", "n_expr_untrusted", "n_expr_in_run", "n_expr_untrusted_in_run",
             "checkout_ref_override", "n_secrets", "has_eval", "self_hosted", "has_env_untrusted",
             "privileged_and_checkout_ref"])


def features(text):
    f = {k: 0 for k in feature_names()}
    f["n_lines"] = text.count("\n") + 1
    doc = load_yaml(text)
    if doc is None:
        return f
    f["parse_ok"] = 1
    trig = triggers_of(doc)
    for t in TRIGGERS:
        f["on_" + t] = int(t in trig)
    top = doc.get("permissions", None)
    f["has_top_perms"] = int("permissions" in doc)
    if isinstance(top, str):
        f["top_write_all"] = int(top == "write-all")
    elif isinstance(top, dict):
        f["top_perms_empty"] = int(len(top) == 0)
        f["top_perms_write_count"] = sum(1 for v in top.values() if str(v) == "write")
    jobs = {k: v for k, v in (doc.get("jobs") or {}).items() if isinstance(v, dict)}
    f["n_jobs"] = len(jobs)
    f["n_jobs_with_perms"] = sum(1 for j in jobs.values() if "permissions" in j)
    f["all_jobs_have_perms"] = int(bool(jobs) and f["n_jobs_with_perms"] == len(jobs))
    uses, runs = [], []
    for j in jobs.values():
        if "uses" in j:
            uses.append(str(j["uses"]))
        if "self-hosted" in str(j.get("runs-on", "")):
            f["self_hosted"] = 1
        for env in (j.get("env"), doc.get("env")):
            if isinstance(env, dict) and any(UNTRUSTED.search(str(v)) for v in env.values()):
                f["has_env_untrusted"] = 1
        for s in j.get("steps") or []:
            if not isinstance(s, dict):
                continue
            f["n_steps"] += 1
            if "uses" in s:
                uses.append(str(s["uses"]))
                w = s.get("with") or {}
                if str(s["uses"]).lower().startswith("actions/checkout") and isinstance(w, dict) and ("ref" in w or "repository" in w):
                    f["checkout_ref_override"] = 1
                if isinstance(w, dict) and "script" in w:
                    runs.append(str(w["script"]))
            if "run" in s:
                runs.append(str(s["run"]))
            if isinstance(s.get("env"), dict) and any(UNTRUSTED.search(str(v)) for v in s["env"].values()):
                f["has_env_untrusted"] = 1
    for u in uses:
        f["n_uses"] += 1
        if u.startswith("./"):
            f["n_uses_local"] += 1
        elif u.startswith("docker://"):
            f["n_uses_docker"] += 1
        else:
            owner = u.split("/")[0].lower()
            ref = u.rsplit("@", 1)[1] if "@" in u else ""
            if owner in ("actions", "github"):
                f["n_uses_official"] += 1
            else:
                f["n_uses_third"] += 1
                if SHA40.match(ref):
                    f["n_uses_third_sha"] += 1
                elif ref.lower() in BRANCHY:
                    f["n_uses_third_branchy"] += 1
                else:
                    f["n_uses_third_tag"] += 1
    for body in runs:
        ex = [m.group(1) for m in EXPR.finditer(body)]
        f["n_expr_in_run"] += len(ex)
        f["n_expr_untrusted_in_run"] += sum(1 for e in ex if UNTRUSTED.search(e))
        if re.search(r"\b(eval|bash -c|sh -c)\b", body):
            f["has_eval"] = 1
    allex = [m.group(1) for m in EXPR.finditer(text)]
    f["n_expr"] = len(allex)
    f["n_expr_untrusted"] = sum(1 for e in allex if UNTRUSTED.search(e))
    f["n_secrets"] = len(re.findall(r"secrets\.", text))
    f["privileged_and_checkout_ref"] = int((f["on_pull_request_target"] or f["on_workflow_run"]) and f["checkout_ref_override"])
    return f


def normalise(text):
    """Strip comments and collapse whitespace so TF-IDF and de-duplication see structure, not formatting."""
    text = re.sub(r"(?m)#.*$", "", text)
    return re.sub(r"\s+", " ", text).strip()
