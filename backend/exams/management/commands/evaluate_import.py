"""The import evaluation: `read` runs a model over the page ranges of a config, `score` compares the stored reads
with the gold labels, `steps` runs the converter and the picture step on the frozen first read of the reference model; the config, the PDFs and the gold live outside the repository.
"""

import json
import tempfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from exams.imports.evaluation import gold, pages, report, runs, score, steps, tracking


def load_ranges(config, splits):
    """{alias: {path, first, last, split, gold}} of the config's ranges in the given splits."""
    ranges = json.loads(Path(config).read_text())
    return {alias: {**spec, "path": spec["file"]} for alias, spec in ranges.items() if spec["split"] in splits}


def load_gold(root, alias):
    """(merged gold, single numbers, agreement) from the labellers' files `<alias>.L1.json` and `.L2.json`, or
    the exact gold of a synthetic range (`<alias>.gold.json`)."""
    exact = root / "pdfs" / f"{alias}.gold.json"
    if exact.exists():
        questions = json.loads(exact.read_text())["questions"]
        both = {q["number"]: {**q, "disputed": [], "edge": False} for q in questions}
        return both, [], {}
    labels = [root / "gold" / f"{alias}.{name}.json" for name in ("L1", "L2")]
    found = [json.loads(path.read_text()) for path in labels if path.exists()]
    if len(found) == 1:
        both = {q["number"]: {**q, "disputed": []} for q in found[0]["questions"]}
        return both, [], {}
    both, single = gold.merge(*found)
    return both, single, gold.agreement(both)


class Command(BaseCommand):
    help = "Evaluate the PDF import: `read` (calls the model) or `score` (no model calls)."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["read", "score", "steps"])
        parser.add_argument("--config", required=True, help="config.json: {alias: {file, first, last, split}}")
        parser.add_argument("--models", nargs="+", required=True)
        parser.add_argument("--splits", nargs="+", default=["dev"])
        parser.add_argument("--only", nargs="*", help="aliases to run (default: all of the splits)")
        parser.add_argument("--repeat", type=int, default=1)
        parser.add_argument("--window", type=int, default=7)
        parser.add_argument("--overlap", type=int, default=2)
        parser.add_argument("--windows", type=int, help="read only this many windows of each range")
        parser.add_argument("--mlflow", help="tracking server address; `score` logs one run per model (numbers only)")
        parser.add_argument("--runs", default="runs", help="folder of the stored reads, next to the config")

    def handle(self, *args, **options):
        root = Path(options["config"]).parent
        ranges = load_ranges(options["config"], options["splits"])
        if options["only"]:
            ranges = {alias: spec for alias, spec in ranges.items() if alias in options["only"]}
        if not ranges:
            raise CommandError("No range matches.")
        folder = root / options["runs"]
        {"read": read, "score": rescore, "steps": run_steps}[options["action"]](self, options, ranges, root, folder)


def stored(folder, model, alias, repeat):
    return folder / model / f"{alias}.{repeat}.json"


def read(command, options, ranges, root, folder):
    for model in options["models"]:
        for alias, spec in ranges.items():
            with tempfile.TemporaryDirectory() as directory:
                rendered = pages.render(spec["path"], directory, spec.get("first", 1), spec.get("last"))
            for repeat in range(1, options["repeat"] + 1):
                path = stored(folder, model, alias, repeat)
                if path.exists():
                    continue
                result = runs.read_windows(rendered, model, options["window"], options["overlap"], options["windows"])
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(result))
                command.stdout.write(f"{model} {alias} #{repeat}: {runs.summary(result)}")


def rescore(command, options, ranges, root, folder):
    """Per model: the pooled scores of each repeat, the flip rate, and the first model's difference to the others."""
    pooled, per_range = {}, {}
    for model in options["models"]:
        rounds, kept = [], []
        for repeat in range(1, options["repeat"] + 1):
            rows, questions = [], []
            for alias in ranges:
                path = stored(folder, model, alias, repeat)
                if not path.exists():
                    continue
                both, single, _ = load_gold(root, alias)
                result = json.loads(path.read_text())
                found = runs.stitched(result)[0]
                questions += found
                row = {**score.score_read(both, single, found), **runs.totals(result)}
                rows.append(row)
                per_range[f"{model}/{alias}/{repeat}"] = row
            if rows:
                rounds.append(report.pooled(rows))
                kept.append(questions)
        pooled[model] = {"repeats": rounds, "flip_rate": report.flips(kept)}
    if options["mlflow"]:
        for model, found in pooled.items():
            metrics = {key: report.mean_of(found["repeats"], key) for key in ("recall", "precision", *report.RATES, "prompt", "completion", "seconds")}
            tracking.log_run(
                options["mlflow"],
                f"{model}-{'+'.join(options['splits'])}",
                {"model": model, "splits": ",".join(options["splits"]), "repeats": options["repeat"], "window": options["window"], "overlap": options["overlap"], "ranges": len(ranges)},
                {**{k: v for k, v in metrics.items() if v is not None}, "flip_rate": found["flip_rate"] or 0.0},
            )
    reference = options["models"][0]
    mean = lambda model, key: report.mean_of(pooled[model]["repeats"], key)
    comparison = {
        model: report.compare({k: mean(model, k) for k in ("recall", "precision", *report.RATES)}, {k: mean(reference, k) for k in ("recall", "precision", *report.RATES)})
        for model in options["models"][1:]
    }
    command.stdout.write(json.dumps({"models": pooled, "ranges": per_range, "vs_first_model": comparison}, indent=1))


def run_steps(command, options, ranges, root, folder):
    """The converter and the picture step of every model on the questions of the first read of `--models[0]`."""
    reference, models = options["models"][0], options["models"]
    for alias, spec in ranges.items():
        read_path = stored(folder, reference, alias, 1)
        if not read_path.exists():
            continue
        questions = runs.stitched(json.loads(read_path.read_text()))[0]
        convertible = [q for q in questions if steps.needs_converter(q)]
        found = steps.exhibits(questions)
        with tempfile.TemporaryDirectory() as directory:
            rendered = pages.render(spec["path"], directory, spec.get("first", 1), spec.get("last")) if found else None
        for model in models:
            path = folder / "steps" / model / f"{alias}.json"
            if path.exists():
                continue
            result = {
                "convert": runs.convert(convertible, model),
                "pictures": steps.transcribe(rendered, found, model) if found else [],
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result))
            command.stdout.write(f"{model} {alias}: {len(result['convert'])} converted, {len(result['pictures'])} pictures")
    kept = {model: [json.loads(path.read_text()) for alias in ranges if (path := folder / "steps" / model / f"{alias}.json").exists()] for model in models}
    command.stdout.write(json.dumps(report.steps_summary(kept, models), indent=1))
