
# Learning to Detect Vulnerable GitHub Actions Workflows

Compares Random Forest, TF-IDF + logistic regression and fine-tuned CodeBERT
against the rule-based scanner zizmor for detecting four weakness types in
GitHub Actions workflows: script injection, unsafe triggers, unpinned actions
and excess permissions.

Training uses weak zizmor labels. Testing uses a 200-file human-reviewed set,
plus mutation-robustness tests that apply meaning-preserving edits.

## Run the demo app

    pip install -r requirements.txt
    python3 -m streamlit run app.py

## Pipeline

| Step | Script |
|------|--------|
| Collect, dedupe, scan, sample | scripts/1_… to 4_… |
| Labeling and agreement | scripts/5_… to 7_… |
| Train baselines, evaluate, mutate | scripts/8_… to 11_… |
| CodeBERT (Colab), fresh zizmor | scripts/12_…, 13_… |

## Limitations

- Test labels are AI-assisted with human review, not independent annotations.
- Training labels are weak labels from zizmor, so models partly learn its rules.
- Data covers Python, JavaScript and TypeScript repositories only.
- script_injection and unsafe_trigger have too few positives to score.

Authors: Chegondi Akhil Sampath Vinay, Gongalla Trisha Reddy
