#!/usr/bin/env python3
"""Initialize dummy profiles in the isolated client, then execute its command."""

import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    data = json.loads(Path("/workspace/session.json").read_text())
    bundle = Path("/tmp/mock-ca-bundle.pem")
    bundle.write_bytes(Path("/etc/ssl/certs/ca-certificates.crt").read_bytes() + Path("/mock-ca.pem").read_bytes())
    os.environ["SSL_CERT_FILE"] = str(bundle)
    os.environ["REQUESTS_CA_BUNDLE"] = str(bundle)
    os.environ["CURL_CA_BUNDLE"] = str(bundle)
    for account in data["accounts"]:
        name = "main" if account == data["account_id"] else "account-" + account
        subprocess.run(["/usr/local/bin/ve-real", "configure", "set", "--profile", name,
                        "--mode", "ak", "--region", "cn-beijing", "--access-key", "MOCK_" + account,
                        "--secret-key", "mock-placeholder-not-a-cloud-credential",
                        "--endpoint", os.environ["MOCK_API_ENDPOINT"]], check=True,
                       stdout=subprocess.DEVNULL)
    subprocess.run(["/usr/local/bin/ve-real", "configure", "profile", "--profile", "main"],
                   check=True, stdout=subprocess.DEVNULL)
    os.chdir("/workspace/run")
    command = sys.argv[1:] or ["/bin/bash"]
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()
