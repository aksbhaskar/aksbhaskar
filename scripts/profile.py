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
W, TILE, PAD = 760, 152, 4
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


def slug(repo):
    return re.sub(r"[^a-z0-9]+", "-", repo.split("/")[1].lower()).strip("-")


def symbol_for(repo, taken):
    if repo in CONF["projects"]:
        return CONF["projects"][repo][0]
    name = re.sub(r"[^A-Za-z]", "", repo.split("/")[1]) or "X"
    for c in name[1:].lower() + "xyz":
        s = name[0].upper() + c
        if s not in taken:
            return s
    return name[0].upper() + "x"


# ---------------------------------------------------------------- pieces

INTRO = ("I love building things and dragging good ideas out into the open where people can use them. "
         "These days that mostly means open source.")


def intro():
    lines = wrap(INTRO, ("serif", 400), 21, W - 10)
    svg("intro", W, 24 + 32 * (len(lines) - 1) + 14, INTRO,
        lambda c, t: "".join(c.text(W / 2, 24 + 32 * i, l, 21, ("serif", 400), INK[t], "middle")
                             for i, l in enumerate(lines)))


def title(merged, count):
    head = "Open Source"
    sub = (f"{merged} PRs merged into {count} projects, numbered in the order they first took my work. "
           "Each dot is one PR. Click around and find out.")
    lines = wrap(sub, ("serif", 400), 18, W - 40)
    svg("periodic-title", W, 40 + 28 * len(lines) + 6, f"{head}. {sub}",
        lambda c, t: c.text(W / 2, 32, head, 30, ("serif", 600), INK[t], "middle")
        + "".join(c.text(W / 2, 66 + 28 * i, l, 18, ("serif", 400), MUTED[t], "middle")
                  for i, l in enumerate(lines)))
    return f"{head}. {sub}"


def tile(n, sym, repo, merged, cat, mark):
    name = repo.split("/")[1]
    size = 12
    lines = wrap(name, ("serif", 400), size, TILE - 2 * PAD - 16, "-")
    if len(lines) > 2:
        size = 10.5
        lines = wrap(name, ("serif", 400), size, TILE - 2 * PAD - 8, "-")
    label, lf, le, df, de = CONF["categories"][cat]
    s = TILE - 2 * PAD
    sy, ny = (86, 116) if len(lines) == 1 else (78, 110)
    per, step, r = (12, 9, 3) if merged <= 12 else (13, 6, 2)   # many PRs: smaller dots in rows

    def draw(c, t):
        fill, edge = (lf, le) if t == "light" else (df, de)
        out = f'<rect x="{PAD + .5}" y="{PAD + .5}" width="{s - 1}" height="{s - 1}" rx="7" fill="{fill}" stroke="{edge}"/>'
        nx = PAD + 10
        if mark:
            out += (f'<clipPath id="m"><rect x="{PAD + 9}" y="{PAD + 8}" width="16" height="16" rx="4"/></clipPath>'
                    f'<image href="{mark}" x="{PAD + 9}" y="{PAD + 8}" width="16" height="16" clip-path="url(#m)"/>')
            nx += 21
        out += c.text(nx, PAD + 20, str(n), 14, ("serif", 400), MUTED[t])
        out += "".join(f'<circle cx="{TILE - PAD - 14 - step * (k % per):.1f}" cy="{PAD + 15 + step * (k // per)}" '
                       f'r="{r}" fill="{INK[t]}"/>' for k in range(merged))
        out += c.text(TILE / 2, sy, sym, 54, ("serif", 600), INK[t], "middle")
        out += "".join(c.text(TILE / 2, ny + 14 * i, l, size, ("serif", 400), MUTED[t], "middle")
                       for i, l in enumerate(lines))
        return f'<g class="t">{out}</g>'

    css = (f".t{{animation:in .5s ease-out {0.05 * n:.2f}s both}}"
           "@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}"
           "@media (prefers-reduced-motion:reduce){.t{animation:none}}")
    alt = f"{n}. {sym}, {repo}: {merged} merged pull request{'s' if merged > 1 else ''} ({label.lower()})"
    svg(f"el-{slug(repo)}", TILE, TILE, alt, draw, css)
    return alt


def featured(f):
    """A larger card for one pull request: what it is, a few lines of the change, and the review."""
    pad, mono = 22, ("mono", 400)
    title_lines = wrap(f["title"], ("serif", 600), 23, W - 2 * pad)
    note_lines = wrap(f["note"], ("serif", 400), 17, W - 2 * pad)
    quote_lines = wrap(f"“{f['quote']}”", ("italic", 400), 18, W - 2 * pad - 16) if f.get("quote") else []
    y_title = 66
    y_note = y_title + 30 * (len(title_lines) - 1) + 32
    y_code = y_note + 25 * (len(note_lines) - 1) + 22
    code_h = 22 * len(f["diff"]) + 20
    y_quote = y_code + code_h + 34
    h = (y_quote + 27 * (len(quote_lines) - 1) + 34 + 14) if quote_lines else y_code + code_h + pad
    GREEN = {"light": ("#dafbe1", "#116329"), "dark": ("#12261e", "#3fb950")}
    RED = {"light": ("#ffebe9", "#82071e"), "dark": ("#25171c", "#f85149")}
    CARD = {"light": ("#f6f8fa", "#d1d9e0", "#ffffff"), "dark": ("#151b23", "#3d444d", "#0d1117")}

    def draw(c, t):
        bg, edge, code_bg = CARD[t]
        out = f'<rect x=".5" y=".5" width="{W - 1}" height="{h - 1}" rx="10" fill="{bg}" stroke="{edge}"/>'
        out += c.text(pad, 36, f"Featured pull request · {f['repo']} #{f['number']}", 15, ("serif", 400), MUTED[t])
        out += "".join(c.text(pad, y_title + 30 * i, l, 23, ("serif", 600), INK[t]) for i, l in enumerate(title_lines))
        out += "".join(c.text(pad, y_note + 25 * i, l, 17, ("serif", 400), MUTED[t]) for i, l in enumerate(note_lines))
        out += f'<rect x="{pad}" y="{y_code}" width="{W - 2 * pad}" height="{code_h}" rx="6" fill="{code_bg}" stroke="{edge}"/>'
        for i, line in enumerate(f["diff"]):
            y = y_code + 10 + 22 * i
            kind = line[:1]
            col = INK[t]
            if kind in "+-":
                row, col = (GREEN if kind == "+" else RED)[t]
                out += f'<rect x="{pad + 1}" y="{y}" width="{W - 2 * pad - 2}" height="22" fill="{row}"/>'
            out += c.text(pad + 12, y + 16, line, 12.5, mono, col if kind in "+-" else MUTED[t])
        if quote_lines:
            out += f'<rect x="{pad}" y="{y_quote - 20}" width="3" height="{27 * len(quote_lines) + 30}" rx="1.5" fill="{edge}"/>'
            out += "".join(c.text(pad + 16, y_quote + 27 * i, l, 18, ("italic", 400), INK[t])
                           for i, l in enumerate(quote_lines))
            out += c.text(pad + 16, y_quote + 27 * (len(quote_lines) - 1) + 30, f"— {f['quote_by']}, on review",
                          15, ("serif", 400), MUTED[t])
        return out

    alt = f"Featured pull request: {f['repo']} #{f['number']}, {f['title']}. {f['note']}"
    if quote_lines:
        alt += f" Review: “{f['quote']}” ({f['quote_by']})"
    svg("featured", W, h, alt, draw)
    return alt


def reactions(items):
    """Short things maintainers said when merging, one image each so each links to its comment."""
    head = "What maintainers said"
    svg("reactions-title", W, 44, head,
        lambda c, t: c.text(W / 2, 32, head, 24, ("serif", 600), INK[t], "middle"))
    out = []
    for i, r in enumerate(items, 1):
        lines = wrap(f"“{r['text']}”", ("italic", 400), 19, W - 80)
        h = 26 + 28 * (len(lines) - 1) + 30 + 10
        by = f"{r['who']}, {r['repo']}"
        svg(f"reaction-{i}", W, h, f"“{r['text']}” ({by})",
            lambda c, t, lines=lines, by=by: "".join(
                c.text(W / 2, 24 + 28 * k, l, 19, ("italic", 400), INK[t], "middle") for k, l in enumerate(lines))
            + c.text(W / 2, 24 + 28 * (len(lines) - 1) + 28, f"— {by}", 15, ("serif", 400), MUTED[t], "middle"))
        out.append(pic(f"reaction-{i}", f"“{r['text']}” ({by})", W, r["url"]))
    return pic("reactions-title", head, W), out


# ---------------------------------------------------------------- README

HEADER = """<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="assets/name-dark.svg"><img src="assets/name-light.svg" alt="Akshat Bhaskar"></picture>
  <br>
  <a href="https://akshatb.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/site-dark.svg"><img src="assets/site-light.svg" alt="akshatb.com"></picture></a>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;<a href="mailto:bhaskarakshat22@gmail.com"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/email-dark.svg"><img src="assets/email-light.svg" alt="bhaskarakshat22@gmail.com"></picture></a>
</p>
"""
POND = """<p align="center">
  <a href="https://akshatb.com/alternate"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/pond-dark.gif"><img src="assets/pond-light.gif" width="448" alt="An ASCII koi pond. Click to visit it and feed the koi."></picture></a>
</p>
"""


def build():
    intro()
    groups = projects()
    taken, cells = set(), []
    for n, (repo, prs) in enumerate(groups, 1):
        sym = symbol_for(repo, taken)
        taken.add(sym)
        cat = CONF["projects"].get(repo, [None, CONF["default_category"]])[1]
        alt = tile(n, sym, repo, len(prs), cat, logo(repo.split("/")[0]))
        cells.append(pic(f"el-{slug(repo)}", alt, TILE,
                         f"https://github.com/{repo}/pulls?q=is%3Apr+author%3A{ME}+is%3Amerged"))
    keep = {f"el-{slug(r)}-{t}.svg" for r, _ in groups for t in ("light", "dark")}
    for old in os.listdir(ASSETS):
        if old.startswith("el-") and old not in keep:
            os.remove(os.path.join(ASSETS, old))

    merged = sum(len(p) for _, p in groups)
    block = [pic("periodic-title", title(merged, len(groups)), W) + "\n  <br><br>"]
    block += ["".join(cells[i:i + 5]) + "<br>" for i in range(0, len(cells), 5)]
    readme = [HEADER, '<p align="center">\n  ' + pic("intro", INTRO, W) + "\n</p>\n",
              '<p align="center">\n  ' + "\n  ".join(block) + "\n</p>\n"]
    if CONF.get("featured"):
        f = CONF["featured"]
        readme.append('<p align="center">\n  ' + pic("featured", featured(f), W,
                      f"https://github.com/{f['repo']}/pull/{f['number']}") + "\n</p>\n")
    if CONF.get("reactions"):
        head, items = reactions(CONF["reactions"])
        readme.append('<p align="center">\n  ' + head + "\n  <br>\n  " + "\n  <br>\n  ".join(items) + "\n</p>\n")
    readme.append(POND)
    open(os.path.join(ROOT, "README.md"), "w").write("\n".join(readme))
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
