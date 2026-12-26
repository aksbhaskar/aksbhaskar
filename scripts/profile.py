"""Fills today's numbers into the profile README.

    python3 scripts/profile.py            # count the merged PRs and rewrite README.md
    python3 scripts/profile.py --inspect  # print maintainers' comments on every merged PR
    python3 scripts/profile.py --inspect dotnet/msbuild#15771 ...   # also print those diffs

The words are in scripts/README.template.md, the settings in scripts/projects.json. An organisation
listed there moves from "under review" to the merged ones by itself; its logo is a file in assets/.
Set GITHUB_TOKEN for higher API limits.
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONF = json.load(open(os.path.join(ROOT, "scripts", "projects.json"), encoding="utf-8"))
ME = CONF["author"]
API = "https://api.github.com"


# ---------------------------------------------------------------- GitHub

def get(url, raw=False):
    req = urllib.request.Request(url if url.startswith("http") else API + url)
    req.add_header("Accept", "application/vnd.github.diff" if raw else "application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    return data if raw else json.loads(data)


def search_prs(query):
    prs, page = [], 1
    q = urllib.parse.quote(query)
    while True:
        d = get(f"/search/issues?q={q}&per_page=100&page={page}")
        prs += d["items"]
        if len(prs) >= d["total_count"] or not d["items"] or page == 10:
            return prs
        page += 1


def merged_prs():
    """Also PRs that a merge bot landed as a new commit, then closed with a "Merged" label, as
    PyTorch's does: GitHub counts them as closed, not merged."""
    return (search_prs(f"is:pr is:merged author:{ME} -user:{ME}")
            + search_prs(f"is:pr is:unmerged label:Merged author:{ME} -user:{ME}"))


def owner(repo):
    return repo.split("/")[0]


def by_repo(prs):
    repos = {}
    for pr in prs:
        repo = pr["repository_url"].split("/repos/")[1]
        if owner(repo) not in CONF["exclude_owners"] and repo not in CONF["exclude_repos"]:
            repos.setdefault(repo, []).append(pr)
    return repos


@lru_cache(maxsize=512)
def is_organisation(login):
    """projects.json caches the answer ("accounts": {owner: true or false}) for known owners."""
    if login in CONF["accounts"]:
        return CONF["accounts"][login]
    try:
        return get(f"/users/{login}")["type"] == "Organization"
    except urllib.error.HTTPError:
        items = get(f"/search/users?q={login}+in:login+type:org")["items"]
        return any(i["login"].lower() == login.lower() for i in items)


# ---------------------------------------------------------------- README

def rounded(n):
    """140+ rather than an exact count that changes every day."""
    return f"{n // 10 * 10}+" if n >= 20 else str(n)


def search_link(*terms):
    q = " ".join(["is:pr", f"author:{ME}", *terms])
    return "https://github.com/search?type=pullrequests&q=" + urllib.parse.quote_plus(q)


def by_organisation(repos):
    """{organisation in projects.json: its part of repos}. A repo with an entry of its own, like
    google/flax, doesn't count for its owner."""
    entries = {key.lower(): o["name"] for o in CONF["organisations"] for key in o["match"]}
    found = {}
    for repo, prs in repos.items():
        name = entries.get(repo.lower()) or entries.get(owner(repo).lower())
        if name:
            found.setdefault(name, {})[repo] = prs
    return found


def mention(o, repos, state):
    """The name, the logo and "(1 merged PR)", linked to that PR or to the list of them."""
    prs = [pr for group in repos.values() for pr in group]
    if len(prs) == 1:
        link = prs[0]["html_url"]
    else:
        by_bot = state == "merged" and any(not pr["pull_request"]["merged_at"] for pr in prs)
        scope = [f"repo:{r}" for r in repos] if len(repos) == 1 else sorted({f"org:{owner(r)}" for r in repos})
        link = search_link("label:Merged" if by_bot else f"is:{state}", *scope).replace("&", "&amp;")
    return (f'{o["name"]}&nbsp;<a href="{link}"><img src="assets/{o["logo"]}" height="16" align="absmiddle" alt="{o["name"]} logo"></a> '
            f'(<a href="{link}">{len(prs)}&nbsp;{state}&nbsp;PR{"s" if len(prs) > 1 else ""}</a>)')


def listed(items):
    return ", ".join(items[:-1]) + ", and " + items[-1] if len(items) > 2 else " and ".join(items)


def build():
    merged = by_repo(merged_prs())
    done = by_organisation(merged)
    waiting = by_organisation(by_repo(search_prs(f"is:pr is:open author:{ME} -user:{ME}")))
    review = [mention(o, waiting[o["name"]], "open") for o in CONF["organisations"]
              if o["name"] in waiting and o["name"] not in done]
    repo = CONF["maintained"]
    facts = {
        "merged": rounded(sum(map(len, merged.values()))),
        "merged_link": search_link("is:merged", f"-user:{ME}"),
        "repositories": len(merged),
        "organisations": len({owner(r) for r in merged if is_organisation(owner(r))}),
        "contributions": listed([mention(o, done[o["name"]], "merged") for o in CONF["organisations"] if o["name"] in done]),
        "under_review": f"Further work is under review at {listed(review)}." if review else "",
        "maintained": repo,
        "stars": rounded(get(f"/repos/{repo}")["stargazers_count"]),
        "contributors": rounded(len(get(f"/repos/{repo}/contributors?per_page=100"))),
        "maintained_mine": rounded(len(merged[repo])),
        "maintained_merged": rounded(get(f"/search/issues?q=repo:{repo}+is:pr+is:merged&per_page=1")["total_count"]),
    }
    page = open(os.path.join(ROOT, "scripts", "README.template.md"), encoding="utf-8").read()
    for name, value in facts.items():
        page = page.replace("{{" + name + "}}", str(value))
    if "{{" in page:
        sys.exit("unknown placeholder: " + page[page.index("{{"):].split("}}")[0] + "}}")
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(page)
    print({k: v for k, v in facts.items() if len(str(v)) < 40})


def inspect(targets):
    """Print what other people said on each merged PR, and the diffs of the PRs named."""
    for repo, prs in by_repo(merged_prs()).items():
        for pr in prs:
            n = pr["number"]
            notes = []
            for kind in (f"/repos/{repo}/issues/{n}/comments", f"/repos/{repo}/pulls/{n}/reviews",
                         f"/repos/{repo}/pulls/{n}/comments"):
                try:
                    notes += get(kind + "?per_page=100")
                except urllib.error.HTTPError as e:
                    print(f"!! {repo}#{n} {kind}: {e}")
            notes = [x for x in notes if x.get("body") and x["user"]["login"] != ME
                     and not x["user"]["login"].endswith("[bot]") and x["user"].get("type") != "Bot"]
            print(f"\n=== {repo}#{n} {pr['title']}  ({pr['html_url']})")
            for x in notes:
                body = " ".join(x["body"].split())
                print(f"  - {x['user']['login']} [{x['html_url']}]: {body[:600]}")
    for t in targets:
        repo, n = t.split("#")
        print(f"\n=== DIFF {t}\n" + get(f"/repos/{repo}/pulls/{n}", raw=True).decode()[:20000])


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inspect"]:
        inspect(sys.argv[2:])
    else:
        build()
