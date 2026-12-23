"""Builds the profile README and its images from scripts/projects.json and my merged pull requests.

    python3 scripts/profile.py            # fetch PRs, redraw assets/, rewrite README.md
    python3 scripts/profile.py --inspect  # print maintainers' comments on every merged PR
    python3 scripts/profile.py --inspect dotnet/msbuild#15771 ...   # also print those diffs

Set GITHUB_TOKEN for higher API limits. Settings live in scripts/projects.json.
"""
import base64, io, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
with open(os.path.join(ROOT, "scripts", "projects.json"), encoding="utf-8") as projects_file:
    CONF = json.load(projects_file)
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


# ---------------------------------------------------------------- drawing

_metrics = {}


def width(s, font, size):
    if font not in _metrics:
        f = TTFont(os.path.join(FONT_DIR, FONTS[font]))
        _metrics[font] = (f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[font]
    return sum(hmtx[cmap.get(ord(c), cmap[ord("?")])][0] for c in s) * size / upm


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


SEARCH = f"https://github.com/search?type=pullrequests&q=is%3Apr+is%3Amerged+author%3A{ME}+-user%3A{ME}"


def rounded(n):
    """140+ rather than an exact count that changes every day."""
    return f"{n // 10 * 10}+" if n >= 20 else str(n)


# ---------------------------------------------------------------- README

PROFILE = CONF.get("profile", {})
RULE = {"light": "#d1d9e0", "dark": "#3d444d"}
WINE = {"light": "#7d2a2a", "dark": "#e3a59b"}       # the one accent: labels and links
SUP = re.compile(r"\^\{(.*?)\}")                    # 2^{k}pq -> 2 with a superscript k


def rich_width(s, font, size):
    """Width of a line that may hold ^{superscripts}, set at 70% size."""
    return (width(SUP.sub("", s), font, size)
            + sum(width(m, font, size * .7) for m in SUP.findall(s)))


def rich(c, x, y, s, size, font, fill):
    """A line of text with ^{superscripts} as raised tspans."""
    if "^{" not in s:
        return c.text(x, y, s, size, font, fill)
    c.used[font] = c.used.get(font, "") + SUP.sub(r"\1", s)
    rise, segs = f"{size * .38:.1f}", SUP.split(s)          # text, sup, text, sup, ... text
    parts = [esc(segs[0])]
    for k in range(1, len(segs), 2):
        parts.append(f'<tspan font-size="{size * .7:.1f}" dy="-{rise}">{esc(segs[k])}</tspan>'
                     f'<tspan dy="{rise}">{esc(segs[k + 1])}</tspan>')
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{font[1]}" '
            f'font-family="{esc(FAMILY[font[0]])}" fill="{fill}" xml:space="preserve">{"".join(parts)}</text>')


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


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def masthead():
    """Name, a hairline, and the one-paragraph introduction, centred like a title page."""
    lines = wrap(PROFILE["intro"], ("serif", 400), 19, 600)
    h = 150 + 30 * (len(lines) - 1) + 14

    def draw(c, t):
        out = c.text(W / 2, 58, "Akshat Bhaskar", 50, ("serif", 400), INK[t], "middle")
        out += f'<line x1="{W / 2 - 28}" y1="92.5" x2="{W / 2 + 28}" y2="92.5" stroke="{WINE[t]}"/>'
        for i, l in enumerate(lines):
            out += c.text(W / 2, 140 + 30 * i, l, 19, ("serif", 400), MUTED[t], "middle")
        return out

    svg("name", W, h, "Akshat Bhaskar. " + PROFILE["intro"], draw)
    return pic("name", "Akshat Bhaskar. " + PROFILE["intro"], W)


def chip(name, text, href, size=16, color=None):
    """A small italic link set in the serif, with a hairline under it."""
    color = color or WINE
    w = width(text, ("italic", 400), size) + 2
    h = size + 12

    def draw(c, t):
        return (c.text(1, size + 2, text, size, ("italic", 400), color[t])
                + f'<line x1="1" y1="{size + 6.5}" x2="{w - 1:.1f}" y2="{size + 6.5}" '
                  f'stroke="{color[t]}" stroke-opacity=".35"/>')

    svg(name, round(w), h, text, draw)
    return (f'<a href="{esc(href)}"><picture><source media="(prefers-color-scheme: dark)" '
            f'srcset="assets/{name}-dark.svg"><img src="assets/{name}-light.svg" alt="{esc(text)}"></picture></a>')


def label(name, text):
    """A section label: spaced small capitals between two hairlines."""
    track, size = 3.2, 13
    tw = width(text.upper(), ("serif", 600), size) + track * (len(text) - 1)

    def draw(c, t):
        out = c.text(W / 2 + track / 2, 26, text.upper(), size, ("serif", 600), WINE[t], "middle")
        out = out.replace("<text ", f'<text letter-spacing="{track}" ', 1)
        gap = tw / 2 + 18
        out += f'<line x1="0" y1="21.5" x2="{W / 2 - gap:.1f}" y2="21.5" stroke="{RULE[t]}"/>'
        out += f'<line x1="{W / 2 + gap:.1f}" y1="21.5" x2="{W}" y2="21.5" stroke="{RULE[t]}"/>'
        return out

    svg(name, W, 40, text, draw)
    return pic(name, text, W)


def paper(i, r):
    """One piece of research: its title and a short account of the result."""
    name = f"research-{i}"
    title = wrap(r["title"], ("serif", 600), 23, W)
    paras = [rich_wrap(b, ("serif", 400), 17, W) for b in r["body"]]
    y, ops = 28, []
    for l in title:
        ops.append((y, l, 23, ("serif", 600), INK))
        y += 31
    y += 2
    for para in paras:
        for l in para:
            ops.append((y, l, 17, ("serif", 400), MUTED))
            y += 27
        y += 9
    h = y - 9 - 27 + 12

    def draw(c, t):
        return "".join(rich(c, 0, yy, l, size, font, col[t]) for yy, l, size, font, col in ops)

    alt = r["title"] + ". " + " ".join(SUP.sub(r"\1", b) for b in r["body"])
    svg(name, W, h, alt, draw)
    return pic(name, alt, W, r["href"])


def avatar(oid, size=64):
    with urllib.request.urlopen(f"https://avatars.githubusercontent.com/u/{oid}?s={size}&v=4", timeout=30) as r:
        return "data:image/png;base64," + base64.b64encode(r.read()).decode()


COL = 214           # where the description starts in a contribution row


def contribution(i, f, last):
    """One row of the open-source ledger: logo, project, what changed."""
    name = f"oss-{i}"
    lines = wrap(f["text"], ("serif", 400), 17, W - COL)
    h = 18 + 27 * len(lines) + 10
    mark = avatar(f["logo"])

    def draw(c, t):
        out = (f'<clipPath id="c"><rect x="0" y="12" width="22" height="22" rx="5"/></clipPath>'
               f'<image href="{mark}" x="0" y="12" width="22" height="22" clip-path="url(#c)"/>'
               f'<rect x=".5" y="12.5" width="21" height="21" rx="5" fill="none" stroke="{RULE[t]}"/>')
        out += c.text(36, 29, f["name"], 17, ("serif", 600), INK[t])
        for k, l in enumerate(lines):
            out += c.text(COL, 29 + 27 * k, l, 17, ("serif", 400), MUTED[t])
        if not last:
            out += f'<line x1="0" y1="{h - .5}" x2="{W}" y2="{h - .5}" stroke="{RULE[t]}" stroke-dasharray="1 3"/>'
        return out

    svg(name, W, h, f"{f['name']}: {f['text']}", draw)
    return pic(name, f"{f['name']}: {f['text']}", W, f["href"])


def tally(merged, count):
    """The running total, refreshed by the daily workflow."""
    text = f"{rounded(merged)} pull requests merged into {count} projects. A few of them:"

    def draw(c, t):
        return c.text(0, 24, text, 18, ("italic", 400), INK[t])

    svg("count", W, 36, text, draw)
    return pic("count", text, W, SEARCH)


def maintains(m):
    lines = wrap(m["text"], ("serif", 400), 17, W)

    def draw(c, t):
        return "".join(c.text(0, 24 + 27 * k, l, 17, ("serif", 400), INK[t]) for k, l in enumerate(lines))

    svg("maintain", W, 24 + 27 * (len(lines) - 1) + 12, m["text"], draw)
    return pic("maintain", m["text"], W, m["href"])


def para(*items, align=None, sep="\n  <br>\n  "):
    a = f' align="{align}"' if align else ""
    return f"<p{a}>\n  " + sep.join(items) + "\n</p>\n"


def links(prefix, pairs):
    return "&nbsp;&nbsp;&nbsp;&nbsp;".join(chip(f"{prefix}-{slug(t)}", t, h) for t, h in pairs)


def build():
    groups = projects()
    merged = sum(len(p) for _, p in groups)
    site, email = PROFILE["site"], PROFILE["email"]
    out = [para(masthead(), align="center"),
           para(chip("site", site[0], site[1], 16, MUTED) + "&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;"
                + chip("email", email, "mailto:" + email, 16, MUTED), align="center"),
           para(label("label-research", "Research"))]
    for i, r in enumerate(PROFILE["research"], 1):
        out.append(para(paper(i, r)))
        out.append(para(links(f"research-{i}", r["links"])))
    out.append(para(label("label-oss", "Open Source")))
    out.append(para(tally(merged, len(groups))))
    rows = PROFILE["contributions"]
    out.append(para(*[contribution(i, f, i == len(rows)) for i, f in enumerate(rows, 1)]))
    out.append(para(maintains(PROFILE["maintain"])))
    out.append(para(links("maintain", PROFILE["maintain"]["links"])))
    with open(os.path.join(ROOT, "README.md"), "w", encoding="utf-8") as output:
        output.write("\n".join(out))
    print(f"{merged} merged PRs across {len(groups)} projects")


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
