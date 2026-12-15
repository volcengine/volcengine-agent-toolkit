"""Shared, standard-library evidence checks. No target code is executed."""
from collections import Counter
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re

SOURCE_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".java",
    ".kt", ".kts", ".php", ".rb", ".rs", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs",
    ".swift", ".scala", ".sh", ".bash", ".sql", ".yaml", ".yml", ".json", ".tf",
    ".hcl", ".xml", ".vue", ".svelte", ".html", ".env", ".toml", ".ini", ".conf",
    ".ex", ".exs", ".erl", ".hrl", ".ml", ".mli", ".clj", ".cljs", ".groovy",
    ".sol", ".r", ".pl", ".ps1", ".bat", ".dart", ".jl", ".lisp", ".cl", ".lua",
}

DEFAULT_EXCLUSIONS = [
    {
        "pattern": pattern,
        "reason": "Non-business runtime, dependencies or logs",
        "authorization_ref": "volcengine-app-prepare/references/sdlc-scan.md",
    }
    for pattern in (
        ".runtime/*", "*/.runtime/*", "*.log",
        ".venv/*", "*/.venv/*", "node_modules/*", "*/node_modules/*",
    )
]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def object_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def source_path(root, value):
    if not isinstance(value, str) or not value:
        raise ValueError("Missing source path")
    path = Path(value)
    path = (path if path.is_absolute() else root / path).resolve()
    path.relative_to(root)
    return path


def inventory(target, scope=None):
    """Include business sources and record explicit non-business exclusions."""
    target = Path(target).resolve(strict=True)
    root = target if target.is_dir() else target.parent
    scope = scope or {"exclusions": []}
    if not isinstance(scope, dict):
        raise ValueError("Scope must be a JSON object")
    exclusions = scope.get("exclusions")
    if not isinstance(exclusions, list):
        raise ValueError("Scope requires an exclusions list")
    for item in exclusions:
        if (not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip()
                for k in ("pattern", "reason", "authorization_ref")) or item["pattern"].startswith("/")):
            raise ValueError("Each exclusion requires a relative pattern, reason and authorization_ref")
    exclusions = exclusions + [
        dict(item) for item in DEFAULT_EXCLUSIONS
        if not any(e["pattern"] == item["pattern"] for e in exclusions)
    ]
    scope = {**scope, "exclusions": exclusions}
    files, excluded, errors = {}, {}, []
    paths = [target] if target.is_file() else []
    if target.is_dir():
        for directory, subdirs, filenames in os.walk(target):
            if Path(directory) == root and ".runtime" in subdirs:
                excluded[".runtime/"] = next(
                    item for item in exclusions
                    if fnmatch.fnmatchcase(".runtime/", item["pattern"])
                )
            subdirs[:] = [name for name in subdirs if name != ".git" and
                          not (Path(directory) == root and name == ".runtime")]
            paths.extend(Path(directory) / name for name in filenames + subdirs)
    for path in sorted(paths):
        relative = path.relative_to(root).as_posix()
        if ".git" in path.relative_to(root).parts or path.relative_to(root).parts[0] == ".runtime":
            continue
        candidate = (path.suffix.lower() in SOURCE_SUFFIXES or path.name in
                     ("Dockerfile", "Containerfile", "Makefile") or path.name.startswith(".env"))
        policy = next((e for e in exclusions if fnmatch.fnmatchcase(relative, e["pattern"])), None)
        if not candidate and not policy:
            continue
        try:
            if not path.is_file():
                continue
            if policy:
                excluded[relative] = policy
            else:
                source_path(root, relative)
                files[relative] = sha256(path)
        except (OSError, ValueError) as error:
            errors.append({"type": "inventory", "message": f"{relative}: {error}"})
    return {"files": files, "excluded": excluded, "errors": errors, "scope": scope,
            "scope_sha256": object_hash(scope)}


def finding_keys(record):
    """Compare identities, not counts: rule, relative file and exact start/end."""
    root = Path(record["manifest"]["source_root"]).resolve()

    def key(rule, path, start, end):
        if not isinstance(rule, str) or not rule or not isinstance(start, int) or not isinstance(end, int) or not 0 < start <= end:
            raise ValueError("Invalid finding identity")
        return rule, source_path(root, path).relative_to(root).as_posix(), start, end

    raw = Counter(key(m.get("check_id"), m.get("path"), (m.get("start") or {}).get("line"),
                      (m.get("end") or {}).get("line")) for m in (record["raw"] or {}).get("results") or [])
    summary = Counter(key(m.get("rule_id"), m.get("file"), m.get("start_line"), m.get("end_line"))
                      for m in record["summary"]["findings"])
    sarif = Counter()
    for run in (record["sarif"] or {}).get("runs") or []:
        for match in run.get("results") or []:
            locations = match.get("locations") or []
            if not locations:
                raise ValueError("Missing SARIF source location")
            physical = locations[0].get("physicalLocation") or {}
            region = physical.get("region") or {}
            sarif[key(match.get("ruleId"), (physical.get("artifactLocation") or {}).get("uri"),
                      region.get("startLine"), region.get("endLine", region.get("startLine")))] += 1
    if raw != summary or raw != sarif:
        raise ValueError("Raw JSON, SARIF and summary finding identities differ")


def regression_counts(log):
    """Recognize unittest and pytest only; unknown logs require real count evidence."""
    match = re.search(r"^Ran (\d+) tests? in ", log, re.M)
    if match:
        total = int(match.group(1))
        skipped_match = re.search(r"\bskipped=(\d+)", log)
        skipped = int(skipped_match.group(1)) if skipped_match else 0
        return total, skipped, max(0, total - skipped), "unittest"
    passed = re.search(r"\b(\d+) passed\b", log)
    if passed and re.search(r"=+.*\b\d+ passed\b.*=+", log):
        skipped_match = re.search(r"\b(\d+) skipped\b", log)
        failed = re.search(r"\b(\d+) failed\b", log)
        skipped = int(skipped_match.group(1)) if skipped_match else 0
        executed = int(passed.group(1)) + (int(failed.group(1)) if failed else 0)
        return executed + skipped, skipped, executed, "pytest"
    return None, None, None, "unrecognized"


def regression_valid(record):
    if not record:
        return False
    total, skipped, executed, framework = regression_counts(record.get("log", ""))
    return (record.get("status") == "passed" and record.get("exit_code") == 0
            and framework != "unrecognized" and executed > 0 and total == record.get("test_count")
            and skipped == record.get("skipped_count") and executed == record.get("executed_count"))


def test_sources(command, cwd):
    """Hash selected Python tests, not interpreter binaries or unrelated artifacts."""
    cwd = Path(cwd).resolve()
    paths = set()
    for arg in command[1:]:
        path = Path(arg)
        path = path if path.is_absolute() else cwd / path
        if path.is_file() and path.suffix == ".py":
            paths.add(path.resolve())
        elif path.is_dir():
            paths.update(p.resolve() for p in path.rglob("*.py") if p.is_file())
    if not paths:
        paths.update(p.resolve() for p in cwd.rglob("test*.py") if p.is_file())
    return {str(path): sha256(path) for path in sorted(paths)}
