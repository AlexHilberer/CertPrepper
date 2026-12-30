"""One model's pass over the windows of a PDF and over its questions, with time, tokens and failures."""

import time
from concurrent.futures import ThreadPoolExecutor

from django.test import override_settings

from exams.ai import llm
from exams.imports.pdf import build, extract, prepare, stitch

WORKERS = 4


def timed(model, work):
    """(value or None, error text or "", Usage, seconds) of `work()` with the PDF model set to `model`."""
    started = time.monotonic()
    with override_settings(FOUNDRY_PDF_DEPLOYMENT=model):
        try:
            value, usage = work()
            error = ""
        except llm.LlmError as failure:
            value, usage, error = None, llm.Usage(), str(failure)
    return value, error, usage, time.monotonic() - started


def read_windows(pages, model, size, overlap, limit=None):
    """{"windows": [{first, last, items, error, prompt, completion, seconds}]} for the planned windows."""
    planned = prepare.plan_windows(pages.count, size, overlap)[:limit]

    def one(window):
        parts = extract.window_parts(None, *window, fetch=pages.fetch)
        answer, error, usage, seconds = timed(model, lambda: extract.ask_window(parts))
        return {
            "first": window[0],
            "last": window[1],
            "items": answer["items"] if answer else [],
            "error": error,
            "prompt": usage.prompt,
            "completion": usage.completion,
            "seconds": round(seconds, 1),
        }

    with ThreadPoolExecutor(WORKERS) as pool:
        return {"model": model, "windows": list(pool.map(one, planned))}


def stitched(read):
    """(questions, panels, loose items) of a read, joined the way an import joins them."""
    return stitch.stitch([window["items"] for window in read["windows"]])


def convert(questions, model):
    """[{number, built, error, prompt, completion, seconds}] of the converter for each stitched question."""

    def one(question):
        flat = {**question, "figures": []}
        built, error, usage, seconds = timed(model, lambda: build.build_question("evaluation", flat))
        return {
            "number": question["number"],
            "built": built,
            "error": error,
            "prompt": usage.prompt,
            "completion": usage.completion,
            "seconds": round(seconds, 1),
        }

    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(one, questions))


def totals(read):
    """Tokens, seconds and failed windows of a read."""
    windows = read["windows"]
    return {
        "windows": len(windows),
        "failed_windows": sum(bool(window["error"]) for window in windows),
        "cut_off": sum("cut off" in window["error"] for window in windows),
        "prompt": sum(window["prompt"] for window in windows),
        "completion": sum(window["completion"] for window in windows),
        "seconds": round(sum(window["seconds"] for window in windows), 1),
    }


def summary(read):
    found = totals(read)
    return f"{found['windows']} windows, {found['failed_windows']} failed, {found['prompt']}+{found['completion']} tokens"
