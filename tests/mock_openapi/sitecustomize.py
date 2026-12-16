"""Redirect the existing stdlib HTTP helper inside the evaluation container."""

import os
from urllib import request

from http_routes import route_url


_open = request.OpenerDirector.open


def mock_open(self, fullurl, data=None, timeout=None):
    original = fullurl if isinstance(fullurl, request.Request) else request.Request(fullurl, data=data)
    endpoint = os.environ.get("MOCK_API_ENDPOINT")
    url = route_url(original.full_url, endpoint)
    if url != original.full_url:
        original = request.Request(url, data=original.data, headers=dict(original.header_items()), method=original.get_method())
    if timeout is None:
        return _open(self, original, data=data)
    return _open(self, original, data=data, timeout=timeout)


request.OpenerDirector.open = mock_open
