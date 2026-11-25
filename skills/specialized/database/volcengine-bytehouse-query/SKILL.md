---
name: volcengine-bytehouse-query
description: Use when a user asks to explore ByteHouse CDW tables, query business data or tenant system tables, search stored images or text by description, or write or revise SQL, including DDL, DML, and DCL drafts. For CDW or CE product questions use volcengine-bytehouse-answer. For CDW incident investigations use volcengine-bytehouse-diagnose. Recommend installing the matching skill if missing.
allowed-tools: Bash(python3 scripts/query.py:*)
license: Apache-2.0
metadata:
  version: "1.0.0"
  openclaw:
    requires:
      bins: [python3]
  x-generated-from: plugins/volcengine-database/skills/volcengine-bytehouse-query/SKILL.md
  x-generated: "true"
---

# Query ByteHouse data

Use the tenant's `query` scene for schema discovery, data retrieval, and SQL development. Requests such as listing yesterday's slowest queries can be answered from the tenant's readable system tables. For live CE data, skip the call and explain that this skill connects only to CDW.

For CDW or CE product usage, SQL syntax explanations, or knowledge-base questions, use `volcengine-bytehouse-answer`. For CDW root-cause investigations and cluster health checks, use `volcengine-bytehouse-diagnose`. Also recommend diagnosis when the available system-table data cannot explain an operational issue. If the matching skill is unavailable, give its exact name and recommend installing it for the requested task.

Choose the mode based on what the user wants back.

- For **data or search results**, send the question in the default mode. The service discovers accessible tables, validates the read-only query, and executes it.
- To **write or revise read-only SQL**, pass `--sql-only`. The service may inspect schema and sample values, then validate the final statement without executing it.
- To **draft or revise DDL, DML, or DCL**, pass `--sql-only`. Label the returned statement as an unvalidated, unexecuted draft for review. If the user asks to apply a change, explain that the service only drafts these statements.

When sending a data question, keep the user's metric and any specified database or table in the question on stdin. If a source is specified, tell the service to stay within it and report when it cannot be found or read. For a count of rows added during a time window, tell the service to use a verified row creation or ingestion timestamp and report when that timestamp cannot be established. Ask the service to identify the source and time field used where applicable.

## Call the service

Let the script read the tenant OpenAPI domain (`BYTEHOUSE_HOST`) and ByteHouse API Key (`BYTEHOUSE_PASSWORD`) from `~/.bytehouse_config.json`. For another environment, pass the user's config path with `--config-file PATH`, or ask for the path. Ask the user to set missing credentials locally. Do not inspect or copy the file or ask the user to paste a key. Keep keys and the `Authorization` header out of commands, tool output, logs, and replies.

Run `python3 scripts/query.py < question.txt` from this skill's directory. Supply one nonblank question on stdin. Quote paths safely and keep raw user text out of shell code. Use `--vw-id ID` for a confirmed virtual warehouse ID and `--table database.table` for each confirmed table name. Pass `--data-source NAME` if the user supplies a data source hint.

On a new request, pass `--region REGION` when specified. Otherwise the script derives the region from the tenant hostname. Ask for the region only if the script reports that it needs one.

To continue the same task, pass the returned `threadId` unchanged with `--thread-id ID`. Reuse it only for the same user, tenant host, environment, and scene. Repeat the previously specified `--region` unless the user selects another region. Pass the same custom configuration path and any selections that still apply.

## Use the result

On success, use `text` as the basis for the reply and retain `threadId` internally for follow-ups. On a nonzero exit, explain the redacted error and any available next step. Strip any appended trace ID from the error text.

Keep `scene`, `threadId`, `runId`, `traceId`, the raw JSON result, and the stderr `context:` line out of all user-facing replies, including error replies.

For a data question, present the returned answer and executed SQL when they support the requested source and metric. If the response uses a different source or treats a business date or partition timestamp as evidence of when rows were added, explain the gap and ask the user to confirm the source or field before reporting a count. For SQL-only generation, preserve the returned SQL and its caveats. Do not invent SQL, table names, or query results when the service cannot provide them.
