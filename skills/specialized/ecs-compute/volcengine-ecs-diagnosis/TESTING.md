# Verification scope

Candidate version: 1.0.7.

The reviewed candidate has 129 passing local Python unit tests. Six native TRAE
CLI scenarios used simulated ve and curl responses: original HTTP URL observation,
exact-rule mismatch, CPU AccessDenied, disk restoration history, nonsecret
configuration summary, and repair-plan awaiting explicit confirmation.
A separate simulated authorized-apply scenario recorded one write, serial
readback, and an independent HTTP sample.

These are limited simulated checks, not real-cloud acceptance, TRAE IDE
compatibility, a complete rerun of the original 84 cases, or an official LLM score.
Earlier failed candidate trajectories remain retained outside this repository.

Repository checks:

```bash
python3 scripts/sync_plugins.py --check
python3 scripts/validate_codex_plugin_layout.py
python3 -m unittest discover -s tests -v
```

These repository checks cover layout and generated distribution consistency.
They do not establish diagnosis correctness or production safety. Dedicated
skill-validator and ClawHub checks remain release gates before merging.

The Draft MR temporarily maps this candidate to the existing optional Service
Support plugin. Final ECS or OPC plugin placement requires maintainer review.
No new plugin is created and no merge is authorized before OA approval.
