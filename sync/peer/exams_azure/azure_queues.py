"""`Queue` on Azure Queue Storage (and Azurite)."""

from azure.core.exceptions import ResourceExistsError
from azure.storage.queue import QueueServiceClient

from exams.store import clients
from exams_azure import connection
from exams.store.queues import Message, Queue, QueueBackend


class AzureQueue(Queue):
    def __init__(self, client):
        self.client = client

    def send(self, content):
        self.client.send_message(content)

    def receive(self, max_messages=1, visibility_timeout=30):
        return [
            Message(
                id=message.id,
                content=message.content,
                dequeue_count=message.dequeue_count,
                handle=f"{message.id}|{message.pop_receipt}",
            )
            for message in self.client.receive_messages(
                max_messages=max_messages, visibility_timeout=visibility_timeout
            )
        ]

    def delete(self, message):
        message_id, pop_receipt = message.handle.split("|", 1)
        self.client.delete_message(message_id, pop_receipt)

    def clear(self):
        self.client.clear_messages()

    def length(self):
        return self.client.get_queue_properties().approximate_message_count


class AzureQueueBackend(QueueBackend):
    def service(self):
        return connection.cached_client("queue", QueueServiceClient)

    def queue(self, name):
        return AzureQueue(self.service().get_queue_client(clients.container_name(name)))

    def create_queues(self, names):
        for name in names:
            try:
                self.service().create_queue(clients.container_name(name))
            except ResourceExistsError:
                pass

    def drop_queues(self, names):
        for name in names:
            self.service().delete_queue(clients.container_name(name))
