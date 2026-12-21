# Volcengine Skills (for Gemini CLI)

This extension installs the Volcengine core plugin. For Volcengine tasks, load the matching core
skill from `plugins/volcengine-core/skills/<skill-name>/SKILL.md`.

<!-- BEGIN GENERATED: skill-catalog -->
Core skills:

- `volcengine-billing-and-cost-management` — Query and analyze bills, cost changes and account balances; reconcile charges and verify payment ownership, packages and coupons.
- `volcengine-cli` — Manage Volcengine resources with ve; route TOS, Ark and TLS tasks to their product skills and run them through ve tosutil, ve arkcli and ve volclog.
- `volcengine-troubleshooting` — Diagnose Volcengine errors, resource health, quotas, metrics, and OpenAPI failures.
- `volcengine-knowledge-search` — Search and fetch official Volcengine documentation with ve docs search/fetch, without login; also covers Volcengine Ark concept, usage and billing-rule questions.
- `volcengine-find-skills` — List all Volcengine skills so an agent can select and install missing capabilities.
- `volcengine-feedback` — Draft and submit voluntary, redacted GitHub feedback on usage issues, capability needs, practical scenarios, and successful workflows without blocking the main task.

Optional catalogued skills:

- `volcengine-ark` — `volcengine-ark`; Use Volcengine Ark through ve arkcli: look up and choose models, check model prices, activate models, manage API Keys and endpoints, run test calls and generation, and query usage and Ark bills.
- `volcengine-ark-cua-harness` — `volcengine-ark`; Connect your agent to an Ark Managed Agents CUA sandbox, check readiness, use desktop MCP tools, run CUA tasks in a shared context, and download artifacts.
- `volcengine-tosutil` — `volcengine-storage`; Manage TOS buckets and objects with the tosutil command-line tool.
- `volcengine-tls` — `volcengine-storage`; Operate Volcengine TLS log service with volclog: contract-first discover/describe/exec, log search, analysis, ingest, export, and error recovery.
- `volcengine-tls-logcollector` — `volcengine-storage`; Design, validate, deploy, and troubleshoot TLS LogCollector collection on Linux hosts or Kubernetes through volclog.
- `volcengine-bytehouse-answer` — `volcengine-database`; Answer ByteHouse CDW and CE product questions and search authorized knowledge bases.
- `volcengine-bytehouse-diagnose` — `volcengine-database`; Investigate ByteHouse CDW query failures, slow workloads, ingestion problems, and cluster health.
- `volcengine-bytehouse-query` — `volcengine-database`; Run read-only queries on authorized ByteHouse CDW data or generate SQL, including DDL, DML, and DCL drafts for review.
- `volcengine-db-supabase` — `volcengine-database`; Manage Volcengine AI-native BaaS Supabase workspaces, SQL, Auth, Realtime, and Edge Functions.
- `volcengine-rds-mysql` — `volcengine-database`; Operate Volcengine RDS MySQL with ve: inventory, backups and binlog, PITR, SSL/TDE, parameter prechecks, resizing, billing, and DBW slow logs, audit, and tickets.
- `volcengine-redis` — `volcengine-database`; Inspect managed Redis, diagnose incidents with public metrics and logs, audit drift, and plan or execute authorized changes.
- `volcengine-context-search` — `volcengine-database`; Query and manage Context Search scenes, agent conversations, multimodal data, models, and inference services with a dependency-free OpenAPI script.
- `volcengine-mem0-memory-management` — `volcengine-database`; Manage Volcengine Mem0 projects, API keys, extraction strategies, and memories scoped by user, agent, or run.
- `volcengine-vefaas` — `volcengine-containers-middleware`; Deploy veFaaS applications and MCP servers, and manage functions, sandboxes, and OpenAPI calls through the vefaas CLI.
- `volcengine-compliance` — `volcengine-security`; Check cloud resource configs, search resources/details/timelines, recommend baselines, author Rego rules, and deliver Config data.
- `volcengine-cloud-trail` — `volcengine-security`; Query CloudTrail audit logs and manage trails and backfill delivery tasks.
- `volcengine-security` — `volcengine-security`; Investigate unexplained account activity, assess current access and impact, plan incident response, and verify mitigation effects.
- `volcengine-landing-zone` — `volcengine-identity-access-control`; Consult, set up, and manage Volcengine landing zones and account baselines, and deploy solutions or blueprints.
- `volcengine-ecs-diagnosis` — `volcengine-ecs-compute`; Diagnose ECS connectivity, CPU permission gaps, disk history and security-rule drift with bounded evidence; apply a single-rule repair only after explicit plan approval.
- `volcengine-task-orchestration` — `volcengine-ecs-compute`; Coordinate cross-product cloud changes through explicit plans, approval boundaries, idempotency, resume evidence and compensation; delegate product-specific execution.
- `volcengine-ecs-consultation` — `volcengine-ecs-compute`; Explain ECS product rules and capability boundaries with official documentation, without changing resources.
- `volcengine-ecs-instance-selection` — `volcengine-ecs-compute`; Choose ECS instance types for a workload, compare prices, and plan capacity within quota without changing resources.
- `volcengine-force-conference` — `volcengine-service-support`; Support current Volcengine FORCE conference discovery, personalized forum planning, ticket and subscription queries, forum subscription changes, and post-event summary availability.
- `volcengine-sale` — `volcengine-service-support`; Orchestrate Volcengine product transactions: purchase, price enquiry, and unsubscribe.
- `volcengine-prepare` — `volcengine-service-support`; Analyze a repository and recommend ECS, VKE, or veFaaS deployment shapes.
- `volcengine-deploy` — `volcengine-service-support`; Deploy a local directory or Git repository to Volcengine.
- `volcengine-iac` — `volcengine-service-support`; Manage Volcengine infrastructure with Terraform and infrastructure as code.
- `volcengine-api` — `volcengine-service-support`; Query Volcengine API specifications, parameters, errors, and response structures.
- `volcengine-sdk-generator` — `volcengine-service-support`; Generate accurate, runnable Volcengine SDK examples in supported languages.
- `volcengine-na-diagnose` — `volcengine-network`; Diagnose network instances, analyze IPv4 reachability, and read diagnostic reports with Network Advisor.
- `volcengine-nat-gateway` — `volcengine-network`; Diagnose and operate public and private NAT gateways with scope-aware configuration and evidence checks.
- `volcengine-nlb-operations` — `volcengine-network`; Identify managed NLB resources, diagnose backend health and VIP reachability, configure TCP allowlists, and inspect TLS certificate metadata and security policies.
- `volcengine-vpc-quota-capacity` — `volcengine-network`; Precheck VPC expansion and CIDR plans; reconcile scoped resource inventories and historical capacity changes.
- `volcengine-vpc-network-path` — `volcengine-network`; Diagnose effective VPC network paths and review least-privilege changes with association and time-scoped evidence.
- `volcengine-vod` — `volcengine-video`; Manage Volcengine VOD spaces, uploads, media, playback, subtitles, editing, workflows, domains, delivery, analytics, audit, migration, AI translation, and drama tasks with native VE OpenAPI.
- `volcengine-sms` — `volcengine-sms`; Check Volcengine SMS registrations, prepare signatures and templates, send confirmed messages or batches, and investigate delivery failures.
<!-- END GENERATED: skill-catalog -->

When an optional skill is needed, or an active Volcengine task exceeds the capabilities of the
currently loaded or installed skills, load `volcengine-find-skills` and follow its discovery and
installation workflow. Do not treat a catalogued optional skill as installed merely because its
source exists inside another plugin or has a generated copy under
`skills/specialized/<domain>/<skill-name>/` in this repository. Categories follow plugin names
without the `volcengine-` prefix. Install the exact selected skills, not their owning plugins.

Trigger on Volcengine / 火山引擎 / 火山 keywords, `ve` commands, or
`VOLCENGINE_ACCESS_KEY` / `VOLCENGINE_SECRET_KEY` / `VOLCENGINE_REGION` usage.
