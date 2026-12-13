"""Builds the profile README and its images from my merged pull requests.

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
CONF = json.load(open(os.path.join(ROOT, "scripts", "projects.json")))
FONT_DIR = os.path.join(ROOT, "scripts", "fonts")
FONTS = {
    ("serif", 400): "newsreader-latin-400-normal.woff2",
    ("serif", 600): "newsreader-latin-600-normal.woff2",
    ("italic", 400): "newsreader-latin-400-italic.woff2",
    ("mono", 400): "jetbrains-mono-latin-400-normal.woff2",
}
FAMILY = {"serif": '"Newsreader",Georgia,serif', "italic": '"Newsreader",Georgia,serif',
          "mono": '"JetBrains Mono",ui-monospace,monospace'}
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


def merged_prs():
    prs, page = [], 1
    q = urllib.parse.quote(f"is:pr is:merged author:{ME} -user:{ME}")
    while True:
        d = get(f"/search/issues?q={q}&per_page=100&page={page}")
        prs += d["items"]
        if len(prs) >= d["total_count"] or not d["items"] or page == 10:
            return prs
        page += 1


def projects():
    """Merged PRs grouped by repo, in the order each repo first merged one."""
    repos = {}
    for pr in merged_prs():
        repo = pr["repository_url"].split("/repos/")[1]
        if repo.split("/")[0] in CONF["exclude_owners"] or repo in CONF["exclude_repos"]:
            continue
        repos.setdefault(repo, []).append(pr)
    return sorted(repos.items(), key=lambda kv: min(p["pull_request"]["merged_at"] for p in kv[1]))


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


def logo(owner):
    """The organisation's avatar as a small PNG data URI. People's photos are left out: not a logo."""
    oid = org_id(owner)
    if not oid:
        return None
    with urllib.request.urlopen(f"https://avatars.githubusercontent.com/u/{oid}?s=48&v=4", timeout=30) as r:
        return "data:image/png;base64," + base64.b64encode(r.read()).decode()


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
    name = {"serif": "Newsreader", "italic": "Newsreader", "mono": "JetBrains Mono"}[fam]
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


INTRO = ("I love building things and dragging good ideas out into the open where people can use them. "
         "These days that mostly means open source.")
CARD = {"light": ("#f6f8fa", "#d1d9e0", "#ffffff"), "dark": ("#151b23", "#3d444d", "#0d1117")}
GREEN = {"light": ("#dafbe1", "#116329"), "dark": ("#12261e", "#3fb950")}
RED = {"light": ("#ffebe9", "#82071e"), "dark": ("#25171c", "#f85149")}
ACCENT = {"light": "#0969da", "dark": "#4493f8"}
SEARCH = f"https://github.com/search?type=pullrequests&q=is%3Apr+is%3Amerged+author%3A{ME}+-user%3A{ME}"


def intro():
    lines = wrap(INTRO, ("serif", 400), 21, W - 10)
    svg("intro", W, 24 + 32 * (len(lines) - 1) + 14, INTRO,
        lambda c, t: "".join(c.text(W / 2, 24 + 32 * i, l, 21, ("serif", 400), INK[t], "middle")
                             for i, l in enumerate(lines)))


def stats(merged, count, orgs, since):
    """The heading and the running totals, in one card."""
    head, sub = "Open Source", "Pull requests I’ve had merged into other people’s projects."
    cols = [(str(merged), "pull requests merged"), (str(count), "projects"),
            (str(orgs), "organisations"), (since, "first merged")]
    top, h = 96, 96 + 118
    cw = W / len(cols)

    def draw(c, t):
        bg, edge, _ = CARD[t]
        out = c.text(W / 2, 32, head, 30, ("serif", 600), INK[t], "middle")
        out += c.text(W / 2, 64, sub, 18, ("serif", 400), MUTED[t], "middle")
        out += f'<rect x=".5" y="{top + .5}" width="{W - 1}" height="{h - top - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
        for i, (num, lab) in enumerate(cols):
            x = cw * i + cw / 2
            if i:
                out += f'<line x1="{cw * i:.1f}" y1="{top + 24}" x2="{cw * i:.1f}" y2="{h - 24}" stroke="{edge}"/>'
            size = min(40, 40 * (cw - 56) / width(num, ("serif", 600), 40))
            out += c.text(x, top + 62, num, round(size, 1), ("serif", 600), INK[t], "middle")
            out += c.text(x, top + 90, lab, 15, ("serif", 400), MUTED[t], "middle")
        return out

    alt = f"{head}. {sub} " + ", ".join(f"{n} {l}" for n, l in cols) + "."
    svg("stats", W, h, alt, draw)
    return alt


def card(i, f):
    """One pull request: what changed, a few lines of it, and what the maintainer said."""
    name, pad, mono = f"pr-{i}", 24, ("mono", 400)
    mark = logo(f["repo"].split("/")[0])
    title_lines = wrap(f["title"], ("serif", 600), 23, W - 2 * pad)
    note_lines = wrap(f["note"], ("serif", 400), 17, W - 2 * pad)
    quote_lines = wrap(f"“{f['quote']}”", ("italic", 400), 17, W - 2 * pad - 40) if f.get("quote") else []
    y_title = 70
    y_note = y_title + 30 * (len(title_lines) - 1) + 31
    y_code = y_note + 25 * (len(note_lines) - 1) + 22
    code_h = 22 * len(f["diff"]) + 20
    y_q = y_code + code_h + 20                       # top of the review box
    q_h = 26 * len(quote_lines) + 58 if quote_lines else 0
    h = (y_q + q_h if quote_lines else y_code + code_h) + pad

    def draw(c, t):
        bg, edge, code_bg = CARD[t]
        out = f'<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
        x = pad
        if mark:
            out += (f'<clipPath id="m"><rect x="{pad}" y="25" width="18" height="18" rx="4"/></clipPath>'
                    f'<image href="{mark}" x="{pad}" y="25" width="18" height="18" clip-path="url(#m)"/>')
            x += 26
        out += c.text(x, 39, f"{f['repo']}  ·  #{f['number']}", 15, ("serif", 400), MUTED[t])
        out += c.text(W - pad, 39, "Merged", 15, ("serif", 400), GREEN[t][1], "end")
        out += "".join(c.text(pad, y_title + 30 * k, l, 23, ("serif", 600), INK[t]) for k, l in enumerate(title_lines))
        out += "".join(c.text(pad, y_note + 25 * k, l, 17, ("serif", 400), MUTED[t]) for k, l in enumerate(note_lines))
        out += f'<rect x="{pad}" y="{y_code}" width="{W - 2 * pad}" height="{code_h}" rx="6" fill="{code_bg}" stroke="{edge}"/>'
        for k, line in enumerate(f["diff"]):
            y = y_code + 10 + 22 * k
            kind = line[:1]
            col = MUTED[t]
            if kind in "+-":
                row, col = (GREEN if kind == "+" else RED)[t]
                out += f'<rect x="{pad + 1}" y="{y}" width="{W - 2 * pad - 2}" height="22" fill="{row}"/>'
            out += c.text(pad + 12, y + 16, line, 12.5, mono, col)
        if quote_lines:
            out += f'<rect x="{pad}" y="{y_q}" width="{W - 2 * pad}" height="{q_h}" rx="6" fill="{code_bg}" stroke="{edge}"/>'
            out += f'<rect x="{pad}" y="{y_q}" width="4" height="{q_h}" rx="2" fill="{ACCENT[t]}"/>'
            out += c.text(pad + 20, y_q + 26, "From the review", 13, ("serif", 600), ACCENT[t])
            out += "".join(c.text(pad + 20, y_q + 52 + 26 * k, l, 17, ("italic", 400), INK[t])
                           for k, l in enumerate(quote_lines))
            out += c.text(W - pad - 18, y_q + 26, f"@{f['quote_by']}, {f['role']}", 13, ("serif", 400),
                          MUTED[t], "end")
        return out

    alt = f"{f['repo']} #{f['number']}, merged: {f['title']}. {f['note']}"
    if quote_lines:
        alt += f" From the review, @{f['quote_by']}: “{f['quote']}”"
    svg(name, W, h, alt, draw)
    return pic(name, alt, W, f"https://github.com/{f['repo']}/pull/{f['number']}")


def more(merged):
    label = f"See all {merged} merged pull requests →"
    svg("all-prs", W, 40, label,
        lambda c, t: c.text(W / 2, 26, label, 18, ("serif", 400), ACCENT[t], "middle"))
    return pic("all-prs", label, W, SEARCH)


# ---------------------------------------------------------------- README

HEADER = """<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/name-dark.svg"><img src="assets/name-light.svg" alt="Akshat Bhaskar"></picture>
  <br>
  <a href="https://akshatb.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/site-dark.svg"><img src="assets/site-light.svg" alt="akshatb.com"></picture></a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="mailto:bhaskarakshat22@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/email-dark.svg"><img src="assets/email-light.svg" alt="bhaskarakshat22@gmail.com"></picture></a>
</p>
"""


def block(*items):
    return '<p align="center">\n  ' + "\n  <br><br>\n  ".join(items) + "\n</p>\n"


def build():
    intro()
    groups = projects()
    merged = sum(len(p) for _, p in groups)
    orgs = len({r.split("/")[0] for r, _ in groups if org_id(r.split("/")[0])})
    first = min(p["pull_request"]["merged_at"] for _, prs in groups for p in prs)
    since = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(first[5:7]) - 1] + " " + first[:4]
    stats_alt = stats(merged, len(groups), orgs, since)
    cards = [card(i, f) for i, f in enumerate(CONF["cards"], 1)]
    readme = [HEADER, block(pic("intro", INTRO, W)),
              block(pic("stats", stats_alt, W, SEARCH)),
              block(*cards, more(merged))]
    open(os.path.join(ROOT, "README.md"), "w").write("\n".join(readme))
    print(f"{merged} merged PRs across {len(groups)} projects ({orgs} organisations) since {since}")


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
