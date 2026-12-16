"""Sorts questions into the areas an uploader listed, by asking the model once per batch of questions."""

from config.system_config import setting
from exams.ai import llm
from exams.ai.prompt_text import prompt
from exams.ai.schema import INT, array_of, strict

BATCH = setting("pdf", "areas_batch")
SNIPPET = setting("pdf", "areas_snippet_chars")
SYSTEM = prompt("area_sort_system")


def schema(names):
    return strict({"areas": array_of(strict({"index": INT, "area": {"type": "string", "enum": names}}))})


def classify(names, texts):
    """([area name or None per text], Usage); raises llm.LlmError."""
    usage, chosen = llm.Usage(), []
    for start in range(0, len(texts), BATCH):
        group = texts[start : start + BATCH]
        answer, used = llm.chat_listing(
            SYSTEM,
            [text[:SNIPPET] for text in group],
            schema(names),
            header="Areas:\n" + "\n".join(f"- {name}" for name in names) + "\n\nQuestions:\n",
            use="assistant",
            effort="low",
            max_output=4000,
        )
        usage.add(used)
        found = {entry["index"]: entry["area"] for entry in answer["areas"]}
        chosen += [found[index] if found.get(index) in names else None for index in range(len(group))]
    return chosen, usage
