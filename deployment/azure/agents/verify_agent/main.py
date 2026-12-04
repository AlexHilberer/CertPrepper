import asyncio
import logging
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Literal

from agent_framework import Agent, Content, MCPStreamableHTTPTool, Message
from agent_framework.openai import OpenAIChatClient, OpenAIChatCompletionClient
from azure.identity import DefaultAzureCredential
from common.host import django_boot, serve, serve_queue
from opentelemetry import trace
from pydantic import BaseModel

django_boot()

from django.conf import settings  # noqa: E402

from exams.ai import budget  # noqa: E402
from exams.questions import verification  # noqa: E402
from exams.store import catalog, questions  # noqa: E402

WORKFLOW_NAME = "verify-v1"
LEARN_URL = os.environ.get("LEARN_MCP_URL", "https://learn.microsoft.com/api/mcp")
PARALLEL = int(os.environ.get("VERIFY_PARALLEL", "3"))
INSTRUCTIONS = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8")
log = logging.getLogger("verify-agent")


class Source(BaseModel):
    url: str
    title: str = ""
    quote: str = ""


class Verdict(BaseModel):
    verdict: Literal["ok", "outdated", "answer_differs", "ambiguous", "inconclusive"]
    proposed_answer: str = ""
    corrected_stem: str = ""
    corrected_explanation: str = ""
    corrected_answers: list[str] = []
    explanation: str = ""
    sources: list[Source] = []
    confidence: float = 0.0


class VerifyRequest(BaseModel):
    """One verify-requests queue message: an exam and the question numbers to check."""

    exam: str
    numbers: list[int]


BUDGET_EXPLANATION = budget.CHECK_NOTE


def is_budget_block(error):
    response = getattr(error, "response", None)
    text = f"{error} {getattr(response, 'headers', '')} {getattr(response, 'text', '')}"
    return budget.MARKER in text or budget.CAUSE in text


async def check_one(agent, exam, number, run_id, model):
    question = await asyncio.to_thread(questions.get_question, exam.slug, number)
    if question is None:
        return "missing"
    started = time.monotonic()
    blocked = False
    with trace.get_tracer("certprepper.verify").start_as_current_span("certprepper.verify.question") as span:
        span.set_attribute("certprepper.exam", exam.slug)
        span.set_attribute("certprepper.number", number)
        try:
            shots = await asyncio.to_thread(verification.pictures, question)
            contents = [Content.from_text(verification.request_text(exam, question))]
            contents += [Content.from_data(data, media) for data, media in shots]
            result = await agent.run([Message("user", contents)], options={"response_format": Verdict})
            raw = (
                result.value.model_dump()
                if result.value is not None
                else {"verdict": "failed", "explanation": "No structured answer."}
            )
        except Exception as error:  # noqa: BLE001 - one failing question must not stop the exam
            log.exception("Check of %s.%s failed", exam.slug, number)
            blocked = is_budget_block(error)
            explanation = BUDGET_EXPLANATION if blocked else f"The check failed: {error}"[:500]
            raw = {"verdict": "failed", "explanation": explanation}
        span.set_attribute("certprepper.verdict", raw.get("verdict", ""))
    seconds = time.monotonic() - started
    try:
        saved = await asyncio.to_thread(verification.save_result, question, raw, run_id, model, seconds)
    except questions.QuestionChanged:  # someone edited it while the model worked: judge the new text, do not change it
        question = await asyncio.to_thread(questions.get_question, exam.slug, number)
        if question is None:
            return "missing"
        try:
            saved = await asyncio.to_thread(verification.save_result, question, raw, run_id, model, seconds, False)
        except questions.QuestionChanged:  # edited again: skip, it is queued again later
            return "changed"
    return "budget" if blocked else saved.verdict


def model_client(model):
    """The hosted Foundry model, or with MODEL_PROVIDER=openai any OpenAI-compatible server (chat completions)."""
    if settings.MODEL_PROVIDER == "openai":
        return OpenAIChatCompletionClient(
            model=model, base_url=settings.FOUNDRY_ENDPOINT, api_key=settings.FOUNDRY_API_KEY or "none"
        )
    return OpenAIChatClient(model=model, azure_endpoint=settings.FOUNDRY_ENDPOINT, credential=DefaultAzureCredential())


async def check_exam(request):
    exam = await asyncio.to_thread(catalog.get_exam, request.exam)
    if exam is None:
        return {"missing exam": 1}
    model = settings.FOUNDRY_PDF_DEPLOYMENT
    client = model_client(model)
    learn = MCPStreamableHTTPTool(
        name="learn",
        url=LEARN_URL,
        allowed_tools=["microsoft_docs_search", "microsoft_docs_fetch"],
        approval_mode="never_require",
        request_timeout=90,
        load_prompts=False,
    )
    run_id = uuid.uuid4().hex[:12]
    counts = {}
    gate = asyncio.Semaphore(PARALLEL)
    async with learn:
        agent = Agent(client=client, name="exam-verifier", instructions=INSTRUCTIONS, tools=[learn])

        stopped = False

        async def one(number):
            nonlocal stopped
            async with gate:
                if stopped:  # the cost control is used up: leave the rest pending
                    counts["pending"] = counts.get("pending", 0) + 1
                    return
                verdict = await check_one(agent, exam, number, run_id, model)
                counts[verdict] = counts.get(verdict, 0) + 1
                stopped = stopped or verdict == "budget"

        await asyncio.gather(*(one(number) for number in request.numbers))
    return counts


async def run_verify(request: VerifyRequest) -> str:
    counts = await check_exam(request)
    return f"verify {request.exam} {counts}"


if __name__ == "__main__":
    if "--queue" in sys.argv:  # without Foundry the verify-requests queue is read by a job instead of a hosted agent
        serve_queue("verify-requests", VerifyRequest, run_verify, once="--once" in sys.argv)
    else:
        serve(WORKFLOW_NAME, VerifyRequest, "run-verify", run_verify)
