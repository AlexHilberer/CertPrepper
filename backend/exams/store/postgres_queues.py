"""`Queue` on PostgreSQL: a message row stays until it is deleted; receiving it hides it for a while and counts the delivery."""

from psycopg import sql

from exams.store import clients
from exams.store.db_retry import retried
from exams.store.postgres_tables import pool
from exams.store.queues import Message, Queue, QueueBackend


def table_of(name):
    return sql.Identifier(f"{clients.container_name(name)}_queue".replace("-", "_"))


class PostgresQueue(Queue):
    def __init__(self, name):
        self.table = table_of(name)

    @retried
    def send(self, content):
        with pool().connection() as connection:
            connection.execute(sql.SQL("INSERT INTO {} (content) VALUES (%s)").format(self.table), (content,))

    @retried
    def receive(self, max_messages=1, visibility_timeout=30):
        with pool().connection() as connection:
            rows = connection.execute(
                sql.SQL(
                    "UPDATE {t} SET visible_at = now() + make_interval(secs => %s), dequeue_count = dequeue_count + 1 "
                    "WHERE id IN (SELECT id FROM {t} WHERE visible_at <= now() ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED) "
                    "RETURNING id, content, dequeue_count"
                ).format(t=self.table),
                (visibility_timeout, max_messages),
            ).fetchall()
        return [
            Message(id=str(row[0]), content=row[1], dequeue_count=row[2], handle=str(row[0])) for row in sorted(rows)
        ]

    @retried
    def delete(self, message):
        with pool().connection() as connection:
            connection.execute(sql.SQL("DELETE FROM {} WHERE id = %s").format(self.table), (int(message.handle),))

    @retried
    def clear(self):
        with pool().connection() as connection:
            connection.execute(sql.SQL("DELETE FROM {}").format(self.table))

    @retried
    def length(self):
        with pool().connection() as connection:
            return connection.execute(sql.SQL("SELECT count(*) FROM {}").format(self.table)).fetchone()[0]


class PostgresQueueBackend(QueueBackend):
    def queue(self, name):
        return PostgresQueue(name)

    def create_queues(self, names):
        with pool().connection() as connection:
            for name in names:
                connection.execute(
                    sql.SQL(
                        "CREATE TABLE IF NOT EXISTS {} (id bigserial PRIMARY KEY, content text NOT NULL, "
                        "visible_at timestamptz NOT NULL DEFAULT now(), dequeue_count integer NOT NULL DEFAULT 0)"
                    ).format(table_of(name))
                )

    def drop_queues(self, names):
        with pool().connection() as connection:
            for name in names:
                connection.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(table_of(name)))
