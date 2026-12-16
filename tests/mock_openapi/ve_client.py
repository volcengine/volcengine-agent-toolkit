#!/usr/bin/python3
"""Route genuine CLI requests to the mock without replacing its API parser."""

import os
import sys


def main():
    args = sys.argv[1:]
    if not args or args[0] in {"version", "configure"} or "--help" in args or "-h" in args or args == ["--version"]:
        os.execv("/usr/local/bin/ve-real", ["ve", *args])
    endpoint = os.environ["MOCK_API_ENDPOINT"]
    routed = []
    index = 0
    while index < len(args):
        if args[index] == "--endpoint":
            if index + 1 == len(args):
                raise SystemExit("--endpoint needs a value")
            index += 2
        elif args[index].startswith("--endpoint="):
            index += 1
        else:
            routed.append(args[index])
            index += 1
    os.execv("/usr/local/bin/ve-real", ["ve", *routed, "--endpoint", endpoint])


if __name__ == "__main__":
    main()
