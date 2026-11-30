from math import ceil

from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.utils.urls import remove_query_param, replace_query_param

from config.system_config import setting

DEFAULT_SIZE = setting("pagination", "default_size")
MAX_SIZE = setting("pagination", "max_size")


def number_param(request, name, default):
    try:
        return int(request.query_params.get(name, default))
    except ValueError:
        return None


def clamped_size(request, name, default, maximum, message="Send a whole number."):
    size = number_param(request, name, default)
    if size is None:
        raise ValidationError({name: message})
    return min(max(size, 1), maximum)


def paginate(request, items):
    size = number_param(request, "page_size", DEFAULT_SIZE)
    size = min(size, MAX_SIZE) if size and size > 0 else DEFAULT_SIZE
    page = number_param(request, "page", 1)
    pages = max(1, ceil(len(items) / size))
    if page is None or not 1 <= page <= pages:
        raise NotFound("Invalid page.")
    url = request.build_absolute_uri()
    next_url = replace_query_param(url, "page", page + 1) if page < pages else None
    previous_url = None
    if page > 1:
        previous_url = remove_query_param(url, "page") if page == 2 else replace_query_param(url, "page", page - 1)
    return {"count": len(items), "next": next_url, "previous": previous_url}, items[(page - 1) * size : page * size]
