from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.documents import decode
from exams.store.records import SyncPair, SyncSetting
from exams.store.tables import delete_partition, number_key, save_record

SYNCSTATE = "syncstate"
SETTINGS = "_settings"  # partition of the settings hashes; exam slugs never start with an underscore


def pairs_of(exam_slug):
    """{local number: SyncPair} the last sync agreed on for one exam."""
    rows = table(SYNCSTATE).query(Where(partition=exam_slug))
    return {pair.local: pair for pair in (SyncPair.from_dict(decode(row)) for row in rows)}


def all_pairs():
    """{exam slug: {local number: SyncPair}} for every exam."""
    found = {}
    try:
        for row in table(SYNCSTATE).query(Where()):
            if row["PartitionKey"] == SETTINGS:
                continue
            pair = SyncPair.from_dict(decode(row))
            found.setdefault(pair.exam, {})[pair.local] = pair
    except RowNotFound:  # a system that never synced has no such table yet
        pass
    return found


def all_settings():
    """{"exam:<slug>" or "provider:<slug>": hash} of the settings both systems agreed on."""
    try:
        rows = table(SYNCSTATE).query(Where(partition=SETTINGS))
        return {item.key: item.hash for item in (SyncSetting.from_dict(decode(row)) for row in rows)}
    except RowNotFound:
        return {}


def replace_settings(hashes):
    delete_partition(SYNCSTATE, SETTINGS)
    for key, value in hashes.items():
        save_record(SYNCSTATE, SETTINGS, key, SyncSetting(key=key, hash=value))


def replace_pairs(exam_slug, pairs):
    """Make `pairs` (SyncPair list) the whole agreed state of the exam."""
    delete_partition(SYNCSTATE, exam_slug)
    for pair in pairs:
        save_record(SYNCSTATE, exam_slug, number_key(pair.local), pair)
