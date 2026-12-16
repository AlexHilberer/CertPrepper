"""Completeness gate: the assistant model flags questions with a severe defect; the import discards them with the reason."""

import json
import logging
import re

from config.system_config import setting
from exams.ai import llm
from exams.ai.prompt_text import prompt
from exams.ai.schema import BOOL, INT, STR, array_of, strict
from exams.imports.matching.panel_text import panel_text

logger = logging.getLogger(__name__)
BATCH = setting("imports", "completeness_batch")
SNIPPET = setting("imports", "completeness_snippet_chars")
SYSTEM = prompt("completeness_system")
NOTE = "Missing information: {reason}"
PICTURE = re.compile(r"!\[([^\]]{0,300})\]\([^)\s\[]{1,2000}\)")


def schema():
    return strict({"checks": array_of(strict({"index": INT, "complete": BOOL, "reason": STR}))})


def mark_pictures(text):
    """A picture link becomes `[PICTURE: alt]`: the checker cannot see the picture, but must know it exists."""
    return PICTURE.sub(lambda found: f"[PICTURE: {found.group(1)}]" if found.group(1) else "[PICTURE]", text)


def describe(data):
    """The text of a question as the checker sees it: stem, payload (choices with their correct marks,
    blanks, statements) and answer text, with every picture marked as present.
    """
    panel = data.get("new_panel") or {}
    parts = [
        mark_pictures(str(data.get("stem") or ""))[:SNIPPET],
        json.dumps(data.get("payload") or {}, ensure_ascii=False),
    ]
    if panel_text(panel):
        parts.append(f"Case study or scenario shown with the question: {panel_text(panel)[:800]}")
    if data.get("answer_text"):
        parts.append(f"Answer text: {data['answer_text']}")
    return mark_pictures("\n".join(parts))


def check(candidates):
    """{candidate index: reason} of the valid candidates the model finds incomplete; a model failure
    flags nothing.
    """
    valid = [candidate for candidate in candidates if not candidate.errors]
    flagged = {}
    for start in range(0, len(valid), BATCH):
        group = valid[start : start + BATCH]
        try:
            answer, _ = llm.chat_listing(
                SYSTEM,
                [describe(candidate.data) for candidate in group],
                schema(),
                use="assistant",
                effort="medium",
                max_output=4000,
            )
        except llm.LlmError as error:
            logger.warning("Completeness check failed: %r", error)
            continue
        for entry in answer.get("checks", []) if isinstance(answer, dict) else []:
            position = entry.get("index")
            if entry.get("complete") is False and isinstance(position, int) and 0 <= position < len(group):
                flagged[group[position].index] = str(entry.get("reason") or "").strip() or "Information is missing."
    return flagged
