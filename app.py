"""Demo interface: score a GitHub Actions workflow with our detectors and compare with zizmor.

Run:   python3 -m streamlit run app.py        (from anywhere; paths are resolved next to this file)
Needs: pip install -r requirements.txt, models/*.joblib (from scripts/9_train_baselines.py), scripts/wf_features.py,
       scripts/wf_demo_core.py. Optional: zizmor on PATH; data/manual_labels.csv + data/workflows/ (or a demo_data/ copy) for examples.
"""
import html as _html, os, sys
from pathlib import Path
import pandas as pd, streamlit as st

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "scripts"))
import wf_demo_core as core
from wf_demo_core import TYPES, NICE, RF, TF
from wf_features import features, load_yaml, triggers_of

st.set_page_config(page_title="Workflow Checker", page_icon="🛡️", layout="wide")
st.markdown("""
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 4.2rem; max-width: 1200px;}
header[data-testid="stHeader"] {background: transparent;}
.stDeployButton {display: none;}
.hero {padding: 1.4rem 1.6rem; border-radius: 14px; margin-bottom: 1rem; color: #fff;
       background: linear-gradient(120deg, #0b2a4a 0%, #0969da 100%);}
.hero h1 {margin: 0; font-size: 1.7rem; font-weight: 700; letter-spacing: -0.01em; color: #fff;}
.hero p {margin: .35rem 0 0 0; opacity: .88; font-size: .95rem;}
.card {border: 1px solid rgba(128,128,128,.28); border-radius: 12px; padding: 1rem 1.1rem; margin-bottom: .9rem;
       background: rgba(128,128,128,.06); height: 100%;}
.card h3 {margin: 0 0 .5rem 0; font-size: 1.02rem; font-weight: 650;}
.pill {display: inline-block; padding: .18rem .6rem; border-radius: 999px; font-size: .78rem; font-weight: 650; color: #fff;}
.p-red {background: #cf222e;} .p-amber {background: #9a6700;} .p-green {background: #1a7f37;} .p-gray {background: #6e7781;}
.row {display: flex; align-items: center; gap: .6rem; margin: .32rem 0; font-size: .86rem;}
.row .lab {width: 7.6rem; opacity: .85;}
.bar {flex: 1; height: 8px; border-radius: 6px; background: rgba(128,128,128,.25); overflow: hidden;}
.bar > span {display: block; height: 100%; border-radius: 6px; background: #0969da;}
.val {width: 2.8rem; text-align: right; font-variant-numeric: tabular-nums;}
.chip {display: inline-block; padding: .1rem .55rem; margin: .1rem .25rem .1rem 0; border-radius: 6px; font-size: .78rem;
       border: 1px solid rgba(128,128,128,.4);}
.note {font-size: .78rem; opacity: .75; margin-top: .45rem;}
.badge {font-size: .72rem; padding: .08rem .45rem; border-radius: 6px; border: 1px solid rgba(128,128,128,.5); margin-left: .4rem; opacity: .9;}
</style>
<div class="hero"><h1>🛡️ GitHub Actions Workflow Checker</h1>
<p>Compares machine-learning detectors with the rule-based scanner zizmor. Research demo for "Beyond Rules: Learning to Detect Vulnerable GitHub Actions Workflows".</p></div>
""", unsafe_allow_html=True)
@st.cache_resource
def get_models(): return core.load_models(str(BASE / "models"))


@st.cache_data(show_spinner=False)
def cached_table(text, _models): return core.table(_models, text)


@st.cache_data(show_spinner=False)
def cached_facts(text): return core.facts(text)


MODELS = get_models()
if not MODELS:
    st.error("No trained models found in the `models/` folder next to app.py. Run `python3 scripts/9_train_baselines.py` first.")
    st.stop()


def esc(x): return _html.escape(str(x))


def bar(label, p):
    if p is None: return f'<div class="row"><span class="lab">{label}</span><span style="opacity:.6">no model</span></div>'
    return (f'<div class="row"><span class="lab">{label}</span><div class="bar"><span style="width:{p*100:.0f}%"></span></div>'
            f'<span class="val">{p*100:.0f}%</span></div>')


def card(r, human_row=None, ev=None):
    t = r["key"]; v, cls, icon = core.verdict(r[RF], r[TF], r["zizmor"])
    z = {"flagged": "🚩 flagged", "clean": "✓ clean", "n/a": "n/a"}[r["zizmor"]]
    badges = ""
    if human_row is not None: badges += f'<span class="badge" style="margin:0 .4rem 0 0">human: {"vulnerable" if int(human_row[t]) else "not vulnerable"}</span>'
    if "Evaluated" not in r["How trustworthy"]: badges += '<span class="badge" style="margin:0 .4rem 0 0">unverified on test set</span>'
    badges = f'<div style="margin:-.2rem 0 .5rem 0">{badges}</div>' if badges else ""
    note = ""
    if t == "unpinned_action" and r["zizmor"] == "flagged" and ev and ev[t] and all("first-party" in e for e in ev[t]):
        note = '<div class="note">zizmor flags first-party tags such as actions/checkout@v4; our label rule counts third-party actions only.</div>'
    return (f'<div class="card"><h3>{esc(NICE[t])}</h3>{badges}<span class="pill {cls}">{icon} {v}</span>'
            f'{bar(RF, r[RF])}{bar(TF, r[TF])}<div class="row"><span class="lab">zizmor</span><span>{z}</span></div>'
            f'<div class="note">{esc(r["How trustworthy"])}</div>{note}</div>')


# ---------------------------------------------------------------- input
EX = next((d for d in (BASE / "data", BASE / "demo_data") if (d / "manual_labels.csv").exists() and (d / "workflows").is_dir()), None)
example, human = "", None
with st.sidebar:
    st.header("Workflow")
    if EX is not None:
        lab = pd.read_csv(EX / "manual_labels.csv")
        pick = st.selectbox("Example from the test set", ["(none)"] + list(lab["file"]))
        if pick != "(none)":
            example = (EX / "workflows" / pick).read_text(encoding="utf-8", errors="ignore")
            human = lab[lab["file"] == pick].iloc[0]
    up = st.file_uploader("Upload a .yml file", type=["yml", "yaml"])
    if up is not None:
        if up.size > core.MAX_BYTES: st.error("That file is too large for this demo.")
        else: example = up.getvalue().decode("utf-8", errors="ignore"); human = None
    st.divider()
    st.caption("Models: Random Forest on structural features, TF-IDF + logistic regression on the text. Trained on weak zizmor labels; "
               "tested on 200 AI-assisted, human-reviewed files. **Not a security tool.**")

with st.expander("Workflow YAML (edit or paste here)", expanded=not example):
    text = st.text_area("YAML", value=example, height=260, key=f"txt_{abs(hash(example))}", label_visibility="collapsed")
if human is not None and text.strip() != example.strip(): human = None      # the file was edited: the human label no longer applies

ok, msg = core.check_input(text)
if not ok:
    (st.info if not text.strip() else st.error)(msg if text.strip() else "Pick an example in the sidebar, upload a file, or paste a workflow above.")
    st.stop()

# ---------------------------------------------------------------- overview + results
doc = load_yaml(text); f0 = features(text)
chips = "".join(f'<span class="chip">{esc(t)}</span>' for t in sorted(triggers_of(doc))) or '<span class="chip">no triggers found</span>'
c1, c2, c3, c4 = st.columns([1, 1, 1, 3])
c1.metric("Jobs", f0["n_jobs"]); c2.metric("Steps", f0["n_steps"]); c3.metric("Actions used", f0["n_uses"])
c4.markdown(f'<div style="font-size:.8rem;opacity:.75;margin-bottom:.2rem">Triggers</div>{chips}', unsafe_allow_html=True)

with st.spinner("Scoring with the models and running zizmor..."):
    rows, zerr = cached_table(text, MODELS)
    ev = cached_facts(text)
if zerr: st.warning(zerr)

tab_res, tab_ev, tab_rob, tab_about = st.tabs(["Results", "Evidence in the file", "Robustness test", "About & limits"])

with tab_res:
    for i in range(0, 4, 2):
        for col, r in zip(st.columns(2), rows[i:i + 2]): col.markdown(card(r, human, ev), unsafe_allow_html=True)
    if human is not None: st.caption("Human labels are AI-generated and human-reviewed, not independent expert ground truth.")

with tab_ev:
    if not any(ev.values()): st.success("No evidence for any of the four weaknesses was found by simple checks.")
    for t in TYPES:
        if ev[t]: st.markdown(f"**{NICE[t]}**\n" + "\n".join(f"- {i}" for i in ev[t][:8]))
    st.caption("These reasons are read directly from the YAML, not produced by the models.")

with tab_rob:
    st.write("Apply an edit that does not change what the workflow does, then check whether the verdicts move.")
    choice = st.selectbox("Edit", list(core.MUT))
    if st.button("Apply edit and re-score", type="primary"):
        mtext, good, why = core.mutate(text, choice)
        if not good: st.session_state["rob"] = dict(src=hash(text), choice=choice, ok=False, why=why)
        else:
            with st.spinner("Re-scoring..."):
                r2, z2 = cached_table(mtext, MODELS)
            st.session_state["rob"] = dict(src=hash(text), choice=choice, ok=True, rows=r2, z2=z2, mtext=mtext)
    res = st.session_state.get("rob")
    if res and res["src"] == hash(text):          # keep showing the last result until the workflow changes
        if not res["ok"]: st.warning(f"Edit '{res['choice']}' was rejected: {res['why']}.")
        else:
            st.success(f"Edit '{res['choice']}' applied. The parsed workflow is identical apart from names, so the weaknesses are unchanged.")
            def pct(x): return "no model" if x is None else f"{round(x * 100)}%"
            out = []
            for a, b in zip(rows, res["rows"]):
                changed = [m for m in (RF, TF) if a[m] is not None and (a[m] >= .5) != (b[m] >= .5)]
                if a["zizmor"] != b["zizmor"]: changed.append("zizmor")
                out.append({"Vulnerability": a["Vulnerability"], "Random Forest": f"{pct(a[RF])} → {pct(b[RF])}",
                            "TF-IDF + LogReg": f"{pct(a[TF])} → {pct(b[TF])}", "zizmor": f"{a['zizmor']} → {b['zizmor']}",
                            "Verdict changed?": ("yes: " + ", ".join(changed)) if changed else "no"})
            st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch")
            if res["z2"]: st.warning("After the edit: " + res["z2"])
            with st.expander("Show edited YAML"): st.code(res["mtext"], language="yaml")

with tab_about:
    st.markdown("""
**What this is.** A demo for a class project comparing rule-based scanning (zizmor) with machine-learning detectors on GitHub Actions workflows.

**How to read the scores.** Each percentage is a model's estimated probability that the workflow has that weakness. A card says *Likely vulnerable* when at least two of the three detectors agree.

**Limits you should know.**
- Training labels came from zizmor, so the models largely learn zizmor's rules.
- The test set has 200 files and is AI-assisted with human review. It has 0 positives for script injection and 1 for unsafe triggers, so those two rows are unverified.
- Our rule counts only *third-party* unpinned actions; zizmor also flags first-party ones like `actions/checkout@v4`.
- zizmor can abort on some valid files; the page says so when it happens.
- Scores come from small models and a small test set. This is a research demo, not a security product.
""")
