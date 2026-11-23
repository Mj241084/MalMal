"""Markdown to safe article HTML.

Raw HTML in the source is switched off, so staff text can never inject markup. Images are only references to the
article's own library (`![alt](img:12 "caption")`) and become responsive figures with real dimensions (no layout
shift). Headings get anchors and feed a table of contents; digits are shown Persian (D30).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html import escape
from urllib.parse import urlsplit

from django.conf import settings
from django.utils.text import slugify
from markdown_it import MarkdownIt
from markdown_it.token import Token

from apps.core.text import normalize_digits, to_fa_text

IMAGE_REF = re.compile(r"^img:(\d{1,12})$")
IMAGE_IN_SOURCE = re.compile(r"!\[([^\]]*)\]\(img:(\d{1,12})")
SCHEMES = {"http", "https", "mailto", "tel"}
WORDS_PER_MINUTE = 200
TOC_LEVELS = (2, 3)
IMAGE_SIZES = "(min-width: 768px) 46rem, 100vw"
_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ـ": None, "\u200d": None})

_parser = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable("table")


@dataclass(frozen=True)
class Rendered:
    html: str
    toc: list
    words: int


def normalize_source(text: str | None) -> str:
    """ASCII digits, Persian letters, no tatweel; indentation is kept (Markdown needs it)."""
    text = normalize_digits(text or "").translate(_LETTERS).replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def render_body(source: str | None, images: dict | None = None) -> Rendered:
    """`images` maps ArticleImage pk to the object (needs .largest(), .srcset(), .width, .height, .alt)."""
    state = _State(images or {})
    tokens = state.process(_parser.parse(normalize_source(source)))
    return Rendered(_parser.renderer.render(tokens, _parser.options, {}), state.toc, state.words)


def _raw(html: str) -> Token:
    return Token("html_block", "", 0, content=html, block=True)


def _blank(token: Token) -> None:
    token.type, token.tag, token.content, token.attrs, token.children = "text", "", "", {}, None


def _unique_slug(text: str, used: set[str]) -> str:
    base = slugify(text, allow_unicode=True)[:60].strip("-") or "section"
    slug, n = base, 2
    while slug in used:
        slug, n = f"{base}-{n}", n + 1
    used.add(slug)
    return slug


def _image_paragraph(tokens: list[Token], i: int) -> bool:
    """A paragraph that holds nothing but images (one per line) becomes figures."""
    if tokens[i].type != "paragraph_open" or i + 2 >= len(tokens):
        return False
    inline, close = tokens[i + 1], tokens[i + 2]
    if inline.type != "inline" or close.type != "paragraph_close":
        return False
    kids = [c for c in (inline.children or []) if c.type not in ("softbreak", "hardbreak")]
    return bool(kids) and all(c.type == "image" for c in kids)


class _State:
    def __init__(self, images: dict):
        self.images = images
        self.toc: list[dict] = []
        self.words = 0
        self.ids: set[str] = set()
        self.heading_tag = "h2"
        self.own_host = urlsplit(settings.SITE_URL).netloc

    def process(self, tokens: list[Token]) -> list[Token]:
        out: list[Token] = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if _image_paragraph(tokens, i):
                out.extend(f for f in (self.figure(c) for c in tokens[i + 1].children if c.type == "image") if f)
                i += 3
                continue
            if token.type == "heading_open":
                inline = tokens[i + 1]
                self.inline(inline)
                self.heading(token, inline)
                out += [token, inline]
                i += 2
                continue
            if token.type == "heading_close":
                token.tag = self.heading_tag
            elif token.type == "inline":
                self.inline(token)
            elif token.type == "table_open":
                out.append(_raw('<div class="article-table">\n'))
            out.append(token)
            if token.type == "table_close":
                out.append(_raw("</div>\n"))
            i += 1
        return out

    def inline(self, token: Token) -> None:
        for child in token.children or []:
            if child.type == "text":
                self.words += len(child.content.split())
                child.content = to_fa_text(child.content)
            elif child.type == "code_inline":
                self.words += len(child.content.split())
            elif child.type == "link_open":
                self.link(child)
            elif child.type == "image":
                _blank(child)  # an image inside running text is dropped; only a paragraph of images becomes figures

    def heading(self, token: Token, inline: Token) -> None:
        level = min(max(int(token.tag[1]), 2), 4)  # h1 is the article title only
        self.heading_tag = token.tag = f"h{level}"
        text = "".join(c.content for c in inline.children or [] if c.type in ("text", "code_inline")).strip()
        anchor = _unique_slug(text, self.ids)
        token.attrSet("id", anchor)
        if level in TOC_LEVELS and text:
            self.toc.append({"level": level, "id": anchor, "text": text})

    def link(self, token: Token) -> None:
        href = str(token.attrGet("href") or "").strip()
        if href.startswith(("/", "#")) and not href.startswith("//"):
            return
        try:
            parts = urlsplit(href)
        except ValueError:
            token.attrs.pop("href", None)
            return
        scheme = parts.scheme.lower()
        if scheme not in SCHEMES:
            token.attrs.pop("href", None)  # an anchor without href is inert text
        elif scheme in ("http", "https") and parts.netloc != self.own_host:
            token.attrSet("rel", "noopener noreferrer")

    def figure(self, child: Token) -> Token | None:
        match = IMAGE_REF.match(str(child.attrGet("src") or "").strip())
        image = self.images.get(int(match.group(1))) if match else None
        if image is None:  # external or deleted image: nothing is rendered
            return None
        alt = to_fa_text((child.content or "").strip() or image.alt)
        caption = to_fa_text(str(child.attrGet("title") or "").strip())
        size = f' width="{image.width}" height="{image.height}"' if image.width and image.height else ""
        srcset = image.srcset()
        responsive = f' srcset="{escape(srcset, quote=True)}" sizes="{IMAGE_SIZES}"' if srcset else ""
        img = (
            f'<img src="{escape(image.largest(), quote=True)}"{responsive}{size} '
            f'alt="{escape(alt, quote=True)}" loading="lazy" decoding="async">'
        )
        text = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        return _raw(f"<figure>{img}{text}</figure>\n")
