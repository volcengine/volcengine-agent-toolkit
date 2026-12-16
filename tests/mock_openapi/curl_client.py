#!/usr/bin/python3
"""Run genuine curl with covered HTTP requests routed to the mock."""

import os
import sys

from http_routes import route_url


if __name__ == "__main__":
    args = [route_url(arg, os.environ.get("MOCK_API_ENDPOINT")) for arg in sys.argv[1:]]
    os.execv("/usr/bin/curl", ["curl", *args])
