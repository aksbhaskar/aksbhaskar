"""Fills today's numbers into the profile README.

    python3 scripts/profile.py            # count the merged PRs and rewrite README.md
    python3 scripts/profile.py --inspect  # print maintainers' comments on every merged PR
    python3 scripts/profile.py --inspect dotnet/msbuild#15771 ...   # also print those diffs

The words are in scripts/README.template.md, the settings in scripts/projects.json. An organisation
with show_open set is included while its first PR is open. Its status updates when the PR merges.
Set GITHUB_TOKEN for higher API limits.
"""
import base64, json, os, sys, urllib.error, urllib.parse, urllib.request
from functools import lru_cache
from html import escape
from pathlib import Path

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


def project_label(org, count, state):
    """Keep the logo, name and status together as the links wrap on narrow screens."""
    logo = Path(ROOT, "assets", org["logo"])
    mime = "svg+xml" if logo.suffix == ".svg" else "png"
    data = base64.b64encode(logo.read_bytes()).decode()
    name = escape(org["name"])
    label = f'{count} {state} PR{"s" if count != 1 else ""}'
    # The long name needs a slightly tighter fit than the other names.
    fit = ' textLength="111" lengthAdjust="spacingAndGlyphs"' if len(name) > 13 else ""
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="152" height="54" viewBox="0 0 152 54">
<style>
text {{font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif}}
.name {{font-size:16px; font-weight:600; fill:#192c30}}
.merged {{fill:#526368}} .open {{fill:#a54e23}}
@media (prefers-color-scheme:dark) {{
  .name {{fill:#f3f6f4}} .merged {{fill:#acbec4}} .open {{fill:#ffab7e}}
}}
</style>
<image x="0" y="13" width="26" height="26" href="data:image/{mime};base64,{data}"/>
<text x="34" y="23" class="name"{fit}>{name}</text>
<text x="34" y="42" class="{state}" font-size="14">{label}</text>
</svg>
'''
    target = Path(ROOT, "assets", "contributions", logo.stem.removeprefix("logo-") + ".svg")
    target.parent.mkdir(exist_ok=True)
    target.write_text(svg, encoding="utf-8")
    return f'<img src="{target.relative_to(ROOT).as_posix()}" alt="{name} ({label})">'


def mention(o, repos, state):
    """Link each logo to the relevant pull request or filtered results."""
    prs = [pr for group in repos.values() for pr in group]
    if len(prs) == 1:
        link = prs[0]["html_url"]
    else:
        by_bot = state == "merged" and any(not pr["pull_request"]["merged_at"] for pr in prs)
        scope = [f"repo:{r}" for r in repos] if len(repos) == 1 else sorted({f"org:{owner(r)}" for r in repos})
        link = search_link("label:Merged" if by_bot else f"is:{state}", *scope)
    return f'<a href="{escape(link)}">{project_label(o, len(prs), state)}</a>'


def featured_projects(merged):
    done = by_organisation(merged)
    waiting = by_organisation(by_repo(search_prs(f"is:pr is:open author:{ME} -user:{ME}")))
    projects = []
    for org in CONF["organisations"]:
        name = org["name"]
        if name in done:
            projects.append(mention(org, done[name], "merged"))
        elif org.get("show_open") and name in waiting:
            projects.append(mention(org, waiting[name], "open"))
    all_merges = search_link("is:merged", f"-user:{ME}")
    projects.append(f'<a href="{escape(all_merges)}">'
                    '<img src="assets/pulls.svg" alt="All merged pull requests"></a>')
    # Limit rows to four links on desktop. They wrap to two on phones.
    rows = ["\n".join(projects[i:i + 4]) for i in range(0, len(projects), 4)]
    return "\n<br>\n".join(rows)


def pages(path):
    page = 1
    while True:
        items = get(f"{path}?per_page=100&page={page}")
        yield from items
        if len(items) < 100:
            break
        page += 1


def downloads(repo):
    """Count desktop packages only, excluding update metadata and block maps."""
    formats = (".dmg", ".zip", ".exe", ".appimage", ".deb", ".rpm")
    return sum(asset["download_count"]
               for release in pages(f"/repos/{repo}/releases") if not release["draft"]
               for asset in release["assets"] if asset["name"].lower().endswith(formats))


def clone_sentence(repo):
    """GitHub only exposes the last 14 days of clones to accounts with traffic access."""
    try:
        traffic = get(f"/repos/{repo}/traffic/clones")
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return ""
        raise
    count = traffic["count"]
    return f' GitHub recorded **{count:,} clone{"s" if count != 1 else ""}** in the past 14 days.'


def build():
    merged = by_repo(merged_prs())
    total = sum(map(len, merged.values()))
    repo = CONF["maintained"]
    facts = {
        "merged": f"over {total // 10 * 10:,}" if total > 20 and total % 10 else f"{total:,}",
        "repositories": len(merged),
        "organisations": len({owner(r) for r in merged if is_organisation(owner(r))}),
        "contributions": featured_projects(merged),
        "maintained": repo,
        "contributors": sum(c["type"] == "User" for c in pages(f"/repos/{repo}/contributors")),
        "maintained_mine": len(merged[repo]),
        "releases": CONF["releases"],
        "downloads": f'{downloads(CONF["releases"]):,}',
        "clones": clone_sentence(repo),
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
