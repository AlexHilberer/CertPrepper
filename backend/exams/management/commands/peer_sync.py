import json
import shutil
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from exams.peersync import snapshot
from exams.peersync.apply import apply_plan
from exams.peersync.plan import plan_sync
from exams.store import syncstate
from exams.store.records import SyncPair

PLAN = "plan.json"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class Command(BaseCommand):
    help = "One step of the sync with a second CertPrepper system: export, plan, pack, apply or commit."

    def add_arguments(self, parser):
        steps = parser.add_subparsers(dest="step", required=True)
        export = steps.add_parser("export", help="write this system's snapshot into a folder")
        export.add_argument("folder")
        plan = steps.add_parser("plan", help="compare the two snapshots (no database needed)")
        plan.add_argument("local_folder")
        plan.add_argument("peer_folder")
        plan.add_argument("out_folder")
        plan.add_argument(
            "--winner",
            choices=["local", "remote"],
            default="remote",
            help="whose settings win when both systems differ (first sync) or both changed them",
        )
        plan.add_argument(
            "--max-deletes", type=int, default=50, help="refuse a plan that deletes more questions than this"
        )
        pack = steps.add_parser("pack", help="copy the pictures the other system wants into a folder")
        pack.add_argument("plan_file")
        pack.add_argument("side", choices=["local", "peer"])
        pack.add_argument("snapshot_folder")
        pack.add_argument("pictures_folder")
        apply = steps.add_parser("apply", help="run this system's part of the plan")
        apply.add_argument("plan_file")
        apply.add_argument("side", choices=["local", "peer"])
        apply.add_argument("snapshot_folder")
        apply.add_argument("pictures_folder")
        clean = steps.add_parser("clean", help="remove a work folder")
        clean.add_argument("folder")
        commit = steps.add_parser("commit", help="remember what both systems agreed on (local side only)")
        commit.add_argument("plan_file")

    def handle(self, *args, step, **options):
        getattr(self, f"step_{step}")(**options)

    def step_export(self, folder, **_):
        snapshot.export_snapshot(folder, say=self.stdout.write)
        state = {
            slug: {str(n): pair.to_dict() for n, pair in pairs.items()} for slug, pairs in syncstate.all_pairs().items()
        }
        state[syncstate.SETTINGS] = syncstate.all_settings()
        Path(folder, "state.json").write_text(json.dumps(state), encoding="utf-8")
        self.stdout.write(f"Exported to {folder}.")

    def step_plan(self, local_folder, peer_folder, out_folder, winner, max_deletes, **_):
        raw = read_json(Path(local_folder, "state.json"))
        settings = raw.pop(syncstate.SETTINGS, {})
        state = {slug: {int(number): pair for number, pair in pairs.items()} for slug, pairs in raw.items()}
        plan = plan_sync(
            snapshot.load(local_folder),
            snapshot.load(peer_folder),
            state,
            settings,
            "peer" if winner == "remote" else "local",
        )
        deletes = sum(count for name, count in plan["report"].items() if name.startswith("deleted_"))
        if deletes > max_deletes:
            raise CommandError(
                f"The plan deletes {deletes} questions (limit {max_deletes}); check both exports or raise --max-deletes."
            )
        Path(out_folder).mkdir(parents=True, exist_ok=True)
        Path(out_folder, PLAN).write_text(json.dumps(plan), encoding="utf-8")
        self.stdout.write(
            "Plan: " + (json.dumps(plan["report"], sort_keys=True) if plan["report"] else "nothing to do")
        )

    def step_pack(self, plan_file, side, snapshot_folder, pictures_folder, **_):
        plan = read_json(plan_file)
        snapshot.pack_pictures(plan["pictures"][side], snapshot_folder, pictures_folder)
        snapshot.pack_pdfs(plan.get("pdfs", {}).get(side, []), snapshot_folder, pictures_folder)

    def step_apply(self, plan_file, side, snapshot_folder, pictures_folder, **_):
        done = apply_plan(read_json(plan_file)["ops"][side], snapshot_folder, pictures_folder)
        self.stdout.write(f"Applied on {side}: " + (json.dumps(dict(done), sort_keys=True) if done else "nothing"))

    def step_clean(self, folder, **_):
        shutil.rmtree(folder, ignore_errors=True)

    def step_commit(self, plan_file, **_):
        plan = read_json(plan_file)
        syncstate.replace_settings(plan.get("settings", {}))
        state = plan["state"]
        for slug, pairs in state.items():
            syncstate.replace_pairs(slug, [SyncPair.from_dict(pair) for pair in pairs])
        self.stdout.write(f"Committed the state of {len(state)} exams.")
