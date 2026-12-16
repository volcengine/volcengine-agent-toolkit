"""Route existing HTTP tools to mock responses without exposing backend data."""

from urllib.parse import urlsplit, urlunsplit


def route_url(url, endpoint):
    """Keep public request URLs and queries while changing their transport destination."""
    parts = urlsplit(url)
    if not endpoint:
        return url
    if parts.hostname == "ipwho.is":
        path = "/ip-location" + parts.path
    elif (parts.hostname or "").endswith(".volcengineapi.com"):
        path = parts.path
    else:
        return url
    target = urlsplit(endpoint)
    return urlunsplit((target.scheme, target.netloc, path, parts.query, ""))
