"""KMS requests over the official local ve MCP stdin/stdout transport."""
from contextlib import contextmanager, suppress
import json
import os
import select
import subprocess
import time

from common import Failure, error_code


class Session:
    def __init__(self, process):
        self.process = process
        self.buffer = bytearray()
        self.request_id = 0

    def request(self, method, params, operation, notification=False):
        deadline = time.monotonic() + 60
        self.request_id += 1
        message = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            message["id"] = self.request_id
        payload = memoryview((json.dumps(message) + "\n").encode("utf-8"))
        while payload:
            remaining = max(deadline - time.monotonic(), 0)
            if not select.select([], [self.process.stdin], [], remaining)[1]:
                raise Failure("CLI_TIMEOUT", operation)
            payload = payload[os.write(self.process.stdin.fileno(), payload):]
        if notification:
            return None
        while True:
            while b"\n" not in self.buffer:
                remaining = max(deadline - time.monotonic(), 0)
                if not select.select([self.process.stdout], [], [], remaining)[0]:
                    raise Failure("CLI_TIMEOUT", operation)
                chunk = os.read(self.process.stdout.fileno(), 8192)
                if not chunk or len(self.buffer) + len(chunk) > 262144:
                    raise Failure("MCP_PROTOCOL_ERROR", operation)
                self.buffer.extend(chunk)
            line, _, self.buffer = self.buffer.partition(b"\n")
            try:
                response = json.loads(line)
                if response.get("id") == self.request_id:
                    return response["result"]
            except (ValueError, KeyError, AttributeError):
                raise Failure("MCP_PROTOCOL_ERROR", operation) from None

    def call(self, service, action, region, parameters=None, approved=False):
        operation = service + "." + action
        arguments = {"service": service, "api": action, "region": region}
        if parameters is not None:
            arguments["parameters"] = parameters
        if approved:
            arguments["yes"] = True
        try:
            response = self.request("tools/call", {"name": "call_api", "arguments": arguments}, operation)
            content = response["content"]
            if response.get("isError"):
                raise Failure(error_code(" ".join(item.get("text", "") for item in content)), operation)
            data = json.loads(content[0]["text"])
            error = data.get("ResponseMetadata", {}).get("Error")
            if error:
                raise Failure(error_code(str(error.get("Code", ""))), operation)
            return data
        except (OSError, ValueError, IndexError, KeyError, TypeError, AttributeError):
            raise Failure("MCP_PROTOCOL_ERROR", operation) from None


@contextmanager
def kms_writer(cli, identity):
    """Use one MCP session to verify its principal and send the authorized write."""
    args = ["ve", "mcp", "--transport", "stdio", "--region", identity["region"]]
    if cli.ve_profile:
        args += ["--profile", cli.ve_profile]
    try:
        process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=cli.child_env())
    except OSError:
        raise Failure("CLI_UNAVAILABLE", "ve.mcp") from None
    session = Session(process)
    try:
        os.set_blocking(process.stdin.fileno(), False)
        initialized = session.request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "opc-kms-irsa", "version": "1"},
        }, "ve.mcp")
        if initialized.get("protocolVersion") != "2024-11-05" or "tools" not in initialized.get("capabilities", {}):
            raise Failure("MCP_PROTOCOL_ERROR", "ve.mcp")
        session.request("notifications/initialized", {}, "ve.mcp", notification=True)
        current = session.call("sts", "GetCallerIdentity", identity["region"])
        if (str(current.get("Result", {}).get("AccountId")) != identity["account_id"]
                or current.get("ResponseMetadata", {}).get("Region") != identity["region"]):
            raise Failure("KMS_WRITER_IDENTITY_MISMATCH", "sts.GetCallerIdentity")
        yield session
    except OSError:
        raise Failure("MCP_PROTOCOL_ERROR", "ve.mcp") from None
    finally:
        with suppress(OSError):
            process.stdin.close()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        process.stdout.close()
