from array import array

from exams.store.backend import RowNotFound, Where
from exams.store.clients import table
from exams.store.records import now_iso
from exams.store.tables import number_key

EMBEDDINGS = "embeddings"


def get_row(exam_slug, number):
    try:
        entity = table(EMBEDDINGS).get(exam_slug, number_key(number))
    except RowNotFound:
        return None
    return {"text_hash": entity["text_hash"], "model": entity["model"]}


def save_row(exam_slug, number, vector, stem_vector, text_hash, model):
    table(EMBEDDINGS).upsert(
        {
            "PartitionKey": exam_slug,
            "RowKey": number_key(number),
            "vec": array("f", vector).tobytes(),
            "stem_vec": array("f", stem_vector).tobytes(),
            "text_hash": text_hash,
            "model": model,
            "updated_at": now_iso(),
        }
    )


def unpack(data):
    vector = array("f")
    vector.frombytes(bytes(data or b""))
    return vector


def load_exam_vectors(exam_slug):
    """{question number: (vector, stem vector, text hash)} for one exam."""
    entities = table(EMBEDDINGS).query(Where(partition=exam_slug), select=["RowKey", "vec", "stem_vec", "text_hash"])
    return {
        int(entity["RowKey"]): (unpack(entity["vec"]), unpack(entity.get("stem_vec")), entity["text_hash"])
        for entity in entities
    }
