from exams.store.clients import container


def put(container_key, name, data, content_type, metadata=None):
    container(container_key).put(name, data, content_type, metadata)


def stage_block(container_key, name, index, data):
    """Uploads one piece of a large blob; it becomes visible once `commit_blocks` lists it."""
    container(container_key).stage(name, index, data)


def commit_blocks(container_key, name, count, content_type):
    """Joins pieces 0..count-1 into the blob; raises ValueError when a piece was never uploaded."""
    container(container_key).commit(name, count, content_type)


def put_file(container_key, name, path, content_type):
    """Uploads a local file without reading it into memory."""
    with open(path, "rb") as handle:
        container(container_key).put(name, handle, content_type)


def names(container_key, prefix):
    return [blob.name for blob in container(container_key).list(prefix)]


def get(container_key, name):
    """The blob's bytes, or None when it does not exist."""
    return container(container_key).get(name)


def read_range(container_key, name, offset, length):
    return container(container_key).read_range(name, offset, length)


def size_of(container_key, name):
    return container(container_key).size_of(name)


def open_stream(container_key, name):
    """(chunks, content_type, size) for a blob, or None when it does not exist."""
    return container(container_key).open_stream(name)


def discard_upload(container_key, name):
    """Removes a blob and any pieces of it that were staged but never committed (an interrupted upload)."""
    container(container_key).discard_upload(name)


def delete_prefix(container_key, prefix):
    container(container_key).delete_prefix(prefix)


def delete(container_key, name):
    container(container_key).delete(name)
