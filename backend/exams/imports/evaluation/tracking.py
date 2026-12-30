"""Logs an evaluation run to an MLflow server over its REST API: only parameters and numbers, never question text."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

EXPERIMENT = "certprepper-import-evaluation"


def call(uri, path, body, get=False):
    url = f"{uri.rstrip('/')}/api/2.0/mlflow/{path}"
    if get:
        request = urllib.request.Request(f"{url}?{urllib.parse.urlencode(body)}")
    else:
        request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read() or b"{}")


def experiment_id(uri):
    try:
        return call(uri, "experiments/get-by-name", {"experiment_name": EXPERIMENT}, get=True)["experiment"]["experiment_id"]
    except urllib.error.HTTPError:
        return call(uri, "experiments/create", {"name": EXPERIMENT})["experiment_id"]


def flat(metrics):
    """{"recall": 1.0, "vs": {"x": 1}} as {"recall": 1.0, "vs.x": 1.0}; non-numbers are dropped."""
    found = {}
    for key, value in metrics.items():
        if isinstance(value, dict):
            found.update({f"{key}.{name}": number for name, number in flat(value).items()})
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            found[key] = float(value)
    return found


def log_run(uri, name, params, metrics, tags=None):
    """The id of a new finished run holding the params, metrics and tags."""
    experiment = experiment_id(uri)
    now = int(time.time() * 1000)
    created = call(uri, "runs/create", {"experiment_id": experiment, "run_name": name, "start_time": now})
    run = created["run"]["info"]["run_id"]
    call(
        uri,
        "runs/log-batch",
        {
            "run_id": run,
            "params": [{"key": key, "value": str(value)} for key, value in params.items()],
            "metrics": [{"key": key, "value": value, "timestamp": now, "step": 0} for key, value in flat(metrics).items()],
            "tags": [{"key": key, "value": str(value)} for key, value in (tags or {}).items()],
        },
    )
    call(uri, "runs/update", {"run_id": run, "status": "FINISHED", "end_time": int(time.time() * 1000)})
    return run
