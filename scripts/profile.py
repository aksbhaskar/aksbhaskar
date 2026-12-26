"""Builds the profile README and its images from my merged pull requests.

    python3 scripts/profile.py            # fetch PRs, redraw assets/, rewrite README.md
    python3 scripts/profile.py --inspect  # print maintainers' comments on every merged PR
    python3 scripts/profile.py --inspect dotnet/msbuild#15771 ...   # also print those diffs

Set GITHUB_TOKEN for higher API limits. Settings live in scripts/projects.json. The organisations
listed there show up on their own once a PR is merged into one of their repos.
"""
import base64, io, json, math, os, sys, urllib.error, urllib.parse, urllib.request
from functools import lru_cache
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
CONF = json.load(open(os.path.join(ROOT, "scripts", "projects.json"), encoding="utf-8"))
FONT_DIR = os.path.join(ROOT, "scripts", "fonts")
FONTS = {400: "newsreader-latin-400-normal.woff2", 600: "newsreader-latin-600-normal.woff2"}
INK = {"light": "#1f2328", "dark": "#f0f6fc"}
MUTED = {"light": "#59636e", "dark": "#9198a1"}
LINK = {"light": "#0969da", "dark": "#4493f8"}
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


def merged_at(pr):
    return pr["pull_request"]["merged_at"] or pr["closed_at"]


def owner(repo):
    return repo.split("/")[0]


def projects():
    """Merged PRs grouped by repo, the repo with the latest merge first."""
    repos = {}
    for pr in merged_prs():
        repo = pr["repository_url"].split("/repos/")[1]
        if owner(repo) in CONF["exclude_owners"] or repo in CONF["exclude_repos"]:
            continue
        repos.setdefault(repo, []).append(pr)
    return sorted(repos.items(), key=lambda kv: max(merged_at(p) for p in kv[1]), reverse=True)


@lru_cache(maxsize=512)
def org_id(login):
    """The owner's account id if it is an organisation, else None. projects.json caches the answer
    ("logos": {owner: id or false}) so known owners need no API call."""
    if login in CONF["logos"]:
        return CONF["logos"][login] or None
    try:
        u = get(f"/users/{login}")
        return u["id"] if u["type"] == "Organization" else None
    except urllib.error.HTTPError:
        items = get(f"/search/users?q={login}+in:login+type:org")["items"]
        return next((i["id"] for i in items if i["login"].lower() == login.lower()), None)


def logo(login, size=96):
    """The organisation's avatar as a small PNG data URI."""
    with urllib.request.urlopen(f"https://avatars.githubusercontent.com/u/{org_id(login)}?s={size}&v=4", timeout=30) as r:
        return "data:image/png;base64," + base64.b64encode(r.read()).decode()


# ---------------------------------------------------------------- drawing

_metrics = {}


def width(s, weight, size):
    if weight not in _metrics:
        f = TTFont(os.path.join(FONT_DIR, FONTS[weight]))
        _metrics[weight] = (f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[weight]
    return sum(hmtx[cmap.get(ord(c), cmap[ord("?")])][0] for c in s) * size / upm


@lru_cache(maxsize=128)
def face(weight, text):
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern", "liga"]
    f = TTFont(os.path.join(FONT_DIR, FONTS[weight]), recalcTimestamp=False)
    sub = subset.Subsetter(opts)
    sub.populate(text=text + " ")
    sub.subset(f)
    buf = io.BytesIO()
    f.save(buf)
    return (f'@font-face{{font-family:"Newsreader";font-weight:{weight};'
            f'src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format("woff2")}}')


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def wrap(s, weight, size, maxw):
    lines, cur = [], ""
    for word in s.split(" "):
        t = f"{cur} {word}" if cur else word
        if cur and width(t, weight, size) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur]


class Canvas:
    """Collects text runs so each image embeds only the glyphs it uses."""

    def __init__(self):
        self.used = {}

    def text(self, x, y, s, size, weight, fill):
        self.used[weight] = self.used.get(weight, "") + s
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" '
                f'font-family="&quot;Newsreader&quot;,Georgia,serif" fill="{fill}" text-anchor="middle">{esc(s)}</text>')

    def style(self):
        return "".join(face(w, s) for w, s in sorted(self.used.items()))


def write(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def svg(name, w, h, label, draw):
    """draw(canvas, theme) -> markup. Writes name-light.svg and name-dark.svg."""
    for theme in ("light", "dark"):
        c = Canvas()
        body = draw(c, theme)
        write(os.path.join(ASSETS, f"{name}-{theme}.svg"),
              f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
              f'role="img" aria-label="{esc(label)}">\n<style>{c.style()}</style>\n{body}\n</svg>\n')


def pic(name, alt, href=None):
    p = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
         f'<img src="assets/{name}-light.svg" alt="{esc(alt)}"></picture>')
    return f'<a href="{esc(href)}">{p}</a>' if href else p


def text(name, s, size, weight=400, color=INK, href=None, maxw=math.inf, above=0):
    """Text as an image no wider than it needs to be, so that it stays readable on a phone."""
    lines, leading = wrap(s, weight, size, maxw), round(size * 1.5)
    w = math.ceil(max(width(l, weight, size) for l in lines)) + 2
    svg(name, w, above + leading * len(lines), s, lambda c, t: "\n".join(
        c.text(w / 2, above + leading * i + size * 1.08, l, size, weight, color[t]) for i, l in enumerate(lines)))
    return pic(name, s, href)


# ---------------------------------------------------------------- README

INTRO = ("I work on compilers, systems software and scientific computing. I study number theory, "
         "graph theory and discrete geometry, and formalize proofs in Lean 4.")
CELL_W, CELL_H, MARK, PER_ROW = 139, 92, 32, 4            # two cells fit side by side on a phone


def pr_search(*scope):
    q = " ".join(["is:pr is:merged", f"author:{ME}", *scope])
    return "https://github.com/search?type=pullrequests&q=" + urllib.parse.quote_plus(q)


def rounded(n):
    """140+ rather than an exact count that changes every day."""
    return f"{n // 10 * 10}+" if n >= 20 else str(n)


def research(i, r):
    """The title, with its status and the main links on the line below."""
    status = [text(f"research-{i}-status-{k}", s, 14, color=MUTED) for k, s in enumerate(r["status"], 1)]
    links = [text(f"research-{i}-link-{k}", s, 14, color=LINK, href=href) for k, (s, href) in enumerate(r["links"], 1)]
    return (text(f"research-{i}", r["title"], 19, 600, href=r["href"], above=10) + "\n  <br>\n  "
            + "&nbsp;&nbsp;".join(status + links))


def organisation(o, groups):
    """A logo, the name and the repos that merged my PRs, or None if there are none yet."""
    owners = [x.lower() for x in o["owners"]]
    repos = [repo for repo, _ in groups if owner(repo).lower() in owners]
    if not repos:
        return None
    names = [repo.split("/")[1] for repo in repos]
    for n in range(len(names), 0, -1):                      # as many as fit, then "+2"
        sub = ", ".join(names[:n]) + (f" +{len(names) - n}" if n < len(names) else "")
        if width(sub, 400, 12) <= CELL_W:
            break
    mark, slug = logo(o["owners"][0]), "org-" + o["owners"][0].lower()

    def draw(c, t):
        x = (CELL_W - MARK) / 2
        return "\n".join([
            f'<clipPath id="m"><rect x="{x}" y="10" width="{MARK}" height="{MARK}" rx="7"/></clipPath>',
            f'<image href="{mark}" x="{x}" y="10" width="{MARK}" height="{MARK}" clip-path="url(#m)"/>',
            c.text(CELL_W / 2, 62, o["name"], 16, 600, INK[t]),
            c.text(CELL_W / 2, 80, sub, 12, 400, MUTED[t])])

    alt = f"{o['name']}: {', '.join(names)}"
    svg(slug, CELL_W, CELL_H, alt, draw)
    if len(repos) == 1:
        by_bot = any(not pr["pull_request"]["merged_at"] for pr in dict(groups)[repos[0]])
        q = f"is:pr is:{'closed' if by_bot else 'merged'} author:{ME}"
        href = f"https://github.com/{repos[0]}/pulls?q=" + urllib.parse.quote_plus(q)
    else:
        href = pr_search(*sorted({f"org:{owner(repo)}" for repo in repos}))
    return pic(slug, alt, href)


def block(*items):
    return '<p align="center">\n  ' + "\n  <br>\n  ".join(items) + "\n</p>\n"


def build():
    groups = projects()
    merged = sum(len(prs) for _, prs in groups)
    orgs = len({owner(repo) for repo, _ in groups if org_id(owner(repo))})
    tally = f"{rounded(merged)} pull requests merged into {len(groups)} projects across {orgs} organisations"
    cells = [c for c in (organisation(o, groups) for o in CONF["organisations"]) if c][:CONF["show"]]
    role = CONF["role"]
    readme = "\n".join([
        block(pic("name", "Akshat Bhaskar"),
              pic("site", "akshatb.com", "https://akshatb.com") + "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
              + pic("email", "bhaskarakshat22@gmail.com", "mailto:bhaskarakshat22@gmail.com")),
        block(text("intro", INTRO, 20, maxw=545)),
        block(text("heading-research", "Research", 26, 600, above=14),
              *[research(i, r) for i, r in enumerate(CONF["research"], 1)]),
        block(text("heading-oss", "Open Source", 26, 600, above=14),
              text("tally", tally, 17, color=MUTED, href=pr_search(f"-user:{ME}")),
              *["".join(cells[k:k + PER_ROW]) for k in range(0, len(cells), PER_ROW)],
              text("role", role["title"], 19, 600, href=role["href"], above=14),
              text("role-note", role["note"], 14, color=MUTED))])
    write(os.path.join(ROOT, "README.md"), readme)
    for f in os.listdir(ASSETS):                            # images the page no longer shows
        if f"assets/{f}" not in readme:
            os.remove(os.path.join(ASSETS, f))
    print(f"{merged} merged PRs across {len(groups)} projects ({orgs} organisations)")


def inspect(targets):
    """Print what other people said on each merged PR, and the diffs of the PRs named."""
    for repo, prs in projects():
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
