/* Page logic: results charts, robustness grid, test-file explorer and the in-browser checker. No network calls except the JSON files in docs/data. */
(function () {
  "use strict";
  var TYPES = WF.TYPES;
  var NICE = { script_injection: "Script injection", unsafe_trigger: "Unsafe privileged trigger", unpinned_action: "Unpinned third-party action", excess_permissions: "Excess permissions" };
  var SHORT = { script_injection: "script injection", unsafe_trigger: "unsafe trigger", unpinned_action: "unpinned action", excess_permissions: "excess permissions" };
  var TOOLS = [
    { key: "zizmor_rules", name: "zizmor (rules)", v: "--s-zizmor", ex: "zizmor" },
    { key: "random_forest", name: "Random Forest", v: "--s-rf", ex: "rf" },
    { key: "tfidf_logreg", name: "TF-IDF + LogReg", v: "--s-tfidf", ex: "tfidf" },
    { key: "codebert", name: "CodeBERT", v: "--s-codebert", ex: "codebert" }
  ];
  var EDITS = [
    ["original", "Original files"], ["strip_comments", "Comments removed"], ["pad_comments", "300 comment lines added"],
    ["rename_steps", "Steps renamed"], ["quote_uses", "`uses:` values quoted"], ["reformat_yaml", "Re-indented to 4 spaces"], ["reorder_keys", "Top-level keys reversed"]
  ];
  var MIN_POS = 5;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var f2 = function (x) { return x == null || isNaN(x) ? "–" : x.toFixed(2); };
  var state = { results: null, examples: null, models: null, prep: null, metric: "f1", asTable: false, filter: "all", q: "", sel: -1, modelsP: null };

  function getJSON(u) { return fetch(u).then(function (r) { if (!r.ok) throw new Error(u + " " + r.status); return r.json(); }); }

  // ---------------------------------------------------------------- tooltip
  var tip = $("#tip");
  document.addEventListener("mouseover", function (e) {
    var t = e.target.closest && e.target.closest("[data-tip]");
    if (!t) { tip.classList.remove("on"); return; }
    tip.innerHTML = esc(t.getAttribute("data-tip")).replace(/\n/g, "<br>"); tip.classList.add("on");
  });
  document.addEventListener("mousemove", function (e) {
    if (!tip.classList.contains("on")) return;
    var x = e.clientX + 14, y = e.clientY + 16, w = tip.offsetWidth;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  });
  document.addEventListener("focusin", function (e) {
    var t = e.target.closest && e.target.closest("[data-tip]");
    if (!t) return; var r = t.getBoundingClientRect();
    tip.innerHTML = esc(t.getAttribute("data-tip")).replace(/\n/g, "<br>"); tip.classList.add("on");
    tip.style.left = Math.min(r.left, window.innerWidth - 300) + "px"; tip.style.top = (r.bottom + 6) + "px";
  });
  document.addEventListener("focusout", function () { tip.classList.remove("on"); });

  // ---------------------------------------------------------------- shared bits
  function presentTools(r) {
    var seen = {}; r.scores.forEach(function (s) { seen[s.model] = 1; });
    r.mutation.forEach(function (m) { TOOLS.forEach(function (t) { if (m[t.key] != null) seen[t.key] = 1; }); });
    return TOOLS.filter(function (t) { return seen[t.key]; });
  }
  function legendHTML(tools) {
    return tools.map(function (t) { return '<span><i style="background:var(' + t.v + ')"></i>' + esc(t.name) + "</span>"; }).join("");
  }
  function ci(c) { return c ? f2(c.v) + " (95% CI " + f2(c.lo) + "–" + f2(c.hi) + ")" : "n/a"; }

  // ---------------------------------------------------------------- results
  function renderResults() {
    var r = state.results, body = $("#resultsBody");
    if (!r.scores.length) { body.innerHTML = '<div class="empty">No score files were found when the site data was built. Run <code>scripts/10_evaluate.py</code> and export again.</div>'; return; }
    var tools = presentTools(r); $("#legend").innerHTML = legendHTML(tools); $("#legend2").innerHTML = legendHTML(tools);
    if (state.asTable) { body.innerHTML = tableHTML(r, tools); return; }
    var html = '<div class="charts">';
    var isScored = function (t) { return r.meta.positives[t] >= MIN_POS && r.scores.some(function (s) { return s.label === t && s.f1; }); };
    TYPES.slice().sort(function (a, b) { return (isScored(b) ? 1 : 0) - (isScored(a) ? 1 : 0); }).forEach(function (t) {
      var pos = r.meta.positives[t], rows = r.scores.filter(function (s) { return s.label === t; });
      var scored = pos >= MIN_POS && rows.some(function (s) { return s.f1; });
      html += '<div class="panel"><h3>' + NICE[t] + '</h3><p class="sub">' + pos + " of " + r.meta.n_test + " files are vulnerable by the reviewers' labels</p>";
      html += scored ? chartSVG(t, tools, rows) + '<p class="cap">Dot is the score, line is the 95% interval. Hover a row for the counts.</p>' : unscoredHTML(t, tools, pos);
      html += "</div>";
    });
    body.innerHTML = html + "</div>";
  }

  function chartSVG(t, tools, rows) {
    var m = state.metric, bw = ($("#resultsBody") || document.body).clientWidth || 560, narrow = bw < 640, W = narrow ? Math.max(300, bw - 36) : 560, rowH = 38, top = 6, left = narrow ? 104 : 128, right = narrow ? 46 : 58, pw = W - left - right, H = top + tools.length * rowH + 28;
    var x = function (v) { return left + v * pw; };
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + NICE[t] + " " + m + ' by tool">';
    [0, 0.25, 0.5, 0.75, 1].forEach(function (g) {
      s += '<line x1="' + x(g) + '" x2="' + x(g) + '" y1="' + top + '" y2="' + (top + tools.length * rowH) + '" class="gl"/>' +
        '<text x="' + x(g) + '" y="' + (H - 8) + '" text-anchor="middle" class="ax">' + g.toFixed(g % 1 ? 2 : 1) + "</text>";
    });
    tools.forEach(function (tool, i) {
      var row = rows.filter(function (q) { return q.model === tool.key; })[0], cy = top + i * rowH + rowH / 2;
      var c = row ? row[m] : null, cf = (state.results.confusion[t] || {})[tool.key];
      var tipText = tool.name + "\n" + (row ? "F1 " + ci(row.f1) + "\nPrecision " + ci(row.precision) + "\nRecall " + ci(row.recall) : "No score for this tool") +
        (cf ? "\nFlagged " + (cf.tp + cf.fp) + " files: " + cf.tp + " correct, " + cf.fp + " false alarms, " + cf.fn + " missed" : "");
      s += '<g data-tip="' + esc(tipText) + '" tabindex="0"><rect x="0" y="' + (cy - rowH / 2) + '" width="' + W + '" height="' + rowH + '" fill="transparent"/>' +
        '<text x="0" y="' + (cy + 4) + '" class="rl">' + esc(tool.name) + "</text>";
      if (c) s += '<line x1="' + x(c.lo) + '" x2="' + x(c.hi) + '" y1="' + cy + '" y2="' + cy + '" style="stroke:var(' + tool.v + ')" stroke-width="2"/>' +
        '<line x1="' + x(c.lo) + '" x2="' + x(c.lo) + '" y1="' + (cy - 4) + '" y2="' + (cy + 4) + '" style="stroke:var(' + tool.v + ')" stroke-width="2"/>' +
        '<line x1="' + x(c.hi) + '" x2="' + x(c.hi) + '" y1="' + (cy - 4) + '" y2="' + (cy + 4) + '" style="stroke:var(' + tool.v + ')" stroke-width="2"/>' +
        '<circle cx="' + x(c.v) + '" cy="' + cy + '" r="5.5" style="fill:var(' + tool.v + ')" class="dot"/>' +
        '<text x="' + (W - right + 10) + '" y="' + (cy + 4) + '" class="vl">' + f2(c.v) + "</text>";
      else s += '<text x="' + (W - right + 10) + '" y="' + (cy + 4) + '" class="ax">n/a</text>';
      s += "</g>";
    });
    return s + "</svg>";
  }

  function unscoredHTML(t, tools, pos) {
    var cf = state.results.confusion[t] || {}, rows = "";
    tools.forEach(function (tool) {
      var c = cf[tool.key]; if (!c) return;
      rows += '<tr><td><i style="background:var(' + tool.v + ')"></i>' + esc(tool.name) + "</td><td>" + (c.tp + c.fp) + " flagged, " + c.tp + " confirmed</td></tr>";
    });
    return '<div class="unscored"><span class="tag">Not scored</span><p>' + (pos === 0 ? "No file is" : pos === 1 ? "Only 1 file is" : "Only " + pos + " files are") + " vulnerable by the reviewers' labels, so precision and recall would be noise. The tools did flag files, and the table shows how many of those flags the reviewers confirmed.</p>" +
      (rows ? '<table class="flags">' + rows + "</table>" : "") + "</div>";
  }

  function tableHTML(r, tools) {
    var h = '<div class="tablewrap"><table class="data"><thead><tr><th>Weakness</th><th>Tool</th><th class="n">Positives</th><th class="n">Precision</th><th class="n">Recall</th><th class="n">F1</th><th class="n">Correct flags</th><th class="n">False alarms</th><th class="n">Missed</th><th class="n">Correct clears</th></tr></thead><tbody>';
    TYPES.forEach(function (t) {
      h += '<tr class="grp"><td colspan="10">' + NICE[t] + "</td></tr>";
      tools.forEach(function (tool) {
        var row = r.scores.filter(function (s) { return s.label === t && s.model === tool.key; })[0], c = (r.confusion[t] || {})[tool.key] || {};
        var cell = function (k) { return row && row[k] ? ci(row[k]) : "n/a"; };
        h += "<tr><td></td><td>" + esc(tool.name) + '</td><td class="n">' + r.meta.positives[t] + '</td><td class="n">' + cell("precision") + '</td><td class="n">' + cell("recall") + '</td><td class="n">' + cell("f1") + '</td><td class="n">' +
          [c.tp, c.fp, c.fn, c.tn].map(function (v) { return v == null ? "–" : v; }).join('</td><td class="n">') + "</td></tr>";
      });
    });
    return h + "</tbody></table></div>";
  }

  // ---------------------------------------------------------------- robustness
  function renderRobust() {
    var r = state.results, body = $("#robBody"), tools = presentTools(r).filter(function (t) { return r.mutation.some(function (m) { return m[t.key] != null; }); });
    if (!r.mutation.length) { body.innerHTML = '<div class="empty">No mutation results were found when the site data was built.</div>'; return; }
    var present = TYPES.filter(function (t) { return r.mutation.some(function (m) { return m.label === t; }); });
    var labels = present.filter(function (t) { return r.meta.positives[t] >= MIN_POS; }), skipped = present.filter(function (t) { return r.meta.positives[t] < MIN_POS; }), html = "";
    labels.forEach(function (t) {
      var rows = r.mutation.filter(function (m) { return m.label === t; }), ns = rows.map(function (m) { return m.n_files; });
      var n0 = Math.min.apply(null, ns), n1 = Math.max.apply(null, ns);
      html += '<div class="panel"><h3>' + NICE[t] + '</h3><p class="sub">Known-vulnerable files still flagged after each edit (' + (n0 === n1 ? n0 : n0 + "–" + n1) + " files per cell)</p><table class=\"grid\"><thead><tr><th></th>" +
        tools.map(function (x) { return "<th>" + esc(x.name) + "</th>"; }).join("") + "</tr></thead><tbody>";
      EDITS.forEach(function (e) {
        var m = rows.filter(function (q) { return q.mutation === e[0]; })[0]; if (!m) return;
        html += '<tr><th class="rowh">' + esc(e[1]).replace(/`([^`]+)`/g, "<code>$1</code>") + "</th>";
        tools.forEach(function (x) {
          var v = m[x.key];
          if (v == null) { html += '<td class="na" data-tip="' + esc(x.name + ": no result for this edit") + '">–</td>'; return; }
          var failed = x.key === "zizmor_rules" && m.zizmor_failed ? Math.round(m.zizmor_failed * m.n_files) : 0, p = Math.round(v * 100);
          var tt = x.name + " · " + e[1].replace(/`/g, "") + "\n" + Math.round(v * m.n_files) + " of " + m.n_files + " files still flagged (" + f2(v) + ")" + (failed ? "\nzizmor aborted on " + failed + " file(s); counted as misses" : "");
          html += '<td data-tip="' + esc(tt) + '" ' + (v > 0.62 ? 'class="hi" ' : "") + 'style="background:color-mix(in srgb, var(--ramp-1) ' + p + '%, var(--ramp-0))">' + f2(v) + (failed ? "<sup>!</sup>" : "") + "</td>";
        });
        html += "</tr>";
      });
      html += "</tbody></table></div>";
    });
    body.innerHTML = html + '<div class="panel" style="grid-column:1/-1"><div class="scale"><span>0 flagged</span><i></i><span>all flagged</span><span style="margin-left:1rem"><b style="color:var(--bad)">!</b> zizmor aborted on some files here; those count as misses</span></div><p class="cap">CodeBERT reads only the first 512 tokens, so padding a file with comments can push the risky lines out of view. The model may then flag everything, which this miss-only table cannot show.</p>' + (skipped.length ? '<p class="cap">Not shown: ' + skipped.map(function (t) { return NICE[t] + " (" + r.meta.positives[t] + " confirmed " + (r.meta.positives[t] === 1 ? "file" : "files") + ")"; }).join(", ") + ". A single file cannot show robustness.</p>" : "") + "</div>";
  }

  // ---------------------------------------------------------------- explorer
  function verdictsOf(ex, t) {
    var v = []; if (ex.zizmor && ex.zizmor[t] != null) v.push(ex.zizmor[t]);
    if (ex.rf && ex.rf[t] != null) v.push(ex.rf[t] > 0.5 ? 1 : 0);
    if (ex.tfidf && ex.tfidf[t] != null) v.push(ex.tfidf[t] > 0.5 ? 1 : 0);
    if (ex.codebert && ex.codebert[t] != null) v.push(ex.codebert[t]);
    return v;
  }
  var FILTERS = [["all", "All"], ["human", "Reviewer-flagged"], ["disagree", "Tools disagree"], ["anyflag", "Any tool flags"]];
  function passes(ex) {
    if (state.q) { var q = state.q.toLowerCase(); if ((ex.repo + " " + ex.file).toLowerCase().indexOf(q) < 0) return false; }
    if (state.filter === "human") return TYPES.some(function (t) { return ex.human[t]; });
    if (state.filter === "disagree") return TYPES.some(function (t) { var v = verdictsOf(ex, t); return v.indexOf(0) >= 0 && v.indexOf(1) >= 0; });
    if (state.filter === "anyflag") return TYPES.some(function (t) { return verdictsOf(ex, t).indexOf(1) >= 0; });
    return true;
  }
  function renderList() {
    var ex = state.examples, shown = [];
    ex.forEach(function (e, i) { if (passes(e)) shown.push(i); });
    $("#items").innerHTML = shown.map(function (i) {
      var e = ex[i], b = TYPES.filter(function (t) { return e.human[t]; }).map(function (t) { return '<span class="pill yes">' + SHORT[t] + "</span>"; }).join("");
      return '<li><button data-i="' + i + '"' + (i === state.sel ? ' aria-current="true"' : "") + '><span class="r">' + esc(e.repo || e.file) + '</span><span class="f">' + esc(e.file) + "</span>" + (b ? '<span class="badges">' + b + "</span>" : "") + "</button></li>";
    }).join("") || '<li style="padding:1rem" class="msg">No files match.</li>';
    $("#count").textContent = shown.length + " of " + ex.length + " files";
  }
  function pill(v, tipText) {
    if (v == null) return '<span class="pill na">–</span>';
    return '<span class="pill ' + (v ? "yes" : "no") + '"' + (tipText ? ' data-tip="' + esc(tipText) + '"' : "") + ">" + (v ? "⚠ Flagged" : "✓ Clear") + "</span>";
  }
  function renderDetail(i) {
    var e = state.examples[i], hasZ = !!e.zizmor, hasC = !!e.codebert;
    var h = '<div class="panel"><h3>' + esc(e.repo || e.file) + '</h3><p class="sub">' + esc(e.file) + "</p><table class=\"verdicts\"><thead><tr><th>Weakness</th><th>Reviewers</th>" +
      (hasZ ? "<th>zizmor</th>" : "") + "<th>Random Forest</th><th>TF-IDF</th>" + (hasC ? "<th>CodeBERT</th>" : "") + "</tr></thead><tbody>";
    TYPES.forEach(function (t) {
      var rf = e.rf && e.rf[t], tf = e.tfidf && e.tfidf[t];
      h += "<tr><td>" + NICE[t] + "</td><td>" + (e.human[t] ? '<span class="pill yes">Vulnerable</span>' : '<span class="pill no">Not vulnerable</span>') + "</td>" +
        (hasZ ? "<td>" + (e.zizmor_failed ? '<span class="pill na" data-tip="zizmor aborted while scanning this file">Scan failed</span>' : pill(e.zizmor ? e.zizmor[t] : null)) + "</td>" : "") +
        "<td>" + pill(rf == null ? null : (rf > 0.5 ? 1 : 0), rf == null ? "" : "Probability " + f2(rf)) + "</td><td>" + pill(tf == null ? null : (tf > 0.5 ? 1 : 0), tf == null ? "" : "Probability " + f2(tf)) + "</td>" +
        (hasC ? "<td>" + pill(e.codebert ? e.codebert[t] : null) + "</td>" : "") + "</tr>";
    });
    h += "</tbody></table></div>";
    if (e.note) h += '<div class="note-box"><b>Label note.</b> ' + esc(e.note) + (e.source ? '<br><span style="font-size:.8rem">Label source: ' + esc(e.source) + "</span>" : "") + "</div>";
    var lines = e.text.split("\n");
    h += '<div class="codebox"><header>' + esc(e.file) + " &middot; " + lines.length + " lines</header><pre><code>" +
      lines.map(function (l, k) { return '<span class="l"><span>' + (k + 1) + "</span><span>" + (esc(l) || " ") + "</span></span>"; }).join("") + "</code></pre></div>";
    h += '<p><button class="btn ghost" id="sendTry">Open this file in the checker</button></p>';
    $("#detail").innerHTML = h;
    $("#sendTry").onclick = function () { $("#yaml").value = e.text; $("#try").scrollIntoView(); runCheck(); };
  }
  function initExplorer() {
    $("#chips").innerHTML = FILTERS.map(function (f) { return '<button class="chip" data-f="' + f[0] + '" aria-pressed="' + (f[0] === state.filter) + '">' + f[1] + "</button>"; }).join("");
    $("#chips").addEventListener("click", function (ev) {
      var b = ev.target.closest("[data-f]"); if (!b) return; state.filter = b.dataset.f;
      Array.prototype.forEach.call($("#chips").children, function (c) { c.setAttribute("aria-pressed", c.dataset.f === state.filter); }); renderList();
    });
    $("#q").addEventListener("input", function (ev) { state.q = ev.target.value; renderList(); });
    $("#items").addEventListener("click", function (ev) { var b = ev.target.closest("[data-i]"); if (!b) return; state.sel = +b.dataset.i; renderList(); renderDetail(state.sel); });
    renderList();
    var d = state.examples.map(function (e, i) { return [e, i]; });
    var dis = d.filter(function (p) { return TYPES.some(function (t) { var v = verdictsOf(p[0], t); return v.indexOf(0) >= 0 && v.indexOf(1) >= 0; }); });
    var rest = d.filter(function (p) { return dis.indexOf(p) < 0; });
    var opt = function (p) { return '<option value="' + p[1] + '">' + esc((p[0].repo || p[0].file) + " · " + p[0].file.replace(/^.*__/, "")) + "</option>"; };
    $("#exSel").innerHTML = '<option value="">Load a test file…</option>' + (dis.length ? '<optgroup label="Tools disagree">' + dis.map(opt).join("") + "</optgroup>" : "") + '<optgroup label="Other files">' + rest.map(opt).join("") + "</optgroup>";
  }

  // ---------------------------------------------------------------- live checker
  function loadModels() {
    if (state.models) return Promise.resolve();
    if (!state.modelsP) state.modelsP = getJSON("data/models.json").then(function (m) { state.models = m; state.prep = m.tfidf && m.tfidf.terms ? WF.tfidfPrepare(m.tfidf) : null; });
    return state.modelsP;
  }
  function vclass(n) { return n >= 2 ? ["red", "⚠ Both models flag this"] : n === 1 ? ["amber", "~ The two models disagree"] : ["green", "✓ Neither model flags this"]; }
  function trust(t) { var p = state.results ? state.results.meta.positives[t] : null; if (p == null) return ""; return p >= MIN_POS ? "Checked against " + p + " confirmed cases in the test set" : (p === 0 ? "Not verified: no confirmed cases in the test set" : "Not verified: only " + p + " confirmed " + (p === 1 ? "case" : "cases") + " in the test set"); }
  function bar(label, v, varName) {
    return '<span>' + label + '</span><span class="track"><span class="fill" style="width:' + Math.round(v * 100) + "%;background:var(" + varName + ')"></span><span class="mid"></span></span><span class="val">' + f2(v) + "</span>";
  }
  function cardsHTML(sc, text) {
    var ev = WF.facts(text), out = '<div class="cards">';
    TYPES.forEach(function (t) {
      var rf = sc.rf[t], tf = sc.tfidf[t]; if (rf == null && tf == null) return;
      var n = (rf > 0.5 ? 1 : 0) + (tf > 0.5 ? 1 : 0), c = vclass(n);
      out += '<div class="card ' + c[0] + '"><div class="top"><h3>' + NICE[t] + "</h3><strong>" + c[1] + '</strong></div><div class="why">' + esc(trust(t)) + "</div>" +
        '<div class="bars">' + (rf != null ? bar("Random Forest", rf, "--s-rf") : "") + (tf != null ? bar("TF-IDF + LogReg", tf, "--s-tfidf") : "") + "</div>" +
        (ev[t].length ? '<div class="why" style="margin-top:.5rem">What the file contains (read from the YAML, not from the models):</div><ul>' + ev[t].map(function (x) { return "<li>" + esc(x).replace(/`([^`]+)`/g, "<code>$1</code>") + "</li>"; }).join("") + "</ul>" : "") + "</div>";
    });
    return out + "</div>";
  }
  function flagged(sc) { var o = {}; TYPES.forEach(function (t) { o["rf:" + t] = sc.rf[t] > 0.5; o["tfidf:" + t] = sc.tfidf[t] > 0.5; }); return o; }
  function robustHTML(text, base) {
    var b = flagged(base), rows = "";
    Object.keys(WF.MUT).forEach(function (k) {
      var m = WF.mutate(text, k), label = WF.MUT[k].label.replace(/`([^`]+)`/g, "<code>$1</code>");
      if (!m.ok) { rows += "<tr><td>" + label + '</td><td colspan="2" class="msg">Skipped: ' + esc(m.reason) + "</td></tr>"; return; }
      var sc = WF.score(state.models, state.prep, m.text), f = flagged(sc), flips = [];
      Object.keys(b).forEach(function (key) { if (b[key] !== f[key] && !isNaN(sc.rf[key.split(":")[1]] + 0)) { var p = key.split(":"); flips.push((p[0] === "rf" ? "Random Forest" : "TF-IDF") + ", " + SHORT[p[1]] + ": " + (b[key] ? "flagged → clear" : "clear → flagged")); } });
      rows += "<tr><td>" + label + "</td><td>" + (flips.length ? '<span class="flip">' + flips.length + " change" + (flips.length > 1 ? "s" : "") + "</span>" : '<span class="pill no">No change</span>') + "</td><td class=\"msg\">" + flips.map(esc).join("<br>") + "</td></tr>";
    });
    return '<div class="panel robust"><h3>Rewrite test</h3><p class="sub">Six edits that keep the workflow\'s meaning. A flag that appears or disappears means a model reacted to formatting, not to risk.</p><table class="verdicts"><thead><tr><th>Edit</th><th>Result</th><th>What changed</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
  }
  function runCheck() {
    var text = $("#yaml").value, msg = $("#liveMsg"), out = $("#liveOut"), chk = WF.checkInput(text);
    msg.className = "msg";
    if (!chk.ok) { msg.textContent = chk.msg; msg.className = "msg" + (text.trim() ? " err" : ""); if (!text.trim()) out.innerHTML = '<div class="empty">Results appear here.</div>'; return; }
    msg.textContent = "Loading models (first time only)…"; $("#check").disabled = true;
    loadModels().then(function () {
      if (!Object.keys(state.models.rf).length && !state.prep) throw new Error("No models were exported.");
      var sc = WF.score(state.models, state.prep, text);
      out.innerHTML = cardsHTML(sc, text) + robustHTML(text, sc); msg.textContent = "";
    }).catch(function (e) { msg.textContent = "Could not run the models: " + e.message; msg.className = "msg err"; })
      .then(function () { $("#check").disabled = false; });
  }
  function initChecker() {
    $("#check").addEventListener("click", runCheck);
    function readFile(f) {
      if (!f) return;
      if (f.size > 400000) { $("#liveMsg").textContent = "That file is larger than 400 KB. This demo only accepts normal-sized workflow files."; $("#liveMsg").className = "msg err"; return; }
      var fr = new FileReader();
      fr.onload = function () { $("#yaml").value = String(fr.result); $("#exSel").value = ""; runCheck(); };
      fr.onerror = function () { $("#liveMsg").textContent = "Could not read that file."; $("#liveMsg").className = "msg err"; };
      fr.readAsText(f);
    }
    $("#upload").addEventListener("click", function () { $("#file").click(); });
    $("#file").addEventListener("change", function (ev) { readFile(ev.target.files[0]); ev.target.value = ""; });
    $("#yaml").addEventListener("dragover", function (ev) { ev.preventDefault(); });
    $("#yaml").addEventListener("drop", function (ev) { if (ev.dataTransfer && ev.dataTransfer.files.length) { ev.preventDefault(); readFile(ev.dataTransfer.files[0]); } });
    $("#exSel").addEventListener("change", function (ev) { if (ev.target.value === "") return; $("#yaml").value = state.examples[+ev.target.value].text; runCheck(); });
    $("#yaml").addEventListener("keydown", function (ev) { if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter") runCheck(); });
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (en) { if (en[0].isIntersecting) { loadModels().catch(function () {}); io.disconnect(); } }, { rootMargin: "400px" });
      io.observe($("#try"));
    }
  }

  // ---------------------------------------------------------------- limits
  function renderLimits() {
    var m = state.results.meta, p = m.positives, small = TYPES.filter(function (t) { return p[t] < MIN_POS; });
    var li = [];
    li.push("<b>The test labels are AI-assisted.</b> Draft labels were produced with AI help and then reconciled with a person's review against a written rule set. They are not two independent human annotations, so there is no human-to-human agreement score.");
    li.push("<b>Training labels come from zizmor.</b> The models learned from the scanner's own findings, so matching it is partly circular. High agreement shows imitation of its rules, not independent insight.");
    if (small.length) li.push("<b>Two weaknesses are too rare to score.</b> " + small.map(function (t) { return NICE[t] + " has " + p[t] + " confirmed " + (p[t] === 1 ? "case" : "cases"); }).join(" and ") + " among " + m.n_test + " files, so the models' verdicts on them are unverified.");
    li.push("<b>Our unpinned-action rule is narrower than zizmor's.</b> We count a third-party action not pinned to a commit SHA. zizmor also flags first-party actions pinned to a tag such as <code>actions/checkout@v4</code>" + (m.official_only ? " (" + m.official_only + " test files only use those)" : "") + ". That definition gap, not an error, lowers zizmor's precision on this weakness.");
    li.push("<b>zizmor version and failures.</b> Scores use " + esc(m.zizmor_version || "an unrecorded zizmor version") + (m.n_zizmor_failed ? "; it aborted on " + m.n_zizmor_failed + " test file" + (m.n_zizmor_failed > 1 ? "s" : "") : "") + ". On rewritten files it sometimes aborts as well, and those files count as misses.");
    li.push("<b>The test set is built around zizmor's findings.</b> It holds 15 files zizmor flagged for each weakness, 90 unflagged files and 50 with other findings, one per repository. The rates here do not estimate how common these weaknesses are on GitHub, and zizmor's misses can only appear in the unflagged and borderline groups.");
    li.push("<b>Limited coverage.</b> Files come from public Python, JavaScript and TypeScript repositories, collected through the GitHub API.");
    li.push("<b>CodeBERT sees 512 tokens.</b> Longer workflows are cut off, so it never reads the end of a long file.");
    $("#limitsList").innerHTML = li.map(function (x) { return "<li>" + x + "</li>"; }).join("");
    $("#gen").textContent = "Data exported " + m.generated;
  }

  // ---------------------------------------------------------------- nav highlight + boot
  function initNav() {
    if (!("IntersectionObserver" in window)) return;
    var links = {}; Array.prototype.forEach.call(document.querySelectorAll(".bar nav a[href^='#']"), function (a) { links[a.getAttribute("href").slice(1)] = a; });
    var io = new IntersectionObserver(function (en) {
      en.forEach(function (x) { if (x.isIntersecting && links[x.target.id]) { Object.keys(links).forEach(function (k) { links[k].classList.remove("on"); }); links[x.target.id].classList.add("on"); } });
    }, { rootMargin: "-40% 0px -55% 0px" });
    Object.keys(links).forEach(function (id) { var el = document.getElementById(id); if (el) io.observe(el); });
  }
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest("[data-metric]"); if (!b) return; state.metric = b.dataset.metric;
    Array.prototype.forEach.call(document.querySelectorAll("[data-metric]"), function (x) { x.setAttribute("aria-pressed", x === b); }); renderResults();
  });
  $("#toggleTable").addEventListener("click", function (ev) {
    state.asTable = !state.asTable; ev.target.setAttribute("aria-pressed", state.asTable); ev.target.textContent = state.asTable ? "Show as chart" : "Show as table"; renderResults();
  });
  var rz; window.addEventListener("resize", function () { clearTimeout(rz); rz = setTimeout(function () { if (state.results && !state.asTable) renderResults(); }, 150); });
  initNav(); initChecker();
  Promise.all([getJSON("data/results.json"), getJSON("data/examples.json")]).then(function (a) {
    state.results = a[0]; state.examples = a[1];
    renderResults(); renderRobust(); initExplorer(); renderLimits();
  }).catch(function (e) {
    var m = '<div class="empty">Could not load the site data (' + esc(e.message) + "). Run <code>python3 scripts/14_export_site_data.py</code> and reload. If you opened this file directly, serve the folder instead: <code>python3 -m http.server -d docs</code>.</div>";
    $("#resultsBody").innerHTML = m; $("#robBody").innerHTML = m;
  });
})();
