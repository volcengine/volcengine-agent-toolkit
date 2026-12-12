# Verification scope

Candidate version: 1.1.0.

Local candidate checks: 27 passing tests covering inventory errors, pagination,
identity redaction, source-side summaries, task locking, task and contract drift,
unknown resource/cost delivery and idempotency boundaries.

Native Agent simulation: the response-loss branch used a local fake ve executable.
It recorded one read query, retained the original unknown intent and host identity,
read back the task and evidence, and did not create, delete or request permissions.
The final reply retained unknown resources/costs and prohibited a new ClientToken
while the original intent remained unresolved.

These checks are not real-cloud acceptance, a complete rerun of the original
evaluation dataset, authorized end-to-end execution, or an official quality score.

Repository validation:

```bash
python3 scripts/sync_plugins.py --check
python3 scripts/validate_codex_plugin_layout.py
python3 -m unittest discover -s tests -v
```

Repository tests cover layout, generated copies and installer behavior, not cloud
execution correctness.
