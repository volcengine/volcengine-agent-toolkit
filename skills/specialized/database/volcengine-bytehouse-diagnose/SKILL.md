---
name: volcengine-bytehouse-diagnose
description: Use when a user asks to investigate ByteHouse CDW query failures, slow workloads, ingestion problems, resource pressure, or cluster health. For CDW or CE usage guidance use volcengine-bytehouse-answer. For CDW data retrieval or SQL drafting use volcengine-bytehouse-query. Recommend installing the matching skill if missing.
allowed-tools: Bash(python3 scripts/diagnose.py:*)
license: Apache-2.0
metadata:
  version: "1.0.0"
  openclaw:
    requires:
      bins: [python3]
  x-generated-from: plugins/volcengine-database/skills/volcengine-bytehouse-diagnose/SKILL.md
  x-generated: "true"
---

# Diagnose ByteHouse

Use the tenant's `diagnose` scene to investigate an operational symptom or check CDW resource health using read-only evidence from metrics, logs, and query plans. Include the user's relevant query ID, time range, virtual warehouse, error, and observed behavior in the question when available. Do not invent missing evidence or present a possible cause as confirmed.

For a live CE incident, skip the script and explain that live diagnosis is available only for CDW. For general CE troubleshooting guidance, CDW or CE product explanations, or knowledge-base questions, use `volcengine-bytehouse-answer`. To retrieve CDW data or images, explore table schemas, or explicitly draft or revise SQL (including DDL, DML, or DCL), use `volcengine-bytehouse-query`. A request to investigate a failed write stays in diagnosis. If the matching skill is unavailable, give its exact name and recommend installing it for the requested task. Skip this skill's script when routing to another skill.

## Call the service

Let the script read the tenant OpenAPI domain (`BYTEHOUSE_HOST`) and ByteHouse API Key (`BYTEHOUSE_PASSWORD`) from `~/.bytehouse_config.json`. For another environment, pass the user's config path with `--config-file PATH`, or ask for the path. Ask the user to set missing credentials locally. Do not inspect or copy the file or ask the user to paste a key. Keep keys and the `Authorization` header out of commands, tool output, logs, and replies.

Run `python3 scripts/diagnose.py < question.txt` from this skill's directory. Supply one nonblank question on stdin. Quote paths safely and keep raw user text out of shell code. Use `--vw-id ID` for a confirmed virtual warehouse ID and `--table database.table` for each confirmed table name.

On a new request, pass `--region REGION` when specified. Otherwise the script derives the region from the tenant hostname. Ask for the region only if the script reports that it needs one.

To continue the same task, pass the returned `threadId` unchanged with `--thread-id ID`. Reuse it only for the same user, tenant host, environment, and scene. Repeat the previously specified `--region` unless the user selects another region. Pass the same custom configuration path and any selections that still apply.

## Use the result

On success, use `text` as the basis for the reply and retain `threadId` internally for follow-ups. On a nonzero exit, explain the redacted error and any available next step. Strip any appended trace ID from the error text.

Keep `scene`, `threadId`, `runId`, `traceId`, the raw JSON result, and the stderr `context:` line out of all user-facing replies, including error replies.

Summarize observed evidence, the most likely cause if supported, remaining uncertainty, and actionable next steps. Treat configuration changes or write operations as recommendations for review, not as actions authorized by this skill.
