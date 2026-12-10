# Beyond Rules: Learning to Detect Vulnerable GitHub Actions Workflows

[![Live demo](https://img.shields.io/badge/live%20demo-GitHub%20Pages-0b5a68)](https://akhilsampathvinay.github.io/Learning-to-Detect-Vulnerable-GitHub-Actions-Workflows/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.13-blue)

A workflow file can leak a repository's secrets through one unpinned action or one pull-request title pasted into a shell command. Rule-based scanners such as [zizmor](https://github.com/zizmorcore/zizmor) catch these patterns with hand-written rules. This project asks whether **learned models can match a rule-based scanner**, and what happens to each tool when a workflow is **rewritten without changing its meaning**.

We trained three models on zizmor's own findings (weak labels), scored them and zizmor against **200 workflows labeled with human review**, and then applied six meaning-preserving edits to the known-vulnerable files to see which tools break.

<p align="center"><a href="https://akhilsampathvinay.github.io/Learning-to-Detect-Vulnerable-GitHub-Actions-Workflows/"><img src="docs/img/site-hero.png" alt="Project website: an annotated risky workflow next to the project summary" width="860"></a></p>

**Try it:** the [project website](https://akhilsampathvinay.github.io/Learning-to-Detect-Vulnerable-GitHub-Actions-Workflows/) shows every result and has a checker that scores any workflow you paste or upload. It runs entirely in your browser, and nothing is uploaded.

## Weaknesses detected

| Label | What it means | Rule used for the human labels |
|---|---|---|
| `script_injection` | Attacker-controlled text reaches a shell or script | An outsider-controllable value is inside `${{ }}` in a `run:` or `github-script` step, and outsiders can trigger the workflow |
| `unsafe_trigger` | A privileged trigger runs untrusted code | `pull_request_target`, `workflow_run` or similar, plus a checkout of the pull request's code that is then executed |
| `unpinned_action` | A third-party action can change under you | A third-party action is not pinned to a 40-character commit SHA (first-party `actions/*` tags do not count) |
| `excess_permissions` | The token can do more than the job needs | `write-all`, a workflow-level write scope not needed by every job, or no `permissions:` block at all |

## Key findings

1. **A Random Forest reproduces zizmor's behavior from structure alone, but that is expected.** On excess permissions both score F1 0.96. The forest was trained on zizmor's labels, so this shows imitation, not new insight.
2. **On unpinned actions the gap is a definition gap, not a model win.** Random Forest F1 is 0.98 and zizmor's is 0.44. zizmor finds 24 of 25 true cases but also flags 60 files that only use first-party actions, which the review rule counts as safe, so its precision is 0.29.
3. **Text models are weaker than hand-built structural features.** TF-IDF + logistic regression and fine-tuned CodeBERT reach F1 0.56 to 0.73, against 0.96 to 0.98 for the Random Forest.
4. **Rewrites left the Random Forest unchanged but hurt the others.** Across all six edits the forest stays at or above 0.96 recall on both scored weaknesses. zizmor drops from 0.96 to 0.84 on excess permissions when a file is re-indented or its keys are reordered, because it aborts on some valid reformatted files. CodeBERT moves by up to 0.32 between edits.
5. **Two of the four weaknesses cannot be scored.** The 200 test files contain 0 confirmed script injections and 1 confirmed unsafe trigger. Tools still flagged files (script injection: zizmor 17, Random Forest 25, TF-IDF 30, CodeBERT 26; unsafe trigger: zizmor 18, Random Forest 15, TF-IDF 15, CodeBERT 15), and the reviewers confirmed none of the script-injection flags and a single trigger flag, which only zizmor raised. Those verdicts are unverified, and we do not report precision or recall for them.

## Results

Test set: 200 workflows from 200 repositories that never appear in training. Values are point estimates with 95% bootstrap intervals (1,000 resamples, seed 42). A weakness with fewer than five confirmed cases is not scored.

| Weakness | Tool | Precision | Recall | F1 |
|---|---|---|---|---|
| Unpinned third-party action | zizmor (rules) | 0.29 (0.20–0.39) | 0.96 (0.86–1.00) | **0.44 (0.33–0.56)** |
|  | Random Forest | 1.00 (1.00–1.00) | 0.96 (0.86–1.00) | **0.98 (0.93–1.00)** |
|  | TF-IDF + LogReg | 0.61 (0.44–0.76) | 0.80 (0.63–0.95) | **0.69 (0.55–0.81)** |
|  | CodeBERT | 0.47 (0.31–0.63) | 0.68 (0.50–0.87) | **0.56 (0.39–0.69)** |
| Excess permissions | zizmor (rules) | 0.96 (0.86–1.00) | 0.96 (0.86–1.00) | **0.96 (0.88–1.00)** |
|  | Random Forest | 0.96 (0.87–1.00) | 0.96 (0.87–1.00) | **0.96 (0.89–1.00)** |
|  | TF-IDF + LogReg | 0.58 (0.42–0.74) | 0.76 (0.57–0.91) | **0.66 (0.49–0.78)** |
|  | CodeBERT | 0.67 (0.48–0.82) | 0.80 (0.62–0.95) | **0.73 (0.56–0.85)** |

zizmor's recall is 0.96 on both scored weaknesses, so its lower F1 on unpinned actions comes from precision. See finding 2.

### Robustness to meaning-preserving edits

Share of the known-vulnerable files each tool still flags after one edit. An edit is applied only if the parsed workflow stays identical apart from names, so the weakness is provably still there. Every cell uses the same files except "Comments removed", where edits that would alter a shell script were rejected.

**Unpinned third-party action** (25 files; 14 for "Comments removed")

| Edit | zizmor | Random Forest | TF-IDF + LogReg | CodeBERT |
|---|---|---|---|---|
| Original files | 0.96 (1 aborted) | 0.96 | 0.80 | 0.68 |
| Comments removed | 0.93 (1 aborted) | 1.00 | 0.86 | 0.86 |
| 300 comment lines added | 0.96 (1 aborted) | 0.96 | 0.80 | 1.00 |
| Steps renamed | 0.96 (1 aborted) | 0.96 | 0.80 | 0.68 |
| `uses:` values quoted | 0.96 (1 aborted) | 0.96 | 0.80 | 0.76 |
| Re-indented (4 spaces) | 0.96 (1 aborted) | 0.96 | 0.80 | 0.72 |
| Top-level keys reversed | 0.96 (1 aborted) | 0.96 | 0.80 | 0.72 |

**Excess permissions** (25 files; 17 for "Comments removed")

| Edit | zizmor | Random Forest | TF-IDF + LogReg | CodeBERT |
|---|---|---|---|---|
| Original files | 0.96 | 0.96 | 0.76 | 0.80 |
| Comments removed | 1.00 | 1.00 | 0.88 | 0.94 |
| 300 comment lines added | 0.96 | 0.96 | 0.76 | 1.00 |
| Steps renamed | 0.96 | 0.96 | 0.72 | 0.80 |
| `uses:` values quoted | 0.96 | 0.96 | 0.76 | 0.80 |
| Re-indented (4 spaces) | 0.84 (3 aborted) | 0.96 | 0.76 | 0.80 |
| Top-level keys reversed | 0.84 (3 aborted) | 0.96 | 0.76 | 0.96 |

"aborted" counts files where zizmor stopped with an error instead of reporting. Those are counted as misses. The test counts misses only, so it cannot reveal a tool that flags everything. CodeBERT's 1.00 after adding 300 comment lines is probably this effect, because it reads only the first 512 tokens.

## Run it

```bash
git clone https://github.com/AkhilSampathVinay/Learning-to-Detect-Vulnerable-GitHub-Actions-Workflows
cd Learning-to-Detect-Vulnerable-GitHub-Actions-Workflows
pip install -r requirements.txt
```

| What | Command |
|---|---|
| Streamlit app (runs the Random Forest, TF-IDF model and zizmor) | `python3 -m streamlit run app.py` |
| Static website with in-browser checker | `python3 -m http.server -d docs 8000`, then open http://localhost:8000 |

The Streamlit app also runs zizmor on your file, so it shows zizmor beside the two baselines. The website cannot run zizmor or CodeBERT in a browser, so those appear only for the 200 test files.

## Reproduce the results

**Quick check, no GitHub token (about a minute).** The models, test set and zizmor results are in the repository, so the evaluation can be reproduced exactly:

```bash
ln -s ../demo_data/workflows data/workflows      # the 200 test files
python3 scripts/10_evaluate.py                    # rewrites results/test_scores.csv and test_predictions.csv
```

The output matches the committed `results/test_scores.csv` and `results/test_predictions.csv` exactly.

**Full pipeline.** Needs `pip install -r requirements-pipeline.txt` and a GitHub token for step 1 (`export GITHUB_TOKEN=...`; never commit it).

| Step | Script | Output |
|---|---|---|
| 1 | `scripts/1_collect_workflows.py --max-repos 1500` | `data/workflows/`, `data/collected_index.csv` |
| 2 | `scripts/2_dedupe.py` | `data/dedup_index.csv` |
| 3 | `scripts/3_run_zizmor.py` | `data/labels.csv` (weak labels) |
| 4 | `scripts/4_sample_for_labeling.py` | `data/manual_review/`, `data/manual_sample.csv` |
| 5 to 7 | `scripts/5_label_helper.py`, `6_agreement.py`, `7_finalize_labels.py` | `data/manual_labels.csv` (the 200-file test set) |
| 8 | `scripts/8_build_training_set.py` | `data/train.csv`, `data/val.csv` |
| 9 | `scripts/9_train_baselines.py` | `models/*.joblib`, `results/val_scores.csv` |
| 10 | `scripts/10_evaluate.py` | `results/test_scores.csv`, `test_predictions.csv` |
| 11 | `scripts/11_mutate_and_test.py` | `results/mutation_scores.csv` |
| 12 | `scripts/12_pack_for_colab.py`, then `notebooks/12_codebert_colab.ipynb` on a Colab GPU | `results/codebert_*.csv` |
| 13 | `scripts/13_zizmor_fresh_test.py` | `results/zizmor_fresh_test.csv`, `results/zizmor_version.txt` |
| 14 | `scripts/14_export_site_data.py` | `docs/data/*.json` for the website |

Step 1 collects whatever GitHub holds at the time, so a fresh run builds a different dataset from ours. The raw training workflows (8,391 files) are not stored here. The CSVs in `data/` record exactly which files were used, and the trained models are in `models/`. To check that the website's JavaScript matches the Python models, run `python3 scripts/14_export_site_data.py --parity tests/parity_py.json && npm i js-yaml && node tests/parity.js`.

## Method

- **Collection.** 13,944 workflow files from 1,552 public repositories (Python 8,038, JavaScript 4,176, TypeScript 1,730 files), through the GitHub API. Near-duplicates are removed with MinHash (Jaccard 0.9, 5-token shingles), leaving 13,562 files, of which 13,345 have zizmor labels.
- **Weak labels.** zizmor's `template-injection`, `dangerous-triggers`, `unpinned-uses` and `excessive-permissions` findings become the training labels.
- **Test set.** 200 files, each from a different repository, sampled around zizmor's findings: 15 flagged files for each weakness (60), 90 unflagged files and 50 files with other zizmor findings. Labeled against a written rule set before zizmor's answers were viewed. The 200 test repositories hold 4,954 of the 13,345 labeled files, so all of those were removed from training.
- **Training and validation.** The remaining 8,391 files, split 80/20 by repository (6,546 train from 1,064 repositories, 1,845 validation from 266). No repository appears in both, and none appears in the test set.
- **Models.** Random Forest (300 trees, 39 structural features such as trigger types, permission scopes and pinning counts, no zizmor output as a feature). TF-IDF (1 to 2 grams, comments stripped) with logistic regression. CodeBERT (`microsoft/codebert-base`, fine-tuned for 3 epochs, 512-token limit, decision thresholds tuned on validation). Hyperparameters were chosen on validation only.
- **Evaluation.** Precision, recall and F1 against the human labels, with bootstrap intervals. zizmor is re-run fresh on the test files (`results/zizmor_fresh_test.csv`).
- **Mutations.** `strip_comments`, `pad_comments`, `rename_steps`, `quote_uses`, `reformat_yaml`, `reorder_keys`, each kept only if the parsed workflow is unchanged apart from names.

## Limitations

- **The test labels are AI-assisted.** Draft labels were produced with AI help and reconciled with a person's review against the written rule set. They are not two independent human annotations, so there is no human-to-human agreement score. The `label_source` column in `data/manual_labels.csv` states this per row.
- **Training labels come from zizmor.** The models learn the scanner's rules, so agreement with zizmor is partly circular. The weak labels also come from a cached run of an earlier zizmor version (step 3 reuses cached results); step 13 re-runs zizmor for the test set and writes the version it used to `results/zizmor_version.txt`.
- **Our unpinned-action rule is narrower than zizmor's.** zizmor also flags first-party actions pinned to a tag (for example `actions/checkout@v4`). 60 test files use only such actions.
- **The test sample is built around zizmor's findings.** It over-represents flagged files, so the scores do not estimate how common these weaknesses are on GitHub, and zizmor's misses can only show up in the unflagged and borderline groups.
- **Two weaknesses are too rare to score.** See finding 5.
- **zizmor aborts on some valid files.** One test file crashes it even unmodified, and it fails on some re-formatted files. We count those as misses.
- **Coverage.** Public Python, JavaScript and TypeScript repositories only.
- **A screening aid, not a security guarantee.** "No signal" does not mean a workflow is safe.

## Repository layout

```
app.py                      Streamlit demo
docs/                       Static website (GitHub Pages): index.html, js/, data/, img/
scripts/                    Pipeline steps 1 to 14 and shared helpers (wf_features.py, wf_demo_core.py)
notebooks/                  CodeBERT fine-tuning notebook for Google Colab
data/                       Indexes, weak labels, train/val splits, the 200-file test set (see data/README.md)
demo_data/                  The 200 test workflows, used by the demos
models/                     Trained Random Forest and TF-IDF models (scikit-learn 1.9.1)
results/                    Scores, predictions and robustness results (CSV)
tests/                      Check that the website's JavaScript matches the Python models
report/                     Final report
```

## Ethics and responsible use

Only public repositories were collected, and no credentials or private data are stored. The workflow files in `data/manual_review/` and `demo_data/` are copies of public files and keep their original authors' licenses; each file name begins with its repository. If you maintain one of these repositories and want a file removed, open an issue. The tools only read workflow text and never execute it.

## AI assistance

Claude (Anthropic) helped write code, draft the test-set labels (reviewed by the authors) and prepare documentation. All results in this repository were produced by running the code here.

## Authors and license

Chegondi Akhil Sampath Vinay and Gongalla Trisha Reddy. Released under the [MIT License](LICENSE). To cite, see [CITATION.cff](CITATION.cff).
