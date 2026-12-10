"""Step 1: collect public GitHub Actions workflow files through the GitHub API.
Usage:  export GITHUB_TOKEN=your_token      (Windows PowerShell: $env:GITHUB_TOKEN="your_token")
        python3 scripts/1_collect_workflows.py --max-repos 1500
Safe to stop and re-run: finished repos are skipped.
"""
import os, sys, time, csv, argparse, requests

TOKEN = os.environ.get("GITHUB_TOKEN")
if not TOKEN:
    sys.exit("Set the GITHUB_TOKEN environment variable first.")
H = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json"}
OUT, IDX = "data/workflows", "data/collected_index.csv"
os.makedirs(OUT, exist_ok=True)

LANGS = ["python", "javascript", "typescript", "java", "go", "rust", "c++", "ruby", "php", "c#"]
STARS = ["20..100", "101..500", "501..2000", ">2000"]   # mix of small and large projects

def get(url, params=None):
    """GET with rate-limit handling."""
    while True:
        r = requests.get(url, headers=H, params=params, timeout=30)
        if r.status_code in (403, 429) and "rate limit" in r.text.lower():
            reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            wait = max(reset - time.time(), 5) + 2
            print(f"Rate limited, sleeping {wait:.0f}s"); time.sleep(wait); continue
        return r

done = set()
if os.path.exists(IDX):
    with open(IDX, newline="") as f:
        done = {row["repo"] for row in csv.DictReader(f)}
new_file = not os.path.exists(IDX)
idx = open(IDX, "a", newline="")
w = csv.writer(idx)
if new_file:
    w.writerow(["repo", "file", "stars", "created_at", "pushed_at", "language"])

ap = argparse.ArgumentParser(); ap.add_argument("--max-repos", type=int, default=1500)
ap.add_argument("--pages", type=int, default=2, help="pages of 100 repos per query")
args = ap.parse_args()
n_repos = len(done)

for lang in LANGS:
    for st in STARS:
        for page in range(1, args.pages + 1):
            if n_repos >= args.max_repos: break
            q = f"language:{lang} stars:{st} fork:false archived:false"
            r = get("https://api.github.com/search/repositories",
                    {"q": q, "sort": "updated", "per_page": 100, "page": page})
            if r.status_code == 401:
                sys.exit("Bad token (401). Create a new token and run the export command again.")
            if r.status_code != 200: print("Search failed:", r.status_code, r.text[:150]); break
            for repo in r.json().get("items", []):
                name = repo["full_name"]
                if name in done: continue
                c = get(f"https://api.github.com/repos/{name}/contents/.github/workflows")
                done.add(name)
                if c.status_code != 200: continue          # repo has no workflows
                got = 0
                for item in c.json():
                    if item.get("type") == "file" and item["name"].endswith((".yml", ".yaml")):
                        raw = requests.get(item["download_url"], timeout=30)
                        if raw.status_code == 200 and len(raw.text) < 200_000:
                            fn = f"{name.replace('/', '__')}__{item['name']}"
                            with open(os.path.join(OUT, fn), "w", encoding="utf-8") as fh:
                                fh.write(raw.text)
                            w.writerow([name, fn, repo["stargazers_count"], repo["created_at"],
                                        repo["pushed_at"], lang]); got += 1
                idx.flush()
                if got: n_repos += 1
                time.sleep(0.3)
            print(f"{lang} {st} page {page}: repos with workflows so far = {n_repos}")
idx.close()
print("Done. Files are in", OUT)
