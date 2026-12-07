"""One turn of a spoken practice session: understands what the person said, checks it, and says what comes next."""

import json

from config.system_config import setting
from exams.ai import llm
from exams.ai.prompt_text import FOLDER
from exams.ai.schema import STR, strict
from exams.assistants.mcp_data import service

PROMPT = (FOLDER / "voice_prompt.md").read_text()
SCHEMA = strict(
    {
        "intent": {"type": "string", "enum": ["answer", "give_up", "repeat", "skip", "stop", "chat"]},
        "answer_json": STR,
        "reply": STR,
    }
)
COMMANDS = ("repeat", "skip", "stop")
ATTEMPTS = setting("voice", "model_attempts")
TIMEOUT = setting("voice", "model_timeout_seconds")
CONTEXT_CHARS = 700
EXPLANATION_CHARS = 500


def say_question(shown):
    """The question as one text to read aloud."""
    lines = []
    if shown.get("context"):
        lines.append(f"Background: {shown['context'][:CONTEXT_CHARS]}")
    lines.append(shown["prompt"])
    if shown["answer_kind"].startswith("multiple_choice"):
        lines += [f"{choice['letter']}. {choice['text']}" for choice in shown["choices"]]
    elif shown["answer_kind"] == "dropdown":
        lines += [
            f"Blank {number}{', ' + blank['label'] if blank['label'] else ''}: " + ", ".join(blank["options"])
            for number, blank in enumerate(shown["blanks"], 1)
        ]
    elif shown["answer_kind"] in ("drag_drop", "ordering"):
        lines.append("Items: " + ", ".join(shown["items"]))
        lines += [
            f"Target {number}{', ' + target['label'] if target['label'] else ''}"
            for number, target in enumerate(shown["targets"], 1)
        ]
    else:
        lines += [f"Statement {statement['number']}: {statement['text']}" for statement in shown["statements"]]
        lines.append("Answer each with " + " or ".join(shown["columns"]) + ".")
    if shown["pictures"]:
        lines.append("This question also has a picture that cannot be read aloud.")
    lines.append(shown["how_to_answer"])
    return "\n".join(lines)


def say_result(result, gave_up=False):
    """Whether the answer was right, what was right, and a short explanation."""
    if result["all_correct"]:
        spoken = "Correct."
    elif "correct_choices" in result:
        spoken = (
            f"{'No problem.' if gave_up else 'Not quite.'} The correct answer is "
            + "; ".join(f"{item['letter']}, {item['text']}" for item in result["correct_choices"])
            + "."
        )
    else:
        spoken = f"{'No problem.' if gave_up else 'Not quite.'} " + " ".join(
            f"For {part['part']}, the answer is {part['expected']}." for part in result["parts"] if not part["ok"]
        )
    if result.get("explanation") and not result["all_correct"]:
        spoken += " " + result["explanation"][:EXPLANATION_CHARS]
    return spoken


def understand(shown, utterance, history=()):
    asked = {
        key: shown[key]
        for key in (
            "prompt",
            "answer_kind",
            "how_to_answer",
            "choices",
            "blanks",
            "items",
            "targets",
            "statements",
            "columns",
        )
        if key in shown
    }
    parts = [
        llm.text_part(
            json.dumps(
                {"open_question": asked, "conversation": list(history), "person_said": utterance}, ensure_ascii=False
            )
        )
    ]
    answer, _ = llm.chat(
        PROMPT,
        parts,
        SCHEMA,
        use="assistant",
        effort="low",
        max_output=600,
        attempts=ATTEMPTS,
        timeout=TIMEOUT,
    )
    return answer


def begin(user, exam, spoken_before="", avoid=None):
    nxt = service.next_question(user, exam, avoid=avoid)
    if nxt["finished"]:
        return {"say": f"{spoken_before} {nxt['message']}".strip(), "token": None, "finished": True}
    return {"say": f"{spoken_before}\n{say_question(nxt)}".strip(), "token": nxt["question_token"], "finished": False}


def turn(user, exam, token, utterance="", command="", history=()):
    """{say, token, finished}: without a token it starts with a question; with one it reacts to what was said."""
    if not token:
        return begin(user, exam)
    shown = service.repeat_question(user, token)
    again = {"say": say_question(shown), "token": token, "finished": False}
    heard = {"intent": command} if command in COMMANDS else understand(shown, utterance, history)
    if heard["intent"] == "repeat":
        return again
    if heard["intent"] == "skip":
        return begin(user, exam, "Skipping.", shown["number"])
    if heard["intent"] == "stop":
        return {"say": "Okay, stopping here.", "token": None, "finished": True}
    if heard["intent"] == "give_up":
        return begin(user, exam, say_result(service.check_answer(user, token, None), gave_up=True))
    if heard["intent"] == "answer" and heard["answer_json"].strip():
        try:
            answer = json.loads(heard["answer_json"])
        except ValueError:
            answer = heard["answer_json"]
        return begin(user, exam, say_result(service.check_answer(user, token, answer)))
    return {**again, "say": heard["reply"] or "I did not catch an answer. Say it again, or say repeat, skip or stop."}
