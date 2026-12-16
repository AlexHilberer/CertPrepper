"""Last import stage: a question discarded as incomplete may only lack its case study or scenario; try the ones of the file and the exam."""

import logging
from types import SimpleNamespace

from config.system_config import setting
from exams.ai import llm
from exams.ai.prompt_text import prompt
from exams.ai.schema import STR, strict
from exams.core import boilerplate
from exams.imports.jobs import completeness
from exams.imports.matching.panel_text import panel_text, panel_words
from exams.store import panels as panel_store

logger = logging.getLogger(__name__)
SNIPPET = setting("imports", "rescue_panel_chars")
MAX_OFFERED = setting("imports", "rescue_max_panels")
SYSTEM = prompt("panel_rescue_system")
NOTE = "Placed with the {kind} “{title}” so that it can be answered."


def schema(count):
    return strict({"choice": {"type": "integer", "enum": list(range(-1, count))}, "reason": STR})


def pool(job, file_panels):
    """[(panel dict, file key or None, panel id of the exam or None)]: the file's panels, then the exam's."""
    entries = [(panel, key, None) for key, panel in file_panels.items() if isinstance(panel, dict)]
    if job.exam:
        entries += [
            ({"kind": p.kind, "title": p.title, "markdown": p.markdown, "html": p.html}, None, p.id)
            for p in panel_store.list_panels(job.exam)
        ]
    return entries


def nearest(candidate, entries):
    """The MAX_OFFERED entries whose text shares the most words with the question."""
    if len(entries) <= MAX_OFFERED:
        return entries
    asked = boilerplate.words(boilerplate.plain(completeness.describe(candidate.data)))
    score = lambda entry: len(asked & panel_words(entry[0]))
    return sorted(entries, key=score, reverse=True)[:MAX_OFFERED]


def listing(candidate, entries):
    shown = "\n\n".join(
        f"[{position}] {panel.get('title')}: {panel_text(panel)[:SNIPPET]}"
        for position, (panel, _, _) in enumerate(entries)
    )
    return f"Question:\n{completeness.describe(candidate.data)}\n\nCase studies and scenarios:\n{shown}"


def attach(candidate, panel, key, exam_panel_id):
    if exam_panel_id:
        candidate.data = {key_: value for key_, value in candidate.data.items() if key_ != "new_panel"}
        candidate.data["panel_id"] = exam_panel_id
    else:
        candidate.data = {**candidate.data, "new_panel": panel}
        candidate.panel_key = key


def works_with(candidate, panel):
    """True when the completeness check no longer flags the question with the panel shown beside it."""
    probe = SimpleNamespace(index=candidate.index, errors={}, data={**candidate.data, "new_panel": panel})
    return candidate.index not in completeness.check([probe])


def rescue(job, candidates, file_panels):
    """Give each flagged question without a panel the case study or scenario that fixes it, when one does."""
    flagged = [c for c in candidates if c.check and not c.errors and not c.panel_key and not c.data.get("panel_id")]
    everything = pool(job, file_panels) if flagged else []
    for candidate in flagged:
        entries = nearest(candidate, everything)
        if not entries:
            return
        try:
            answer, _ = llm.chat(
                SYSTEM,
                [llm.text_part(listing(candidate, entries))],
                schema(len(entries)),
                use="assistant",
                effort="medium",
                max_output=500,
            )
        except llm.LlmError as error:
            logger.warning("Placing question %s with a case study failed: %r", candidate.index, error)
            continue
        choice = answer.get("choice") if isinstance(answer, dict) else None
        if not isinstance(choice, int) or not 0 <= choice < len(entries):
            continue
        panel, key, exam_panel_id = entries[choice]
        if works_with(candidate, panel):
            attach(candidate, panel, key, exam_panel_id)
            candidate.check = ""
            candidate.issues.append(
                NOTE.format(kind=str(panel.get("kind")).replace("_", " "), title=panel.get("title"))
            )
