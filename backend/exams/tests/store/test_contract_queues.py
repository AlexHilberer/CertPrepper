"""What every queue backend must do; the suite runs against the backend named by `QUEUE_BACKEND`."""

import time

from exams.store.clients import queue
from exams.tests.support import StorageTestCase

Q = "import-jobs"


class QueueContractTests(StorageTestCase):
    def test_messages_arrive_in_order_and_one_at_a_time_by_default(self):
        for text in ("a", "b", "c"):
            queue(Q).send(text)
        self.assertEqual(queue(Q).length(), 3)
        first = queue(Q).receive(visibility_timeout=60)
        self.assertEqual([(m.content, m.dequeue_count) for m in first], [("a", 1)])
        more = queue(Q).receive(max_messages=5, visibility_timeout=60)
        self.assertEqual([m.content for m in more], ["b", "c"])
        self.assertEqual(queue(Q).receive(visibility_timeout=60), [])

    def test_a_deleted_message_does_not_come_back(self):
        queue(Q).send("x")
        (message,) = queue(Q).receive(visibility_timeout=1)
        queue(Q).delete(message)
        time.sleep(1.5)
        self.assertEqual(queue(Q).receive(), [])
        self.assertEqual(queue(Q).length(), 0)

    def test_a_message_that_is_not_deleted_returns_after_its_lease_and_is_counted(self):
        queue(Q).send("x")
        (first,) = queue(Q).receive(visibility_timeout=1)
        self.assertEqual(queue(Q).length(), 1)
        time.sleep(1.5)
        (second,) = queue(Q).receive(visibility_timeout=60)
        self.assertEqual((second.id, second.dequeue_count), (first.id, 2))

    def test_a_queue_is_cleared(self):
        queue(Q).send("x")
        queue(Q).send("y")
        queue(Q).clear()
        self.assertEqual((queue(Q).length(), queue(Q).receive()), (0, []))

    def test_queues_do_not_share_messages(self):
        queue("import-jobs").send("job")
        self.assertEqual(queue("import-commit").receive(), [])
