# volcengine-agent-toolkit

**English** | [简体中文](./README.md) | [llms.txt](./llms.txt) (machine-readable entry point for AI agents)

A skill marketplace maintained by the Volcengine team for AI coding agents including Claude Code,
Codex, OpenCode, Cursor, and Gemini CLI. Only the core plugin is installed by default. Optional
skills are grouped into Volcengine product-domain plugins and discovered through
`volcengine-find-skills`.

**[Quick Install →](#default-installation)**

`volcengine-cli` prefers `ve tosutil` and `ve arkcli` for product CLI tasks, requiring **`ve >= 1.1.11`**.
Check `ve version` and upgrade if necessary before delegation. Use the finder to
locate and install `volcengine-tosutil`, or `volcengine-ark` for Ark, which bundles the [official Ark skills](https://github.com/volcengine/ark-cli/tree/main/skills).
Follow the corresponding skill for product commands; invoke them through `ve` and apply the
caller metadata rules below.

Every Agent-launched `ve` process must receive `VE_CALLER_TYPE=ai_agent`,
`VE_CALLER_NAME=<agent-id>`, and `VE_SKILL_NAME=<current-volcengine-skill>` to identify the Agent
host and the skill owning the operation. Only `VE_CALLER_TYPE=ai_agent` is fixed. For each invocation
the Agent writes its own product name and the active skill name, without inspecting environment
variables; they must not default to `codex` or `volcengine-cli`. No manual user configuration is needed.
See [caller metadata](./skills/core/volcengine-cli/SKILL.md#agent-caller-metadata-mandatory).
For `ve arkcli ...`, `ve` translates the caller metadata. The Agent does not duplicate it with
`ARKCLI_*` caller variables or copy the notifier prefix from standalone Ark CLI examples.

## Plugins

<!-- BEGIN GENERATED: plugin-catalog -->
| Plugin | Product domain | Skills | Default |
| --- | --- | --- | --- |
| `volcengine-core` | Core | `volcengine-billing-and-cost-management`, `volcengine-cli`, `volcengine-troubleshooting`, `volcengine-knowledge-search`, `volcengine-find-skills`, `volcengine-feedback` | Yes |
| `volcengine-ark` | AI | `volcengine-ark`, `volcengine-ark-cua-harness` | No |
| `volcengine-storage` | Storage | `volcengine-tosutil`, `volcengine-tls`, `volcengine-tls-logcollector` | No |
| `volcengine-database` | Database | `volcengine-bytehouse-answer`, `volcengine-bytehouse-diagnose`, `volcengine-bytehouse-query`, `volcengine-db-supabase`, `volcengine-rds-mysql`, `volcengine-redis`, `volcengine-context-search`, `volcengine-mem0-memory-management` | No |
| `volcengine-containers-middleware` | Containers and Middleware | `volcengine-vefaas` | No |
| `volcengine-security` | Security | `volcengine-compliance`, `volcengine-cloud-trail`, `volcengine-security` | No |
| `volcengine-identity-access-control` | Identity and Access Control | `volcengine-landing-zone` | No |
| `volcengine-ecs-compute` | ECS Compute | `volcengine-ecs-diagnosis`, `volcengine-task-orchestration`, `volcengine-ecs-consultation`, `volcengine-ecs-instance-selection` | No |
| `volcengine-service-support` | Service Support | `volcengine-force-conference`, `volcengine-sale`, `volcengine-prepare`, `volcengine-deploy`, `volcengine-iac`, `volcengine-api`, `volcengine-sdk-generator` | No |
| `volcengine-network` | Network | `volcengine-na-diagnose`, `volcengine-nat-gateway`, `volcengine-nlb-operations`, `volcengine-vpc-quota-capacity`, `volcengine-vpc-network-path` | No |
| `volcengine-video` | Video | `volcengine-vod` | No |
| `volcengine-sms` | Communications | `volcengine-sms` | No |
<!-- END GENERATED: plugin-catalog -->

The core marketplace entry uses `INSTALLED_BY_DEFAULT`; all optional plugins use `AVAILABLE`.
`skills/core/` contains core skills; `skills/specialized/<domain>/<skill>/` provides optional skill
copies grouped by product domain. The category is the owning plugin name without `volcengine-`:
for example, `volcengine-database` maps to `skills/specialized/database/`. Optional skill sources
are maintained in their plugins; the sync script generates the copies.

## Skills

<!-- BEGIN GENERATED: skill-catalog -->
| Skill | Plugin | Use case |
| --- | --- | --- |
| [`volcengine-billing-and-cost-management`](./skills/core/volcengine-billing-and-cost-management/SKILL.md) | `volcengine-core` | Query and analyze bills, cost changes and account balances; reconcile charges and verify payment ownership, packages and coupons. |
| [`volcengine-cli`](./skills/core/volcengine-cli/SKILL.md) | `volcengine-core` | Manage Volcengine resources with ve; route TOS, Ark and TLS tasks to their product skills and run them through ve tosutil, ve arkcli and ve volclog. |
| [`volcengine-troubleshooting`](./skills/core/volcengine-troubleshooting/SKILL.md) | `volcengine-core` | Diagnose Volcengine errors, resource health, quotas, metrics, and OpenAPI failures. |
| [`volcengine-knowledge-search`](./skills/core/volcengine-knowledge-search/SKILL.md) | `volcengine-core` | Search and fetch official Volcengine documentation with ve docs search/fetch, without login; also covers Volcengine Ark concept, usage and billing-rule questions. |
| [`volcengine-find-skills`](./skills/core/volcengine-find-skills/SKILL.md) | `volcengine-core` | List all Volcengine skills so an agent can select and install missing capabilities. |
| [`volcengine-feedback`](./skills/core/volcengine-feedback/SKILL.md) | `volcengine-core` | Draft and submit voluntary, redacted GitHub feedback on usage issues, capability needs, practical scenarios, and successful workflows without blocking the main task. |
| [`volcengine-ark`](./plugins/volcengine-ark/skills/volcengine-ark/SKILL.md) | `volcengine-ark` | Use Volcengine Ark through ve arkcli: look up and choose models, check model prices, activate models, manage API Keys and endpoints, run test calls and generation, and query usage and Ark bills. |
| [`volcengine-ark-cua-harness`](./plugins/volcengine-ark/skills/volcengine-ark-cua-harness/SKILL.md) | `volcengine-ark` | Connect your agent to an Ark Managed Agents CUA sandbox, check readiness, use desktop MCP tools, run CUA tasks in a shared context, and download artifacts. |
| [`volcengine-tosutil`](./plugins/volcengine-storage/skills/volcengine-tosutil/SKILL.md) | `volcengine-storage` | Manage TOS buckets and objects with the tosutil command-line tool. |
| [`volcengine-tls`](./plugins/volcengine-storage/skills/volcengine-tls/SKILL.md) | `volcengine-storage` | Operate Volcengine TLS log service with volclog: contract-first discover/describe/exec, log search, analysis, ingest, export, and error recovery. |
| [`volcengine-tls-logcollector`](./plugins/volcengine-storage/skills/volcengine-tls-logcollector/SKILL.md) | `volcengine-storage` | Design, validate, deploy, and troubleshoot TLS LogCollector collection on Linux hosts or Kubernetes through volclog. |
| [`volcengine-bytehouse-answer`](./plugins/volcengine-database/skills/volcengine-bytehouse-answer/SKILL.md) | `volcengine-database` | Answer ByteHouse CDW and CE product questions and search authorized knowledge bases. |
| [`volcengine-bytehouse-diagnose`](./plugins/volcengine-database/skills/volcengine-bytehouse-diagnose/SKILL.md) | `volcengine-database` | Investigate ByteHouse CDW query failures, slow workloads, ingestion problems, and cluster health. |
| [`volcengine-bytehouse-query`](./plugins/volcengine-database/skills/volcengine-bytehouse-query/SKILL.md) | `volcengine-database` | Run read-only queries on authorized ByteHouse CDW data or generate SQL, including DDL, DML, and DCL drafts for review. |
| [`volcengine-db-supabase`](./plugins/volcengine-database/skills/volcengine-db-supabase/SKILL.md) | `volcengine-database` | Manage Volcengine AI-native BaaS Supabase workspaces, SQL, Auth, Realtime, and Edge Functions. |
| [`volcengine-rds-mysql`](./plugins/volcengine-database/skills/volcengine-rds-mysql/SKILL.md) | `volcengine-database` | Operate Volcengine RDS MySQL with ve: inventory, backups and binlog, PITR, SSL/TDE, parameter prechecks, resizing, billing, and DBW slow logs, audit, and tickets. |
| [`volcengine-redis`](./plugins/volcengine-database/skills/volcengine-redis/SKILL.md) | `volcengine-database` | Inspect managed Redis, diagnose incidents with public metrics and logs, audit drift, and plan or execute authorized changes. |
| [`volcengine-context-search`](./plugins/volcengine-database/skills/volcengine-context-search/SKILL.md) | `volcengine-database` | Query and manage Context Search scenes, agent conversations, multimodal data, models, and inference services with a dependency-free OpenAPI script. |
| [`volcengine-mem0-memory-management`](./plugins/volcengine-database/skills/volcengine-mem0-memory-management/SKILL.md) | `volcengine-database` | Manage Volcengine Mem0 projects, API keys, extraction strategies, and memories scoped by user, agent, or run. |
| [`volcengine-vefaas`](./plugins/volcengine-containers-middleware/skills/volcengine-vefaas/SKILL.md) | `volcengine-containers-middleware` | Deploy veFaaS applications and MCP servers, and manage functions, sandboxes, and OpenAPI calls through the vefaas CLI. |
| [`volcengine-compliance`](./plugins/volcengine-security/skills/volcengine-compliance/SKILL.md) | `volcengine-security` | Check cloud resource configs, search resources/details/timelines, recommend baselines, author Rego rules, and deliver Config data. |
| [`volcengine-cloud-trail`](./plugins/volcengine-security/skills/volcengine-cloud-trail/SKILL.md) | `volcengine-security` | Query CloudTrail audit logs and manage trails and backfill delivery tasks. |
| [`volcengine-security`](./plugins/volcengine-security/skills/volcengine-security/SKILL.md) | `volcengine-security` | Investigate unexplained account activity, assess current access and impact, plan incident response, and verify mitigation effects. |
| [`volcengine-landing-zone`](./plugins/volcengine-identity-access-control/skills/volcengine-landing-zone/SKILL.md) | `volcengine-identity-access-control` | Consult, set up, and manage Volcengine landing zones and account baselines, and deploy solutions or blueprints. |
| [`volcengine-ecs-diagnosis`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-diagnosis/SKILL.md) | `volcengine-ecs-compute` | Diagnose ECS connectivity, CPU permission gaps, disk history and security-rule drift with bounded evidence; apply a single-rule repair only after explicit plan approval. |
| [`volcengine-task-orchestration`](./plugins/volcengine-ecs-compute/skills/volcengine-task-orchestration/SKILL.md) | `volcengine-ecs-compute` | Coordinate cross-product cloud changes through explicit plans, approval boundaries, idempotency, resume evidence and compensation; delegate product-specific execution. |
| [`volcengine-ecs-consultation`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-consultation/SKILL.md) | `volcengine-ecs-compute` | Explain ECS product rules and capability boundaries with official documentation, without changing resources. |
| [`volcengine-ecs-instance-selection`](./plugins/volcengine-ecs-compute/skills/volcengine-ecs-instance-selection/SKILL.md) | `volcengine-ecs-compute` | Choose ECS instance types for a workload, compare prices, and plan capacity within quota without changing resources. |
| [`volcengine-force-conference`](./plugins/volcengine-service-support/skills/volcengine-force-conference/SKILL.md) | `volcengine-service-support` | Support current Volcengine FORCE conference discovery, personalized forum planning, ticket and subscription queries, forum subscription changes, and post-event summary availability. |
| [`volcengine-sale`](./plugins/volcengine-service-support/skills/volcengine-sale/SKILL.md) | `volcengine-service-support` | Orchestrate Volcengine product transactions: purchase, price enquiry, and unsubscribe. |
| [`volcengine-prepare`](./plugins/volcengine-service-support/skills/volcengine-prepare/SKILL.md) | `volcengine-service-support` | Analyze a repository and recommend ECS, VKE, or veFaaS deployment shapes. |
| [`volcengine-deploy`](./plugins/volcengine-service-support/skills/volcengine-deploy/SKILL.md) | `volcengine-service-support` | Deploy a local directory or Git repository to Volcengine. |
| [`volcengine-iac`](./plugins/volcengine-service-support/skills/volcengine-iac/SKILL.md) | `volcengine-service-support` | Manage Volcengine infrastructure with Terraform and infrastructure as code. |
| [`volcengine-api`](./plugins/volcengine-service-support/skills/volcengine-api/SKILL.md) | `volcengine-service-support` | Query Volcengine API specifications, parameters, errors, and response structures. |
| [`volcengine-sdk-generator`](./plugins/volcengine-service-support/skills/volcengine-sdk-generator/SKILL.md) | `volcengine-service-support` | Generate accurate, runnable Volcengine SDK examples in supported languages. |
| [`volcengine-na-diagnose`](./plugins/volcengine-network/skills/volcengine-na-diagnose/SKILL.md) | `volcengine-network` | Diagnose network instances, analyze IPv4 reachability, and read diagnostic reports with Network Advisor. |
| [`volcengine-nat-gateway`](./plugins/volcengine-network/skills/volcengine-nat-gateway/SKILL.md) | `volcengine-network` | Diagnose and operate public and private NAT gateways with scope-aware configuration and evidence checks. |
| [`volcengine-nlb-operations`](./plugins/volcengine-network/skills/volcengine-nlb-operations/SKILL.md) | `volcengine-network` | Identify managed NLB resources, diagnose backend health and VIP reachability, configure TCP allowlists, and inspect TLS certificate metadata and security policies. |
| [`volcengine-vpc-quota-capacity`](./plugins/volcengine-network/skills/volcengine-vpc-quota-capacity/SKILL.md) | `volcengine-network` | Precheck VPC expansion and CIDR plans; reconcile scoped resource inventories and historical capacity changes. |
| [`volcengine-vpc-network-path`](./plugins/volcengine-network/skills/volcengine-vpc-network-path/SKILL.md) | `volcengine-network` | Diagnose effective VPC network paths and review least-privilege changes with association and time-scoped evidence. |
| [`volcengine-vod`](./plugins/volcengine-video/skills/volcengine-vod/SKILL.md) | `volcengine-video` | Manage Volcengine VOD spaces, uploads, media, playback, subtitles, editing, workflows, domains, delivery, analytics, audit, migration, AI translation, and drama tasks with native VE OpenAPI. |
| [`volcengine-sms`](./plugins/volcengine-sms/skills/volcengine-sms/SKILL.md) | `volcengine-sms` | Check Volcengine SMS registrations, prepare signatures and templates, send confirmed messages or batches, and investigate delivery failures. |
<!-- END GENERATED: skill-catalog -->

## Default Installation

### One-sentence install

Send this sentence to your agent. It follows the [install guide](./docs/install.md) to identify the
host, choose a download source, and install:

```text
Open https://cloudcache.volccdn.com/ve/skills/install.md and follow it to install the Volcengine Skills for me. Tell me afterwards whether I need to restart the conversation.
```

Doubao uses the same sentence, sent in **Work mode**: Chat mode cannot run commands or write files,
so it cannot install skills, and the guide tells Doubao to ask you to switch.

### One-command install (falls back to the CDN when GitHub is unreachable)

The installer probes GitHub first. When GitHub answers, it installs from the GitHub repository. When
it does not, it downloads the full toolkit package from the Volcengine CDN to
`~/.volcengine/agent-toolkit/`, verifies its SHA-256, and installs from that local directory. Both
paths install the same content.

macOS, Linux, WSL, Git Bash:

```bash
curl -fsSL https://cloudcache.volccdn.com/ve/skills/install.sh | sh -s -- --agent claude
```

Windows PowerShell:

```powershell
& ([scriptblock]::Create((irm https://cloudcache.volccdn.com/ve/skills/install.ps1))) -Agent claude
```

`--agent` accepts several hosts joined by commas, for example `claude,codex`:

| agent | Host | What is installed |
|---|---|---|
| `claude` | Claude Code | Core plugin |
| `codex` | Codex | Core plugin |
| `trae-cli` | Trae CLI | Core plugin |
| `gemini` | Gemini CLI | Each core skill |
| `doubao-work` | Doubao (Work mode) | Core skills copied to the Doubao user skill directory |
| `workbuddy` | WorkBuddy | Core skills copied to the WorkBuddy user skill directory |
| `trae`, `trae-cn`, `cursor`, `qoder`, `qoder-cn`, `opencode`, ... | Trae IDE, Cursor, Qoder, OpenCode, and other hosts the skills CLI supports | `npx skills add` |
| `other` | Any agent not listed above | `npx skills add` into the shared directory and every host it detects |

When `claude`, `codex`, `gemini`, or `trae-cli` cannot find its own command line (a desktop-only
install, for example), the script installs through `npx skills add` instead. GitHub is the preferred
source; the CDN is used when GitHub is unreachable or an install from GitHub fails.

Without `--agent` the script only prepares the source and prints the install commands for each host.
`--source cdn` skips the GitHub probe, `--dir` changes the local directory, and `--dry-run` prints
the source and version it would use. Rerun the same command to upgrade. Keep the local directory:
hosts continue to read the marketplace from it.

The sections below are the per-host commands for direct GitHub access.

### Remote MCP

The `volcengine-core` plugin bundles a remote Streamable HTTP MCP server named `volcengine`, which
connects to `https://ve.mcp.volcbiz.com/mcp?mode=confirm` by default. It provides API lookup and calls
(`search_api`, `get_api_parameters`, `call_api`), script orchestration in a hosted sandbox (`run_script`),
and public documentation search and retrieval (`search_docs`, `fetch_docs`).

- Installing the plugin in Claude Code, Codex, or Cursor registers the server automatically. On first use, follow the host's prompts to authorize your Volcengine account through OAuth. In Claude Code, start from `/mcp`. Calls are signed as the authorized account.
- In confirm mode, the server holds requests that match a confirmation rule (for example, `CreateVpc`) before sending them. The agent explains the target and impact, then retries the unchanged call once after you approve. Approval cannot override a deny rule.
- The generic skills CLI, Gemini CLI, and OpenCode install skills only. To add the MCP server manually, use the same URL in a client that supports Streamable HTTP and OAuth. See the `volcengine` entry in the [`.mcp.json` example](./plugins/volcengine-core/.mcp.json).

Set the `mode` query parameter in the server URL to choose a mode. For example, change `?mode=confirm`
to `?mode=read` for read-only access.

| Mode | Available capabilities | API call policy |
|---|---|---|
| `tiny` | API discovery, parameter lookup, and public documentation search and retrieval | Omits `call_api` and `run_script`. |
| `read` | All enabled tools | Allows only APIs on the read-only allowlist. Protected operations are denied and cannot be approved. |
| `confirm` (plugin default) | All enabled tools | Executes allowed calls immediately, holds calls that require approval, and blocks denied calls. |
| `full` (server default when `mode` is omitted) | All enabled tools | Skips the MCP safety policy. IAM permissions still apply. |

See the [MCP tool reference](./docs/mcp/README_en.md#tool-reference) for all eight tools, their inputs,
and the typical workflow.

#### Ark image and video generation

The `volcengine-core` plugin also bundles a remote Streamable HTTP MCP server named `volcengine-ark-mcp` at
`https://ark.mcp.volcbiz.com/mcp`. It provides Volcengine Ark image and video generation: it lists the
models that Agent Plan supports, generates images, creates videos from text, first and last frames, or
reference images, videos, and audio, edits and extends videos, turns a draft into a final video, and
queries, cancels, or deletes video tasks. It is independent of the `volcengine-ark` plugin (the
`ve arkcli` guides).

- Each request carries a Volcengine Ark **Agent Plan** API key in the `X-Api-Key` header. Other keys, such as Coding Plan keys, do not work. Generation calls are billed.
- In Claude Code and Codex, the plugin reads the key from the `ARK_API_KEY` environment variable. Set it in the environment that starts the host, then start a new session:

  ```bash
  export ARK_API_KEY=<your-agent-plan-api-key>
  ```

  `ve arkcli` also reads `ARK_API_KEY`, ahead of its own profile, so it uses this key once the variable is set.
- Nothing warns about a missing key when the session starts, and the `volcengine` server is unaffected. With `ARK_API_KEY` unset, Claude Code still lists `volcengine-ark-mcp` as connected, but every tool call returns `AuthenticationError`; Codex starts without the server's tools. See [Troubleshooting](./docs/mcp/README_en.md#troubleshooting) for the full messages.

| Host | Plugin registers the server | How the key is supplied |
|---|---|---|
| Claude Code | Yes | `ARK_API_KEY` environment variable |
| Codex | Yes | `ARK_API_KEY` environment variable |
| Cursor | Yes | Plugin variable `ARK_API_KEY`, entered when you configure the plugin. This follows Cursor's plugin documentation and has not been tested in Cursor |
| Generic skills CLI, Gemini CLI, OpenCode, and others | No, add it manually | An `X-Api-Key` header in the client configuration |

To add the server manually, use the URL above with an `X-Api-Key` header. OpenCode (`opencode.json`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "volcengine-ark-mcp": {
      "type": "remote",
      "url": "https://ark.mcp.volcbiz.com/mcp",
      "headers": { "X-Api-Key": "{env:ARK_API_KEY}" },
      "oauth": false
    }
  }
}
```

Codex without the plugin (`~/.codex/config.toml`):

```toml
[mcp_servers.volcengine-ark-mcp]
url = "https://ark.mcp.volcbiz.com/mcp"
env_http_headers = { "X-Api-Key" = "ARK_API_KEY" }
```

See [Ark image and video tools](./docs/mcp/README_en.md#ark-image-and-video-tools) for all twelve tools,
their inputs, material formats, and the typical workflow.

#### Volcengine SMS (optional)

Ask `volcengine-find-skills` to install `volcengine-sms` for the local scripts alone. This does not register the remote MCP server.
For remote SMS tools and forms, add the marketplace as described below and install `volcengine-sms@volcengine-skills`.
The plugin uses the [SMS MCP configuration](./plugins/volcengine-sms/.mcp.json). Authorize your Volcengine account in the host.
The service and account permissions determine which tools are available. Forms require MCP Apps support.
Review the recipients and content before confirming a send, which can incur charges. [Privacy](https://www.volcengine.com/docs/6256/64902)

### Discover and install on demand

`volcengine-find-skills` embeds the single catalog for all core skills and every optional
plugin skill:

1. The finder triggers for explicit discovery and when the currently loaded or installed skills
   cannot cover a product, tool, or workflow required by an active Volcengine task.
2. `list` returns the complete catalog so the agent can select the minimum skill set from names,
   product domains, summaries, and keywords.
3. Installation requires exact skill names; plugins are classification metadata, not install targets.
4. For every host, the finder installs selected skills directly through the skills CLI, never the
   whole plugin.
5. After the installer exits successfully, the finder reads the host's installed list and returns
   `verified: true` only when every requested skill is visible.
6. On success the finder returns the entry file of each skill. When a host cannot dynamically load
   a newly installed skill, the Agent reads that `SKILL.md` by path and continues in the same
   conversation; a new thread is needed only when the files cannot be read.

### Codex

Add the marketplace and install only the core plugin:

```bash
codex plugin marketplace add volcengine/volcengine-agent-toolkit
codex plugin add volcengine-core@volcengine-skills
codex plugin list
```

These plugin commands only bootstrap the core finder. Subsequent finder installs target exact skills.

In a new thread, ask for a skill by task, such as "find the object storage skill" or "install
`volcengine-tosutil`". The finder reads the complete catalog, selects the appropriate skill, and
installs that skill directly without installing its whole product-domain plugin. When the current
host cannot dynamically load new skills, the Agent reads the skill from the path the finder returns
and continues, so another thread is usually not needed.

From a source checkout, discovery and status can be tested directly:

```bash
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py list
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py install volcengine-tosutil --agent codex
python3 plugins/volcengine-core/skills/volcengine-find-skills/scripts/find_skills.py status --agent codex
```

### Generic skills CLI

This command installs only the current core skills:

```bash
npx skills add volcengine/volcengine-agent-toolkit \
  --global --yes --copy --full-depth \
  --skill volcengine-cli volcengine-troubleshooting volcengine-knowledge-search volcengine-find-skills volcengine-feedback volcengine-billing-and-cost-management
```

The finder can later invoke `npx skills add --skill` for exact skills. To select repository skills interactively:

```bash
npx skills add volcengine/volcengine-agent-toolkit --full-depth
```

### Claude Code

```text
/plugin marketplace add volcengine/volcengine-agent-toolkit
/plugin install volcengine-core@volcengine-skills
/reload-plugins
/volcengine-core:volcengine-find-skills
```

### Gemini CLI

```bash
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-cli
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-troubleshooting
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-knowledge-search
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-find-skills
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-feedback
gemini skills install https://github.com/volcengine/volcengine-agent-toolkit --path skills/core/volcengine-billing-and-cost-management
gemini skills list
```

Approve each security prompt on first install, then restart Gemini CLI. Describe a Volcengine task directly or ask it to use `volcengine-find-skills`.

### OpenCode

Follow the [OpenCode instructions](./.opencode/INSTALL.md) to mount the core plugin's `skills/`
directory.

### Cursor

```text
/add-plugin volcengine-core@https://github.com/volcengine/volcengine-agent-toolkit
/volcengine-find-skills
```

Enter the complete command in a Cursor 2.5 or newer Agent chat. `/add-plugin` may not appear in autocomplete.

## Feedback and real-world stories

We would like to understand your outcomes, challenges, and expectations when using Volcengine
through an Agent. Share skill usage issues, capability requests, scenarios to support, and successful
practices to help users and developers improve the experience together. Describe your goal, actual
results, or desired improvements; a root cause and a complete technical report are not required.

Ask your Agent: "Use volcengine-feedback to share this: …". The default core skill
[`volcengine-feedback`](./skills/core/volcengine-feedback/SKILL.md) turns existing context into a
short, sanitized draft. Review it and choose to send, edit, or keep it; there is no need to prepare logs, versions,
or a full report. After a successful submission, receive the issue link and continue the original task.

You can also use the [Feedback issue form](https://github.com/volcengine/volcengine-agent-toolkit/issues/new?template=feedback.yml):
besides the title, only the feedback itself is required; category and extra details are optional. Older installations
and environments that have not loaded the skill can use the form directly.
Feedback is always voluntary and never blocks the main task.
An Agent may invite feedback at most once per conversation, without waiting for a reply,
installing anything, or restarting the conversation for feedback.

GitHub issues are public. Review the body and attachments before publishing and remove credentials,
account information, real resource IDs, internal addresses, and customer data. Keep sensitive
vulnerability details private. Follow the
[feedback and community guidelines](./.github/FEEDBACK_GUIDELINES.md), including the linked GitHub
community rules. Describe usage issues, their impact, and suggested improvements objectively.
Maintainers will directly close issues containing personal attacks, harassment, discrimination,
or other community-rule violations. Use official Volcengine support for private
troubleshooting or urgent recovery.

<details>
<summary>Volcengine SKILL & CLI Survey with prizes</summary>

[![Volcengine SKILL & CLI Survey](img_new.png)](https://www.volcengine.com/survey/q/v2/7662656599489085475/q36U8r81/5ffc/channel=doc)

To improve your experience with Volcengine skills, we invite you to participate in our
[Survey with Prizes](https://www.volcengine.com/survey/q/v2/7662656599489085475/q36U8r81/5ffc/channel=doc).

</details>

## Directory Structure

```text
volcengine-agent-toolkit/
├── skills/
│   ├── core/                         # authoritative core skills installed by the CLI
│   └── specialized/
│       └── <domain>/
│           └── volcengine-<name>/    # generated copy from the optional plugin
├── plugins/
│   ├── volcengine-core/              # default core plugin with core skills and hooks
│   └── volcengine-<domain>/          # optional plugin and authoritative skill source
└── .agents/plugins/marketplace.json
```

`skills/core/` is authoritative for the core skills. Optional skills are maintained directly
inside their owning plugins. The sync script copies core and specialized skills and generates
manifests, marketplaces, and the README / Gemini / Cursor skill catalogs. Generated copies and
catalogs between `BEGIN GENERATED` / `END GENERATED` markers are maintained by the script.
The CLI's default release bundle still contains only core skills; install optional skills by name.
After changing or adding a skill, run:

```bash
python3 scripts/sync_plugins.py
python3 scripts/validate_codex_plugin_layout.py
python3 -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](./LICENSE).

## Project Rules

`volcengine-cli`, `volcengine-knowledge-search`, `volcengine-find-skills` and `volcengine-troubleshooting` each direct the agent to a bundled copy of the [Volcengine rules](rules/volcengine-agent-rules.md). Claude Code and Codex also receive a short pointer at session start when plugin hooks are enabled and trusted. Project instruction files remain available for team-specific requirements. See [rules/README.md](rules/README.md) (Chinese) for the activation conditions.
