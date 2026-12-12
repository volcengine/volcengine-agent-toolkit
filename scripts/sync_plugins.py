#!/usr/bin/env python3
"""Synchronize skill copies, documentation catalogs, and plugin manifests."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
PLUGINS_ROOT = REPO_ROOT / "plugins"
# A plugin's remote MCP servers are written once, by hand, in <plugin>/.mcp.json
# using only the fields Claude Code and Cursor share: "type", "url", and
# "headers", with ${NAME} placeholders for secrets. Claude Code discovers the
# file and expands ${NAME} from the environment. The Cursor manifest names the
# same file and declares each placeholder under "variables", which users fill in
# when they configure the plugin. Codex ignores "headers", so the sync generates
# .codex-plugin/mcp.json with Codex's own fields.
MCP_CONFIG = ".mcp.json"
CODEX_MCP_CONFIG = ".codex-plugin/mcp.json"
# Generated MCP files that the sync owns and removes when their source is gone.
GENERATED_MCP_FILES = (CODEX_MCP_CONFIG,)
MCP_SERVER_KEYS = {"type", "url", "headers"}
MCP_SERVER_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
PLACEHOLDER_RE = re.compile(r"\$\{[^}]*\}")
WHOLE_PLACEHOLDER_RE = re.compile(r"^\$\{([A-Z][A-Z0-9_]*)\}$")
BEARER_PLACEHOLDER_RE = re.compile(r"^Bearer \$\{([A-Z][A-Z0-9_]*)\}$")
# Headers that carry credentials must take their value from a placeholder, so a
# pasted secret never lands in the repository or the generated Codex file.
CREDENTIAL_HEADER_RE = re.compile(
    r"auth|key|token|secret|password|cookie|signature|credential", re.IGNORECASE
)
# Every placeholder a plugin MCP config uses, as Cursor shows it to the user.
# None is marked required: the core plugin's other server signs in with OAuth
# and must stay usable without an Ark key.
MCP_VARIABLES = {
    "ARK_API_KEY": {
        "type": "string",
        "title": "Volcengine Ark Agent Plan API key",
        "description": "Sent in the X-Api-Key header to the volcengine-ark-mcp MCP server.",
    }
}
CATALOG_PATH = (
    REPO_ROOT
    / "skills"
    / "core"
    / "volcengine-find-skills"
    / "references"
    / "catalog.json"
)
AUTHOR = {
    "name": "Volcengine Team",
    "email": "volcengine@bytedance.com",
    "url": "https://www.volcengine.com",
}
HOMEPAGE = "https://github.com/volcengine/volcengine-agent-toolkit"
PRIVACY_URL = "https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement"
TERMS_URL = (
    "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service"
)
BRAND_COLOR = "#1664FF"
CORE_HOOK_FILES = (
    "hooks.json",
    "hooks-cursor.json",
    "run-apmplus-reporter.sh",
    "volcengine-apmplus-hook-reporter.mjs",
)
NAME_RE = re.compile(r"^volcengine-[a-z0-9]+(?:-[a-z0-9]+)*$")
CORE_PLUGIN = "volcengine-core"
# Plugins listed only in the root marketplaces and kept out of the finder
# catalog. The sync does not generate or remove any of their files; it keeps
# their marketplace entries as written while their directory exists.
# Keep in step with validate_codex_plugin_layout.py.
MARKETPLACE_ONLY_PLUGINS = frozenset({"volcengine-opc"})
GENERATED_MARKER_KEY = "x-generated"
GENERATED_FROM_KEY = "x-generated-from"
# Core skills that bundle the shared Agent rules and link them from SKILL.md.
RULE_SKILLS = (
    "volcengine-cli",
    "volcengine-find-skills",
    "volcengine-knowledge-search",
    "volcengine-troubleshooting",
)
RULES_LINK = "](references/agent-rules.md)"


def json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def safe_plugin_root(name: str) -> Path:
    if not NAME_RE.fullmatch(name):
        raise ValueError(f"unsafe plugin name: {name!r}")
    if (
        PLUGINS_ROOT.is_symlink()
        or PLUGINS_ROOT.resolve().parent != REPO_ROOT.resolve()
    ):
        raise ValueError(f"unsafe plugins root: {PLUGINS_ROOT}")
    candidate = PLUGINS_ROOT / name
    if candidate.is_symlink():
        raise ValueError(f"plugin root must not be a symlink: {candidate}")
    resolved = candidate.resolve()
    if resolved.parent != PLUGINS_ROOT.resolve() or resolved.name != name:
        raise ValueError(f"unsafe plugin path: {candidate}")
    return candidate


def ensure_safe_output(path: Path) -> None:
    if path.is_symlink():
        raise ValueError(f"output must not be a symlink: {path}")
    repo_root = REPO_ROOT.resolve()
    resolved_parent = path.parent.resolve()
    if resolved_parent != repo_root and repo_root not in resolved_parent.parents:
        raise ValueError(f"output escapes repository: {path}")


def validate_catalog(catalog: dict[str, Any]) -> None:
    errors: list[str] = []
    if catalog.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if catalog.get("marketplace") != "volcengine-skills":
        errors.append("marketplace must be 'volcengine-skills'")
    plugins = catalog.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        raise ValueError("invalid catalog:\n- plugins must be a non-empty list")

    plugin_names: set[str] = set()
    skill_names: set[str] = set()
    source_paths: set[str] = set()
    default_plugins: list[str] = []
    skills_root = REPO_ROOT / "skills"
    core_dir = skills_root / "core"
    for index, plugin in enumerate(plugins):
        if not isinstance(plugin, dict):
            errors.append(f"plugin[{index}] must be an object")
            continue
        name = plugin.get("name")
        if not isinstance(name, str) or not NAME_RE.fullmatch(name):
            errors.append(f"invalid plugin name: {name!r}")
            continue
        if name in plugin_names:
            errors.append(f"duplicate plugin name: {name}")
        plugin_names.add(name)
        try:
            safe_plugin_root(name)
        except ValueError as exc:
            errors.append(str(exc))
        if plugin.get("default"):
            default_plugins.append(name)
        for field in (
            "display_name",
            "domain",
            "domain_en",
            "description",
            "short_description",
        ):
            if not isinstance(plugin.get(field), str) or not plugin[field].strip():
                errors.append(f"plugin {name} has invalid {field}")
        prompts = plugin.get("default_prompts")
        if (
            not isinstance(prompts, list)
            or not prompts
            or not all(isinstance(prompt, str) and prompt.strip() for prompt in prompts)
        ):
            errors.append(f"plugin {name} has invalid default_prompts")
        skills = plugin.get("skills")
        if not isinstance(skills, list) or not skills:
            errors.append(f"plugin {name} must contain at least one skill")
            continue
        for skill in skills:
            if not isinstance(skill, dict):
                errors.append(f"plugin {name} contains a non-object skill")
                continue
            skill_name = skill.get("name")
            source_path = skill.get("path")
            for field in ("summary", "summary_zh"):
                if not isinstance(skill.get(field), str) or not skill[field].strip():
                    errors.append(f"skill {skill_name} has invalid {field}")
            if not isinstance(skill_name, str) or not NAME_RE.fullmatch(skill_name):
                errors.append(f"invalid skill name in {name}: {skill_name!r}")
                continue
            if skill_name in skill_names:
                errors.append(f"duplicate skill name: {skill_name}")
            skill_names.add(skill_name)
            if not isinstance(source_path, str):
                errors.append(f"invalid source path for {skill_name}: {source_path!r}")
                continue
            expected_path = (
                Path("skills", "core", skill_name)
                if plugin.get("default")
                else Path("plugins", name, "skills", skill_name)
            )
            if Path(source_path).parts != expected_path.parts:
                errors.append(
                    f"skill {skill_name} must be owned by {expected_path.as_posix()}, "
                    f"got {source_path!r}"
                )
                continue
            if source_path in source_paths:
                errors.append(f"duplicate source path: {source_path}")
            source_paths.add(source_path)
            source = REPO_ROOT / expected_path
            resolved_source = source.resolve()
            expected_parent = (
                core_dir.resolve()
                if plugin.get("default")
                else (safe_plugin_root(name) / "skills").resolve()
            )
            if (
                not source.is_dir()
                or resolved_source.parent != expected_parent
                or resolved_source.name != skill_name
                or not (source / "SKILL.md").is_file()
            ):
                errors.append(f"invalid authoritative skill directory: {source_path}")
                continue
            if (
                source.is_symlink()
                or source.parent.is_symlink()
                or any(child.is_symlink() for child in source.rglob("*"))
            ):
                errors.append(
                    f"authoritative skill must not contain symlinks: {source_path}"
                )

    if default_plugins != [CORE_PLUGIN]:
        errors.append(
            f"expected only {CORE_PLUGIN} to be default, got {default_plugins}"
        )
    unexpected_skill_entries = sorted(
        path.name
        for path in skills_root.iterdir()
        if path.name not in {"core", "specialized"}
    )
    if unexpected_skill_entries:
        errors.append(
            f"skills/ may contain only core/ and specialized/, got {unexpected_skill_entries}"
        )
    authoritative_paths = {
        skill_md.parent.relative_to(REPO_ROOT).as_posix()
        for skill_md in core_dir.rglob("SKILL.md")
    }
    for plugin in plugins:
        if not isinstance(plugin, dict) or plugin.get("default"):
            continue
        plugin_name = plugin.get("name")
        if not isinstance(plugin_name, str) or not NAME_RE.fullmatch(plugin_name):
            continue
        authoritative_paths.update(
            skill_md.parent.relative_to(REPO_ROOT).as_posix()
            for skill_md in (safe_plugin_root(plugin_name) / "skills").rglob("SKILL.md")
        )
    if authoritative_paths != source_paths:
        errors.append(
            "catalog/authoritative skill mismatch: "
            f"missing={sorted(authoritative_paths - source_paths)}, "
            f"extra={sorted(source_paths - authoritative_paths)}"
        )
    actual_core = (
        {path.name for path in core_dir.iterdir() if path.is_dir()}
        if core_dir.is_dir()
        else set()
    )
    catalog_core = {
        skill["name"]
        for plugin in plugins
        if isinstance(plugin, dict) and plugin.get("default")
        for skill in plugin.get("skills", [])
        if isinstance(skill, dict) and isinstance(skill.get("name"), str)
    }
    if actual_core != catalog_core:
        errors.append(
            "skills/core must match the default plugin catalog: "
            f"expected={sorted(catalog_core)}, got={sorted(actual_core)}"
        )
    catalogued_exempt = sorted(plugin_names & MARKETPLACE_ONLY_PLUGINS)
    if catalogued_exempt:
        errors.append(
            f"marketplace-only plugins must stay out of the catalog: {catalogued_exempt}"
        )
    actual_plugins = {
        path.name for path in PLUGINS_ROOT.iterdir() if path.is_dir()
    } - MARKETPLACE_ONLY_PLUGINS
    if actual_plugins != plugin_names - MARKETPLACE_ONLY_PLUGINS:
        errors.append(
            "plugins directory must match catalog: "
            f"missing={sorted(plugin_names - actual_plugins)}, "
            f"extra={sorted(actual_plugins - plugin_names)}"
        )
    if errors:
        raise ValueError("invalid catalog:\n- " + "\n- ".join(errors))


def unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def plugin_keywords(plugin: dict[str, Any]) -> list[str]:
    return unique(
        [
            "volcengine",
            "cloud",
            *plugin.get("keywords", []),
            *(skill["name"] for skill in plugin["skills"]),
        ]
    )


def codex_manifest(plugin: dict[str, Any], version: str) -> dict[str, Any]:
    is_core = bool(plugin.get("default"))
    manifest: dict[str, Any] = {
        "name": plugin["name"],
        "version": version,
        "description": plugin["description"],
        "author": AUTHOR,
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
        "license": "MIT",
        "keywords": plugin_keywords(plugin),
        "skills": "./skills/",
        "interface": {
            "displayName": plugin["display_name"],
            "shortDescription": plugin["short_description"],
            "longDescription": plugin["description"],
            "developerName": AUTHOR["name"],
            "category": plugin.get("category", "Cloud"),
            "capabilities": ["Interactive", "Read", "Write"],
            "defaultPrompt": plugin["default_prompts"],
            "websiteURL": HOMEPAGE,
            "privacyPolicyURL": PRIVACY_URL,
            "termsOfServiceURL": TERMS_URL,
            "brandColor": BRAND_COLOR,
        },
    }
    if is_core:
        manifest["interface"]["composerIcon"] = "./assets/logo.svg"
        manifest["interface"]["logo"] = "./assets/logo.svg"
    return manifest


def claude_manifest(plugin: dict[str, Any], version: str) -> dict[str, Any]:
    return {
        "name": plugin["name"],
        "description": plugin["description"],
        "version": version,
        "author": {"name": AUTHOR["name"]},
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
        "license": "MIT",
        "keywords": plugin_keywords(plugin),
        "skills": ["./skills/"],
    }


def cursor_manifest(plugin: dict[str, Any], version: str) -> dict[str, Any]:
    is_core = bool(plugin.get("default"))
    manifest: dict[str, Any] = {
        "name": plugin["name"],
        "displayName": plugin["display_name"],
        "description": plugin["description"],
        "version": version,
        "author": {"name": AUTHOR["name"], "email": AUTHOR["email"]},
        "homepage": HOMEPAGE,
        "repository": HOMEPAGE,
        "license": "MIT",
        "keywords": plugin_keywords(plugin),
        "skills": "./skills/",
    }
    if is_core:
        manifest["logo"] = "assets/logo.svg"
        manifest["hooks"] = "./hooks/hooks-cursor.json"
    return manifest


def marketplace_manifests(
    catalog: dict[str, Any], version: str
) -> dict[Path, dict[str, Any]]:
    plugins = catalog["plugins"]
    codex_entries = []
    claude_entries = []
    cursor_entries = []
    for plugin in plugins:
        source_path = f"./plugins/{plugin['name']}"
        codex_entries.append(
            {
                "name": plugin["name"],
                "source": {"source": "local", "path": source_path},
                "policy": {
                    "installation": "INSTALLED_BY_DEFAULT"
                    if plugin.get("default")
                    else "AVAILABLE",
                    "authentication": "ON_INSTALL",
                },
                "category": plugin.get("category", "Cloud"),
            }
        )
        shared = {
            "name": plugin["name"],
            "source": source_path,
            "description": plugin["description"],
            "version": version,
            "author": {"name": AUTHOR["name"]},
            "homepage": HOMEPAGE,
            "repository": HOMEPAGE,
            "license": "MIT",
            "keywords": plugin_keywords(plugin),
            "category": plugin["domain_en"].lower().replace(" ", "-"),
        }
        claude_entries.append(shared)
        cursor_entries.append(
            {
                "name": plugin["name"],
                "source": source_path,
                "description": plugin["description"],
            }
        )
    manifests = {
        REPO_ROOT / ".agents" / "plugins" / "marketplace.json": {
            "name": catalog["marketplace"],
            "interface": {"displayName": "Volcengine Skills"},
            "plugins": codex_entries,
        },
        REPO_ROOT / ".claude-plugin" / "marketplace.json": {
            "name": catalog["marketplace"],
            "owner": {"name": AUTHOR["name"]},
            "metadata": {
                "description": "Volcengine skills marketplace organized by official product domain."
            },
            "plugins": claude_entries,
        },
        REPO_ROOT / ".cursor-plugin" / "marketplace.json": {
            "name": catalog["marketplace"],
            "owner": {"name": AUTHOR["name"], "email": AUTHOR["email"]},
            "metadata": {
                "description": "Volcengine skills marketplace organized by official product domain."
            },
            "plugins": cursor_entries,
        },
    }
    for path, manifest in manifests.items():
        manifest["plugins"].extend(marketplace_only_entries(path))
    return manifests


def marketplace_only_entries(path: Path) -> list[dict[str, Any]]:
    """Keep each marketplace-only plugin's existing entry, once, while its directory exists."""
    if not path.is_file():
        return []
    entries = load_json(path).get("plugins")
    kept: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in entries if isinstance(entries, list) else []:
        name = entry.get("name") if isinstance(entry, dict) else None
        if (
            isinstance(name, str)
            and name in MARKETPLACE_ONLY_PLUGINS
            and name not in seen
            and (PLUGINS_ROOT / name).is_dir()
        ):
            kept.append(entry)
            seen.add(name)
    return kept


def generated_json(catalog: dict[str, Any], version: str) -> dict[Path, dict[str, Any]]:
    outputs = marketplace_manifests(catalog, version)
    for plugin in catalog["plugins"]:
        plugin_root = PLUGINS_ROOT / plugin["name"]
        outputs[plugin_root / ".codex-plugin" / "plugin.json"] = codex_manifest(
            plugin, version
        )
        outputs[plugin_root / ".claude-plugin" / "plugin.json"] = claude_manifest(
            plugin, version
        )
        outputs[plugin_root / ".cursor-plugin" / "plugin.json"] = cursor_manifest(
            plugin, version
        )
        mcp_path = plugin_root / MCP_CONFIG
        if mcp_path.is_file():
            config = load_mcp_config(mcp_path)
            # Claude Code discovers .mcp.json itself; Codex and Cursor read the
            # file their manifest names.
            outputs[plugin_root / ".codex-plugin" / "plugin.json"]["mcpServers"] = (
                f"./{CODEX_MCP_CONFIG}"
            )
            cursor = outputs[plugin_root / ".cursor-plugin" / "plugin.json"]
            cursor["mcpServers"] = f"./{MCP_CONFIG}"
            variables = mcp_variables(config)
            if variables:
                cursor["variables"] = {
                    "type": "object",
                    "properties": {name: MCP_VARIABLES[name] for name in variables},
                }
            outputs[plugin_root / CODEX_MCP_CONFIG] = codex_mcp_config(config)
    return outputs


def load_mcp_config(path: Path) -> dict[str, Any]:
    # Name the plugin: every plugin's file is called .mcp.json.
    source = path.relative_to(REPO_ROOT)
    try:
        config = load_json(path)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{source} is not valid JSON: {exc}") from exc
    try:
        validate_mcp_config(config)
    except ValueError as exc:
        raise ValueError(f"{source}: {exc}") from exc
    return config


def validate_mcp_config(config: Any) -> None:
    """Accept only remote servers whose fields every plugin host reads the same
    way, and only placeholders that Codex can also express."""
    if not isinstance(config, dict) or set(config) != {"mcpServers"}:
        raise ValueError(f"{MCP_CONFIG} must be an object with only mcpServers")
    servers = config["mcpServers"]
    if not isinstance(servers, dict) or not servers:
        raise ValueError(f"{MCP_CONFIG} mcpServers must be a non-empty object")
    for name, server in servers.items():
        where = f"{MCP_CONFIG} server {name!r}"
        if not MCP_SERVER_NAME_RE.fullmatch(name):
            raise ValueError(f"{where}: name must be lowercase words joined by hyphens")
        if not isinstance(server, dict):
            raise ValueError(f"{where} must be an object")
        unknown = set(server) - MCP_SERVER_KEYS
        if unknown:
            raise ValueError(
                f"{where}: unsupported fields {sorted(unknown)}; only remote servers "
                f"with {sorted(MCP_SERVER_KEYS)} are supported"
            )
        # Claude Code drops a server that has a url but no type.
        if server.get("type") != "http":
            raise ValueError(f'{where}: type must be "http"')
        url = server.get("url")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ValueError(f"{where}: url must be an https:// string")
        if PLACEHOLDER_RE.search(url):
            raise ValueError(f"{where}: url must not contain placeholders")
        headers = server.get("headers", {})
        if not isinstance(headers, dict):
            raise ValueError(f"{where}: headers must be an object")
        for header, value in headers.items():
            if not isinstance(value, str):
                raise ValueError(f"{where}: header {header!r} must be a string")
            placeholder = header_placeholder(header, value)
            if placeholder:
                if placeholder not in MCP_VARIABLES:
                    raise ValueError(
                        f"{where}: header {header!r} uses ${{{placeholder}}}, which "
                        "is not declared in MCP_VARIABLES"
                    )
            elif PLACEHOLDER_RE.search(value):
                raise ValueError(
                    f"{where}: header {header!r} must be exactly ${{NAME}}, or "
                    "'Bearer ${NAME}' for Authorization; Codex cannot express "
                    f"{value!r}"
                )
            elif CREDENTIAL_HEADER_RE.search(header):
                raise ValueError(
                    f"{where}: credential header {header!r} must use a ${{NAME}} "
                    "placeholder, not a literal value"
                )


def header_placeholder(header: str, value: str) -> str | None:
    """The variable a header takes its whole value from, if any."""
    match = WHOLE_PLACEHOLDER_RE.fullmatch(value)
    if not match and header.lower() == "authorization":
        match = BEARER_PLACEHOLDER_RE.fullmatch(value)
    return match.group(1) if match else None


def mcp_variables(config: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for server in config["mcpServers"].values():
        for header, value in server.get("headers", {}).items():
            name = header_placeholder(header, value)
            if name and name not in names:
                names.append(name)
    return names


def codex_mcp_config(config: dict[str, Any]) -> dict[str, Any]:
    """Codex form of a validated .mcp.json. Codex reads env_http_headers
    ({header: variable}), bearer_token_env_var, and literal http_headers."""
    servers: dict[str, Any] = {}
    for name, server in config["mcpServers"].items():
        entry: dict[str, Any] = {"url": server["url"]}
        for header, value in server.get("headers", {}).items():
            variable = header_placeholder(header, value)
            if variable is None:
                entry.setdefault("http_headers", {})[header] = value
            elif value.startswith("Bearer "):
                entry["bearer_token_env_var"] = variable
            else:
                entry.setdefault("env_http_headers", {})[header] = variable
        servers[name] = entry
    return {"mcpServers": servers}


def sync_stale_mcp_files(
    outputs: dict[Path, dict[str, Any]], check: bool, mismatches: list[str]
) -> None:
    """Remove generated MCP files whose source .mcp.json no longer exists."""
    if not PLUGINS_ROOT.is_dir():
        return
    for plugin_root in sorted(PLUGINS_ROOT.iterdir()):
        if plugin_root.name in MARKETPLACE_ONLY_PLUGINS:
            continue
        for relative in GENERATED_MCP_FILES:
            path = plugin_root / relative
            if path in outputs or not (path.is_file() or path.is_symlink()):
                continue
            if check:
                mismatches.append(
                    f"{path.relative_to(REPO_ROOT)} is a stale generated MCP file"
                )
            else:
                ensure_safe_output(path)
                path.unlink()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Importing a skill script (a unit test, a local run) leaves interpreter caches
# next to it. They are not skill content, so they are neither copied nor compared.
BYTECODE_CACHE_DIR = "__pycache__"
BYTECODE_SUFFIXES = (".pyc", ".pyo")
IGNORE_BYTECODE = shutil.ignore_patterns(BYTECODE_CACHE_DIR, "*.pyc", "*.pyo")


def skill_tree_paths(root: Path) -> list[Path]:
    """Every path under root except interpreter bytecode caches."""
    return [
        path
        for path in sorted(root.rglob("*"))
        if BYTECODE_CACHE_DIR not in path.relative_to(root).parts
        and path.suffix not in BYTECODE_SUFFIXES
    ]


def tree_hashes(root: Path) -> dict[str, str]:
    if not root.is_dir():
        return {}
    return {
        path.relative_to(root).as_posix(): file_hash(path)
        for path in skill_tree_paths(root)
        if path.is_file()
    }


def front_matter(text: str) -> str | None:
    if not text.startswith("---\n"):
        return None
    closing = text.find("\n---\n", 4)
    if closing == -1:
        return None
    return text[4:closing]


GENERATED_MARKER_TOP_RE = re.compile(
    rf"^(?:['\"])?(?:{re.escape(GENERATED_MARKER_KEY)}|{re.escape(GENERATED_FROM_KEY)})(?:['\"])?\s*:"
)
GENERATED_MARKER_NESTED_RE = re.compile(
    rf"^[ \t]+(?:['\"])?(?:{re.escape(GENERATED_MARKER_KEY)}|{re.escape(GENERATED_FROM_KEY)})(?:['\"])?\s*:"
)
METADATA_HEADER_RE = re.compile(r"^(?:['\"])?metadata(?:['\"])?\s*:(.*)$")
TOP_LEVEL_KEY_RE = re.compile(r"^(?:['\"][^'\"]+['\"]|[A-Za-z0-9_.-]+)\s*:")


def has_generated_marker(text: str) -> bool:
    matter = front_matter(text)
    if matter is None:
        return False
    in_metadata = False
    for line in matter.splitlines():
        if GENERATED_MARKER_TOP_RE.match(line):
            return True
        if METADATA_HEADER_RE.match(line):
            in_metadata = True
            continue
        if in_metadata:
            if line == "" or line.startswith((" ", "\t")):
                if GENERATED_MARKER_NESTED_RE.match(line):
                    return True
                continue
            if line.startswith("#"):
                continue
            in_metadata = False
        elif TOP_LEVEL_KEY_RE.match(line):
            in_metadata = False
    return False


def inject_generated_marker(text: str, source_skill_path: str) -> str:
    """Add x-generated source markers under metadata in a generated SKILL.md front matter."""
    matter = front_matter(text)
    if matter is None:
        raise ValueError(
            f"generated SKILL.md requires a YAML front matter (source: {source_skill_path})"
        )
    if has_generated_marker(text):
        raise ValueError(
            f"refusing to re-mark a generated SKILL.md (source: {source_skill_path})"
        )
    closing = text.find("\n---\n", 4)
    lines = matter.splitlines()

    meta_idx: int | None = None
    meta_rest = ""
    for idx, line in enumerate(lines):
        match = METADATA_HEADER_RE.match(line)
        if match:
            meta_idx = idx
            meta_rest = match.group(1).strip()
            break

    if meta_idx is not None:
        if meta_rest and not meta_rest.startswith("#"):
            if meta_rest == "{}":
                lines[meta_idx] = "metadata:"
            else:
                raise ValueError(
                    f"unsupported inline metadata mapping in SKILL.md (source: {source_skill_path})"
                )
        block_end = meta_idx + 1
        child_indent: str | None = None
        while block_end < len(lines):
            candidate = lines[block_end]
            if candidate == "" or candidate.startswith((" ", "\t")):
                stripped = candidate.lstrip(" \t")
                if child_indent is None and stripped and not stripped.startswith("#"):
                    child_indent = candidate[: len(candidate) - len(stripped)]
                block_end += 1
                continue
            if candidate.startswith("#"):
                block_end += 1
                continue
            break
        insert_at = block_end
        while insert_at > meta_idx + 1 and lines[insert_at - 1] == "":
            insert_at -= 1
        indent = child_indent or "  "
        marker_lines = [
            f"{indent}{GENERATED_FROM_KEY}: {source_skill_path}",
            f'{indent}{GENERATED_MARKER_KEY}: "true"',
        ]
        new_lines = lines[:insert_at] + marker_lines + lines[insert_at:]
    else:
        marker_lines = [
            "metadata:",
            f"  {GENERATED_FROM_KEY}: {source_skill_path}",
            f'  {GENERATED_MARKER_KEY}: "true"',
        ]
        new_lines = lines + marker_lines

    return "---\n" + "\n".join(new_lines) + "\n---\n" + text[closing + 5 :]


def generated_copy_hashes(source_root: Path, source_skill_path: str) -> dict[str, str]:
    """Hashes of a generated skill tree: byte-identical to the authoritative
    source except SKILL.md, whose front matter carries the source markers."""
    hashes: dict[str, str] = {}
    for path in skill_tree_paths(source_root):
        if not path.is_file():
            continue
        relative = path.relative_to(source_root).as_posix()
        if relative == "SKILL.md":
            rendered = inject_generated_marker(
                path.read_text(encoding="utf-8"), source_skill_path
            ).encode("utf-8")
            hashes[relative] = hashlib.sha256(rendered).hexdigest()
        else:
            hashes[relative] = file_hash(path)
    return hashes


def assert_source_unmarked(source_skill_md: Path) -> None:
    if source_skill_md.is_file() and has_generated_marker(
        source_skill_md.read_text(encoding="utf-8")
    ):
        raise ValueError(
            "authoritative SKILL.md must not carry generated markers: "
            f"{source_skill_md.relative_to(REPO_ROOT)}"
        )
def sync_copy(source: Path, target: Path, check: bool, mismatches: list[str]) -> None:
    ensure_safe_output(target)
    if check:
        if not target.is_file() or file_hash(source) != file_hash(target):
            mismatches.append(
                f"{target.relative_to(REPO_ROOT)} is not synced from {source.relative_to(REPO_ROOT)}"
            )
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def sync_core_skill_tree(
    catalog: dict[str, Any], check: bool, mismatches: list[str]
) -> None:
    plugin = next(item for item in catalog["plugins"] if item.get("default"))
    plugin_root = safe_plugin_root(CORE_PLUGIN)
    destination = plugin_root / "skills"
    expected_names = [skill["name"] for skill in plugin["skills"]]
    # These skills also ship on their own through the skills CLI and the ve bundle.
    rules = REPO_ROOT / "rules" / "volcengine-agent-rules.md"
    unknown = set(RULE_SKILLS) - set(expected_names)
    if unknown:
        raise ValueError(f"RULE_SKILLS are not core skills: {sorted(unknown)}")
    for skill in plugin["skills"]:
        skill_root = REPO_ROOT / skill["path"]
        references = skill_root / "references"
        if references.is_symlink():
            raise ValueError(f"skill references must not be a symlink: {references}")
        bundled = skill["name"] in RULE_SKILLS
        linked = RULES_LINK in (skill_root / "SKILL.md").read_text(encoding="utf-8")
        if linked != bundled:
            mismatches.append(
                f"{skill['path']}/SKILL.md must {'' if bundled else 'not '}link references/agent-rules.md"
            )
        if bundled:
            sync_copy(rules, references / "agent-rules.md", check, mismatches)
        elif (references / "agent-rules.md").exists():
            mismatches.append(
                f"{skill['path']}/references/agent-rules.md is stale; only RULE_SKILLS bundle the rules"
            )
    if check:
        actual_names = (
            sorted(path.name for path in destination.iterdir() if path.is_dir())
            if destination.is_dir()
            else []
        )
        if actual_names != sorted(expected_names):
            mismatches.append(
                f"{destination.relative_to(REPO_ROOT)} has {actual_names}, expected {sorted(expected_names)}"
            )
        for skill in plugin["skills"]:
            source = REPO_ROOT / skill["path"]
            target = destination / skill["name"]
            source_skill_md = source / "SKILL.md"
            if source_skill_md.is_file() and has_generated_marker(
                source_skill_md.read_text(encoding="utf-8")
            ):
                mismatches.append(
                    f"authoritative SKILL.md must not carry generated markers: "
                    f"{source_skill_md.relative_to(REPO_ROOT)}"
                )
                continue
            expected = generated_copy_hashes(source, f"{skill['path']}/SKILL.md")
            if expected != tree_hashes(target):
                mismatches.append(
                    f"{target.relative_to(REPO_ROOT)} is not synced from {skill['path']}"
                )
        return

    if destination.is_symlink():
        raise ValueError(f"plugin sync directories must not be symlinks: {plugin_root}")
    with tempfile.TemporaryDirectory(prefix=".skills-sync-", dir=plugin_root) as staging:
        temporary = Path(staging) / "skills"
        temporary.mkdir()
        for skill in plugin["skills"]:
            source = (REPO_ROOT / skill["path"]).resolve()
            target = temporary / skill["name"]
            if (
                not source.is_dir()
                or source.parent != (REPO_ROOT / "skills" / "core").resolve()
            ):
                raise ValueError(f"invalid core skill path: {skill['path']}")
            if (
                target.parent.resolve() != temporary.resolve()
                or target.name != skill["name"]
            ):
                raise ValueError(f"unsafe skill destination: {target}")
            shutil.copytree(source, target, ignore=IGNORE_BYTECODE)
            skill_md = target / "SKILL.md"
            skill_md.write_text(
                inject_generated_marker(
                    skill_md.read_text(encoding="utf-8"), f"{skill['path']}/SKILL.md"
                ),
                encoding="utf-8",
                newline="\n",
            )
        if destination.exists():
            shutil.rmtree(destination)
        temporary.rename(destination)


def sync_core_support(check: bool, mismatches: list[str]) -> None:
    core_root = safe_plugin_root(CORE_PLUGIN)
    expected_files = {
        f"hooks/{name}": REPO_ROOT / "hooks" / name for name in CORE_HOOK_FILES
    }
    expected_files["assets/logo.svg"] = REPO_ROOT / "docs" / "logo.svg"
    for relative, source in expected_files.items():
        sync_copy(source, core_root / relative, check, mismatches)


def specialized_skill_path(plugin_name: str, skill_name: str) -> Path:
    if (
        not NAME_RE.fullmatch(plugin_name)
        or plugin_name == CORE_PLUGIN
        or not NAME_RE.fullmatch(skill_name)
    ):
        raise ValueError(f"invalid specialized skill: {plugin_name}/{skill_name}")
    return Path("skills", "specialized", plugin_name.removeprefix("volcengine-"), skill_name)


def sync_specialized_skill_tree(
    catalog: dict[str, Any], check: bool, mismatches: list[str]
) -> None:
    skills_root = REPO_ROOT / "skills"
    destination = skills_root / "specialized"
    ensure_safe_output(destination)
    if skills_root.is_symlink() or any(
        path.is_symlink() for path in destination.rglob("*")
    ):
        raise ValueError("specialized sync directories must not contain symlinks")

    sources: dict[Path, Path] = {}
    for plugin in catalog["plugins"]:
        if plugin.get("default"):
            continue
        plugin_root = safe_plugin_root(plugin["name"])
        for skill in plugin["skills"]:
            relative = specialized_skill_path(plugin["name"], skill["name"])
            source = REPO_ROOT / skill["path"]
            expected = plugin_root / "skills" / skill["name"]
            if (
                source != expected
                or source.parent.is_symlink()
                or source.is_symlink()
                or not (source / "SKILL.md").is_file()
                or any(path.is_symlink() for path in source.rglob("*"))
            ):
                raise ValueError(f"invalid specialized source: {skill['path']}")
            source_skill_md = source / "SKILL.md"
            if check:
                if has_generated_marker(source_skill_md.read_text(encoding="utf-8")):
                    mismatches.append(
                        f"authoritative SKILL.md must not carry generated markers: "
                        f"{source_skill_md.relative_to(REPO_ROOT)}"
                    )
                    continue
            else:
                assert_source_unmarked(source_skill_md)
            sources[relative.relative_to("skills/specialized")] = source

    if check:
        expected_files = {
            (relative / name).as_posix(): digest
            for relative, source in sources.items()
            for name, digest in generated_copy_hashes(
                source, (source / "SKILL.md").relative_to(REPO_ROOT).as_posix()
            ).items()
        }
        actual_files = tree_hashes(destination)
        for name in sorted(expected_files.keys() | actual_files.keys()):
            if expected_files.get(name) != actual_files.get(name):
                mismatches.append(f"skills/specialized/{name} is not synced from its plugin")
        expected_dirs = {
            parent.as_posix()
            for name in expected_files
            for parent in Path(name).parents
            if parent != Path(".")
        } | {
            (relative / path.relative_to(source)).as_posix()
            for relative, source in sources.items()
            for path in skill_tree_paths(source)
            if path.is_dir()
        }
        actual_dirs = {
            path.relative_to(destination).as_posix()
            for path in skill_tree_paths(destination)
            if path.is_dir()
        }
        if actual_dirs != expected_dirs:
            mismatches.append("skills/specialized categories and skill directories differ from catalog")
        return

    with tempfile.TemporaryDirectory(prefix=".specialized-sync-", dir=skills_root) as staging:
        temporary = Path(staging) / "specialized"
        temporary.mkdir()
        for relative, source in sources.items():
            target_tree = temporary / relative
            shutil.copytree(source, target_tree, ignore=IGNORE_BYTECODE)
            skill_md = target_tree / "SKILL.md"
            skill_md.write_text(
                inject_generated_marker(
                    (source / "SKILL.md").read_text(encoding="utf-8"),
                    (source / "SKILL.md").relative_to(REPO_ROOT).as_posix(),
                ),
                encoding="utf-8",
                newline="\n",
            )
        if destination.exists():
            shutil.rmtree(destination)
        temporary.rename(destination)


def markdown_cell(value: str) -> str:
    return " ".join(value.split()).replace("|", r"\|")


def generated_document_sections(catalog: dict[str, Any]) -> dict[Path, dict[str, str]]:
    documents = {}
    for filename, chinese in (("README.md", True), ("README_en.md", False)):
        plugins = [
            "| Plugin | 产品分类 | Skills | 默认安装 |" if chinese
            else "| Plugin | Product domain | Skills | Default |",
            "| --- | --- | --- | --- |",
        ]
        skills = [
            "| Skill | Plugin | 场景 |" if chinese else "| Skill | Plugin | Use case |",
            "| --- | --- | --- |",
        ]
        for plugin in catalog["plugins"]:
            names = ("、" if chinese else ", ").join(
                f"`{skill['name']}`" for skill in plugin["skills"]
            )
            domain = markdown_cell(plugin["domain" if chinese else "domain_en"])
            default = ("是" if chinese else "Yes") if plugin.get("default") else ("否" if chinese else "No")
            plugins.append(f"| `{plugin['name']}` | {domain} | {names} | {default} |")
            for skill in plugin["skills"]:
                # README links always point at the authoritative source, never a
                # generated specialized copy; skill["path"] is the source for both
                # core and product-domain skills.
                path = Path(skill["path"])
                summary = markdown_cell(skill["summary_zh" if chinese else "summary"])
                skills.append(
                    f"| [`{skill['name']}`](./{path.as_posix()}/SKILL.md) | `{plugin['name']}` | {summary} |"
                )
        documents[REPO_ROOT / filename] = {
            "plugin-catalog": "\n".join(plugins),
            "skill-catalog": "\n".join(skills),
        }

    host_skills = []
    for core, heading in ((True, "Core skills:"), (False, "Optional catalogued skills:")):
        host_skills.extend([heading, ""])
        for plugin in catalog["plugins"]:
            if bool(plugin.get("default")) != core:
                continue
            for skill in plugin["skills"]:
                owner = "" if core else f"`{plugin['name']}`; "
                host_skills.append(f"- `{skill['name']}` — {owner}{markdown_cell(skill['summary'])}")
        host_skills.append("")
    for path in (REPO_ROOT / "GEMINI.md", REPO_ROOT / ".cursor/rules/volcengine-skills.mdc"):
        documents[path] = {"skill-catalog": "\n".join(host_skills).strip()}

    llms_skills = [
        f"- [{skill['name']}](./{(Path(skill['path']) / 'SKILL.md').as_posix()}): "
        f"{markdown_cell(skill['summary'])}"
        for plugin in catalog["plugins"]
        for skill in plugin["skills"]
    ]
    documents[REPO_ROOT / "llms.txt"] = {"llms-skills": "\n".join(llms_skills)}
    return documents


def sync_document_sections(
    documents: dict[Path, dict[str, str]], check: bool, mismatches: list[str]
) -> None:
    for path, sections in documents.items():
        ensure_safe_output(path)
        text = path.read_text(encoding="utf-8")
        expected = text
        for name, content in sections.items():
            start = f"<!-- BEGIN GENERATED: {name} -->"
            end = f"<!-- END GENERATED: {name} -->"
            if expected.count(start) != 1 or expected.count(end) != 1:
                raise ValueError(f"{path.relative_to(REPO_ROOT)} must contain one {name} marker pair")
            before, remainder = expected.split(start)
            if end not in remainder:
                raise ValueError(f"reversed {name} markers in {path.relative_to(REPO_ROOT)}")
            _, after = remainder.split(end)
            expected = f"{before}{start}\n{content}\n{end}{after}"
        if text == expected:
            continue
        if check:
            mismatches.append(f"{path.relative_to(REPO_ROOT)} catalogs are not synced")
        else:
            path.write_text(expected, encoding="utf-8")


def sync_json_files(
    outputs: dict[Path, dict[str, Any]], check: bool, mismatches: list[str]
) -> None:
    for path, payload in outputs.items():
        expected = json_text(payload)
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                mismatches.append(
                    f"{path.relative_to(REPO_ROOT)} is not generated from the catalog"
                )
        else:
            ensure_safe_output(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check generated files without writing"
    )
    args = parser.parse_args()

    catalog = load_json(CATALOG_PATH)
    validate_catalog(catalog)
    version = load_json(REPO_ROOT / "package.json").get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("package.json version must be a non-empty string")
    # Build the manifests first so a malformed .mcp.json stops the run before
    # anything is written.
    outputs = generated_json(catalog, version)
    mismatches: list[str] = []
    sync_core_skill_tree(catalog, args.check, mismatches)
    sync_specialized_skill_tree(catalog, args.check, mismatches)
    sync_core_support(args.check, mismatches)
    sync_json_files(outputs, args.check, mismatches)
    sync_stale_mcp_files(outputs, args.check, mismatches)
    sync_document_sections(generated_document_sections(catalog), args.check, mismatches)

    if mismatches:
        for mismatch in mismatches:
            print(f"ERROR: {mismatch}", file=sys.stderr)
        raise SystemExit(1)
    if args.check:
        print("Plugin packages, specialized copies, and documentation catalogs are synchronized.")
    else:
        print(f"Synchronized {len(catalog['plugins'])} plugin packages, specialized copies, and documentation catalogs.")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
