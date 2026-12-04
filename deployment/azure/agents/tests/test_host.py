import asyncio
import os
import sys
import types
import unittest
from unittest import mock

AGENTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Subscriptable:
    def __class_getitem__(cls, item):
        return cls


class Recorder:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeServer(Recorder):
    instances = []

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        FakeServer.instances.append(self)

    def run(self):
        self.ran = True


class FakeRequest(Recorder):
    async def get_input_text(self):
        return '{"n": 3}'


class FakeTurn(Recorder):
    def __init__(self, input):
        super().__init__(input=input)

    def __class_getitem__(cls, item):
        return cls


class Message:
    def __init__(self, n=0):
        self.n = n

    @classmethod
    def model_validate_json(cls, text):
        return cls(int(text.split(":")[1].strip(" }")))

    @classmethod
    def model_dump(cls):
        return {}


class FakeExecutor:
    def __init__(self, id):
        self.id = id


class FakeBuilder(Recorder):
    def build(self):
        return self


def fake_modules():
    def module(name, **attrs):
        mod = types.ModuleType(name)
        vars(mod).update(attrs)
        return mod

    settings_calls = []
    return {
        "django": module("django", setup=lambda: settings_calls.append("setup")),
        "agent_framework": module(
            "agent_framework",
            Executor=FakeExecutor,
            Workflow=object,
            WorkflowBuilder=FakeBuilder,
            WorkflowContext=Subscriptable,
            handler=lambda fn: fn,
        ),
        "agent_framework_foundry_hosting": module(
            "agent_framework_foundry_hosting",
            CheckpointStoreProvider=Recorder,
            HostedResponseRequest=FakeRequest,
            ResponsesHostServer=FakeServer,
            WorkflowTurn=FakeTurn,
        ),
        "azure": module("azure"),
        "azure.ai": module("azure.ai"),
        "azure.ai.agentserver": module("azure.ai.agentserver"),
        "azure.ai.agentserver.core": module("azure.ai.agentserver.core"),
        "azure.ai.agentserver.core.tasks": module(
            "azure.ai.agentserver.core.tasks", set_resilient_tasks_enabled=lambda on: settings_calls.append(on)
        ),
        "azure.ai.agentserver.responses": module("azure.ai.agentserver.responses", ResponsesServerOptions=Recorder),
        "pydantic": module("pydantic", BaseModel=object),
        "_calls": settings_calls,
    }


class ServeTests(unittest.TestCase):
    def setUp(self):
        FakeServer.instances.clear()
        modules = fake_modules()
        self.calls = modules.pop("_calls")
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("common.host", None)
        sys.path.insert(0, AGENTS)
        self.addCleanup(sys.path.remove, AGENTS)
        self.addCleanup(sys.modules.pop, "common.host", None)
        self.addCleanup(sys.modules.pop, "common", None)

    def test_serve_passes_the_workflow_and_checkpoint_type(self):
        from common.host import serve

        async def work(request):
            return f"done {request.n}"

        serve("demo-v1", Message, "run-demo", work)

        (server,) = FakeServer.instances
        self.assertTrue(server.ran)
        self.assertIn(True, self.calls)
        kwargs = server.kwargs
        self.assertEqual(
            kwargs["checkpoint_store_provider"].kwargs["allowed_checkpoint_types"], [f"{Message.__module__}:Message"]
        )
        self.assertTrue(kwargs["options"].kwargs["resilient_background"])
        workflow = kwargs["workflow"](FakeRequest())
        self.assertEqual(workflow.kwargs["name"], "demo-v1")
        self.assertEqual(workflow.kwargs["start_executor"].id, "run-demo")
        turn = asyncio.run(kwargs["parse_response"](FakeRequest()))
        self.assertEqual(turn.kwargs["input"].n, 3)

    def test_executor_yields_the_work_result(self):
        from common.host import serve

        async def work(request):
            return f"done {request.n}"

        serve("demo-v1", Message, "run-demo", work)
        step = FakeServer.instances[0].kwargs["workflow"](FakeRequest()).kwargs["start_executor"]
        outputs = []

        class Ctx:
            async def yield_output(self, text):
                outputs.append(text)

        asyncio.run(step.run(Message(7), Ctx()))
        self.assertEqual(outputs, ["done 7"])

    def test_django_boot_sets_path_and_settings(self):
        from common.host import django_boot

        with (
            mock.patch.dict(os.environ, {"BACKEND_PATH": "/tmp/backend-x"}),
            mock.patch.object(sys, "path", list(sys.path)),
        ):
            django_boot()
            self.assertEqual(sys.path[0], "/tmp/backend-x")
            self.assertEqual(os.environ["DJANGO_SETTINGS_MODULE"], "config.settings")
        self.assertIn("setup", self.calls)

    def test_serve_queue_handles_one_message_and_deletes_it(self):
        from common.host import serve_queue

        done = []

        async def work(request):
            done.append(request.n)
            return "ok"

        message = types.SimpleNamespace(content='{"n": 5}', dequeue_count=1)
        client = mock.MagicMock()
        client.receive_messages.return_value = [message]
        clients = types.ModuleType("exams.store.clients")
        clients.queue = lambda name: client
        with mock.patch.dict(
            sys.modules,
            {
                "exams": types.ModuleType("exams"),
                "exams.store": types.ModuleType("exams.store"),
                "exams.store.clients": clients,
            },
        ):
            serve_queue("verify-requests", Message, work, once=True)
        self.assertEqual(done, [5])
        client.delete_message.assert_called_once_with(message)

    def test_serve_queue_drops_a_message_handed_out_before(self):
        from common.host import serve_queue

        async def work(request):
            raise AssertionError("must not run")

        message = types.SimpleNamespace(content='{"n": 5}', dequeue_count=2)
        client = mock.MagicMock()
        client.receive_messages.return_value = [message]
        clients = types.ModuleType("exams.store.clients")
        clients.queue = lambda name: client
        with mock.patch.dict(
            sys.modules,
            {
                "exams": types.ModuleType("exams"),
                "exams.store": types.ModuleType("exams.store"),
                "exams.store.clients": clients,
            },
        ):
            serve_queue("verify-requests", Message, work, once=True)
        client.delete_message.assert_called_once_with(message)


if __name__ == "__main__":
    unittest.main()
