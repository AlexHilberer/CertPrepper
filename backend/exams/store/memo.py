"""Short-lived in-process copies of reads that every request repeats (the catalog, the light rows of an exam).

A process drops a copy when it writes the same data itself; another instance sees a change after at most
`[cache] ttl_seconds` (0 turns the copies off).
"""

import time
from contextlib import contextmanager

from config.system_config import setting

_caches = []
_ttl_override = None


def ttl_seconds():
    return setting("cache", "ttl_seconds") if _ttl_override is None else _ttl_override


@contextmanager
def ttl_of(seconds):
    """Use another lifetime inside the block (tests turn the copies off or on)."""
    global _ttl_override
    previous, _ttl_override = _ttl_override, seconds
    try:
        yield
    finally:
        _ttl_override = previous


class TtlCache:
    def __init__(self, copy, now=time.monotonic):
        self.copy = copy
        self.now = now
        self.entries = {}
        _caches.append(self)

    def get_or_load(self, key, load):
        """The copy of `key` when it is younger than the lifetime, else the result of `load()`, kept for next time."""
        ttl = ttl_seconds()
        if ttl <= 0:
            return load()
        entry = self.entries.get(key)
        if entry is None or self.now() - entry[0] > ttl:
            entry = self.entries[key] = (self.now(), load())
        return self.copy(entry[1])

    def forget_prefix(self, first):
        """Drop every entry whose key is `first` or a tuple that starts with it."""
        for key in [key for key in self.entries if key == first or (isinstance(key, tuple) and key[0] == first)]:
            del self.entries[key]

    def clear(self, key=None):
        if key is None:
            self.entries.clear()
        else:
            self.entries.pop(key, None)


def clear_all():
    for cache in _caches:
        cache.clear()
