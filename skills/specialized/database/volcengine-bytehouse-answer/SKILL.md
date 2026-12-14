---
name: volcengine-bytehouse-answer
description: Use when a user asks about ByteHouse CDW or CE product features, SQL syntax, or an accessible knowledge base. For CDW incident investigations use volcengine-bytehouse-diagnose. For CDW data retrieval or SQL drafting use volcengine-bytehouse-query. Recommend installing the matching skill if missing.
allowed-tools: Bash(python3 scripts/answer.py:*)
license: Apache-2.0
metadata:
  version: "1.0.0"
  openclaw:
    requires:
      bins: [python3]
  x-generated-from: plugins/volcengine-database/skills/volcengine-bytehouse-answer/SKILL.md
  x-generated: "true"
---

# Answer ByteHouse questions

Use the tenant's `answer` scene for product and knowledge-base questions, including general guidance on how to investigate slow queries. Ground the answer and any documentation citations in the service response. Only claim a knowledge base was searched when the service confirms it.

To investigate a specific CDW incident such as a slow query or failed import, use `volcengine-bytehouse-diagnose`. To explore CDW tables, retrieve data or images, or write or revise SQL, including DDL, DML, and DCL drafts, use `volcengine-bytehouse-query`. If the matching skill is unavailable, give its exact name and recommend installing it for the requested task. Skip this skill's script in either case.

## Call the service

Let the script read the tenant OpenAPI domain (`BYTEHOUSE_HOST`) and ByteHouse API Key (`BYTEHOUSE_PASSWORD`) from `~/.bytehouse_config.json`. For another environment, pass the user's config path with `--config-file PATH`, or ask for the path. Ask the user to set missing credentials locally. Do not inspect or copy the file or ask the user to paste a key. Keep keys and the `Authorization` header out of commands, tool output, logs, and replies.

Run `python3 scripts/answer.py < question.txt` from this skill's directory. Supply one nonblank question on stdin. Quote paths safely and keep raw user text out of shell code. Use `--vw-id ID` for a confirmed virtual warehouse ID and `--table database.table` for each confirmed table name.

On a new request, pass `--region REGION` when specified. Otherwise the script derives the region from the tenant hostname. If that fails, product Q&A without a selected knowledge base defaults to `cn-beijing`. Ask for the region if the script requires one for a selected knowledge base.

Pass `--knowledge-base-id ID` for each selected knowledge base on every request that should search it, including follow-ups about the same material. Reuse the IDs the user already confirmed. Ask for an ID only when the user requests a knowledge base and its ID is unclear. Omitting the option skips user knowledge-base retrieval.

To continue the same task, pass the returned `threadId` unchanged with `--thread-id ID`. Reuse it only for the same user, tenant host, environment, and scene. Repeat the previously specified `--region` unless the user selects another region. Pass the same custom configuration path and any selections that still apply.

## Use the result

On success, use `text` as the basis for the reply and retain `threadId` internally for follow-ups. On a nonzero exit, explain the redacted error and any available next step. Strip any appended trace ID from the error text.

Keep `scene`, `threadId`, `runId`, `traceId`, the raw JSON result, and the stderr `context:` line out of all user-facing replies, including error replies.

Give the answer in the user's language. Preserve any source links returned by the service and state uncertainty when the response lacks enough evidence.
