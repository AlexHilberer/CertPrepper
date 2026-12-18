"""Retries a database call whose connection was lost or refused (restart, crash recovery, network drop)."""

import functools
import logging
import time

from psycopg import InterfaceError, OperationalError
from psycopg_pool import PoolTimeout

logger = logging.getLogger(__name__)
DELAYS = (60,) * 10  # one check a minute for ten minutes, long enough for crash recovery
RESTARTING = ("57P01", "57P02", "57P03")  # admin shutdown, crash shutdown, cannot connect now


def transient(error):
    """Whether `error` means the server could not be reached, not that the statement is wrong."""
    if isinstance(error, (InterfaceError, PoolTimeout)):
        return True
    return isinstance(error, OperationalError) and (error.sqlstate is None or error.sqlstate in RESTARTING)


def retried(call):
    """The call again after a lost connection, a minute apart up to ten times; the last error is raised."""

    @functools.wraps(call)
    def wrapper(*args, **kwargs):
        for delay in DELAYS:
            try:
                return call(*args, **kwargs)
            except (InterfaceError, OperationalError, PoolTimeout) as error:
                if not transient(error):
                    raise
                logger.warning("Database connection lost (%s); trying again in %ss", error, delay)
                time.sleep(delay)
        return call(*args, **kwargs)

    return wrapper


def retried_rows(call):
    """`retried` for a generator: a loss before the first row starts over, a loss after it is raised."""

    @functools.wraps(call)
    def wrapper(*args, **kwargs):
        for delay in (*DELAYS, None):
            started = False
            try:
                for row in call(*args, **kwargs):
                    started = True
                    yield row
                return
            except (InterfaceError, OperationalError, PoolTimeout) as error:
                if started or delay is None or not transient(error):
                    raise
                logger.warning("Database connection lost (%s); trying again in %ss", error, delay)
                time.sleep(delay)

    return wrapper
