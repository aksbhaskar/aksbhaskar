"""Builds the profile README and its images from my merged pull requests.

    python3 scripts/profile.py            # fetch PRs, redraw assets/, rewrite README.md
    python3 scripts/profile.py --inspect  # print maintainers' comments on every merged PR
    python3 scripts/profile.py --inspect dotnet/msbuild#15771 ...   # also print those diffs

Set GITHUB_TOKEN for higher API limits. Settings live in scripts/projects.json.
"""
import base64, http.client, io, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from functools import lru_cache
from itertools import islice
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
CONF = json.load(open(os.path.join(ROOT, "scripts", "projects.json")))
FONT_DIR = os.path.join(ROOT, "scripts", "fonts")
FONTS = {
    ("serif", 400): "newsreader-latin-400-normal.woff2",
    ("serif", 600): "newsreader-latin-600-normal.woff2",
    ("italic", 400): "newsreader-latin-400-italic.woff2",
}
FAMILY = {"serif": '"Newsreader",Georgia,serif', "italic": '"Newsreader",Georgia,serif'}
INK = {"light": "#1f2328", "dark": "#f0f6fc"}
MUTED = {"light": "#59636e", "dark": "#9198a1"}
W = 760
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


def projects():
    """Merged PRs grouped by repo, in the order each repo first merged one."""
    repos = {}
    for pr in merged_prs():
        repo = pr["repository_url"].split("/repos/")[1]
        if repo.split("/")[0] in CONF["exclude_owners"] or repo in CONF["exclude_repos"]:
            continue
        repos.setdefault(repo, []).append(pr)
    return sorted(repos.items(), key=lambda kv: min(merged_at(p) for p in kv[1]))


@lru_cache(maxsize=512)
def org_id(owner):
    """The owner's account id if it is an organisation, else None. projects.json caches the answer
    ("logos": {owner: id or false}) so known owners need no API call."""
    if owner in CONF["logos"]:
        return CONF["logos"][owner] or None
    try:
        u = get(f"/users/{owner}")
        return u["id"] if u["type"] == "Organization" else None
    except urllib.error.HTTPError:
        items = get(f"/search/users?q={owner}+in:login+type:org")["items"]
        return next((i["id"] for i in items if i["login"].lower() == owner.lower()), None)


def batch_stars(repos):
    """Return only usable counts. Leave missing or renamed repositories to REST."""
    aliases = {f"r{i}": repo for i, repo in enumerate(repos)}
    fields = []
    for alias, repo in aliases.items():
        owner, name = map(json.dumps, repo.split("/", 1))
        fields.append(f"{alias}:repository(owner:{owner},name:{name}){{nameWithOwner stargazerCount}}")
    body = json.dumps({"query": "{ " + " ".join(fields) + " }"}).encode()
    req = urllib.request.Request(API + "/graphql", body, {"Content-Type": "application/json"})
    req.add_unredirected_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.load(response)
    except (OSError, http.client.HTTPException, ValueError):
        return {}

    if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
        return {}
    errors = result.get("errors", [])
    if not isinstance(errors, list):
        return {}
    for error in errors:
        path = error.get("path") if isinstance(error, dict) else None
        if not isinstance(path, list) or not path or not isinstance(path[0], str) or path[0] not in aliases:
            return {}
        result["data"].pop(path[0], None)

    stars = {}
    for alias, repo in aliases.items():
        item = result["data"].get(alias)
        if isinstance(item, dict) and item.get("nameWithOwner") == repo:
            count = item.get("stargazerCount")
            if type(count) is int and count >= 0:
                stars[repo] = count
    return stars


def logo(owner, size=48):
    """The organisation's avatar as a small PNG data URI. People's photos are left out: not a logo."""
    oid = org_id(owner)
    if not oid:
        return None
    with urllib.request.urlopen(f"https://avatars.githubusercontent.com/u/{oid}?s={size}&v=4", timeout=30) as r:
        return "data:image/png;base64," + base64.b64encode(r.read()).decode()


# ---------------------------------------------------------------- drawing

_metrics = {}


def width(s, font, size):
    if font not in _metrics:
        f = TTFont(os.path.join(FONT_DIR, FONTS[font]))
        _metrics[font] = (f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[font]
    return sum(hmtx[cmap.get(ord(c), cmap[ord("?")])][0] for c in s) * size / upm


@lru_cache(maxsize=128)
def face(font, text):
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern", "liga"]
    f = TTFont(os.path.join(FONT_DIR, FONTS[font]), recalcTimestamp=False)
    sub = subset.Subsetter(opts)
    sub.populate(text=text + " ")
    sub.subset(f)
    buf = io.BytesIO()
    f.save(buf)
    fam, w = font
    name = "Newsreader"
    style = "italic" if fam == "italic" else "normal"
    return (f'@font-face{{font-family:"{name}";font-weight:{w};font-style:{style};'
            f'src:url(data:font/woff2;base64,{base64.b64encode(buf.getvalue()).decode()}) format("woff2")}}')


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def wrap(text, font, size, maxw, sep=" "):
    lines, cur = [], ""
    for word in text.split(sep):
        t = f"{cur}{sep}{word}" if cur else word
        if cur and width(t, font, size) > maxw:
            lines.append(cur + ("-" if sep == "-" else ""))
            cur = word
        else:
            cur = t
    return lines + [cur]


class Canvas:
    """Collects text runs so each image embeds only the glyphs it uses."""

    def __init__(self):
        self.used = {}

    def text(self, x, y, s, size, font, fill, anchor="start"):
        self.used[font] = self.used.get(font, "") + s
        fam = font[0]
        st = ' font-style="italic"' if fam == "italic" else ""
        return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{font[1]}" '
                f'font-family="{esc(FAMILY[fam])}"{st} fill="{fill}" text-anchor="{anchor}" '
                f'xml:space="preserve">{esc(s)}</text>')

    def style(self, css=""):
        return "".join(face(f, t) for f, t in sorted(self.used.items())) + css


def write(name, content):
    path = os.path.join(ASSETS, name)
    if not os.path.exists(path) or open(path).read() != content:
        open(path, "w").write(content)


def svg(name, w, h, label, draw, css=""):
    """draw(canvas, theme) -> markup. Writes name-light.svg and name-dark.svg."""
    for theme in ("light", "dark"):
        c = Canvas()
        body = draw(c, theme)
        write(f"{name}-{theme}.svg",
              f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
              f'role="img" aria-label="{esc(label)}">\n<style>{c.style(css)}</style>\n{body}\n</svg>\n')


def pic(name, alt, width, href=None):
    p = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
         f'<img src="assets/{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')
    return f'<a href="{esc(href)}">{p}</a>' if href else p


INTRO = ("I work on compilers, systems software and scientific computing. I study number theory, "
         "graph theory and discrete geometry, and formalize proofs in Lean 4.")
CARD = {"light": ("#f6f8fa", "#d1d9e0", "#ffffff"), "dark": ("#151b23", "#3d444d", "#0d1117")}
GREEN = {"light": ("#dafbe1", "#116329"), "dark": ("#12261e", "#3fb950")}
ACCENT = {"light": "#0969da", "dark": "#4493f8"}
SEARCH = f"https://github.com/search?type=pullrequests&q=is%3Apr+is%3Amerged+author%3A{ME}+-user%3A{ME}"


def intro():
    lines = wrap(INTRO, ("serif", 400), 21, W - 10)
    svg("intro", W, 24 + 32 * (len(lines) - 1) + 14, INTRO,
        lambda c, t: "".join(c.text(W / 2, 24 + 32 * i, l, 21, ("serif", 400), INK[t], "middle")
                             for i, l in enumerate(lines)))


SUP = re.compile(r"\^\{(.*?)\}")                    # 2^{k}pq: k is set as a superscript


def rich_width(s, font, size):
    return width(SUP.sub("", s), font, size) + sum(width(m, font, size * .7) for m in SUP.findall(s))


def rich_wrap(text, font, size, maxw):
    lines, cur = [], ""
    for word in text.split(" "):
        t = f"{cur} {word}" if cur else word
        if cur and rich_width(t, font, size) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = t
    return lines + [cur]


def rich(c, x, y, s, size, font, fill):
    """A line of text whose ^{...} parts are raised superscripts."""
    if "^{" not in s:
        return c.text(x, y, s, size, font, fill)
    c.used[font] = c.used.get(font, "") + SUP.sub(r"\1", s)
    rise, segs = f"{size * .38:.1f}", SUP.split(s)          # text, sup, text, ..., text
    body = esc(segs[0]) + "".join(
        f'<tspan font-size="{size * .7:.1f}" dy="-{rise}">{esc(segs[k])}</tspan>'
        f'<tspan dy="{rise}">{esc(segs[k + 1])}</tspan>' for k in range(1, len(segs), 2))
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{font[1]}" '
            f'font-family="{esc(FAMILY[font[0]])}" fill="{fill}" xml:space="preserve">{body}</text>')


def research(i, r):
    """One research project with its status and a short explanation."""
    name, pad = f"research-{i}", 24
    title_lines = wrap(r["title"], ("serif", 600), 23, W - 2 * pad)
    paras = [rich_wrap(p, ("serif", 400), 17, W - 2 * pad) for p in r["note"]]
    y_title = 70
    y = y_title + 30 * (len(title_lines) - 1) + 31
    rows = []
    for para in paras:
        for line in para:
            rows.append((y, line))
            y += 25
        y += 10
    h = y - 10 - 25 + pad + 6

    def draw(c, t):
        bg, edge, _ = CARD[t]
        out = f'<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
        out += c.text(pad, 39, r["area"], 15, ("serif", 400), MUTED[t])
        status_color = MUTED[t] if r.get("draft") else GREEN[t][1]
        out += c.text(W - pad, 39, r["status"], 15, ("serif", 400), status_color, "end")
        out += "".join(c.text(pad, y_title + 30 * k, l, 23, ("serif", 600), INK[t]) for k, l in enumerate(title_lines))
        out += "".join(rich(c, pad, yy, l, 17, ("serif", 400), MUTED[t]) for yy, l in rows)
        return out

    alt = f"{r['area']}, {r['status'].replace('  ·  ', ', ')}: {r['title']}. " + " ".join(SUP.sub(r"\1", p) for p in r["note"])
    svg(name, W, h, alt, draw)
    return pic(name, alt, W, r["href"])


def research_links(i, r):
    """The paper, the proof and so on, as small links under the card."""
    out = []
    for k, (text, href) in enumerate(r["links"], 1):
        w = round(width(text, ("serif", 400), 16)) + 2
        svg(f"research-{i}-link-{k}", w, 26, text,
            lambda c, t, text=text: c.text(1, 18, text, 16, ("serif", 400), ACCENT[t]))
        out.append(f'<a href="{esc(href)}"><picture><source media="(prefers-color-scheme: dark)" '
                   f'srcset="assets/research-{i}-link-{k}-dark.svg"><img src="assets/research-{i}-link-{k}-light.svg" '
                   f'alt="{esc(text)}"></picture></a>')
    return "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;".join(out)


def spotlight():
    """The biggest projects I've had merged into: a compact strip under the totals."""
    items = CONF.get("spotlight", [])
    if not items:
        return None
    gap, h, m, per_row = 16, 76, 36, 2
    pw = (W - gap * (per_row - 1)) / per_row
    rows = (len(items) + per_row - 1) // per_row
    total = rows * h + (rows - 1) * gap
    marks = [logo(f["repo"].split("/")[0], 96) for f in items]

    def draw(c, t):
        bg, edge, _ = CARD[t]
        out = ""
        for i, (f, mark) in enumerate(zip(items, marks)):
            x0, y0 = (i % per_row) * (pw + gap), (i // per_row) * (h + gap)
            out += (f'<rect x="{x0 + .5:.1f}" y="{y0 + .5}" width="{pw - 1:.1f}" height="{h - 1}" rx="10" '
                    f'fill="{bg}" stroke="{edge}"/>')
            out += (f'<clipPath id="s{i}"><rect x="{x0 + 18:.1f}" y="{y0 + (h - m) / 2}" width="{m}" height="{m}" rx="8"/>'
                    f'</clipPath><image href="{mark}" x="{x0 + 18:.1f}" y="{y0 + (h - m) / 2}" width="{m}" height="{m}" '
                    f'clip-path="url(#s{i})"/>')
            out += c.text(x0 + 68, y0 + 34, f"Merged into {f['name']}", 18, ("serif", 600), INK[t])
            out += c.text(x0 + 68, y0 + 56, f['repo'], 13, ("serif", 400), GREEN[t][1])
        return out

    alt = "; ".join(f"Merged into {f['name']} ({f['repo']})" for f in items) + "."
    svg("spotlight", W, total, alt, draw)
    return pic("spotlight", alt, W, SEARCH)


def rounded(n):
    """140+ rather than an exact count that changes every day."""
    return f"{n // 10 * 10}+" if n >= 20 else str(n)


def short(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def heading(name, text):
    svg(name, W, 44, text, lambda c, t: c.text(W / 2, 32, text, 30, ("serif", 600), INK[t], "middle"))
    return pic(name, text, W)


TILE_W, TILE_H, PER_ROW = 240, 76, 3


def tiles(groups):
    """The organisations' repos I've had PRs merged into, most-starred first, as logo tiles."""
    spot = {f["repo"] for f in CONF.get("spotlight", [])}
    eligible = ((repo, len(prs)) for repo, prs in groups
                if org_id(repo.split("/")[0]) and repo not in CONF.get("hide_tiles", []) and repo not in spot)
    ranked = []
    batch_size = 25 if os.environ.get("GITHUB_TOKEN") else 1
    while batch := list(islice(eligible, batch_size)):
        counts = batch_stars(repo for repo, _ in batch) if len(batch) > 1 else {}
        if not counts:
            batch_size = 1  # Don't retry an unavailable endpoint for later batches.
        for repo, n in batch:
            stars = counts[repo] if repo in counts else get(f"/repos/{repo}")["stargazers_count"]
            ranked.append((stars, repo, n))
    ranked.sort(reverse=True)
    out = []
    for i, (stars, repo, n) in enumerate(ranked[:CONF.get("tiles", 12)], 1):
        mark = logo(repo.split("/")[0])
        sub = f"{short(stars)} stars  ·  {n} PR{'s' if n > 1 else ''} merged"

        def draw(c, t, repo=repo, mark=mark, sub=sub):
            bg, edge, _ = CARD[t]
            o = f'<rect x=".5" y=".5" width="{TILE_W - 1}" height="{TILE_H - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
            o += (f'<clipPath id="t"><rect x="16" y="20" width="36" height="36" rx="7"/></clipPath>'
                  f'<image href="{mark}" x="16" y="20" width="36" height="36" clip-path="url(#t)"/>')
            name = repo.split("/")[1]
            size = min(17, 17 * (TILE_W - 80) / width(name, ("serif", 600), 17))
            o += c.text(64, 35, name, round(size, 1), ("serif", 600), INK[t])
            o += c.text(64, 56, sub, 13, ("serif", 400), MUTED[t])
            return o

        alt = f"{repo}: {sub.replace('  ·  ', ', ')}"
        svg(f"org-{i}", TILE_W, TILE_H, alt, draw)
        url = f"https://github.com/{repo}/pulls?q=" + urllib.parse.quote(f"is:pr author:{ME} is:closed")
        out.append(pic(f"org-{i}", alt, TILE_W, url))
    return [" ".join(out[k:k + PER_ROW]) for k in range(0, len(out), PER_ROW)]


def role(i, r, groups):
    """A project where I have more than contributor access."""
    n = len(dict(groups).get(r["repo"], []))
    title = f"{r['role']}  ·  {r['repo']}"
    note = f"{r['note']} {n} pull requests merged."
    lines = wrap(note, ("serif", 400), 17, W - 48)
    h = 70 + 25 * len(lines)

    def draw(c, t):
        bg, edge, _ = CARD[t]
        o = f'<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
        o += f'<rect x=".5" y=".5" width="4" height="{h - 1}" rx="2" fill="{ACCENT[t]}"/>'
        o += c.text(24, 40, title, 21, ("serif", 600), INK[t])
        o += "".join(c.text(24, 68 + 25 * k, l, 17, ("serif", 400), MUTED[t]) for k, l in enumerate(lines))
        return o

    svg(f"role-{i}", W, h, f"{title}. {note}", draw)
    url = f"https://github.com/{r['repo']}/pulls?q=" + urllib.parse.quote(f"is:pr author:{ME} is:merged")
    return pic(f"role-{i}", f"{title}. {note}", W, url)


# ---------------------------------------------------------------- README

HEADER = """<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/name-dark.svg"><img src="assets/name-light.svg" alt="Akshat Bhaskar"></picture>
  <br>
  <a href="https://akshatb.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/site-dark.svg"><img src="assets/site-light.svg" alt="akshatb.com"></picture></a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="mailto:bhaskarakshat22@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/email-dark.svg"><img src="assets/email-light.svg" alt="bhaskarakshat22@gmail.com"></picture></a>
</p>
"""


def block(*items):
    return '<p align="center">\n  ' + "\n  <br><br>\n  ".join(items) + "\n</p>\n"


def tally(merged, count, orgs):
    """The totals as one line of body text."""
    text = f"{rounded(merged)} pull requests merged into {count} projects across {orgs} organisations"
    svg("tally", W, 34, text, lambda c, t: c.text(W / 2, 22, text, 17, ("serif", 400), MUTED[t], "middle"))
    return pic("tally", text, W, SEARCH)


def build():
    intro()
    groups = projects()
    merged = sum(len(p) for _, p in groups)
    orgs = len({r.split("/")[0] for r, _ in groups if org_id(r.split("/")[0])})
    roles = [role(i, r, groups) for i, r in enumerate(CONF.get("roles", []), 1)]
    spot = spotlight()
    papers = []
    for i, r in enumerate(CONF.get("research", []), 1):
        papers += [research(i, r), research_links(i, r)]
    readme = [HEADER, block(pic("intro", INTRO, W))]
    if papers:
        readme.append(block(heading("heading-research", "Research"), *papers))
    readme += [block(*[heading("heading-oss", "Open Source"), tally(merged, len(groups), orgs)] + ([spot] if spot else [])),
               block(heading("heading-orgs", "Merged"), "\n  <br>\n  ".join(tiles(groups)))]
    if roles:
        readme.append(block(heading("heading-roles", "Core Maintainer"), *roles))
    open(os.path.join(ROOT, "README.md"), "w").write("\n".join(readme))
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
