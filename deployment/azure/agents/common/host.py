import asyncio
import os
import sys
import time
from collections.abc import Awaitable, Callable

from agent_framework import Executor, Workflow, WorkflowBuilder, WorkflowContext, handler
from agent_framework_foundry_hosting import (
    CheckpointStoreProvider,
    HostedResponseRequest,
    ResponsesHostServer,
    WorkflowTurn,
)
from azure.ai.agentserver.core.tasks import set_resilient_tasks_enabled
from azure.ai.agentserver.responses import ResponsesServerOptions
from pydantic import BaseModel


def django_boot() -> None:
    import django

    sys.path.insert(0, os.environ.get("BACKEND_PATH", "/app/backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()


def serve(
    name: str, request_model: type[BaseModel], executor_id: str, work: Callable[[BaseModel], Awaitable[str]]
) -> None:
    """Hosts a one-step workflow; `work` handles the request and returns the response text."""

    class Step(Executor):
        def __init__(self) -> None:
            super().__init__(id=executor_id)

        @handler
        async def run(self, request: request_model, ctx: WorkflowContext[None, str]) -> None:
            await ctx.yield_output(await work(request))

    def build_workflow(request: HostedResponseRequest) -> Workflow:
        step = Step()
        return WorkflowBuilder(name=name, start_executor=step, output_from=[step]).build()

    async def parse_response(request: HostedResponseRequest) -> WorkflowTurn[request_model]:
        return WorkflowTurn(input=request_model.model_validate_json(await request.get_input_text() or ""))

    set_resilient_tasks_enabled(True)
    ResponsesHostServer(
        workflow=build_workflow,
        parse_response=parse_response,
        checkpoint_store_provider=CheckpointStoreProvider(
            allowed_checkpoint_types=[f"{request_model.__module__}:{request_model.__qualname__}"]
        ),
        options=ResponsesServerOptions(resilient_background=True),
    ).run()


def serve_queue(
    queue_name: str,
    request_model: type[BaseModel],
    work: Callable[[BaseModel], Awaitable[str]],
    once: bool = False,
    visibility_seconds: int = 7200,
    poll_seconds: int = 10,
) -> None:
    """Handles the messages of a storage queue with `work`, the stand-in for hosting when there is no Foundry;
    `once` stops after one message or an empty queue (a queue-triggered job), otherwise it waits for more.
    """
    from exams.store.clients import queue

    client = queue(queue_name)
    while True:
        messages = list(client.receive_messages(max_messages=1, visibility_timeout=visibility_seconds))
        for message in messages:
            try:
                if message.dequeue_count > 1:
                    print(f"Dropped a message that was handed out before and not finished: {message.content[:200]!r}")
                else:
                    print(asyncio.run(work(request_model.model_validate_json(message.content))))
            except Exception as error:  # noqa: BLE001 - a bad message must not stop the worker
                print(f"Message failed: {error}", file=sys.stderr)
            finally:
                client.delete_message(message)
        if once:
            return
        if not messages:
            time.sleep(poll_seconds)
