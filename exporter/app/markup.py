import re

import nh3
from markdown_it import MarkdownIt
from markupsafe import Markup
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

MARKDOWN_IMAGE = re.compile(r"!\[([^\]]*)\]\(\s*([^)\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)")
HTML_IMAGE = re.compile(r"<img\b[^>]*>", re.I)
HTML_SRC = re.compile(r"""\bsrc\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)
MISSING_IMAGE_MARKDOWN = "*[image not available]*"
MISSING_IMAGE_HTML = "<em>[image not available]</em>"
BARE_IMAGE = re.compile(r"<img(?![^>]*\bsrc=)[^>]*>", re.I)
TAGS = {
    "a", "b", "blockquote", "br", "caption", "code", "del", "div", "em", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
    "i", "img", "li", "ol", "p", "pre", "s", "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th",
    "thead", "tr", "u", "ul",
}  # fmt: skip
ATTRIBUTES = {
    "a": {"href"},
    "img": {"src", "alt"},
    "td": {"colspan", "rowspan", "align"},
    "th": {"colspan", "rowspan", "align"},
    "span": {"class"},
    "pre": {"class"},
    "code": {"class"},
    "div": {"class"},
}
# Only the short classes Pygments writes (or its wrapper) survive, so content cannot pick the booklet's own styles.
SAFE_CLASS = re.compile(r"^(highlight|[a-z]{1,3}\d?)$")
FORMATTER = HtmlFormatter(nowrap=True)
# Only token colours are kept: backgrounds and borders of the style would show as patches in the code box.
PYGMENTS_CSS = HtmlFormatter(style="friendly").get_style_defs(".highlight") + (
    "\n.highlight, .highlight span { background: none !important; border: 0 !important; }"
)


def highlight(code, language, _attributes):
    """Colour a fenced code block with a language; without one, plain text."""
    try:
        lexer = get_lexer_by_name(language.split()[0]) if language.strip() else None
    except ClassNotFound:
        lexer = None
    if lexer is None:
        return ""
    return f'<pre><code class="highlight">{pygments_highlight(code, lexer, FORMATTER)}</code></pre>'


PARSER = MarkdownIt("commonmark", {"html": True, "highlight": highlight}).enable(["table", "strikethrough"])


def localize_images(text, images, source_format):
    """Point image links at downloaded files; drop images we could not fetch."""
    if source_format == "markdown":

        def replace(match):
            local = images.get(match.group(2))
            return f"![{match.group(1)}]({local})" if local else MISSING_IMAGE_MARKDOWN

        return MARKDOWN_IMAGE.sub(replace, text)

    def replace_html(match):
        src = HTML_SRC.search(match.group(0))
        local = images.get(next(group for group in src.groups() if group is not None)) if src else None
        return f'<img src="{local}">' if local else MISSING_IMAGE_HTML

    return HTML_IMAGE.sub(replace_html, text)


def clean(html, allowed_images):
    """Keep only harmless tags, our own image files and Pygments classes: question text can never inject markup."""

    def keep(tag, name, value):
        if name == "src":
            return value if value in allowed_images else None
        if name == "class":
            kept = [part for part in value.split() if SAFE_CLASS.match(part)]
            return " ".join(kept) or None
        return value

    cleaned = nh3.clean(
        html,
        tags=TAGS,
        attributes=ATTRIBUTES,
        attribute_filter=keep,
        url_schemes={"http", "https", "mailto"},
        link_rel=None,
        clean_content_tags={"script", "style"},
    )
    return BARE_IMAGE.sub(MISSING_IMAGE_HTML, cleaned).strip()


def to_html(fragments, source_format, images=None):
    """Convert {key: text} from markdown or html to {key: safe html}."""
    images = images or {}
    allowed = set(images.values())
    converted = {}
    for key, text in fragments.items():
        text = localize_images(text or "", images, source_format)
        html = PARSER.render(text) if source_format == "markdown" else text
        converted[key] = Markup(clean(html, allowed))
    return converted
