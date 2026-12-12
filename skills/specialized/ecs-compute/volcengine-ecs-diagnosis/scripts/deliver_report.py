#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extract delivery text from a reviewed report; does not verify its claims."""

import argparse
import re
from pathlib import Path


def build(path):
    path = Path(path)
    if path.stat().st_size > 262144:
        raise ValueError("report exceeds delivery size limit")
    sections = {}
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        heading = re.fullmatch(r"##\s+(.+)", line)
        if heading:
            current = heading[1].strip()
            if current in sections:
                raise ValueError("duplicate report section")
            sections[current] = []
        elif current:
            sections[current].append(line)
    conclusion = sections.get("结论")
    limitations = [value for title, value in sections.items() if title.startswith("未验证")]
    if conclusion is None or len(limitations) != 1:
        raise ValueError("conclusion and one limitations section required")
    def compact(lines):
        return "；".join(re.sub(r"^[-*]\s+", "", line.strip())
                        for line in lines if line.strip())
    verdict, unknown = compact(conclusion), compact(limitations[0])
    if not verdict or not unknown:
        raise ValueError("empty delivery section")
    return f"结论：{verdict}\n报告：{path.resolve()}\n未验证：{unknown}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        text = build(args.report)
    except (ValueError, OSError, UnicodeError):
        parser.exit(2, "Incomplete or unavailable report; no delivery emitted.\n")
    print(text)


if __name__ == "__main__":
    main()
