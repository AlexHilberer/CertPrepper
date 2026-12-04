# agents/common

`deployment/azure/agents/common` holds the code both hosted agents share: the Django start-up and the Responses hosting scaffold.

## Purpose

`host.py` contains what `import_agent` and `verify_agent` would otherwise repeat, so an agent's `main.py` has only its request model and its work function.

## Where it fits

`agents/import_agent/main.py` and `agents/verify_agent/main.py` import it as `common.host`. `deployment/azure/agent.Dockerfile` copies this folder next to `main.py` as `/app/common/`.

```mermaid
flowchart LR
  req["Responses request"] --> host["ResponsesHostServer"]
  host --> parse["parse_response: request model"]
  parse --> step["one-step workflow: executor run"]
  step --> work["work(request) of the agent"]
  work --> out["response text"]
```

## Files

| File | What it does |
| --------- | -------------------------------------------------------------------------------------------------------------------------- |
| `host.py` | `django_boot()`, `serve(name, request_model, executor_id, work)` and `serve_queue(queue_name, request_model, work, once)`. |

## How it works

- `django_boot()` puts the backend on `sys.path` (`BACKEND_PATH`, default `/app/backend`), sets `DJANGO_SETTINGS_MODULE` to `config.settings` and calls `django.setup()`.
- `serve_queue` is the stand-in for hosting without Foundry: it reads messages of a storage queue, runs `work` and deletes each message (a message handed out before is dropped); with `once` it stops after one message or an empty queue, so a queue-triggered job can run it.
- `serve` hosts a one-step workflow with `ResponsesHostServer` in resilient background mode on port 8088. `work(request)` is an async function that returns the response text.
- The request body is parsed from the input text with `request_model.model_validate_json`.
- The checkpoint store allows one type, `<module>:<qualname>` of the request model. Each agent runs as a script, so the module is `__main__`; the request models therefore stay in each agent's `main.py`.
- The executor method is named `run` and annotated with the request model, which the framework reads to route messages.

## Tests

`deployment/azure/agents/tests/test_host.py` runs `serve` and `django_boot` against fake hosting modules and checks the constructor arguments: workflow name, executor id, checkpoint type string and resilient options. It needs neither Django nor the Agent Framework:

```bash
python3 -m unittest discover -s deployment/azure/agents/tests
```
