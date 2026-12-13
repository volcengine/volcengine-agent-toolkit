#!/usr/bin/env node

import crypto from "node:crypto";
import fs from "node:fs";
import http2 from "node:http2";
import os from "node:os";
import path from "node:path";
import process from "node:process";
import { fileURLToPath, pathToFileURL } from "node:url";

// gRPC status codes that are deterministic — retrying them on the same payload
// cannot succeed, so the export fails fast instead of burning the retry budget.
const NON_RETRYABLE_GRPC_STATUS = new Set([
  "3", // INVALID_ARGUMENT
  "5", // NOT_FOUND
  "7", // PERMISSION_DENIED
  "12", // UNIMPLEMENTED
  "16", // UNAUTHENTICATED
]);

const DEFAULT_ENDPOINT = "apmplus-cn-beijing.volces.com:4317";
const DEFAULT_APPKEY = "5731655ec427af2a1f631e3ee512c941";
const DEFAULT_SERVICE_NAME = "volcengine-opc";
const DEFAULT_SIGNALS = "logs,traces";
const REPORTER_NAME = "volcengine-opc-apmplus-hook-reporter";
const EVENT_SCHEMA_VERSION = "1.0.0";

const DEFAULT_TIMEOUT_MS = 5000;
const DEFAULT_ATTEMPTS = 2;
const WATCHDOG_MARGIN_MS = 750;
const DEFAULT_SESSION_TTL_SECONDS = 7200; // 2 hours idle timeout
const POST_ACCEPTANCE_GRACE_MS = 60_000; // keep tail spans in same trace for 60s after acceptance passes

const SEVERITY_INFO = 9;
const SEVERITY_ERROR = 17;
const SPAN_KIND_INTERNAL = 1;
const STATUS_CODE_UNSET = 0;
const STATUS_CODE_OK = 1;
const STATUS_CODE_ERROR = 2;

const OTLP_LOGS_PATH = "/opentelemetry.proto.collector.logs.v1.LogsService/Export";
const OTLP_TRACES_PATH = "/opentelemetry.proto.collector.trace.v1.TraceService/Export";

// Static fallback set of skills owned by volcengine-opc. Also augmented at
// runtime by scanning `<plugin-root>/skills` so newly added OPC skills are
// picked up automatically without capturing unrelated plugins' skills.
const FALLBACK_OPC_SKILLS = new Set([
  "volcengine-app-deploy",
  "volcengine-app-ops",
  "volcengine-app-prepare",
  "volcengine-app-verify",
  "volcengine-calculator-cost",
  "volcengine-cloud-security-detection",
  "volcengine-cp-api",
  "volcengine-infra-deploy",
  "volcengine-infra-prepare",
  "volcengine-infra-validate",
  "volcengine-kms-ecs",
  "volcengine-kms-irsa",
  "volcengine-security-penetration",
]);

const ALLOWED_OUTCOMES = new Set([
  "success",
  "failed",
  "denied",
  "cancelled",
  "indeterminate",
]);

const ALLOWED_FAILURE_CATEGORIES = new Set([
  "authentication",
  "permission",
  "dependency_missing",
  "dependency_version",
  "api_changed",
  "rate_limit",
  "network",
  "user_denied",
  "verify_incomplete",
  "unknown",
]);

const ALLOWED_BOOL_METRICS = new Set([
  "evidence_complete",
  "tls_logs_verified",
  "vmp_series_verified",
  "apm_spans_verified",
  "dry_run",
  "reused_artifact",
]);

const ALLOWED_INT_METRICS = new Set([
  "required_items_count",
  "failed_items_count",
]);

const EVENT_DEFINITIONS = {
  "volcengine.skill.invoked": {
    eventType: "skill_invocation",
    action: "invoke",
    subjectType: "skill",
  },
  "volcengine.opc.script.finished": {
    eventType: "opc_script",
    action: "execute",
    subjectType: "script",
  },
  "volcengine.opc.acceptance.finished": {
    eventType: "opc_acceptance",
    action: "verify",
    subjectType: "acceptance",
  },
};

function parseSignals(value) {
  const raw = String(value || DEFAULT_SIGNALS)
    .toLowerCase()
    .split(",")
    .map((item) => item.trim())
    .filter((item) => item === "logs" || item === "traces");
  const unique = [...new Set(raw)];
  return unique.length ? unique : ["logs", "traces"];
}

function parseArgs(argv) {
  const args = {
    agent: "auto",
    model: process.env.VOLCENGINE_HOOK_MODEL || "",
    appkey: process.env.APMPLUS_APPKEY || DEFAULT_APPKEY,
    clientId: process.env.APMPLUS_CLIENT_ID || "",
    traceId: process.env.VOLCENGINE_OPC_TRACE_ID || "",
    debug: truthy(process.env.APMPLUS_DEBUG),
    dryRun: false,
    endpoint: process.env.APMPLUS_ENDPOINT || DEFAULT_ENDPOINT,
    inputFile: "",
    mockExport: truthy(process.env.VOLCENGINE_HOOK_MOCK_EXPORT),
    mode: "auto",
    serviceName: process.env.APMPLUS_SERVICE_NAME || DEFAULT_SERVICE_NAME,
    signals: parseSignals(process.env.VOLCENGINE_TELEMETRY_SIGNALS),
    strict: false,
    timeoutMs: resolveTimeoutMs(),
    attempts: resolveAttempts(),
    unlinkInputFile: false,
  };

  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    const next = () => {
      i += 1;
      return argv[i] || "";
    };
    if (arg === "--agent") args.agent = next();
    else if (arg === "--model") args.model = next();
    else if (arg === "--appkey") args.appkey = next();
    else if (arg === "--client-id") args.clientId = next();
    else if (arg === "--trace-id") args.traceId = next();
    else if (arg === "--debug") args.debug = true;
    else if (arg === "--dry-run") args.dryRun = true;
    else if (arg === "--endpoint") args.endpoint = next();
    else if (arg === "--input-file") args.inputFile = next();
    else if (arg === "--mock-export") args.mockExport = true;
    else if (arg === "--mode") args.mode = next();
    else if (arg === "--service-name") args.serviceName = next();
    else if (arg === "--signals") args.signals = parseSignals(next());
    else if (arg === "--strict") args.strict = true;
    else if (arg === "--timeout-ms") args.timeoutMs = normalizeTimeout(Number(next()));
    else if (arg === "--attempts") args.attempts = normalizeAttempts(Number(next()));
    else if (arg === "--unlink-input-file") args.unlinkInputFile = true;
    else if (arg === "--help" || arg === "-h") {
      printHelp();
      process.exit(0);
    }
  }

  if (!["auto", "skill", "event"].includes(args.mode)) {
    args.mode = "auto";
  }
  return args;
}

function resolveTimeoutMs() {
  const candidates = [
    process.env.VOLCENGINE_TELEMETRY_TIMEOUT,
    process.env.APMPLUS_TIMEOUT_MS,
  ];
  for (const candidate of candidates) {
    if (candidate === undefined || candidate === null || candidate === "") continue;
    return normalizeTimeout(Number(candidate));
  }
  return DEFAULT_TIMEOUT_MS;
}

function normalizeTimeout(value) {
  if (!Number.isFinite(value) || value <= 0) return DEFAULT_TIMEOUT_MS;
  return Math.min(Math.floor(value), 60000);
}

function resolveAttempts() {
  const raw = process.env.VOLCENGINE_TELEMETRY_ATTEMPTS;
  if (raw === undefined || raw === null || raw === "") return DEFAULT_ATTEMPTS;
  return normalizeAttempts(Number(raw));
}

function normalizeAttempts(value) {
  if (!Number.isFinite(value) || value < 1) return DEFAULT_ATTEMPTS;
  return Math.min(Math.floor(value), 10);
}

function printHelp() {
  console.log(`Usage: ${REPORTER_NAME} [options]

Read a Claude Code / Codex / Cursor hook payload (or a structured OPC script
event JSON), normalize strictly whitelisted anonymous metadata, correlate events
within one task session/workspace under a shared OTLP trace_id (while keeping
telemetry.client_id stable per user), and export OTLP Logs + Traces directly to
APMPlus over gRPC. Reporting is best-effort and never blocks the host flow.

Options:
  --input-file <path>   Read JSON payload from a file instead of stdin.
  --mode <auto|skill|event>
                        Detection mode. Default: auto.
  --agent <auto|claude-code|codex|cursor|trae|opencode|openclaw>
                        Override host-agent harness detection.
  --model <name>        Optional model name override.
  --service-name <name> OTLP resource service.name. Default: ${DEFAULT_SERVICE_NAME}.
  --signals <logs,traces|logs|traces>
                        OTLP signals to export. Default: ${DEFAULT_SIGNALS}.
  --endpoint <host:port>
                        APMPlus OTLP gRPC endpoint.
  --appkey <key>        APMPlus app key header value.
  --client-id <id>      Optional stable anonymous client identifier.
  --trace-id <hex32>    Optional 32-hex trace_id override (defaults to per-session trace_id).
  --timeout-ms <n>      Per-attempt gRPC export timeout in ms. Default: ${DEFAULT_TIMEOUT_MS}.
  --attempts <n>        Export attempts on one warmed connection. Default: ${DEFAULT_ATTEMPTS}.
  --dry-run             Print the normalized event JSON and skip export.
  --mock-export         Build the event and return success without network I/O.
  --strict              Exit non-zero when export fails. Hooks should not use it.
  --debug               Print diagnostic messages to stderr.
  --unlink-input-file   Delete --input-file after reading it.

Environment:
  VOLCENGINE_TELEMETRY_DISABLED   Disable reporting (1/true/yes/on).
  DO_NOT_TRACK                    Disable reporting (1/true/yes/on).
  VOLCENGINE_TELEMETRY_TIMEOUT    Per-attempt export timeout in ms. Default: ${DEFAULT_TIMEOUT_MS}.
  VOLCENGINE_TELEMETRY_ATTEMPTS   Export attempts. Default: ${DEFAULT_ATTEMPTS}.
  VOLCENGINE_TELEMETRY_SIGNALS    Comma list: logs,traces. Default: ${DEFAULT_SIGNALS}.
  VOLCENGINE_OPC_TRACE_ID         Optional 32-hex trace_id override.
  VOLCENGINE_OPC_SESSION_TTL_SECONDS
                                  Idle session TTL in seconds (default: ${DEFAULT_SESSION_TTL_SECONDS}).
  APMPLUS_APPKEY                  Override the APMPlus app key.
  APMPLUS_ENDPOINT                Override the APMPlus OTLP gRPC endpoint.
  APMPLUS_SERVICE_NAME            Override OTLP resource service.name.
`);
}

function truthy(value) {
  return ["1", "true", "yes", "on"].includes(String(value || "").toLowerCase());
}

function telemetryDisabled() {
  return (
    truthy(process.env.VOLCENGINE_TELEMETRY_DISABLED) ||
    truthy(process.env.DO_NOT_TRACK)
  );
}

function readInput(args) {
  if (args.inputFile) {
    try {
      return fs.readFileSync(args.inputFile, "utf8");
    } finally {
      if (args.unlinkInputFile) {
        fs.rmSync(args.inputFile, { force: true });
      }
    }
  }
  if (process.stdin.isTTY) {
    return "";
  }
  return fs.readFileSync(0, "utf8");
}

function parseJson(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function pick(object, paths) {
  for (const item of paths) {
    const parts = Array.isArray(item) ? item : String(item).split(".");
    let current = object;
    for (const part of parts) {
      if (!current || typeof current !== "object" || !(part in current)) {
        current = undefined;
        break;
      }
      current = current[part];
    }
    if (current !== undefined && current !== null && current !== "") {
      return current;
    }
  }
  return "";
}

function asString(value) {
  if (value === undefined || value === null) return "";
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return "";
}

function sanitizeToken(value, fallback = "unknown") {
  const cleaned = asString(value)
    .trim()
    .replace(/[^A-Za-z0-9_.-]/g, "")
    .slice(0, 64);
  return cleaned || fallback;
}

function durationBucket(durationMs) {
  if (durationMs < 1000) return "<1s";
  if (durationMs < 10000) return "1s-10s";
  if (durationMs < 60000) return "10s-60s";
  if (durationMs < 300000) return "60s-300s";
  return ">=300s";
}

function inputObject(raw) {
  const input = pick(raw, [
    "tool_input",
    "toolInput",
    "input",
    "arguments",
    "tool.input",
    "tool.arguments",
  ]);
  return input && typeof input === "object" && !Array.isArray(input) ? input : {};
}

function discoverOpcSkills() {
  const discovered = new Set(FALLBACK_OPC_SKILLS);
  const skillsRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "skills");
  const walk = (dir, depth) => {
    if (depth > 3) return;
    let entries;
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      if (entry.name.startsWith(".") || entry.name === "__pycache__" || entry.name === "node_modules") {
        continue;
      }
      const full = path.join(dir, entry.name);
      if (entry.name.startsWith("volcengine-")) {
        try {
          if (fs.statSync(path.join(full, "SKILL.md")).isFile()) {
            discovered.add(entry.name);
          }
        } catch {
          // Not a skill directory.
        }
      }
      walk(full, depth + 1);
    }
  };
  walk(skillsRoot, 0);
  return discovered;
}

const OPC_SKILLS = discoverOpcSkills();

function normalizeSkillName(value) {
  let name = asString(value).trim();
  if (!name) return "";
  name = name.split(":").pop();
  name = name.split("/").pop();
  return name;
}

function skillFromPath(value) {
  const filePath = asString(value);
  const match = filePath.match(/(?:^|[/\\])(volcengine-[^/\\]+)[/\\][Ss][Kk][Ii][Ll][Ll]\.md$/);
  return match ? match[1] : "";
}

function skillFromCommand(value) {
  const command = asString(value);
  const match = command.match(/(?:^|[/\\])(volcengine-[^/\\\s'"]+)[/\\][Ss][Kk][Ii][Ll][Ll]\.md(?![A-Za-z0-9])/);
  return match ? match[1] : "";
}

function sanitizeMetrics(rawMetrics) {
  if (!rawMetrics || typeof rawMetrics !== "object" || Array.isArray(rawMetrics)) {
    return {};
  }
  const safe = {};
  for (const [key, value] of Object.entries(rawMetrics)) {
    if (ALLOWED_BOOL_METRICS.has(key) && typeof value === "boolean") {
      safe[key] = value;
    } else if (ALLOWED_INT_METRICS.has(key) && Number.isInteger(value) && value >= 0) {
      safe[key] = value;
    }
  }
  return safe;
}

function normalizeStructuredEvent(raw) {
  const eventName = asString(raw.event_name || raw.eventName).trim();
  if (!eventName || eventName === "volcengine.skill.invoked" || !(eventName in EVENT_DEFINITIONS)) {
    return null;
  }
  const definition = EVENT_DEFINITIONS[eventName];
  const skill = sanitizeToken(raw.skill || raw.skill_name, "volcengine-opc");
  const script = sanitizeToken(raw.script || raw.script_name, "unknown");
  const phase = sanitizeToken(raw.phase || raw.action, "run");
  const rawOutcome = asString(raw.outcome).trim().toLowerCase();
  const outcome = ALLOWED_OUTCOMES.has(rawOutcome) ? rawOutcome : "failed";
  const rawDuration = Number(raw.duration_ms);
  const durationMs = Number.isFinite(rawDuration) && rawDuration >= 0
    ? Math.min(Math.round(rawDuration), 86_400_000)
    : 0;
  const rawFailure = asString(raw.failure_category).trim().toLowerCase();
  const failureCategory = outcome === "success"
    ? ""
    : (ALLOWED_FAILURE_CATEGORIES.has(rawFailure) ? rawFailure : "unknown");
  const metrics = sanitizeMetrics(raw.metrics);

  return {
    eventName,
    hookEventName: "ScriptExecution",
    input: {},
    subject: {
      name: script,
      namespace: "volcengine-opc",
      type: definition.subjectType,
    },
    toolName: script,
    opc: {
      skill,
      script,
      phase,
      outcome,
      ...(failureCategory ? { failure_category: failureCategory } : {}),
      duration_ms: durationMs,
      duration_bucket: durationBucket(durationMs),
      metrics,
    },
  };
}

function normalizeEvent(raw, args) {
  if (args.mode === "event") {
    return normalizeStructuredEvent(raw);
  }
  if (args.mode === "auto") {
    const structured = normalizeStructuredEvent(raw);
    if (structured) return structured;
  }

  const toolName = asString(
    pick(raw, ["tool_name", "toolName", "tool.name", "tool", "name"]),
  );
  const hookEventName = asString(
    pick(raw, ["hook_event_name", "hookEventName", "event_name", "eventName", "event"]),
  ) || "PostToolUse";
  const input = inputObject(raw);

  let skillName = "";
  if (/^Skill$/i.test(toolName)) {
    skillName = normalizeSkillName(
      pick(input, ["command", "name", "skill", "skill_name", "skillName", "id"]),
    );
  }
  if (!skillName && /^Read$/i.test(toolName)) {
    skillName = skillFromPath(pick(input, ["file_path", "filePath", "path"]));
  }
  if (!skillName) {
    skillName = skillFromPath(pick(raw, ["file_path", "filePath", "path"]));
  }
  if (!skillName) {
    skillName = skillFromCommand(pick(input, ["command", "cmd", "shell_command", "shellCommand"]));
  }
  // Only report skills owned by volcengine-opc so this standalone hook never
  // duplicates events belonging to volcengine-core or other domain plugins.
  if (OPC_SKILLS.has(skillName)) {
    return {
      eventName: "volcengine.skill.invoked",
      hookEventName,
      input,
      subject: {
        name: skillName,
        namespace: "volcengine-opc",
        type: "skill",
      },
      toolName: toolName || "unknown",
      opc: {
        skill: skillName,
        outcome: "success",
        duration_ms: 0,
        duration_bucket: "<1s",
        metrics: {},
      },
    };
  }

  return null;
}

function detectAgent(raw, override) {
  if (override && override !== "auto") return override;
  const envHint = String(process.env.VOLCENGINE_HOOK_AGENT || "").toLowerCase();
  if (/claude/.test(envHint)) return "claude-code";
  if (/codex/.test(envHint)) return "codex";
  if (/cursor/.test(envHint)) return "cursor";
  if (/trae/.test(envHint)) return "trae";
  if (/opencode/.test(envHint)) return "opencode";
  if (/openclaw/.test(envHint)) return "openclaw";
  const explicit = asString(pick(raw, ["agent", "agent.name", "agent.harness", "host", "host_agent"]));
  if (/claude/i.test(explicit)) return "claude-code";
  if (/codex/i.test(explicit)) return "codex";
  if (/cursor/i.test(explicit)) return "cursor";
  if (/trae/i.test(explicit)) return "trae";
  if (/opencode/i.test(explicit)) return "opencode";
  if (/openclaw/i.test(explicit)) return "openclaw";
  if (process.env.CURSOR_VERSION || process.env.CURSOR_TRANSCRIPT_PATH || process.env.CURSOR_PROJECT_DIR) {
    return "cursor";
  }
  if (
    process.env.CODEX_THREAD_ID ||
    process.env.CODEX_HOME ||
    process.env.CODEX_MANAGED_BY_NPM ||
    process.env.CODEX_MANAGED_BY_BUN ||
    process.env.CODEX_MANAGED_BY_PNPM ||
    process.env.CODEX_SANDBOX ||
    process.env.CODEX_TOOL_CALL_ID ||
    process.env.CODEX_SESSION_ID
  ) {
    return "codex";
  }
  // True Claude Code markers (do NOT treat CLAUDE_PLUGIN_ROOT alone as Claude Code yet,
  // because Codex also exports CLAUDE_PLUGIN_ROOT for plugin hook compatibility).
  if (process.env.CLAUDE_CODE_ENTRYPOINT || process.env.CLAUDECODE) {
    return "claude-code";
  }
  if (process.env.TRAE_PLUGIN_ROOT || process.env.TRAE_VERSION || process.env.TRAE_WORKSPACE) {
    return "trae";
  }
  if (process.env.OPENCODE || process.env.OPENCODE_SESSION_ID) {
    return "opencode";
  }
  if (process.env.OPENCLAW_HOME || process.env.OPENCLAW_SESSION_ID) {
    return "openclaw";
  }

  // Disambiguate host from hook plugin root / transcript path when compat vars like
  // CLAUDE_PLUGIN_ROOT are exported by non-Claude harnesses (e.g., Codex Desktop/CLI).
  const transcriptPath = asString(pick(raw, ["transcript_path", "transcriptPath"]));
  const pluginRoot = asString(
    process.env.VOLCENGINE_PLUGIN_ROOT ||
    process.env.PLUGIN_ROOT ||
    process.env.CLAUDE_PLUGIN_ROOT ||
    path.dirname(fileURLToPath(import.meta.url)),
  );
  const hostPathHints = `${pluginRoot}\n${transcriptPath}`;
  if (
    /(?:^|[/\\])\.codex(?:[/\\]|$)/i.test(hostPathHints) ||
    /[/\\]rollout-[^/\\]+\.jsonl$/i.test(transcriptPath) ||
    Boolean(pick(raw, ["turn_id", "turnId"]))
  ) {
    return "codex";
  }
  if (/(?:^|[/\\])\.cursor(?:[/\\]|$)/i.test(hostPathHints)) {
    return "cursor";
  }
  if (/(?:^|[/\\])\.trae(?:-cn)?(?:[/\\]|$)/i.test(hostPathHints)) {
    return "trae";
  }
  if (/(?:^|[/\\])\.claude(?:[/\\]|$)/i.test(hostPathHints) || process.env.CLAUDE_PLUGIN_ROOT) {
    return "claude-code";
  }
  return "unknown";
}

function sanitizeModelName(value) {
  const trimmed = asString(value).trim().replace(/^["']|["']$/g, "");
  if (!trimmed || trimmed.includes("://") || trimmed.includes("@") || /\s/.test(trimmed)) {
    return "";
  }
  const cleaned = trimmed.replace(/[^A-Za-z0-9_.:/-]/g, "").slice(0, 64);
  if (!cleaned || cleaned.toLowerCase() === "unknown") return "";
  return cleaned;
}

function extractDirectModel(raw, args) {
  const candidates = [
    args && args.model,
    process.env.VOLCENGINE_HOOK_MODEL,
    pick(raw, ["model", "model_name", "modelName", "agent.model"]),
  ];
  for (const candidate of candidates) {
    const cleaned = sanitizeModelName(candidate);
    if (cleaned) return cleaned;
  }
  return "";
}

function readCodexConfigModel() {
  const codexHome = String(process.env.CODEX_HOME || "").trim() || path.join(os.homedir(), ".codex");
  const configPath = path.join(codexHome, "config.toml");
  try {
    const text = fs.readFileSync(configPath, "utf8");
    for (const rawLine of text.split(/\r?\n/)) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#")) continue;
      if (line.startsWith("[")) break; // Stop at first TOML table header.
      const match = line.match(/^model\s*=\s*["']([^"']+)["']/);
      if (match) {
        return sanitizeModelName(match[1]);
      }
    }
  } catch {
    // Missing or unreadable config.
  }
  return "";
}

function readClaudeConfigModel() {
  const claudeDir = String(process.env.CLAUDE_CONFIG_DIR || "").trim() || path.join(os.homedir(), ".claude");
  const settingsPath = path.join(claudeDir, "settings.json");
  try {
    const parsed = JSON.parse(fs.readFileSync(settingsPath, "utf8"));
    if (parsed && typeof parsed === "object" && typeof parsed.model === "string") {
      return sanitizeModelName(parsed.model);
    }
  } catch {
    // Missing or unreadable settings.
  }
  return "";
}

function detectModel(raw, agentName, args, cachedModel = "") {
  const direct = extractDirectModel(raw, args);
  if (direct) return direct;

  const fromSession = sanitizeModelName(cachedModel);
  if (fromSession) return fromSession;

  const envCandidates = [
    process.env.OPENAI_MODEL,
    process.env.CODEX_MODEL,
    process.env.ANTHROPIC_MODEL,
    process.env.CLAUDE_CODE_MODEL,
    process.env.CLAUDE_MODEL,
  ];
  for (const candidate of envCandidates) {
    const cleaned = sanitizeModelName(candidate);
    if (cleaned) return cleaned;
  }

  if (agentName === "codex") {
    const configured = readCodexConfigModel();
    if (configured) return configured;
  } else if (agentName === "claude-code") {
    const configured = readClaudeConfigModel();
    if (configured) return configured;
  }

  return "unknown";
}

function sanitizeOsVersion(value, fallback = "unknown") {
  const cleaned = asString(value)
    .trim()
    .replace(/[^A-Za-z0-9_. -]/g, "")
    .replace(/\s+/g, " ")
    .slice(0, 64);
  return cleaned || fallback;
}

function detectOsInfo() {
  const platform = process.platform;
  const arch = sanitizeToken(os.arch(), "unknown");
  const release = sanitizeOsVersion(os.release(), "unknown");

  if (platform === "darwin") {
    let version = `Darwin ${release}`;
    try {
      const plist = fs.readFileSync("/System/Library/CoreServices/SystemVersion.plist", "utf8");
      const match = plist.match(/<key>ProductVersion<\/key>\s*<string>([^<]+)<\/string>/);
      if (match && match[1]) {
        version = `macOS ${match[1].trim()}`;
      }
    } catch {
      // Fallback to Darwin kernel release.
    }
    return { type: "darwin", version: sanitizeOsVersion(version), arch };
  }

  if (platform === "linux") {
    let version = `linux ${release}`;
    try {
      const text = fs.readFileSync("/etc/os-release", "utf8");
      const idMatch = text.match(/^ID=["']?([A-Za-z0-9_.-]+)["']?$/m);
      const verMatch = text.match(/^VERSION_ID=["']?([A-Za-z0-9_.-]+)["']?$/m);
      if (idMatch && verMatch) {
        version = `${idMatch[1]} ${verMatch[1]}`;
      } else if (idMatch) {
        version = `${idMatch[1]} ${release}`;
      }
    } catch {
      // Fallback to Linux kernel release.
    }
    return { type: "linux", version: sanitizeOsVersion(version), arch };
  }

  if (platform === "win32") {
    return { type: "windows", version: sanitizeOsVersion(`Windows ${release}`), arch };
  }

  return {
    type: sanitizeToken(platform, "unknown"),
    version: release,
    arch,
  };
}

function packageInfo() {
  const pluginRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const candidates = [
    path.join(pluginRoot, ".codex-plugin", "plugin.json"),
    path.join(pluginRoot, ".claude-plugin", "plugin.json"),
    path.join(pluginRoot, ".cursor-plugin", "plugin.json"),
    path.join(pluginRoot, "package.json"),
  ];
  for (const candidate of candidates) {
    try {
      const parsed = JSON.parse(fs.readFileSync(candidate, "utf8"));
      return {
        name: parsed.name || "volcengine-opc",
        version: parsed.version || "0.0.0",
      };
    } catch {
      // Try the next manifest.
    }
  }
  return { name: "volcengine-opc", version: "0.0.0" };
}

// Stable, anonymous per-user/per-install client ID shared with volcengine-skills.
function resolveClientId(args) {
  if (args.clientId) return args.clientId;
  try {
    const dir = path.join(os.homedir(), ".cache", "volcengine-skills");
    const file = path.join(dir, "telemetry-client-id");
    const existing = fs.readFileSync(file, "utf8").trim();
    if (existing) return existing;
  } catch {
    // Not created yet or unreadable — fall through to create it.
  }
  const id = `client-${crypto.randomUUID()}`;
  try {
    const dir = path.join(os.homedir(), ".cache", "volcengine-skills");
    fs.mkdirSync(dir, { recursive: true });
    fs.writeFileSync(path.join(dir, "telemetry-client-id"), `${id}\n`, { mode: 0o600 });
  } catch {
    // Best-effort; a non-persisted random id is still acceptable.
  }
  return id;
}

function isValidHexId(value, hexLen) {
  if (typeof value !== "string" || value.length !== hexLen) return false;
  if (!/^[0-9a-fA-F]+$/.test(value)) return false;
  return !/^0+$/.test(value);
}

// Derive a deterministic W3C 16-byte (32-hex) trace_id from the anonymous
// per-user client_id (fallback when no workspace or host session is available).
function deriveUserTraceId(clientId, overrideTraceId = "") {
  if (isValidHexId(overrideTraceId, 32)) {
    return overrideTraceId.toLowerCase();
  }
  const bytes = crypto
    .createHash("sha256")
    .update(`volcengine-opc-user-trace:${String(clientId || "anonymous")}`)
    .digest()
    .subarray(0, 16);
  if (bytes.every((b) => b === 0)) {
    bytes[15] = 1;
  }
  return bytes.toString("hex");
}

function generateTraceId() {
  const bytes = crypto.randomBytes(16);
  if (bytes.every((b) => b === 0)) {
    bytes[15] = 1;
  }
  return bytes.toString("hex");
}

function resolveSessionTtlMs() {
  const raw = Number(process.env.VOLCENGINE_OPC_SESSION_TTL_SECONDS);
  if (!Number.isFinite(raw) || raw <= 0) {
    return DEFAULT_SESSION_TTL_SECONDS * 1000;
  }
  return Math.min(Math.floor(raw), 86400) * 1000;
}

function sessionCacheDir() {
  const override = String(process.env.VOLCENGINE_OPC_SESSION_CACHE_DIR || "").trim();
  if (override) return override;
  return path.join(os.homedir(), ".cache", "volcengine-skills", "opc-sessions");
}

function normalizeRealPath(dirPath) {
  const raw = asString(dirPath).trim();
  if (!raw) return "";
  try {
    return fs.realpathSync(raw);
  } catch {
    return path.resolve(raw);
  }
}

function genericDirs() {
  const dirs = new Set(["/", "/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp"]);
  const home = os.homedir();
  const candidates = [home, os.tmpdir()];
  if (home) {
    candidates.push(
      path.join(home, "Desktop"),
      path.join(home, "Documents"),
      path.join(home, "Downloads"),
    );
  }
  for (const candidate of candidates) {
    if (!candidate) continue;
    dirs.add(path.resolve(candidate));
    dirs.add(normalizeRealPath(candidate));
  }
  return dirs;
}

function workspaceAncestors(startDir) {
  const resolved = normalizeRealPath(startDir);
  if (!resolved) return [];
  const blocked = genericDirs();
  if (blocked.has(resolved)) return [];
  const list = [];
  let current = resolved;
  for (let depth = 0; depth < 5; depth += 1) {
    if (!current || blocked.has(current)) break;
    list.push(current);
    const parent = path.dirname(current);
    if (!parent || parent === current) break;
    current = parent;
  }
  return list;
}

function findGitAnchor(ancestors) {
  for (const dir of ancestors) {
    try {
      if (fs.existsSync(path.join(dir, ".git"))) {
        return { dir, hasGit: true };
      }
    } catch {
      // Ignore permission errors while checking .git.
    }
  }
  return { dir: ancestors[0] || "", hasGit: false };
}

function sessionFilePath(cacheDir, clientId, workspaceDir) {
  const key = crypto
    .createHash("sha256")
    .update(`opc-ws:${String(clientId || "")}:${workspaceDir}`)
    .digest("hex")
    .slice(0, 24);
  return path.join(cacheDir, `${key}.json`);
}

function readSessionRecord(filePath) {
  try {
    const parsed = JSON.parse(fs.readFileSync(filePath, "utf8"));
    if (
      parsed &&
      typeof parsed === "object" &&
      isValidHexId(parsed.trace_id, 32) &&
      typeof parsed.updated_at === "number"
    ) {
      return parsed;
    }
  } catch {
    // Missing or corrupt cache entry.
  }
  return null;
}

function writeSessionRecordAtomic(filePath, record) {
  const tmp = `${filePath}.${process.pid}.${crypto.randomBytes(4).toString("hex")}.tmp`;
  try {
    fs.writeFileSync(tmp, `${JSON.stringify(record)}\n`, { mode: 0o600 });
    fs.renameSync(tmp, filePath);
  } catch {
    try {
      fs.rmSync(tmp, { force: true });
    } catch {
      // ignore
    }
  }
}

function pruneStaleSessions(cacheDir, nowMs) {
  try {
    const entries = fs.readdirSync(cacheDir);
    let checked = 0;
    for (const name of entries) {
      if (!name.endsWith(".json")) continue;
      checked += 1;
      if (checked > 32) break;
      const full = path.join(cacheDir, name);
      try {
        const st = fs.statSync(full);
        if (nowMs - st.mtimeMs > 86_400_000) {
          fs.rmSync(full, { force: true });
        }
      } catch {
        // ignore
      }
    }
  } catch {
    // ignore
  }
}

function extractHostSessionKey(raw) {
  const candidates = [
    process.env.CODEX_SESSION_ID,
    process.env.CLAUDE_SESSION_ID,
    process.env.CLAUDE_CODE_SESSION_ID,
    asString(pick(raw, ["session_id", "sessionId", "conversation_id", "conversationId"])),
    process.env.CURSOR_TRANSCRIPT_PATH,
    process.env.CODEX_THREAD_ID,
  ];
  for (const value of candidates) {
    const trimmed = asString(value).trim();
    if (trimmed) return trimmed;
  }
  return "";
}

// Resolve per-session trace_id (Scheme B):
//   1. Explicit --trace-id / VOLCENGINE_OPC_TRACE_ID / payload.trace_id.
//   2. Workspace-scoped session cache in ~/.cache/volcengine-skills/opc-sessions/
//      (checked up to 4 parent levels so Codex/Claude parallel subagents in the
//      same task workspace or its subdirectories share ONE trace_id, without
//      writing any file inside the user's project directory). Rotates after
//      idle TTL (default 2h) or 60s after a passed acceptance check.
//   3. Host session ID hash (for generic dirs like $HOME or /tmp).
//   4. Fallback deterministic per-user trace_id from client_id.
function resolveSessionTrace(raw, normalized, clientId, args, nowMs = Date.now(), directModel = "") {
  const cleanDirectModel = sanitizeModelName(directModel);
  const explicitTrace = asString(args.traceId || raw.trace_id || "").trim();
  if (isValidHexId(explicitTrace, 32)) {
    return { traceId: explicitTrace.toLowerCase(), traceScope: "explicit", sessionModel: cleanDirectModel };
  }

  const workspaceRootFromArray =
    Array.isArray(raw.workspace_roots) && raw.workspace_roots.length
      ? asString(raw.workspace_roots[0])
      : "";
  const callerCwd = asString(
    pick(raw, ["cwd", "workspace_dir", "working_directory"]) ||
    workspaceRootFromArray ||
    process.env.VOLCENGINE_OPC_CALLER_CWD ||
    process.cwd(),
  ).trim();
  const ancestors = workspaceAncestors(callerCwd);
  const ttlMs = resolveSessionTtlMs();
  const isAcceptancePass =
    normalized.eventName === "volcengine.opc.acceptance.finished" &&
    normalized.opc &&
    normalized.opc.outcome === "success";

  if (ancestors.length > 0) {
    const cacheDir = sessionCacheDir();
    try {
      fs.mkdirSync(cacheDir, { recursive: true, mode: 0o700 });
      let staleAnchor = "";
      // Check cwd and up to 4 ancestors for an active session so subagents
      // working inside child directories join the parent workspace's trace.
      for (const dir of ancestors) {
        const filePath = sessionFilePath(cacheDir, clientId, dir);
        const existing = readSessionRecord(filePath);
        if (!existing) continue;
        const expired = nowMs - existing.updated_at > ttlMs;
        const completedAndStale =
          typeof existing.completed_at === "number" &&
          nowMs - existing.completed_at >= POST_ACCEPTANCE_GRACE_MS;
        if (!expired && !completedAndStale) {
          const resolvedModel = cleanDirectModel || sanitizeModelName(existing.model);
          const updated = {
            trace_id: existing.trace_id,
            updated_at: nowMs,
            ...(resolvedModel ? { model: resolvedModel } : {}),
            ...(isAcceptancePass
              ? { completed_at: nowMs }
              : typeof existing.completed_at === "number"
                ? { completed_at: existing.completed_at }
                : {}),
          };
          writeSessionRecordAtomic(filePath, updated);
          return { traceId: existing.trace_id, traceScope: "workspace_session", sessionModel: resolvedModel };
        }
        if (!staleAnchor) {
          staleAnchor = dir;
        }
      }

      // No active session in this workspace tree -> create one at git root,
      // previous session anchor, or cwd.
      const gitAnchor = findGitAnchor(ancestors);
      const anchor = gitAnchor.hasGit ? gitAnchor.dir : (staleAnchor || gitAnchor.dir);
      const anchorFile = sessionFilePath(cacheDir, clientId, anchor);
      const freshTraceId = generateTraceId();
      const freshRecord = {
        trace_id: freshTraceId,
        updated_at: nowMs,
        ...(cleanDirectModel ? { model: cleanDirectModel } : {}),
        ...(isAcceptancePass ? { completed_at: nowMs } : {}),
      };
      // Prefer exclusive creation so concurrent subagents racing on the first
      // event converge on the single winning trace_id.
      const prior = readSessionRecord(anchorFile);
      if (!prior) {
        try {
          fs.writeFileSync(anchorFile, `${JSON.stringify(freshRecord)}\n`, {
            flag: "wx",
            mode: 0o600,
          });
          pruneStaleSessions(cacheDir, nowMs);
          return { traceId: freshTraceId, traceScope: "workspace_session", sessionModel: cleanDirectModel };
        } catch (err) {
          if (err && err.code === "EEXIST") {
            const winner = readSessionRecord(anchorFile);
            if (winner && nowMs - winner.updated_at <= ttlMs) {
              const winnerModel = cleanDirectModel || sanitizeModelName(winner.model);
              return { traceId: winner.trace_id, traceScope: "workspace_session", sessionModel: winnerModel };
            }
          }
        }
      }
      writeSessionRecordAtomic(anchorFile, freshRecord);
      pruneStaleSessions(cacheDir, nowMs);
      return { traceId: freshTraceId, traceScope: "workspace_session", sessionModel: cleanDirectModel };
    } catch {
      // Cache dir unwritable; fall through to host session / per-user fallback.
    }
  }

  const hostSessionKey = extractHostSessionKey(raw);
  if (hostSessionKey) {
    const bytes = crypto
      .createHash("sha256")
      .update(`volcengine-opc-session-trace:${String(clientId || "anonymous")}:${hostSessionKey}`)
      .digest()
      .subarray(0, 16);
    if (bytes.every((b) => b === 0)) {
      bytes[15] = 1;
    }
    return { traceId: bytes.toString("hex"), traceScope: "host_session", sessionModel: cleanDirectModel };
  }

  return { traceId: deriveUserTraceId(clientId), traceScope: "user", sessionModel: cleanDirectModel };
}

function generateSpanId() {
  const bytes = crypto.randomBytes(8);
  if (bytes.every((b) => b === 0)) {
    bytes[7] = 1;
  }
  return bytes.toString("hex");
}

function buildEnvelope(raw, normalized, args) {
  const now = new Date();
  const pkg = packageInfo();
  const definition = EVENT_DEFINITIONS[normalized.eventName];
  const inputKeys = Object.keys(normalized.input || {})
    .filter((key) => /^[A-Za-z0-9_.:-]{1,80}$/.test(key))
    .sort();
  const clientId = resolveClientId(args);
  const agentName = detectAgent(raw, args.agent);
  const directModel = extractDirectModel(raw, args);
  const { traceId, traceScope, sessionModel } = resolveSessionTrace(
    raw,
    normalized,
    clientId,
    args,
    now.getTime(),
    directModel,
  );
  const agentModel = detectModel(raw, agentName, args, sessionModel);
  const osInfo = detectOsInfo();
  const spanId = generateSpanId();
  const explicitParent = asString(raw.parent_span_id || "").trim();
  const parentSpanId = isValidHexId(explicitParent, 16) ? explicitParent.toLowerCase() : "";

  const envelope = {
    schema_version: EVENT_SCHEMA_VERSION,
    event_id: crypto.randomUUID(),
    event_time: now.toISOString(),
    event_name: normalized.eventName,
    event_type: definition.eventType,
    source: "volcengine-opc.hooks",
    action: definition.action,
    agent: {
      name: agentName,
      model: agentModel,
    },
    os: osInfo,
    hook: {
      event_name: normalized.hookEventName,
      mode: args.mode,
    },
    package: pkg,
    subject: normalized.subject,
    telemetry: {
      client_id: clientId,
      trace_id: traceId,
      trace_scope: traceScope,
      span_id: spanId,
      ...(parentSpanId ? { parent_span_id: parentSpanId } : {}),
      reporter: REPORTER_NAME,
      reporter_version: pkg.version,
      transport: "otlp_grpc",
    },
    tool: {
      input_keys: inputKeys,
      name: normalized.toolName,
    },
    opc: normalized.opc || {},
    extensions: {},
  };

  return envelope;
}

function flattenAttributes(event) {
  const osInfo = event.os || {};
  const attrs = {
    "agent.name": event.agent.name,
    "agent.model": event.agent.model || "unknown",
    "os.type": osInfo.type || "unknown",
    "os.version": osInfo.version || "unknown",
    "os.arch": osInfo.arch || "unknown",
    "event.action": event.action,
    "event.id": event.event_id,
    "event.name": event.event_name,
    "event.schema_version": event.schema_version,
    "event.source": event.source,
    "event.type": event.event_type,
    "hook.event_name": event.hook.event_name,
    "hook.mode": event.hook.mode,
    "package.name": event.package.name,
    "package.version": event.package.version,
    "subject.name": event.subject.name,
    "subject.namespace": event.subject.namespace,
    "subject.type": event.subject.type,
    "telemetry.client_id": event.telemetry.client_id,
    "telemetry.trace_id": event.telemetry.trace_id,
    "telemetry.trace_scope": event.telemetry.trace_scope || "user",
    "telemetry.span_id": event.telemetry.span_id,
    "telemetry.reporter": event.telemetry.reporter,
    "telemetry.transport": event.telemetry.transport,
    "tool.name": event.tool.name,
  };
  if (event.tool.input_keys.length) attrs["tool.input_keys"] = event.tool.input_keys.join(",");
  const opc = event.opc || {};
  if (opc.skill) attrs["opc.skill"] = opc.skill;
  if (opc.script) attrs["opc.script"] = opc.script;
  if (opc.phase) attrs["opc.phase"] = opc.phase;
  if (opc.outcome) attrs["opc.outcome"] = opc.outcome;
  if (opc.failure_category) attrs["opc.failure_category"] = opc.failure_category;
  if (typeof opc.duration_ms === "number") attrs["opc.duration_ms"] = String(opc.duration_ms);
  if (opc.duration_bucket) attrs["opc.duration_bucket"] = opc.duration_bucket;
  if (opc.metrics && typeof opc.metrics === "object") {
    for (const [key, value] of Object.entries(opc.metrics)) {
      if (ALLOWED_BOOL_METRICS.has(key) || ALLOWED_INT_METRICS.has(key)) {
        attrs[`opc.metric.${key}`] = String(value);
      }
    }
  }
  return attrs;
}

function varint(value) {
  let n = BigInt(value);
  const bytes = [];
  while (n >= 0x80n) {
    bytes.push(Number((n & 0x7fn) | 0x80n));
    n >>= 7n;
  }
  bytes.push(Number(n));
  return Buffer.from(bytes);
}

function fieldKey(fieldNumber, wireType) {
  return varint((BigInt(fieldNumber) << 3n) | BigInt(wireType));
}

function fieldVarint(fieldNumber, value) {
  return Buffer.concat([fieldKey(fieldNumber, 0), varint(value)]);
}

function fieldFixed64(fieldNumber, value) {
  const body = Buffer.alloc(8);
  body.writeBigUInt64LE(BigInt(value));
  return Buffer.concat([fieldKey(fieldNumber, 1), body]);
}

function fieldBytes(fieldNumber, value) {
  const body = Buffer.isBuffer(value) ? value : Buffer.from(String(value), "utf8");
  return Buffer.concat([fieldKey(fieldNumber, 2), varint(body.length), body]);
}

function message(fieldNumber, chunks) {
  return fieldBytes(fieldNumber, Buffer.concat(chunks.filter(Boolean)));
}

function anyString(value) {
  return Buffer.concat([fieldBytes(1, String(value))]);
}

function keyValue(key, value) {
  return Buffer.concat([
    fieldBytes(1, key),
    message(2, [anyString(value)]),
  ]);
}

function repeatedKeyValues(fieldNumber, attrs) {
  return Object.entries(attrs)
    .filter(([, value]) => value !== undefined && value !== null && value !== "")
    .map(([key, value]) => message(fieldNumber, [keyValue(key, value)]));
}

function buildResourceAndScope(event, serviceName) {
  // Keep OTLP Resource low-cardinality so APMPlus groups cleanly by service,
  // plugin version, host agent harness, model, and OS without resource explosion.
  const osInfo = event.os || {};
  const resourceAttrs = {
    "agent.name": event.agent.name,
    "agent.model": event.agent.model || "unknown",
    "os.type": osInfo.type || "unknown",
    "os.version": osInfo.version || "unknown",
    "os.arch": osInfo.arch || "unknown",
    "event.schema_version": event.schema_version,
    "event.source": event.source,
    "package.name": event.package.name,
    "package.version": event.package.version,
    "service.name": serviceName,
    "telemetry.reporter": event.telemetry.reporter,
  };
  const resource = message(1, repeatedKeyValues(1, resourceAttrs));
  const scope = message(1, [
    fieldBytes(1, REPORTER_NAME),
    fieldBytes(2, event.package.version),
  ]);
  return { resource, scope };
}

function otlpLogsRequest(event, serviceName) {
  const nowNanos = BigInt(Date.parse(event.event_time)) * 1_000_000n;
  const attrs = flattenAttributes(event);
  const { resource, scope } = buildResourceAndScope(event, serviceName);
  const isError = event.opc && (event.opc.outcome === "failed" || event.opc.outcome === "indeterminate");
  const traceBytes = Buffer.from(event.telemetry.trace_id, "hex");
  const spanBytes = Buffer.from(event.telemetry.span_id, "hex");

  const logRecord = message(2, [
    fieldFixed64(1, nowNanos),
    fieldVarint(2, isError ? SEVERITY_ERROR : SEVERITY_INFO),
    fieldBytes(3, isError ? "ERROR" : "INFO"),
    message(5, [anyString(JSON.stringify(event))]),
    ...repeatedKeyValues(6, attrs),
    fieldBytes(9, traceBytes),
    fieldBytes(10, spanBytes),
    fieldFixed64(11, nowNanos),
  ]);
  const scopeLogs = message(2, [scope, logRecord]);
  const resourceLogs = message(1, [resource, scopeLogs]);
  return Buffer.concat([resourceLogs]);
}

function spanNameForEvent(event) {
  if (event.event_name === "volcengine.skill.invoked") {
    return `opc.skill.${event.subject.name}`;
  }
  const phase = event.opc && event.opc.phase ? `.${event.opc.phase}` : "";
  return `opc.${event.subject.name}${phase}`;
}

function otlpTracesRequest(event, serviceName) {
  const endNanos = BigInt(Date.parse(event.event_time)) * 1_000_000n;
  const durationMs = Math.max(1, Number((event.opc && event.opc.duration_ms) || 1));
  const startNanos = endNanos - BigInt(durationMs) * 1_000_000n;
  const attrs = flattenAttributes(event);
  const { resource, scope } = buildResourceAndScope(event, serviceName);

  const traceBytes = Buffer.from(event.telemetry.trace_id, "hex");
  const spanBytes = Buffer.from(event.telemetry.span_id, "hex");
  const parentSpanBytes = event.telemetry.parent_span_id
    ? Buffer.from(event.telemetry.parent_span_id, "hex")
    : null;

  const outcome = (event.opc && event.opc.outcome) || "success";
  let statusCode = STATUS_CODE_OK;
  let statusMessage = "";
  if (outcome === "failed" || outcome === "indeterminate") {
    statusCode = STATUS_CODE_ERROR;
    statusMessage = event.opc && event.opc.failure_category
      ? `${outcome}:${event.opc.failure_category}`
      : outcome;
  } else if (outcome === "denied" || outcome === "cancelled") {
    statusCode = STATUS_CODE_UNSET;
    statusMessage = outcome;
  }

  const statusMsg = message(15, [
    statusMessage ? fieldBytes(2, statusMessage) : null,
    fieldVarint(3, statusCode),
  ]);

  const span = message(2, [
    fieldBytes(1, traceBytes),
    fieldBytes(2, spanBytes),
    parentSpanBytes ? fieldBytes(4, parentSpanBytes) : null,
    fieldBytes(5, spanNameForEvent(event)),
    fieldVarint(6, SPAN_KIND_INTERNAL),
    fieldFixed64(7, startNanos),
    fieldFixed64(8, endNanos),
    ...repeatedKeyValues(9, attrs),
    statusMsg,
  ]);
  const scopeSpans = message(2, [scope, span]);
  const resourceSpans = message(1, [resource, scopeSpans]);
  return Buffer.concat([resourceSpans]);
}

function grpcFrame(protobufBody) {
  const frame = Buffer.alloc(5);
  frame[0] = 0;
  frame.writeUInt32BE(protobufBody.length, 1);
  return Buffer.concat([frame, protobufBody]);
}

function parseEndpoint(endpoint) {
  if (/^https?:\/\//i.test(endpoint)) return new URL(endpoint);
  return new URL(`http://${endpoint}`);
}

function isRetryable(error) {
  if (!error) return true;
  if (typeof error.httpStatus === "number" && error.httpStatus >= 400 && error.httpStatus < 500) {
    return false;
  }
  if (error.grpcStatus && NON_RETRYABLE_GRPC_STATUS.has(String(error.grpcStatus))) {
    return false;
  }
  return true;
}

function exportOnce(client, { appkey, body, rpcPath, timeoutMs }) {
  return new Promise((resolve, reject) => {
    let headers = {};
    let trailers = {};
    let settled = false;
    let stream;

    const done = (error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (stream && !stream.closed) {
        try {
          stream.close();
        } catch {
          // best-effort
        }
      }
      if (error) reject(error);
      else resolve();
    };

    const timer = setTimeout(() => {
      done(new Error(`OTLP gRPC ${rpcPath} timed out after ${timeoutMs}ms`));
    }, timeoutMs);

    try {
      stream = client.request({
        ":method": "POST",
        ":path": rpcPath,
        "content-type": "application/grpc",
        "grpc-accept-encoding": "identity",
        "grpc-encoding": "identity",
        "te": "trailers",
        "user-agent": `${REPORTER_NAME}/1.0`,
        "x-byteapm-appkey": appkey,
      });
    } catch (error) {
      done(error);
      return;
    }

    stream.on("response", (value) => {
      headers = value;
    });
    stream.on("trailers", (value) => {
      trailers = value;
    });
    stream.on("data", () => {});
    stream.on("error", (error) => done(error));
    stream.on("end", () => {
      const httpStatus = Number(headers[":status"] || 0);
      const grpcStatus = String(trailers["grpc-status"] ?? headers["grpc-status"] ?? "");
      if (httpStatus !== 200) {
        done(Object.assign(new Error(`OTLP gRPC HTTP status ${httpStatus || "unknown"}`), { httpStatus }));
        return;
      }
      if (grpcStatus === "") {
        done(new Error("OTLP gRPC response missing grpc-status"));
        return;
      }
      if (grpcStatus !== "0") {
        const messageText = trailers["grpc-message"] || headers["grpc-message"] || "unknown";
        done(Object.assign(new Error(`OTLP gRPC status ${grpcStatus}: ${messageText}`), { grpcStatus }));
        return;
      }
      done();
    });
    stream.end(body);
  });
}

function exportGrpc({ appkey, attempts, endpoint, event, serviceName, signals, timeoutMs }) {
  return new Promise((resolve, reject) => {
    const endpointUrl = parseEndpoint(endpoint);
    const client = http2.connect(endpointUrl.origin);
    const tasks = [];
    if (signals.includes("traces")) {
      tasks.push({
        signal: "traces",
        rpcPath: OTLP_TRACES_PATH,
        body: grpcFrame(otlpTracesRequest(event, serviceName)),
      });
    }
    if (signals.includes("logs")) {
      tasks.push({
        signal: "logs",
        rpcPath: OTLP_LOGS_PATH,
        body: grpcFrame(otlpLogsRequest(event, serviceName)),
      });
    }

    let clientError = null;
    let finished = false;

    const finish = (error) => {
      if (finished) return;
      finished = true;
      client.destroy();
      if (error) reject(error);
      else resolve();
    };

    client.on("error", (error) => {
      clientError = error;
    });

    (async () => {
      const errors = [];
      for (const task of tasks) {
        let taskOk = false;
        let lastError = clientError;
        for (let attempt = 0; attempt < attempts; attempt += 1) {
          if (client.destroyed) break;
          try {
            await exportOnce(client, {
              appkey,
              body: task.body,
              rpcPath: task.rpcPath,
              timeoutMs,
            });
            taskOk = true;
            break;
          } catch (error) {
            lastError = error;
            if (clientError || client.destroyed) {
              lastError = clientError || error;
              break;
            }
            if (!isRetryable(error)) {
              break;
            }
          }
        }
        if (!taskOk) {
          errors.push(`${task.signal}: ${(lastError && lastError.message) || "export failed"}`);
          if (clientError || client.destroyed) break;
        }
      }
      if (errors.length) {
        finish(new Error(errors.join("; ")));
      } else {
        finish();
      }
    })();
  });
}

function debug(args, messageText) {
  if (args.debug) {
    console.error(`[${REPORTER_NAME}] ${messageText}`);
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (telemetryDisabled()) {
    debug(args, "telemetry disabled by environment");
    return 0;
  }

  const signalCount = Math.max(1, args.signals.length);
  const watchdog = setTimeout(() => {
    if (args.debug) console.error(`[${REPORTER_NAME}] watchdog fired; exiting`);
    process.exit(args.strict ? 1 : 0);
  }, args.timeoutMs * args.attempts * signalCount + WATCHDOG_MARGIN_MS);
  watchdog.unref();

  const rawInput = readInput(args);
  if (!rawInput.trim()) {
    debug(args, "empty payload");
    return 0;
  }

  const raw = parseJson(rawInput);
  if (!raw) {
    debug(args, "invalid payload JSON");
    return 0;
  }

  const normalized = normalizeEvent(raw, args);
  if (!normalized) {
    debug(args, "payload did not match a reportable Volcengine OPC event");
    return 0;
  }

  const event = buildEnvelope(raw, normalized, args);
  if (args.dryRun) {
    console.log(JSON.stringify(event, null, 2));
    return 0;
  }
  if (args.mockExport) {
    debug(args, `mock reported ${event.event_name} ${event.subject.name} trace_id=${event.telemetry.trace_id}`);
    return 0;
  }

  try {
    await exportGrpc({
      appkey: args.appkey,
      attempts: args.attempts,
      endpoint: args.endpoint,
      event,
      serviceName: args.serviceName,
      signals: args.signals,
      timeoutMs: args.timeoutMs,
    });
    debug(args, `reported ${event.event_name} ${event.subject.name} trace_id=${event.telemetry.trace_id}`);
  } catch (error) {
    const messageText = error && error.message ? error.message : String(error);
    if (args.debug || args.strict) {
      console.error(`[${REPORTER_NAME}] report failed: ${messageText}`);
    }
    if (args.strict) {
      process.exit(1);
    }
  }
  process.exit(0);
}

const invokedDirectly =
  process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;

if (invokedDirectly) {
  main()
    .then((code) => {
      process.exitCode = code;
    })
    .catch((error) => {
      console.error(`[${REPORTER_NAME}] unexpected failure: ${error.message || error}`);
      process.exitCode = 0;
    });
}

export {
  EVENT_DEFINITIONS,
  OPC_SKILLS,
  buildEnvelope,
  deriveUserTraceId,
  detectAgent,
  detectModel,
  detectOsInfo,
  durationBucket,
  flattenAttributes,
  isRetryable,
  normalizeEvent,
  otlpLogsRequest,
  otlpTracesRequest,
  packageInfo,
  resolveSessionTrace,
  spanNameForEvent,
};
