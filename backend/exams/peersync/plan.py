"""Compares two snapshots and says what each system has to do; no I/O, so it can be tested on small examples."""

from collections import Counter

from exams.peersync import canon
from exams.peersync.pairing import Numbers, content_of, decide, find_deleted, find_pairs

SIDES = ("local", "peer")
EXAM_COPY_FIELDS = (
    "provider",
    "slug",
    "code",
    "title",
    "is_retired",
    "description",
    "official_url",
    "level",
    "areas",
    "last_area_id",
    "deleted_at",
)


EXAM_SETTINGS = ("code", "title", "description", "official_url", "level", "areas", "is_retired", "deleted_at")
PROVIDER_SETTINGS = ("name", "website_url", "logo", "levels", "deleted_at")
SETTINGS_FIELDS = {"exam": EXAM_SETTINGS, "provider": PROVIDER_SETTINGS}


def settings_of(kind, row):
    """The settings of an exam or provider row; areas are their names in order, since ids differ per system."""
    found = {name: row.get(name) for name in SETTINGS_FIELDS[kind]}
    if kind == "exam":
        found["areas"] = [area["name"] for area in sorted(row["areas"], key=lambda area: area.get("position", 0))]
    return found


def other(side):
    return "peer" if side == "local" else "local"


def index(snapshot):
    """The snapshot's rows by what they belong to."""
    questions = {}
    for row in snapshot["questions"]:
        questions.setdefault(row["exam"], {})[row["number"]] = row
    panels = {}
    for row in snapshot["panels"]:
        panels.setdefault(row["exam"], {})[row["key"]] = row
    return {
        "providers": {row["slug"]: row for row in snapshot["providers"]},
        "exams": {row["slug"]: row for row in snapshot["exams"]},
        "questions": questions,
        "panels": panels,
    }


class Plan:
    def __init__(self, local, peer, state, settings=None):
        self.snapshots = {"local": local, "peer": peer}
        self.found = {"local": index(local), "peer": index(peer)}
        self.state = state
        self.ops = {"local": [], "peer": []}
        self.report = Counter()
        self.pairs = {}
        self.removed_exams = set()
        self.settings_in, self.settings_out = settings or {}, {}

    def run(self):
        self.agree_settings("provider", self.found["local"]["providers"], self.found["peer"]["providers"])
        self.providers_and_exams()
        local_exams, peer_exams = self.found["local"]["exams"], self.found["peer"]["exams"]
        self.agree_settings(
            "exam",
            {slug: row for slug, row in local_exams.items() if slug not in self.removed_exams},
            {slug: row for slug, row in peer_exams.items() if slug not in self.removed_exams},
        )
        for slug in sorted(self.found["local"]["exams"].keys() & self.found["peer"]["exams"].keys()):
            if slug in self.removed_exams:
                continue
            self.panels(slug)
            self.questions(slug)
        for slug in self.removed_exams:
            self.pairs[slug] = []
        return {
            "ops": self.ops,
            "state": {slug: pairs for slug, pairs in self.pairs.items()},
            "report": dict(self.report),
            "pictures": self.pictures(),
            "settings": self.settings_out,
        }

    def add(self, side, op, counter=None):
        self.ops[side].append(op)
        if counter:
            self.report[f"{counter}_{side}"] += 1

    def providers_and_exams(self):
        for side in SIDES:
            mine, theirs = self.found[side], self.found[other(side)]
            for slug, row in sorted(theirs["providers"].items()):
                if slug not in mine["providers"]:
                    self.add(side, {"op": "provider", "data": row}, "providers_copied")
                    self.remember_settings("provider", slug, row)
            for slug, row in sorted(theirs["exams"].items()):
                if slug not in mine["exams"] and self.untouched_since_sync(other(side), slug):
                    self.add(other(side), {"op": "delete_exam", "slug": slug}, "exams_deleted")
                    self.report[f"deleted_{other(side)}"] += len(theirs["questions"].get(slug, {}))
                    self.removed_exams.add(slug)
                    continue
                if slug not in mine["exams"]:
                    self.add(
                        side, {"op": "exam", "data": {name: row[name] for name in EXAM_COPY_FIELDS}}, "exams_copied"
                    )
                    self.remember_settings("exam", slug, row)
                    continue
                if f"exam:{slug}" in self.settings_in:
                    continue
                known = {area["name"].casefold() for area in mine["exams"][slug]["areas"]}
                missing = [area["name"] for area in row["areas"] if area["name"].casefold() not in known]
                if missing:
                    self.add(side, {"op": "areas", "exam": slug, "names": missing})

    def remember_settings(self, kind, slug, row):
        self.settings_out[f"{kind}:{slug}"] = canon.digest(settings_of(kind, row))

    def agree_settings(self, kind, local_rows, peer_rows):
        """Settings of things both systems hold: a change on one side only travels; on both, this system's wins.

        There are no edit times to compare, and the first sync of settings that differ changes nothing.
        """
        for slug in sorted(local_rows.keys() & peer_rows.keys()):
            rows, key = {"local": local_rows[slug], "peer": peer_rows[slug]}, f"{kind}:{slug}"
            found = {side: settings_of(kind, rows[side]) for side in SIDES}
            hashes = {side: canon.digest(found[side]) for side in SIDES}
            base = self.settings_in.get(key)
            if hashes["local"] == hashes["peer"]:
                self.settings_out[key] = hashes["local"]
                continue
            if base is None:
                if self.same_but_for_area_order(found):
                    self.add(
                        "peer", {"op": f"{kind}_settings", "slug": slug, "fields": found["local"]}, f"{kind}_settings"
                    )
                    self.settings_out[key] = hashes["local"]
                else:
                    self.fill_empty(kind, slug, found)
                continue
            winner = "peer" if hashes["local"] == base else "local"
            if base not in hashes.values():
                self.report["settings_conflicts"] += 1
            self.add(
                other(winner), {"op": f"{kind}_settings", "slug": slug, "fields": found[winner]}, f"{kind}_settings"
            )
            self.settings_out[key] = hashes[winner]

    @staticmethod
    def same_but_for_area_order(found):
        """Whether the settings differ only in the order of the areas, which would otherwise block the first agreement."""
        names = {side: [name.casefold() for name in found[side].get("areas") or []] for side in SIDES}
        rest = {side: {key: value for key, value in found[side].items() if key != "areas"} for side in SIDES}
        return (
            rest["local"] == rest["peer"]
            and names["local"] != names["peer"]
            and sorted(names["local"]) == sorted(names["peer"])
        )

    def fill_empty(self, kind, slug, found):
        """Settings that differ at the first sync stay as they are, except that an empty one takes the other side's value."""
        self.report["settings_differ_no_base"] += 1
        for side in SIDES:
            fill = {
                name: value
                for name, value in found[other(side)].items()
                if isinstance(value, (str, list)) and value and not found[side][name] and name != "deleted_at"
            }
            if fill:
                self.add(side, {"op": f"{kind}_settings", "slug": slug, "fields": fill}, f"{kind}_settings_filled")

    def untouched_since_sync(self, side, slug):
        """Whether the last sync knew this exam and `side` still holds exactly what was agreed (so the other side deleted it)."""
        agreed = self.state.get(slug)
        if not agreed:
            return False
        rows = self.found[side]["questions"].get(slug, {})
        if side == "local":
            wanted = {number: pair["local_hash"] for number, pair in agreed.items()}
        else:
            wanted = {pair["peer"]: pair["peer_hash"] for pair in agreed.values()}
        return {number: row["hash"] for number, row in rows.items()} == wanted

    def panels(self, slug):
        for side in SIDES:
            mine = self.found[side]["panels"].get(slug, {})
            for key, row in sorted(self.found[other(side)]["panels"].get(slug, {}).items()):
                if key not in mine:
                    self.add(side, {"op": "panel", "exam": slug, "key": key, "data": row["data"]}, "panels_copied")

    def questions(self, slug):
        local = self.found["local"]["questions"].get(slug, {})
        peer = self.found["peer"]["questions"].get(slug, {})
        base = {number: pair for number, pair in self.state.get(slug, {}).items()}
        pairs, only_local, only_peer = find_pairs(local, peer, base)
        gone_peer, gone_local = find_deleted(local, peer, base)
        for number in gone_peer:
            self.add("peer", {"op": "delete", "exam": slug, "number": number}, "deleted")
        for number in gone_local:
            self.add("local", {"op": "delete", "exam": slug, "number": number}, "deleted")
        only_local = [number for number in only_local if number not in gone_local]
        only_peer = [number for number in only_peer if number not in gone_peer]
        numbers = {"local": Numbers(local), "peer": Numbers(peer)}
        rows = {"local": local, "peer": peer}
        final = []
        for ln, pn, how in pairs:
            action, winner = decide(local[ln], peer[pn], base.get(ln), how)
            hashes = (local[ln]["hash"], peer[pn]["hash"])
            if action == "same":
                self.report["same"] += 1
            elif action == "differs":
                self.report["differs_no_base"] += 1
            else:
                loser = other(winner)
                at = {"local": ln, "peer": pn}
                source = rows[winner][at[winner]]
                if action == "conflict":
                    lost = rows[loser][at[loser]]
                    origin = f"{loser}, edited {lost['updated_at']}"
                    self.add(
                        loser,
                        {
                            "op": "conflict",
                            "exam": slug,
                            "number": at[loser],
                            "fields": content_of(lost),
                            "origin": origin,
                        },
                        "conflicts",
                    )
                self.add(
                    loser,
                    {"op": "question", "mode": "update", "exam": slug, "number": at[loser], "row": source},
                    "updated",
                )
                hashes = (source["hash"], source["hash"])
            final.append({"exam": slug, "local": ln, "peer": pn, "local_hash": hashes[0], "peer_hash": hashes[1]})
        for ln in only_local:
            pn = numbers["peer"].take(ln)
            self.add(
                "peer", {"op": "question", "mode": "create", "exam": slug, "number": pn, "row": local[ln]}, "copied"
            )
            final.append(
                {"exam": slug, "local": ln, "peer": pn, "local_hash": local[ln]["hash"], "peer_hash": local[ln]["hash"]}
            )
        for pn in only_peer:
            ln = numbers["local"].take(pn)
            self.add(
                "local", {"op": "question", "mode": "create", "exam": slug, "number": ln, "row": peer[pn]}, "copied"
            )
            final.append(
                {"exam": slug, "local": ln, "peer": pn, "local_hash": peer[pn]["hash"], "peer_hash": peer[pn]["hash"]}
            )
        self.pairs[slug] = sorted(final, key=lambda pair: pair["local"])

    def pictures(self):
        wanted = {}
        for side in SIDES:
            needed = set()
            for op in self.ops[side]:
                needed |= canon.placeholders_in(op)
            have = {(row["hash"], row["extension"]) for row in self.snapshots[side]["images"]}
            wanted[other(side)] = sorted(list(item) for item in needed - have)
        return wanted


def plan_sync(local, peer, state, settings=None):
    """The operations each system has to run to agree, the new agreed state and a count of what happens."""
    return Plan(local, peer, state, settings).run()
