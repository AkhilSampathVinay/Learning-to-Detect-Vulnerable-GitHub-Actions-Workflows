// Compares the browser port (docs/js/wf.js) with Python on every test file.
// Usage (repo root): python3 scripts/14_export_site_data.py --parity tests/parity_py.json && node tests/parity.js
const fs = require("fs"), WF = require("../docs/js/wf.js");
const models = JSON.parse(fs.readFileSync("docs/data/models.json")), ex = JSON.parse(fs.readFileSync("docs/data/examples.json"));
const par = JSON.parse(fs.readFileSync("tests/parity_py.json")), prep = WF.tfidfPrepare(models.tfidf);
let badF = 0, badP = 0, maxD = 0, n = 0; const msgs = [];
par.forEach((p, i) => {
  const text = ex[i].text, out = WF.score(models, prep, text);
  for (const k of models.feature_names) if (out.features[k] !== p.features[k]) { badF++; if (msgs.length < 8) msgs.push(`${p.file} feature ${k}: js=${out.features[k]} py=${p.features[k]}`); }
  for (const m of ["rf", "tfidf"]) for (const t of Object.keys(p[m])) {
    const d = Math.abs(out[m][t] - p[m][t]); maxD = Math.max(maxD, d); n++;
    if (d > 0.01) { badP++; if (msgs.length < 8) msgs.push(`${p.file} ${m}/${t}: js=${out[m][t].toFixed(4)} py=${p[m][t].toFixed(4)}`); }
  }
});
console.log(`files ${par.length}, probabilities ${n}, feature mismatches ${badF}, probability mismatches >0.01: ${badP}, max |diff| ${maxD.toExponential(2)}`);
msgs.forEach(m => console.log("  " + m)); process.exit(badF || badP ? 1 : 0);
