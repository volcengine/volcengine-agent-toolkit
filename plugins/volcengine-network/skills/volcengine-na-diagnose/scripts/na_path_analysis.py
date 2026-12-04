#!/usr/bin/env python3
# Copyright (c) 2025 Beijing Volcano Engine Technology Co., Ltd. and/or its affiliates.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
# Adapted for Volcengine Agent Toolkit operation confirmation.

"""Validate path inputs, call ve and present path analysis evidence."""

from __future__ import annotations

import argparse
from typing import Any, Dict, Optional

from na_path_analysis_common import FINISH_STATUS, SkillError, emit, field, input_payload, resolve_api_call_region
from na_path_analysis_inputs import confirmation_assistant_response, confirmation_summary, missing_input_prompt, normalize_input
from na_path_analysis_report import build_report_assistant_response, summarize_report
from na_path_analysis_resolve import resolve_assistant_response, resolve_resource
from na_path_analysis_cli import CliError, create_path_analysis, poll_report


def command_error_response(operation: str, error: Any, next_action: Optional[str] = None) -> str:
    lines = [f"{operation} 执行失败。", f"- 错误：{error}"]
    if next_action:
        lines.append(f"- 下一步：{next_action}")
    return "\n".join(lines)


def emit_assistant_or_json(payload: Dict[str, Any], exit_code: int, args: argparse.Namespace) -> None:
    if getattr(args, "json_output", False):
        emit(payload, exit_code)
    if payload.get("assistant_response"):
        print(payload["assistant_response"])
        raise SystemExit(exit_code)
    emit(payload, exit_code)


def cmd_normalize(args: argparse.Namespace) -> None:
    try:
        normalized = normalize_input(args)
        emit(
            {
                "ok": True,
                "operation": "normalize",
                "normalized_input": normalized,
                "confirmation_summary": confirmation_summary(normalized),
                "assistant_response": confirmation_assistant_response(normalized),
                "next_action": "核对 confirmation_summary，按当前 CLI 确认模式处理后，用相同入参运行 analyze --confirmed。",
            }
        )
    except SkillError as exc:
        emit(
            {
                "ok": False,
                "operation": "normalize",
                "error": str(exc),
                "assistant_response": command_error_response(
                    "标准化检查",
                    str(exc),
                    "请修正入参后重新运行 normalize；不要在错误未修复时发起路径分析。",
                ),
            },
            2,
        )


def cmd_resolve(args: argparse.Namespace) -> None:
    try:
        payload = resolve_resource(args)
    except SkillError as exc:
        payload = {
            "ok": False,
            "operation": "resolve",
            "input": input_payload(args),
            "query_attempts": [],
            "candidates": [],
            "candidate_count": 0,
            "resolution_status": "error",
            "error": str(exc),
            "next_action": "请先修正输入、CLI 依赖或权限问题，然后重新运行 resolve。",
        }
        payload["assistant_response"] = resolve_assistant_response(payload)
        emit(payload, 2)
    except CliError as exc:
        payload = {
            "ok": False,
            "operation": "resolve",
            "input": input_payload(args),
            "query_attempts": [],
            "candidates": [],
            "candidate_count": 0,
            "resolution_status": "error",
            "error": str(exc),
            "next_action": "请检查只读资源查询权限后重试。",
        }
        payload["assistant_response"] = resolve_assistant_response(payload)
        emit(payload, 1)
    emit(payload, 0 if payload.get("ok") else 2)


def cmd_prompt_missing_input(args: argparse.Namespace) -> None:
    try:
        prompt = missing_input_prompt(
            args.source_type,
            args.target_type,
            args.source_type_confirmed,
            args.target_type_confirmed,
            args.source_id,
            args.source_ip,
            args.target_id,
            args.target_ip,
            args.protocol,
            args.target_port,
        )
        emit(
            {
                "ok": True,
                "operation": "prompt",
                "prompt_type": "missing-input",
                **prompt,
                "assistant_response": prompt["user_prompt"],
                "next_action": "请向用户展示 user_prompt。后续按用户补充的信息判断：入参完整则进入 normalize；入参不完整但查询条件足够则进入 resolve；信息仍不足则继续请用户补充。",
            }
        )
    except SkillError as exc:
        emit(
            {
                "ok": False,
                "operation": "prompt",
                "prompt_type": "missing-input",
                "error": str(exc),
                "assistant_response": command_error_response("提示语生成", str(exc), "请修正资源类型参数后重试。"),
            },
            2,
        )


def show_report(args, region, path_report_id, normalized=None, create_result=None):
    try:
        report, attempts = poll_report(
            region, path_report_id, args.timeout_seconds, args.poll_interval,
            profile=args.profile, approved=args.command == "report" and args.yes,
        )
    except (CliError, SkillError) as exc:
        path_id = (create_result or {}).get("PathId")
        path_hint = f"PathId={path_id}，" if path_id else ""
        next_action = (
            f"保留 {path_hint}PathReportId={path_report_id} 和调用地域 {region}，"
            "修复查询问题后用 report 继续查询。"
        )
        emit_assistant_or_json(
            {
                "ok": False,
                "operation": args.command,
                "api_call_region": region,
                "path_report_id": path_report_id,
                "create_result": create_result,
                "error": str(exc),
                "error_code": getattr(exc, "code", None),
                "assistant_response": command_error_response("报告查询", str(exc), next_action),
            },
            1,
            args,
        )

    summary = summarize_report(report)
    assistant_response = build_report_assistant_response(
        summary,
        report=report,
        normalized_input=normalized,
        create_result=create_result,
        path_report_id=path_report_id,
        operation=args.command,
    )
    finished = summary["status"] == FINISH_STATUS
    if summary["conclusion"] == "pending":
        assistant_response += f"\n\n报告仍在处理中，可使用同一个 PathReportId 和调用地域 {region} 继续查询。"
    summary["assistant_response"] = assistant_response
    emit_assistant_or_json(
        {
            "ok": finished,
            "operation": args.command,
            "api_call_region": region,
            "normalized_input": normalized,
            "create_result": create_result,
            "path_report_id": path_report_id,
            "poll_attempts": attempts,
            "report": report,
            "summary": summary,
            "assistant_response": assistant_response,
        },
        0 if finished else 3,
        args,
    )


def cmd_analyze(args: argparse.Namespace) -> None:
    try:
        normalized = normalize_input(args)
        if not args.confirmed:
            emit_assistant_or_json(
                {
                    "ok": False,
                    "operation": "analyze",
                    "normalized_input": normalized,
                    "confirmation_summary": confirmation_summary(normalized),
                    "assistant_response": confirmation_assistant_response(normalized),
                    "next_action": "核对入参并遵循 CLI 确认规则后，追加 --confirmed 再执行。",
                },
                2,
                args,
            )
        create_result = create_path_analysis(normalized, profile=args.profile, approved=args.yes)
        path_report_id = field(create_result, "path_report_id", "PathReportId")
        if not path_report_id:
            path_id = field(create_result, "path_id", "PathId")
            path_hint = f"已返回的 PathId 为 {path_id}。" if path_id else ""
            raise CliError(f"CreatePathAnalysis 未返回 PathReportId。{path_hint}")
    except (CliError, SkillError) as exc:
        error_code = getattr(exc, "code", None)
        next_action = {
            "SafetyPolicyDenied": "安全策略已拒绝该操作，当前操作已停止。",
            "SafetyPolicyConfirmationRequired": "仅在用户批准此次拦截后，为同一创建请求追加一次 --yes。",
        }.get(error_code, "先核对任务是否已受理，再决定是否重新发起。")
        emit_assistant_or_json(
            {
                "ok": False,
                "operation": "analyze",
                "error": str(exc),
                "error_code": error_code,
                "assistant_response": command_error_response("路径分析", str(exc), next_action),
            },
            2 if isinstance(exc, SkillError) else 1,
            args,
        )
    show_report(args, normalized["api_call_region"], path_report_id, normalized, create_result)


def cmd_report(args: argparse.Namespace) -> None:
    try:
        region = resolve_api_call_region(args.region)["api_call_region"]
    except SkillError as exc:
        emit_assistant_or_json(
            {
                "ok": False,
                "operation": "report",
                "error": str(exc),
                "assistant_response": command_error_response("报告查询", str(exc)),
            },
            2,
            args,
        )
    show_report(args, region, args.path_report_id)


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("请填写大于 0 的整数。")
    return number


def add_path_analysis_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--region",
        default=None,
        help="Optional NA API call region override. Takes precedence over VOLCENGINE_REGION; defaults to cn-beijing.",
    )
    parser.add_argument("--source-type", required=True)
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--source-ip")
    parser.add_argument("--target-type", required=True)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--target-ip")
    parser.add_argument("--protocol", required=True)
    parser.add_argument("--target-port")
    parser.add_argument("--path-name")
    parser.add_argument("--description")
    parser.add_argument("--source-region")
    parser.add_argument("--target-region")
    parser.add_argument("--save", default=False, action="store_true")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Volcengine NA path analysis helper.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    normalize = subparsers.add_parser("normalize", help="Normalize and validate path-analysis input.")
    add_path_analysis_args(normalize)
    normalize.set_defaults(func=cmd_normalize)

    resolve = subparsers.add_parser("resolve", help="Resolve partial resource information into path-analysis fields.")
    resolve.add_argument("--side", required=True, choices=["source", "target"])
    resolve.add_argument("--resource-type", help="Optional resource type to resolve.")
    resolve.add_argument("--resource-region")
    resolve.add_argument("--id")
    resolve.add_argument("--ip")
    resolve.add_argument("--name")
    resolve.add_argument("--profile", help="Use the Volcengine CLI profile selected by the user.")
    resolve.set_defaults(func=cmd_resolve)

    prompt = subparsers.add_parser("prompt", help="Generate fixed user-facing prompts without calling cloud APIs.")
    prompt_subparsers = prompt.add_subparsers(dest="prompt_type", required=True)
    missing_input = prompt_subparsers.add_parser(
        "missing-input",
        help="Generate the two-option prompt for missing path-analysis input fields.",
    )
    missing_input.add_argument("--source-type")
    missing_input.add_argument("--target-type")
    missing_input.add_argument("--source-type-confirmed", default=False, action="store_true")
    missing_input.add_argument("--target-type-confirmed", default=False, action="store_true")
    missing_input.add_argument("--source-id")
    missing_input.add_argument("--source-ip")
    missing_input.add_argument("--target-id")
    missing_input.add_argument("--target-ip")
    missing_input.add_argument("--protocol")
    missing_input.add_argument("--target-port")
    missing_input.set_defaults(func=cmd_prompt_missing_input)

    analyze = subparsers.add_parser("analyze", help="Create path analysis and poll report.")
    add_path_analysis_args(analyze)
    analyze.add_argument("--confirmed", default=False, action="store_true", help="Proceed after reviewing normalized inputs and following the applicable CLI confirmation rules.")
    analyze.add_argument("--profile", help="Use the Volcengine CLI profile selected by the user.")
    analyze.add_argument("--yes", action="store_true", help="Retry a ve creation explicitly approved after a policy prompt.")
    analyze.add_argument("--timeout-seconds", type=positive_int, default=180)
    analyze.add_argument("--poll-interval", type=positive_int, default=5)
    analyze.add_argument("--json", dest="json_output", default=False, action="store_true", help="Print the full JSON payload instead of the final user-facing response.")
    analyze.set_defaults(func=cmd_analyze)

    report = subparsers.add_parser("report", help="Poll and parse an existing path report.")
    report.add_argument(
        "--region",
        default=None,
        help="Optional NA API call region override. Takes precedence over VOLCENGINE_REGION; defaults to cn-beijing.",
    )
    report.add_argument("--path-report-id", required=True)
    report.add_argument("--profile", help="Use the Volcengine CLI profile selected by the user.")
    report.add_argument("--yes", action="store_true", help="Retry the first report query explicitly approved after a ve policy prompt.")
    report.add_argument("--timeout-seconds", type=positive_int, default=180)
    report.add_argument("--poll-interval", type=positive_int, default=5)
    report.add_argument("--json", dest="json_output", default=False, action="store_true", help="Print the full JSON payload instead of the final user-facing response.")
    report.set_defaults(func=cmd_report)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
