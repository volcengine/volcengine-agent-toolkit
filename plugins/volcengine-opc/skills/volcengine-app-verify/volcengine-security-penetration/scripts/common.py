"""Shared scope, evidence and publication helpers (Python 3.9+)."""
import hashlib
import ipaddress
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit
from datetime import datetime

SCHEMA = "web-security-evidence/1"
ENGINE_VERSION = "3.11.1"
TEMPLATE_REF = "6f454cb7a63947553a015842e71fe05bb8885dc9"
ALIAS = "target.example.invalid"


def now():
    return datetime.now().astimezone().isoformat()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def jsonl(path):
    records, errors = [], []
    if not Path(path).is_file():
        return records, ["missing " + Path(path).name]
    for number, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError("expected object")
            records.append(value)
        except (ValueError, TypeError):
            errors.append("%s line %d is malformed" % (Path(path).name, number))
    return records, errors


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def work_path(path, project=None):
    """Allow project runtime outputs while keeping source and plugin directories separate."""
    requested = Path(path).expanduser().absolute()
    path = requested.resolve()
    if project:
        project_root = Path(project).expanduser().resolve()
        runtime = project_root / ".runtime"
        requested_runtime = Path(project).expanduser().absolute() / ".runtime"
        in_runtime = path == runtime or runtime in path.parents
        if any(requested == root or root in requested.parents for root in (runtime, requested_runtime)) and not in_runtime:
            raise ValueError("Runtime paths must remain under .runtime after resolving symlinks")
        if (path == project_root or project_root in path.parents) and not in_runtime:
            raise ValueError("Project runtime outputs must be under .runtime")
    roots = []
    for parent in Path(__file__).resolve().parents:
        if (parent / ".git").exists():
            roots.append(parent)
            break
    roots.append(Path(__file__).resolve().parents[1])
    if any(path == root or root in path.parents for root in roots):
        raise ValueError("Runtime and raw evidence must be outside the plugin: " + str(path))
    return path


def target_url(value):
    url = urlsplit(value)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
        raise ValueError("Use an HTTP(S) root URL without credentials")
    if url.query or url.fragment or url.path not in {"", "/"}:
        raise ValueError("This policy accepts a site root only; scoped subpaths need a separate policy")
    if any(c.isspace() for c in value) or "%" in url.netloc or "\\" in value:
        raise ValueError("Invalid target URL")
    url.port  # validate the port
    return urlunsplit((url.scheme, url.netloc, "/", "", ""))


def same_origin(candidate, target):
    try:
        a, b = urlsplit(candidate), urlsplit(target)
        port = lambda u: u.port or (443 if u.scheme == "https" else 80)
        return (a.scheme, a.hostname, port(a)) == (b.scheme, b.hostname, port(b)) and not a.username
    except ValueError:
        return False


def isolated_env(work):
    home = Path(work) / "process-home"
    home.mkdir(parents=True, exist_ok=True)
    config = home / ".config" / "nuclei"
    config.mkdir(parents=True, exist_ok=True)
    (config / ".nuclei-ignore").write_text("tags: []\nfiles: []\n")
    # Nuclei on macOS also uses the platform config directory.
    mac = home / "Library" / "Application Support" / "nuclei"
    mac.mkdir(parents=True, exist_ok=True)
    (mac / ".nuclei-ignore").write_text("tags: []\nfiles: []\n")
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMPDIR", "LANG") if k in os.environ}
    env.update({"HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_CACHE_HOME": str(home / ".cache"), "NO_COLOR": "1"})
    for provider in ("PUBLIC", "GITHUB", "GITLAB", "AWS", "AZURE"):
        env["DISABLE_NUCLEI_TEMPLATES_%s_DOWNLOAD" % provider] = "true"
    return env


class Publisher:
    """Publication uses structural whitelists; this is a final address/secret scrub."""
    def __init__(self, target, extra=()):
        host = urlsplit(target).hostname or ""
        self.secrets = sorted({x for x in [target, host, *extra] if x}, key=len, reverse=True)

    def text(self, value):
        value = str(value)
        for _ in range(3):
            decoded = unquote(value)
            if decoded == value:
                break
            value = decoded
        for secret in self.secrets:
            value = re.sub(re.escape(secret), ALIAS, value, flags=re.I)
            for separator in ("_", "-"):
                value = value.replace(secret.replace(".", separator), "target-a")
        value = re.sub(r"\b(?:\d{1,3}[._-]){3}\d{1,3}\b", "target-a", value)
        # IPv6 candidates are validated, so timestamps and ordinary text survive.
        def ipv6(match):
            token = match.group(0).strip("[]")
            try:
                ipaddress.IPv6Address(token.split("%")[0])
                return "target-a"
            except ValueError:
                return match.group(0)
        value = re.sub(r"\[?[0-9a-fA-F:]*:[0-9a-fA-F:%]*:[0-9a-fA-F:%]+\]?", ipv6, value)
        # Mask every URL host, userinfo, query and fragment, including unrelated hosts.
        def url(match):
            try:
                u = urlsplit(match.group(0))
                return u.scheme + "://" + ALIAS + self.path(u.path)
            except ValueError:
                return "[地址已脱敏]"
        value = re.sub(r"https?://[^\s<>\"'`]+", url, value)
        value = re.sub(r"(?i)\b(?:bearer|basic)\s+[A-Za-z0-9+/_.=-]+", "[凭据已移除]", value)
        value = re.sub(r"(?i)((?:password|passwd|secret|token|api[-_]?key|authorization|cookie)\s*[:=]\s*)[^\s,;]+",
                       r"\1[已移除]", value)
        value = re.sub(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b", "[凭据已移除]", value)
        value = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b", "[凭据已移除]", value)
        return value

    def path(self, value):
        path = urlsplit(str(value)).path
        # Arbitrary path segments can contain customer IDs or secrets. Publish shape only.
        safe = re.sub(r"[^/a-zA-Z0-9._-]", "_", path)
        safe = re.sub(r"[a-zA-Z0-9_-]{24,}", "[segment]", safe)
        for secret in self.secrets:
            safe = safe.replace(secret, "target-a")
        return safe[:240] or "/"

    def clean(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.clean(x) for x in value]
        if isinstance(value, dict):
            return {self.text(k): self.clean(v) for k, v in value.items()}
        return value


if __name__ == "__main__":
    assert target_url("https://example.invalid") == "https://example.invalid/"
    assert not same_origin("https://other.invalid/", "https://example.invalid/")
    print(SCHEMA)
