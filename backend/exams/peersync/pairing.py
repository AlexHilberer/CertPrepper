"""Which question of one system is which question of the other, and what to do about each pair."""

from exams.peersync.canon import CONTENT


class Numbers:
    """The question numbers of one system's exam, so a copy never lands on a taken number."""

    def __init__(self, taken):
        self.taken = set(taken)

    def take(self, wanted):
        number = wanted if wanted not in self.taken else max(self.taken, default=0) + 1
        self.taken.add(number)
        return number


def find_pairs(local, peer, base):
    """([(local number, peer number, how)], unpaired local numbers, unpaired peer numbers) of one exam.

    `local` and `peer` map number to question row; `base` maps local number to the pair the last sync agreed on.
    A first sync (empty base) also pairs the same number with different content: both versions are kept.
    """
    pairs, left, right = [], dict(local), dict(peer)
    for number, agreed in base.items():
        if number in left and agreed["peer"] in right:
            pairs.append((number, agreed["peer"], "base"))
            del left[number], right[agreed["peer"]]
    by_ident = {}
    for number, row in sorted(right.items()):
        by_ident.setdefault(row["ident"], []).append(number)
    for number, row in sorted(left.items()):
        candidates = by_ident.get(row["ident"], [])
        found = number if number in candidates else (candidates[0] if candidates else None)
        if found is not None:
            candidates.remove(found)
            pairs.append((number, found, "ident"))
    paired_left, paired_right = {p[0] for p in pairs}, {p[1] for p in pairs}
    if not base:
        for number in sorted(set(left) - paired_left):
            if number in right and number not in paired_right:
                pairs.append((number, number, "differs"))
                paired_right.add(number)
        paired_left = {p[0] for p in pairs}
    return pairs, sorted(set(left) - paired_left), sorted(set(right) - paired_right)


def find_deleted(local, peer, base):
    """([peer numbers to delete], [local numbers to delete]) of questions one system removed since the last sync.

    A question the last sync agreed on that is gone on one side goes from the other side too, unless that side
    changed it since: an edit beats a deletion, so it is copied back instead.
    """
    from_peer, from_local = [], []
    for number, agreed in base.items():
        in_local, in_peer = number in local, agreed["peer"] in peer
        if in_local and not in_peer and local[number]["hash"] == agreed["local_hash"]:
            from_local.append(number)
        elif in_peer and not in_local and peer[agreed["peer"]]["hash"] == agreed["peer_hash"]:
            from_peer.append(agreed["peer"])
    return from_peer, from_local


def decide(local_row, peer_row, agreed, how):
    """What one pair needs: ("same"|"differs"|"to_peer"|"to_local"|"conflict", winner side, new hashes)."""
    hl, hp = local_row["hash"], peer_row["hash"]
    if hl == hp:
        return "same", None
    if how != "base" or agreed["local_hash"] != agreed["peer_hash"]:
        return "differs", None
    changed_local, changed_peer = hl != agreed["local_hash"], hp != agreed["peer_hash"]
    if changed_local and not changed_peer:
        return "to_peer", "local"
    if changed_peer and not changed_local:
        return "to_local", "peer"
    if not changed_local and not changed_peer:
        return "differs", None
    return "conflict", "local" if local_row["updated_at"] >= peer_row["updated_at"] else "peer"


def content_of(row):
    return {name: row["fields"][name] for name in CONTENT if name in row["fields"]}
