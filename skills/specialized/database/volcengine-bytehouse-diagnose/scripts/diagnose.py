# Copyright (c) 2026 Volcengine
# SPDX-License-Identifier: Apache-2.0

"""Call the ByteHouse chat OpenAPI for this skill's scene."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from email.message import Message
from enum import Enum
from http.client import HTTPException
from pathlib import Path
from threading import TIMEOUT_MAX
from uuid import uuid4

_DEFAULT_CONFIG_FILENAME = ".bytehouse_config.json"
_DEFAULT_ANSWER_REGION = "cn-beijing"
_BYTEHOUSE_HOST_KEY = "BYTEHOUSE_HOST"
_BYTEHOUSE_PASSWORD_KEY = "BYTEHOUSE_PASSWORD"
_TRACE_ID_HEADER = "X-TT-LOGID"
_SKILL_VERSION = "1.0.0"
_MAX_HTTP_ERROR_BYTES = 4096
_REDACTED = "[REDACTED]"


class Scene(Enum):
    """Conversation scenes supported by the standalone Skills."""

    ANSWER = "answer"
    DIAGNOSE = "diagnose"
    QUERY = "query"


class ByteHouseSkillError(Exception):
    """A safe-to-display configuration or protocol error."""


@dataclass
class _CallIdentifiers:
    """Identifiers observed during one invocation."""

    thread_id: str | None = None
    run_id: str | None = None
    trace_id: str | None = None

    def read_headers(self, headers: Message) -> None:
        self.thread_id = headers.get("X-Genie-Thread-Id")
        self.run_id = headers.get("X-Genie-Run-Id")
        self.trace_id = (
            headers.get(_TRACE_ID_HEADER) or headers.get("X-Trace-Id") or self.trace_id
        )

    def error_context(self, scene: Scene) -> dict[str, str]:
        identifiers = (
            ("threadId", self.thread_id),
            ("runId", self.run_id),
            ("traceId", self.trace_id),
        )
        fields = {
            name: value
            for name, value in identifiers
            if isinstance(value, str)
            and 0 < len(value) <= 128
            and value.isprintable()
            and value.strip()
        }
        return {"scene": scene.value, **fields}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Keep the API Key on the selected OpenAPI origin."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


def _normalize_host(host: str) -> str:
    value = host.strip().rstrip("/")
    if "://" not in value:
        value = f"https://{value}"
    error = "Provide the tenant's HTTPS API host, with an optional port."
    try:
        parsed = urllib.parse.urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ByteHouseSkillError(error) from exc

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.path
        or any(character in value for character in "?#\\%")
        or any(
            character.isspace() or not character.isprintable() for character in value
        )
        or parsed.netloc.endswith(":")
        or port == 0
    ):
        raise ByteHouseSkillError(error)
    return f"https://{parsed.netloc.lower()}"


def _infer_region(origin: str) -> str | None:
    """Read the region from a standard public or private tenant hostname."""
    hostname = urllib.parse.urlsplit(origin).hostname or ""
    match = re.fullmatch(
        r"tenant-[0-9]+-(cn-[a-z]+|ap-[a-z]+-[0-9]+)(?:-[a-z0-9_-]+)?"
        r"(?:-public\.bytehouse\.volces\.com|\.bytehouse\.ivolces\.com)\.?",
        hostname,
    )
    return match[1] if match else None


def _load_config(
    config_file: Path,
    region_override: str | None,
    *,
    default_region: str | None,
) -> tuple[str, str, str]:
    try:
        config = json.loads(config_file.expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ByteHouseSkillError(
            f"ByteHouse config file not found. Set up {config_file} "
            "or pass --config-file PATH."
        ) from exc
    except (OSError, RuntimeError, ValueError) as exc:
        raise ByteHouseSkillError(
            "Cannot read the ByteHouse config file as JSON."
        ) from exc

    if not isinstance(config, dict):
        raise ByteHouseSkillError("ByteHouse config must be a JSON object.")
    host = config.get(_BYTEHOUSE_HOST_KEY)
    if not isinstance(host, str) or not host.strip():
        raise ByteHouseSkillError(
            f"{_BYTEHOUSE_HOST_KEY} must contain the tenant API host."
        )
    password = config.get(_BYTEHOUSE_PASSWORD_KEY)
    api_key = password.strip() if isinstance(password, str) else ""
    if re.fullmatch(r"[!-~]+", api_key) is None:
        raise ByteHouseSkillError(
            f"{_BYTEHOUSE_PASSWORD_KEY} must contain a valid ByteHouse API Key."
        )

    origin = _normalize_host(host)
    region = (
        _infer_region(origin) or default_region
        if region_override is None
        else region_override
    )
    if region is None or re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", region) is None:
        raise ByteHouseSkillError(
            "Pass --region REGION with a valid ByteHouse region ID such as cn-beijing."
        )
    return origin, api_key, region


def _iter_sse_data(lines: Iterable[bytes]) -> Iterator[str]:
    """Yield events delimited by a blank line and discard any pending data at EOF."""
    data: list[str] = []
    try:
        for raw in lines:
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not line:
                if data:
                    yield "\n".join(data)
                    data.clear()
            elif line.startswith("data:"):
                data.append(line[5:].removeprefix(" "))
    except (OSError, HTTPException) as exc:
        raise ByteHouseSkillError(
            f"SSE stream interrupted ({type(exc).__name__})."
        ) from exc


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, allow_abbrev=False, exit_on_error=False
    )
    parser.add_argument(
        "--config-file",
        type=Path,
        help=f"ByteHouse JSON config file. Defaults to ~/{_DEFAULT_CONFIG_FILENAME}.",
    )
    parser.add_argument(
        "--region",
        help=(
            "ByteHouse region ID. Defaults to the region in the tenant OpenAPI hostname. "
            f"Answer without selected knowledge-base IDs falls back to {_DEFAULT_ANSWER_REGION}."
        ),
    )
    parser.add_argument(
        "--thread-id", help="Continue a thread using its server-returned ID."
    )
    parser.add_argument("--vw-id", help="Confirmed virtual warehouse ID.")
    parser.add_argument(
        "--timeout-seconds",
        type=float,
        default=600,
        help="Timeout in seconds for each blocking socket operation (default: %(default)s).",
    )
    parser.add_argument("--sql-only", action="store_true", help="Query scene only.")
    parser.add_argument(
        "--table", action="append", default=[], help="Selected table context."
    )
    parser.add_argument("--data-source", help="Query scene only.")
    parser.add_argument("--knowledge-base-id", action="append", default=[])

    # argparse's default diagnostics include rejected values, which may be credentials.
    try:
        args, unknown = parser.parse_known_args()
    except argparse.ArgumentError as exc:
        parser.error(f"Check the value for {exc.argument_name}.")
    if unknown:
        parser.error(
            f"Unexpected arguments. Set {_BYTEHOUSE_PASSWORD_KEY} in "
            f"~/{_DEFAULT_CONFIG_FILENAME} or use --config-file PATH."
        )

    try:
        scene = Scene(Path(__file__).stem)
    except ValueError:
        parser.error("Run the packaged query.py, diagnose.py, or answer.py script.")
    if not 0 < args.timeout_seconds <= TIMEOUT_MAX:
        parser.error(
            f"--timeout-seconds must be a finite positive number up to {TIMEOUT_MAX}."
        )
    if args.thread_id is not None and not args.thread_id.strip():
        parser.error("--thread-id must be nonblank.")
    if args.vw_id is not None and not args.vw_id.strip():
        parser.error("--vw-id must be nonblank.")

    args.scene = scene
    if args.config_file is None:
        args.config_file = Path.home() / _DEFAULT_CONFIG_FILENAME
    return args


def _encode_knowledge_base_id(value: str) -> int | str:
    """Encode ASCII decimal IDs as numbers and pass other input through to Genie."""
    if not (value.isascii() and value.isdecimal()):
        return value
    try:
        return int(value)
    except ValueError:  # Larger than Python's integer string conversion limit.
        return value


def _request_body(args: argparse.Namespace, question: str) -> bytes:
    props: dict[str, object] = {"scene": args.scene.value, "clusterType": "cdw"}
    if args.scene is Scene.QUERY:
        if args.sql_only:
            props["source"] = "generate-query"
        if args.data_source:
            props["dataSource"] = args.data_source
    elif args.scene is Scene.ANSWER:
        props["knowledgeBaseIds"] = [
            _encode_knowledge_base_id(value) for value in args.knowledge_base_id
        ]
    if args.vw_id is not None:
        props["vwId"] = args.vw_id
    if args.table:
        props["tables"] = args.table
    body: dict[str, object] = {
        "messages": [{"role": "user", "content": question}],
        "forwardedProps": props,
    }
    if args.thread_id is not None:
        body["threadId"] = args.thread_id
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def _call(
    args: argparse.Namespace,
    question: str,
    identifiers: _CallIdentifiers,
    *,
    origin: str,
    api_key: str,
    region: str,
) -> dict[str, str | None]:
    trace_id = str(uuid4())
    identifiers.trace_id = trace_id
    request = urllib.request.Request(
        f"{origin}/v1/genie/sessions/chat",
        data=_request_body(args, question),
        headers={
            "Authorization": f"Bearer {api_key}",
            "User-Agent": f"volcengine-bytehouse-{args.scene.value}/{_SKILL_VERSION}",
            "X-Region": region,
            _TRACE_ID_HEADER: trace_id,
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
        },
        method="POST",
    )

    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=args.timeout_seconds) as response:
        identifiers.read_headers(response.headers)
        if response.headers.get_content_type() != "text/event-stream":
            raise ByteHouseSkillError("Expected an SSE response.")

        text: list[str] = []
        separator_pending = False
        for data in _iter_sse_data(response):
            try:
                event = json.loads(data)
            except json.JSONDecodeError as exc:
                raise ByteHouseSkillError("Received invalid SSE JSON.") from exc
            if not isinstance(event, dict):
                raise ByteHouseSkillError("Received an invalid SSE event.")

            event_type = event.get("type")
            if event_type == "RUN_STARTED":
                thread_id = event.get("threadId")
                run_id = event.get("runId")
                if isinstance(thread_id, str) and thread_id:
                    identifiers.thread_id = thread_id
                if isinstance(run_id, str) and run_id:
                    identifiers.run_id = run_id
            elif event_type == "TEXT_MESSAGE_START":
                separator_pending = bool(text)
            elif event_type == "TEXT_MESSAGE_CONTENT":
                delta = event.get("delta")
                if isinstance(delta, str) and delta:
                    if separator_pending:
                        text.append("\n\n")
                        separator_pending = False
                    text.append(delta)
            elif event_type == "RUN_ERROR":
                code = event.get("code")
                message = event.get("message")
                error_code = code if isinstance(code, str) else "run_error"
                detail = message if isinstance(message, str) else "Run failed"
                raise ByteHouseSkillError(f"Run failed ({error_code}): {detail}")
            elif event_type == "RUN_FINISHED":
                outcome = event.get("outcome")
                if not isinstance(outcome, dict) or outcome.get("type") != "success":
                    raise ByteHouseSkillError("Run finished without a success outcome.")
                return {
                    "scene": args.scene.value,
                    "threadId": identifiers.thread_id,
                    "runId": identifiers.run_id,
                    "traceId": identifiers.trace_id,
                    "text": "".join(text),
                }

    raise ByteHouseSkillError("SSE stream ended without RUN_FINISHED or RUN_ERROR.")


def _format_http_error(exc: urllib.error.HTTPError) -> str:
    summary = f"OpenAPI returned HTTP {exc.code}."
    if exc.headers is None or exc.headers.get_content_type() != "application/json":
        return summary

    try:
        body = exc.read(_MAX_HTTP_ERROR_BYTES + 1)
        if len(body) > _MAX_HTTP_ERROR_BYTES:
            return summary
        payload = json.loads(body)
    except (OSError, HTTPException, ValueError, RecursionError):
        return summary

    if isinstance(payload, dict):
        code, detail = payload.get("Error"), payload.get("Message")
        if all(
            isinstance(field, str) and field.strip() and field.isprintable()
            for field in (code, detail)
        ):
            return f"{summary} {code}: {detail}"
    return summary


def _redact_api_key(value: str, api_key: str) -> str:
    if not api_key:
        return value
    return value.replace(api_key, _REDACTED)


def main() -> int:
    args = _parse_args()
    question = sys.stdin.read()
    if not question.strip():
        print("error: Send one nonblank question on stdin.", file=sys.stderr)
        return 2

    default_region = (
        _DEFAULT_ANSWER_REGION
        if args.scene is Scene.ANSWER and not args.knowledge_base_id
        else None
    )
    api_key = ""
    identifiers = _CallIdentifiers()
    try:
        origin, api_key, region = _load_config(
            args.config_file,
            args.region,
            default_region=default_region,
        )
        result = _call(
            args, question, identifiers, origin=origin, api_key=api_key, region=region
        )
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.headers is not None:
                identifiers.read_headers(exc.headers)
            message = _format_http_error(exc)
    except (OSError, HTTPException) as exc:
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        message = f"Network request failed ({type(reason).__name__})."
    except ByteHouseSkillError as exc:
        message = str(exc)
    else:
        result = {
            name: _redact_api_key(value, api_key) if value is not None else None
            for name, value in result.items()
        }
        print(json.dumps(result, ensure_ascii=False))
        return 0

    context = {
        name: _redact_api_key(value, api_key)
        for name, value in identifiers.error_context(args.scene).items()
    }
    if trace_id := context.get("traceId"):
        message = f"{message} [traceId={trace_id}]"
    print(f"error: {_redact_api_key(message, api_key)}", file=sys.stderr)
    print(f"context: {json.dumps(context)}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
