/* Browser port of scripts/wf_features.py plus model scoring (Random Forest + TF-IDF/logistic regression).
   Works in the browser (window.WF) and in Node (module.exports) so tests/parity.js can compare it with Python. */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("js-yaml"));
  else root.WF = factory(root.jsyaml);
})(typeof self !== "undefined" ? self : this, function (jsyaml) {
  "use strict";

  var TYPES = ["script_injection", "unsafe_trigger", "unpinned_action", "excess_permissions"];
  var TRIGGERS = ["pull_request", "pull_request_target", "workflow_run", "issue_comment", "issues",
    "push", "schedule", "workflow_dispatch", "workflow_call", "release", "pull_request_review"];
  var UNTRUSTED = /github\.event\.(issue|pull_request|comment|review|review_comment|discussion)\.(title|body)|github\.head_ref|github\.event\.pull_request\.head\.(ref|label)|github\.event\.(commits|head_commit)|github\.event\.workflow_run\.(head_branch|head_commit|display_title)/;
  var SHA40 = /^[0-9a-f]{40}$/;
  var BRANCHY = ["main", "master", "latest", "develop", "dev", "head", "stable", "release"];

  function featureNames() {
    return ["n_lines", "n_jobs", "n_steps", "parse_ok"].concat(TRIGGERS.map(function (t) { return "on_" + t; }),
      ["has_top_perms", "top_perms_write_count", "top_write_all", "top_perms_empty", "n_jobs_with_perms",
        "all_jobs_have_perms", "n_uses", "n_uses_official", "n_uses_third", "n_uses_third_sha",
        "n_uses_third_tag", "n_uses_third_branchy", "n_uses_local", "n_uses_docker",
        "n_expr", "n_expr_untrusted", "n_expr_in_run", "n_expr_untrusted_in_run",
        "checkout_ref_override", "n_secrets", "has_eval", "self_hosted", "has_env_untrusted",
        "privileged_and_checkout_ref"]);
  }

  // ---- small helpers that mimic Python behaviour
  function isObj(x) { return x !== null && typeof x === "object" && !Array.isArray(x); }
  function has(o, k) { return isObj(o) && Object.prototype.hasOwnProperty.call(o, k); }
  function pystr(v) {
    if (v === null || v === undefined) return "None";
    if (v === true) return "True";
    if (v === false) return "False";
    if (typeof v === "object") { try { return JSON.stringify(v); } catch (e) { return ""; } }
    return String(v);
  }
  function truthy(v) {
    if (v === null || v === undefined || v === false || v === 0 || v === "") return false;
    if (Array.isArray(v)) return v.length > 0;
    if (isObj(v)) return Object.keys(v).length > 0;
    return true;
  }
  function count(text, re) { var m = text.match(re); return m ? m.length : 0; }

  function loadYaml(text) {
    try {
      var doc = jsyaml.load(text, { json: true });   // json:true = last duplicate key wins, like PyYAML
      return isObj(doc) ? doc : null;
    } catch (e) { return null; }
  }

  function triggersOf(doc) {
    var on = doc.on;
    if (typeof on === "string") return [on];
    if (Array.isArray(on)) return on.map(pystr);
    if (isObj(on)) return Object.keys(on);
    return [];
  }

  function envUntrusted(env) {
    return isObj(env) && Object.keys(env).some(function (k) { return UNTRUSTED.test(pystr(env[k])); });
  }

  function features(text) {
    var f = {}, names = featureNames();
    names.forEach(function (k) { f[k] = 0; });
    f.n_lines = count(text, /\n/g) + 1;
    var doc = loadYaml(text);
    if (doc === null) return f;
    f.parse_ok = 1;
    var trig = triggersOf(doc);
    TRIGGERS.forEach(function (t) { f["on_" + t] = trig.indexOf(t) >= 0 ? 1 : 0; });
    var top = has(doc, "permissions") ? doc.permissions : null;
    f.has_top_perms = has(doc, "permissions") ? 1 : 0;
    if (typeof top === "string") f.top_write_all = top === "write-all" ? 1 : 0;
    else if (isObj(top)) {
      var tk = Object.keys(top);
      f.top_perms_empty = tk.length === 0 ? 1 : 0;
      f.top_perms_write_count = tk.filter(function (k) { return pystr(top[k]) === "write"; }).length;
    }
    var jobs = {};
    if (isObj(doc.jobs)) Object.keys(doc.jobs).forEach(function (k) { if (isObj(doc.jobs[k])) jobs[k] = doc.jobs[k]; });
    var jl = Object.keys(jobs).map(function (k) { return jobs[k]; });
    f.n_jobs = jl.length;
    f.n_jobs_with_perms = jl.filter(function (j) { return has(j, "permissions"); }).length;
    f.all_jobs_have_perms = jl.length > 0 && f.n_jobs_with_perms === jl.length ? 1 : 0;
    var uses = [], runs = [];
    jl.forEach(function (j) {
      if (has(j, "uses")) uses.push(pystr(j.uses));
      if (pystr(has(j, "runs-on") ? j["runs-on"] : "").indexOf("self-hosted") >= 0) f.self_hosted = 1;
      [j.env, doc.env].forEach(function (env) { if (envUntrusted(env)) f.has_env_untrusted = 1; });
      var steps = Array.isArray(j.steps) ? j.steps : [];
      steps.forEach(function (s) {
        if (!isObj(s)) return;
        f.n_steps += 1;
        if (has(s, "uses")) {
          uses.push(pystr(s.uses));
          var w = truthy(s["with"]) ? s["with"] : {};
          if (pystr(s.uses).toLowerCase().indexOf("actions/checkout") === 0 && isObj(w) && (has(w, "ref") || has(w, "repository"))) f.checkout_ref_override = 1;
          if (isObj(w) && has(w, "script")) runs.push(pystr(w.script));
        }
        if (has(s, "run")) runs.push(pystr(s.run));
        if (envUntrusted(s.env)) f.has_env_untrusted = 1;
      });
    });
    uses.forEach(function (u) {
      f.n_uses += 1;
      if (u.indexOf("./") === 0) f.n_uses_local += 1;
      else if (u.indexOf("docker://") === 0) f.n_uses_docker += 1;
      else {
        var owner = u.split("/")[0].toLowerCase();
        var at = u.lastIndexOf("@");
        var ref = at >= 0 ? u.slice(at + 1) : "";
        if (owner === "actions" || owner === "github") f.n_uses_official += 1;
        else {
          f.n_uses_third += 1;
          if (SHA40.test(ref)) f.n_uses_third_sha += 1;
          else if (BRANCHY.indexOf(ref.toLowerCase()) >= 0) f.n_uses_third_branchy += 1;
          else f.n_uses_third_tag += 1;
        }
      }
    });
    var EXPR = /\$\{\{([\s\S]*?)\}\}/g;
    runs.forEach(function (body) {
      var m; EXPR.lastIndex = 0;
      while ((m = EXPR.exec(body)) !== null) {
        f.n_expr_in_run += 1;
        if (UNTRUSTED.test(m[1])) f.n_expr_untrusted_in_run += 1;
      }
      if (/\b(eval|bash -c|sh -c)\b/.test(body)) f.has_eval = 1;
    });
    var m2; EXPR.lastIndex = 0;
    while ((m2 = EXPR.exec(text)) !== null) {
      f.n_expr += 1;
      if (UNTRUSTED.test(m2[1])) f.n_expr_untrusted += 1;
    }
    f.n_secrets = count(text, /secrets\./g);
    f.privileged_and_checkout_ref = (f.on_pull_request_target || f.on_workflow_run) && f.checkout_ref_override ? 1 : 0;
    return f;
  }

  function normalise(text) {
    return text.replace(/#.*$/gm, "").replace(/\s+/g, " ").trim();
  }

  // ---- models
  function rfProba(trees, x) {
    var sum = 0;
    for (var i = 0; i < trees.length; i++) {
      var t = trees[i], n = 0;
      while (t.f[n] !== -1) n = x[t.f[n]] <= t.t[n] ? t.l[n] : t.r[n];
      sum += t.v[n];
    }
    return sum / trees.length;
  }

  function tfidfPrepare(tf) {
    var map = new Map();
    for (var i = 0; i < tf.terms.length; i++) map.set(tf.terms[i], i);
    return { map: map, idf: tf.idf, labels: tf.labels, ngram: tf.ngram_range, sublinear: tf.sublinear_tf };
  }
  function tfidfVector(prep, norm) {
    var tokens = norm.toLowerCase().match(/[A-Za-z_][A-Za-z0-9_.\-\/@]+/g) || [];
    var grams = [], n, i;
    for (n = prep.ngram[0]; n <= prep.ngram[1]; n++)
      for (i = 0; i + n <= tokens.length; i++) grams.push(n === 1 ? tokens[i] : tokens.slice(i, i + n).join(" "));
    var counts = new Map();
    grams.forEach(function (g) { var j = prep.map.get(g); if (j !== undefined) counts.set(j, (counts.get(j) || 0) + 1); });
    var vec = [], sq = 0;
    counts.forEach(function (c, j) {
      var v = (prep.sublinear ? 1 + Math.log(c) : c) * prep.idf[j];
      vec.push([j, v]); sq += v * v;
    });
    var norm2 = Math.sqrt(sq) || 1;
    return vec.map(function (p) { return [p[0], p[1] / norm2]; });
  }
  function tfidfProba(prep, vec, label) {
    var m = prep.labels[label], z = m.intercept;
    for (var i = 0; i < vec.length; i++) z += m.coef[vec[i][0]] * vec[i][1];
    return 1 / (1 + Math.exp(-z));
  }

  function score(models, prep, text) {
    var names = models.feature_names, f = features(text), x = names.map(function (k) { return f[k]; });
    var vec = prep ? tfidfVector(prep, normalise(text)) : [], out = { rf: {}, tfidf: {}, features: f };
    Object.keys(models.rf).forEach(function (t) { out.rf[t] = rfProba(models.rf[t], x); });
    if (prep) Object.keys(prep.labels).forEach(function (t) { out.tfidf[t] = tfidfProba(prep, vec, t); });
    return out;
  }

  // ---- plain-language evidence (port of facts() in wf_demo_core.py)
  function facts(text) {
    var out = {}; TYPES.forEach(function (t) { out[t] = []; });
    var doc = loadYaml(text); if (!doc) return out;
    var jobs = {}; if (isObj(doc.jobs)) Object.keys(doc.jobs).forEach(function (k) { if (isObj(doc.jobs[k])) jobs[k] = doc.jobs[k]; });
    var jk = Object.keys(jobs), f = features(text), trig = triggersOf(doc), uses = [];
    jk.forEach(function (k) {
      var j = jobs[k]; if (has(j, "uses")) uses.push(pystr(j.uses));
      (Array.isArray(j.steps) ? j.steps : []).forEach(function (s) { if (isObj(s) && has(s, "uses")) uses.push(pystr(s.uses)); });
    });
    var seen = {};
    uses.forEach(function (u) {
      if (seen[u] || u.indexOf("./") === 0) return; seen[u] = 1;
      if (u.indexOf("docker://") === 0) { if (u.indexOf("@sha256:") < 0) out.unpinned_action.push("`" + u + "` is a Docker image not pinned to a digest"); return; }
      var owner = u.split("/")[0].toLowerCase(), at = u.lastIndexOf("@"), ref = at >= 0 ? u.slice(at + 1) : "";
      if (SHA40.test(ref)) return;
      if (owner === "actions" || owner === "github") out.unpinned_action.push("`" + u + "` is first-party and not SHA-pinned (zizmor counts this, our label rule does not)");
      else out.unpinned_action.push("`" + u + "` is third-party and not pinned to a 40-character commit SHA");
    });
    var top = has(doc, "permissions") ? doc.permissions : null;
    var noperm = jk.filter(function (k) { return !has(jobs[k], "permissions"); });
    var onlyCall = trig.length === 1 && trig[0] === "workflow_call";
    if (!has(doc, "permissions") && jk.length && noperm.length === jk.length)
      out.excess_permissions.push("No `permissions:` block at workflow or job level, so the token gets the repository default" + (onlyCall ? " (reusable workflow: it inherits the caller's token scope)" : ""));
    else if (!has(doc, "permissions") && noperm.length)
      out.excess_permissions.push("No workflow-level permissions; jobs without their own block: " + noperm.slice(0, 5).join(", "));
    if (typeof top === "string" && top === "write-all") out.excess_permissions.push("Workflow grants `write-all`");
    if (isObj(top)) {
      var w = Object.keys(top).filter(function (k) { return pystr(top[k]) === "write"; });
      if (w.length && jk.length > 1) out.excess_permissions.push("Workflow-level write scopes (" + w.join(", ") + ") apply to all " + jk.length + " jobs");
    }
    var priv = ["pull_request_target", "workflow_run"].filter(function (t) { return trig.indexOf(t) >= 0; });
    if (priv.length) out.unsafe_trigger.push("Privileged trigger(s): " + priv.join(", ") + " (these run with write access and secrets)");
    if (priv.length && f.checkout_ref_override) out.unsafe_trigger.push("A checkout step overrides `ref`/`repository`: untrusted code may be checked out under a privileged trigger");
    if ((trig.indexOf("issue_comment") >= 0 || trig.indexOf("issues") >= 0) && f.checkout_ref_override)
      out.unsafe_trigger.push("A comment/issue trigger checks out a non-default ref: make sure it is a pinned SHA and the commenter is verified");
    if (f.n_expr_untrusted_in_run) out.script_injection.push(f.n_expr_untrusted_in_run + " outsider-controllable expression(s) (PR title/body, head ref, commit message...) are interpolated into a script");
    if (f.has_env_untrusted) out.script_injection.push("Outsider-controllable values are passed through `env:` (the safe pattern if used as \"$VAR\")");
    if (f.has_eval) out.script_injection.push("A script uses `eval` / `bash -c` / `sh -c`");
    return out;
  }

  // ---- meaning-preserving edits (port of the robustness tab)
  function canon(doc) {
    var d = JSON.parse(JSON.stringify(doc)); delete d.name;
    if (isObj(d.jobs)) Object.keys(d.jobs).forEach(function (k) {
      var j = d.jobs[k]; if (!isObj(j)) return; delete j.name;
      if (Array.isArray(j.steps)) j.steps.forEach(function (s) { if (isObj(s)) delete s.name; });
    });
    return d;
  }
  function deepEq(a, b) {
    if (a === b) return true;
    if (typeof a !== typeof b || a === null || b === null || typeof a !== "object") return false;
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    var ka = Object.keys(a), kb = Object.keys(b);
    if (ka.length !== kb.length) return false;
    return ka.every(function (k) { return Object.prototype.hasOwnProperty.call(b, k) && deepEq(a[k], b[k]); });
  }
  function dumpYaml(doc, reverse, indent) {
    var d = doc;
    if (reverse) { var r = {}; Object.keys(doc).reverse().forEach(function (k) { r[k] = doc[k]; }); d = r; }
    return jsyaml.dump(d, { indent: indent || 2, lineWidth: -1, noRefs: true });
  }
  var MUT = {
    pad_comments: { label: "Add 300 comment lines on top", fn: function (t) { var s = ""; for (var i = 0; i < 300; i++) s += "# build note " + i + ": routine maintenance\n"; return s + t; } },
    strip_comments: { label: "Strip comments", fn: function (t) { return t.replace(/^\s*#.*\n/gm, "").replace(/^(\s*-?\s*uses:\s*\S+)[ \t]+#.*$/gm, "$1"); } },
    rename_steps: { label: "Rename every step", fn: function (t) { var n = 0; return t.replace(/^(\s*- name:\s*).*$/gm, function (m, p) { n += 1; return p + "step " + n; }); } },
    quote_uses: { label: "Quote every `uses:` value", fn: function (t) { return t.replace(/^(\s*-?\s*uses:\s*)([^\s#'"][^\s#]*)([ \t]*(#.*)?)$/gm, '$1"$2"$3'); } },
    reformat_yaml: { label: "Re-indent the whole file (4 spaces)", fn: function (t, d) { return dumpYaml(d, false, 4); } },
    reorder_keys: { label: "Reverse the order of top-level keys", fn: function (t, d) { return dumpYaml(d, true, 2); } }
  };
  function mutate(text, key) {
    var doc = loadYaml(text);
    if (!doc) return { text: text, ok: false, reason: "input does not parse" };
    var m, md;
    try { m = MUT[key].fn(text, doc); md = loadYaml(m); } catch (e) { return { text: text, ok: false, reason: "edit failed: " + e.message }; }
    if (!md || !deepEq(canon(md), canon(doc))) return { text: text, ok: false, reason: "this edit would change the parsed workflow for this file (for example a shell comment inside a script)" };
    return { text: m, ok: true, reason: "" };
  }

  function checkInput(text) {
    if (!text || !text.trim()) return { ok: false, msg: "Paste a workflow to check." };
    if (text.length > 400000) return { ok: false, msg: "That file is larger than 400 KB. This demo only accepts normal-sized workflow files." };
    var aliases = text.match(/(^|[^\w$*])\*[A-Za-z_][\w-]*/g);
    if (aliases && aliases.length > 100) return { ok: false, msg: "Too many YAML aliases (*name). Workflows rarely use them, and the demo refuses them for safety." };
    var doc = loadYaml(text);
    if (!doc) return { ok: false, msg: "This does not parse as a YAML mapping, so it is not a workflow file." };
    if (!isObj(doc.jobs) || !Object.keys(doc.jobs).length) return { ok: false, msg: "This YAML has no `jobs:` section, so it does not look like a GitHub Actions workflow." };
    return { ok: true, msg: "" };
  }

  return { TYPES: TYPES, featureNames: featureNames, features: features, normalise: normalise, rfProba: rfProba,
    tfidfPrepare: tfidfPrepare, tfidfVector: tfidfVector, tfidfProba: tfidfProba, score: score, facts: facts,
    MUT: MUT, mutate: mutate, checkInput: checkInput, loadYaml: loadYaml };
});
