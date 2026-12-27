"""Render the profile's inline text in Source Serif 4.

GitHub removes custom CSS from Markdown. Each short run below refers to a
named view in one SVG, so the browser can wrap the text between runs. The
template remains ordinary prose and actual links are still HTML anchors.
"""
import base64
import io
import math
import re
from html import escape, unescape
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont

SIZE = 18
HEIGHT = 26
FONTS = Path(__file__).parent / "fonts"
FACES = {"regular": "400-normal", "bold": "600-normal", "italic": "400-italic"}


def font_css(font, variant, chars):
    """Only embed the glyphs used by this edition of the profile."""
    weight, style = variant.split("-")
    keep = subset.Subsetter()
    keep.populate(text="".join(sorted(chars)))
    keep.subset(font)
    out = io.BytesIO()
    font.save(out)
    data = base64.b64encode(out.getvalue()).decode()
    return (f"@font-face{{font-family:SourceSerif;font-weight:{weight};font-style:{style};"
            f"src:url(data:font/woff;base64,{data}) format('woff')}}")


class Body:
    def __init__(self):
        self.fonts = {key: TTFont(FONTS / f"source-serif-4-{variant}.woff", recalcTimestamp=False)
                      for key, variant in FACES.items()}
        self.used = {key: set() for key in FACES}
        self.views = []
        self.x = self.y = 0

    def measure(self, text, face="regular"):
        font = self.fonts[face]
        cmap = font.getBestCmap()
        return SIZE * sum(font["hmtx"][cmap[ord(c)]][0] for c in text) / font["head"].unitsPerEm

    def image(self, text, face="regular"):
        # Retain the mathematical superscript and italic variables in the proof.
        label = text
        if text.startswith("2<sup>"):
            content = '2<tspan class="italic" dy="-7" font-size="13">k</tspan><tspan class="italic" dy="7">pq</tspan>,'
            label = "2ᵏpq,"
            advance = self.measure("2,") + self.measure("pq", "italic") + self.measure("k", "italic") * 13 / SIZE
            self.used["italic"].update("kpq")
            self.used["regular"].update("2,")
        else:
            font = face if face in FACES else "regular"
            self.used[font].update(text)
            content = escape(text)
            advance = self.measure(text, font)
        width = math.ceil(advance + 1)
        if self.x + width > 800:
            self.x = 0
            self.y += HEIGHT
        key = f"t{len(self.views)}"
        self.views.append(
            f'<view id="{key}" viewBox="{self.x} {self.y} {width} {HEIGHT}"/>'
            f'<text x="{self.x + 0.5}" y="{self.y + 19}" class="{face}" '
            f'textLength="{advance:.2f}" lengthAdjust="spacingAndGlyphs">{content}</text>')
        self.x += width + 4
        return (f'<picture><img src="assets/body.svg#{key}" width="{width}" height="{HEIGHT}" '
                f'align="absmiddle" alt="{escape(label)}"></picture>')

    def prose(self, text, face="regular"):
        # Group short words while keeping line breaks flexible at phone widths.
        run = ""
        for word in unescape(text).strip().split(" "):
            if not word:
                continue
            word = word.replace("\xa0", " ")
            if run and self.measure(run + " " + word, face) > 82:
                yield self.image(run, face)
                run = ""
            run = f"{run} {word}" if run else word
        if run:
            yield self.image(run, face)

    def paragraph(self, text):
        # The template uses emphasis, math, ordinary links and inline logo images.
        tokens = re.split(r'(<a [^>]+><img [^>]+></a>|\[(?:<img [^>]+>|[^\]]+)\]\([^)]+\)|'
                          r'<img [^>]+>|2<sup>\*k\*</sup>\*pq\*,|\*\*[^*]+\*\*|\*[^*]+\*)', text)
        result = []
        for i, token in enumerate(tokens):
            if i % 2 == 0:
                words = self.prose(token)
                if token.startswith((",", ".")) and result:
                    # No word space between an inline logo and the following comma.
                    result[-1] += next(words)
                result.extend(words)
            elif token.startswith("["):
                label, url = token[1:-1].split("](", 1)
                if label.startswith("<img "):
                    link = label
                elif label == "merged pull requests":
                    link = self.image(label, "underlined")
                else:
                    link = self.image(f"[{label}]", "link")
                result.append(f'<a href="{escape(url)}">{link}</a>')
            elif token.startswith("**"):
                result.extend(self.prose(token[2:-2], "bold"))
            elif token.startswith("*"):
                result.append(self.image(token[1:-1], "italic"))
            elif token.startswith("<"):
                result.append(token)
            else:
                result.append(self.image(token))
        self.x = 0
        self.y += HEIGHT + 16
        return "<p>\n" + "\n".join(result) + "\n</p>"

    def svg(self):
        styles = "\n".join(font_css(self.fonts[k], variant, self.used[k])
                           for k, variant in FACES.items() if self.used[k])
        return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 {self.y}">
<style>
{styles}
text {{ font: {SIZE}px SourceSerif, Georgia, serif; fill: #1f2328 }}
.bold {{ font-weight: 600 }}
.italic {{ font-style: italic }}
.link, .underlined {{ fill: #545454 }}
.underlined {{ text-decoration: underline }}
@media (prefers-color-scheme: dark) {{
  text {{ fill: #f0f6fc }}
  .link, .underlined {{ fill: #bdbdbd }}
}}
</style>
''' + "\n".join(self.views) + "\n</svg>\n"


def render(page, assets):
    header, *paragraphs = page.strip().split("\n\n")
    body = Body()
    blocks = [body.paragraph(line) for line in paragraphs]
    (Path(assets) / "body.svg").write_text(body.svg(), encoding="utf-8")
    return "\n\n".join([header, *blocks]) + "\n"
