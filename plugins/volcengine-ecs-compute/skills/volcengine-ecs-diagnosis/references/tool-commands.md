# 工具命令清单

需要某个工具的参数、退出码或输出格式时，先读对应脚本的帮助，不猜参数：

```bash
python3 "$skill_dir/scripts/prepare_diagnosis.py" --help
python3 "$skill_dir/scripts/run_diagnosis.py" --help
python3 "$skill_dir/scripts/execute_diagnostic.py" --help
python3 "$skill_dir/scripts/audit_contract.py" --help
python3 "$skill_dir/scripts/summarize_history.py" --help
python3 "$skill_dir/scripts/summarize_permission_gap.py" --help
python3 "$skill_dir/scripts/render_config_summary.py" --help
python3 "$skill_dir/scripts/deliver_report.py" --help
python3 "$skill_dir/scripts/render_rule_gap.py" --help
python3 "$skill_dir/scripts/render_verified_report.py" --help
python3 "$skill_dir/scripts/render_repair_report.py" --help
python3 "$skill_dir/scripts/restore_security_rule.py" --help
python3 "$skill_dir/scripts/summarize_config.py" --help
python3 "$skill_dir/scripts/validate_observations.py" --help
python3 "$skill_dir/scripts/check_evidence_gaps.py" --help
python3 "$skill_dir/scripts/compare_protected_baseline.py" --help
python3 "$skill_dir/scripts/score_process_compliance.py" --help
```

`$skill_dir` 是本 Skill 的根目录，即包含本 `SKILL.md` 的目录。

观察校验、响应包络和字段diff仅检查给定输入，不证明来源真实性、业务或授权。
`score_process_compliance` 仅为**文案格式 lint**，不是合规分。
包内执行回执与宿主预算的责任范围见[执行边界](execution-boundary.md)。
