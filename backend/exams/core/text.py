"""Turns the Markdown and HTML of a question into plain text that can be read aloud, and lists the
pictures it refers to.
"""

import html
import re

IMAGE = re.compile(r"!\[([^\]]{0,300})\]\(([^)\s\[]{1,2000})(?:\s+\"[^\"]{0,300}\")?\)")
LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
INLINE_CODE = re.compile(r"`([^`\n]*)`")
BREAKS = re.compile(r"<br\s*/?>|</p>|</div>|</li>|</tr>|</h\d>", re.I)
TAG = re.compile(r"<[^>]+>")
SEPARATOR_ROW = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|?)+\s*$")
HEADING = re.compile(r"^#{1,6}\s*", re.M)
EMPHASIS = re.compile(r"(\*\*|__)(.+?)\1|(?<![\w*])([*_])(.+?)\3(?![\w*])")
BULLET = re.compile(r"^\s*[-*+]\s+", re.M)
SPACES = re.compile(r"[ \t]+")
BLANK_LINES = re.compile(r"\n{3,}")


def table_rows(text):
    """Table rows of Markdown become one line of comma separated cells; the separator row goes."""
    lines = []
    for line in text.split("\n"):
        if line.strip().startswith("|") and line.strip().endswith("|"):
            if not SEPARATOR_ROW.match(line):
                lines.append(
                    ", ".join(cell.strip() for cell in line.strip().strip("|").split("|") if cell.strip()) + "."
                )
        else:
            lines.append(line)
    return "\n".join(lines)


def plain_text(markdown):
    """(text, pictures): `text` can be read aloud, `pictures` is [{alt, link}] in order of appearance,
    each marked as "(picture n)" in the text.
    """
    pictures = []

    def mark(match):
        pictures.append({"alt": match.group(1).strip(), "link": match.group(2)})
        return f" (picture {len(pictures)}) "

    text = IMAGE.sub(mark, markdown or "")
    text = FENCE.sub(lambda match: "\n" + match.group(1) + "\n", text)
    text = table_rows(text)
    text = INLINE_CODE.sub(lambda match: match.group(1), text)
    text = LINK.sub(lambda match: match.group(1), text)
    text = BREAKS.sub("\n", text)
    text = html.unescape(TAG.sub("", text))
    text = HEADING.sub("", text)
    text = BULLET.sub("", text)
    text = EMPHASIS.sub(lambda match: match.group(2) or match.group(4), text)
    text = "\n".join(SPACES.sub(" ", line).strip() for line in text.split("\n"))
    return BLANK_LINES.sub("\n\n", text).strip(), pictures
