"""The queue store: named queues of text messages that are leased for a while, then deleted when handled.

`handle` is a string with whatever the backend needs to delete the message, so it can travel through an API.
A message that is received but not deleted before its lease ends comes back with a higher `dequeue_count`.
"""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Message:
    id: str
    content: str
    dequeue_count: int
    handle: str = ""


class Queue:
    def send(self, content: str) -> None:
        raise NotImplementedError

    def receive(self, max_messages: int = 1, visibility_timeout: int = 30) -> list[Message]:
        """Up to `max_messages` visible messages, each hidden from other receivers for `visibility_timeout` seconds."""
        raise NotImplementedError

    def delete(self, message: Message) -> None:
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError

    def length(self) -> int:
        """How many messages the queue holds, leased ones included (a count, not a promise)."""
        raise NotImplementedError


class QueueBackend:
    def queue(self, name: str) -> Queue:
        raise NotImplementedError

    def create_queues(self, names: Iterable[str]) -> None:
        raise NotImplementedError

    def drop_queues(self, names: Iterable[str]) -> None:
        """Remove the queues and their messages (tests)."""
        raise NotImplementedError
