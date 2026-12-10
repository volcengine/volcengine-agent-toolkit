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

"""Call Volcengine OpenAPIs through the Toolkit CLI."""

import json
import subprocess
import time

from na_path_analysis_common import DEFAULT_API_CALL_REGION, RUNNING_STATUSES, SkillError


class CliError(RuntimeError):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def _json_object(output):
    try:
        value = json.loads(output)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}


def call_api(service, action, arguments, *, region, profile=None, timeout=30, approved=False):
    command = ["ve", service, action, *arguments, "--region", region, "--output", "json"]
    if profile:
        if profile.startswith("--"):
            raise SkillError("请提供有效的 CLI profile。")
        command.extend(["--profile", profile])
    if approved:
        command.append("--yes")
    try:
        process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise CliError("找不到 ve，请按 volcengine-cli 的指引安装 CLI。") from exc
    except subprocess.TimeoutExpired as exc:
        raise CliError(f"{action} 请求超时。") from exc
    except OSError as exc:
        raise CliError(f"无法启动 ve（{exc.__class__.__name__}）。") from exc

    response = _json_object(process.stdout)
    for output in (response, _json_object(process.stderr)):
        metadata = output.get("ResponseMetadata") or {}
        error = metadata.get("Error") or {}
        if error:
            code = error.get("Code") or "UnknownError"
            message = error.get("Message") or "未返回错误描述。"
            request_id = metadata.get("RequestId")
            request_hint = f"（RequestId={request_id}）" if request_id else ""
            raise CliError(f"{action} 返回 {code}{request_hint}：{message}", code)
    if process.returncode:
        diagnostic = (process.stderr + process.stdout).lower()
        if "operation blocked by safety policy" in diagnostic or "操作被安全策略拒绝" in diagnostic:
            raise CliError(f"ve 安全策略已拒绝 {action}，请求未发送。", "SafetyPolicyDenied")
        if "safety policy requires confirmation" in diagnostic or "安全策略要求确认" in diagnostic:
            raise CliError(f"ve 安全策略要求确认 {action}，请求未发送。", "SafetyPolicyConfirmationRequired")
        if "failed to refresh session token" in diagnostic or "no active session" in diagnostic:
            raise CliError("ve 登录会话不可用，请按 volcengine-cli 的认证流程恢复。", "AuthenticationRequired")
        raise CliError(f"ve {action} 执行失败（退出码 {process.returncode}），未返回结构化 API 错误。")
    result = response.get("Result")
    if not isinstance(result, dict):
        raise CliError(f"{action} 未返回有效的 JSON Result。")
    return result


def search_resources(filters, max_results=100, *, profile=None):
    request = {
        "Filter": [
            {"Key": item["key"], "MatchType": item["match_type"], "Values": item["values"]}
            for item in filters
        ],
        "MaxResults": max_results,
    }
    resources = []
    seen_tokens = set()
    while True:
        result = call_api(
            "resourcecenter", "SearchResources", ["--body", json.dumps(request, ensure_ascii=False)],
            region=DEFAULT_API_CALL_REGION, profile=profile,
        )
        resources.extend(result.get("Resources") or [])
        next_token = result.get("NextToken")
        if not next_token:
            return {"Resources": resources}
        if next_token in seen_tokens:
            raise CliError("资源中心返回了重复的 NextToken，查询未完成。")
        seen_tokens.add(next_token)
        request["NextToken"] = next_token


def create_path_analysis(normalized, *, profile=None, approved=False):
    parameters = {
        "PathName": normalized["path_name"],
        "Description": normalized.get("description"),
        "Protocol": normalized["protocol"],
        "Save": str(normalized["save"]).lower(),
        "SourceId": normalized["source_id"],
        "SourceType": normalized["source_type"],
        "SourceIP": normalized.get("source_ip"),
        "TargetId": normalized["target_id"],
        "TargetType": normalized["target_type"],
        "TargetIP": normalized.get("target_ip"),
        "TargetPort": normalized.get("target_port"),
    }
    arguments = []
    for key, value in parameters.items():
        if value is None:
            continue
        value = str(value)
        if value.startswith("--"):
            raise SkillError(f"{key} 不能以两个连字符开头。")
        arguments.extend([f"--{key}", value])
    return call_api(
        "na", "CreatePathAnalysis", arguments, region=normalized["api_call_region"], profile=profile, approved=approved
    )


def poll_report(region, path_report_id, timeout_seconds, poll_interval, *, profile=None, approved=False):
    if not path_report_id or path_report_id.startswith("--"):
        raise SkillError("请提供有效的 PathReportId。")
    deadline = time.monotonic() + timeout_seconds
    report = {}
    attempts = []
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        report = call_api(
            "na", "GetAnalysisPathReport", ["--PathReportId", path_report_id],
            region=region, profile=profile, timeout=min(30, remaining), approved=approved and not attempts,
        )
        status = report.get("Status")
        if not status:
            raise SkillError("GetAnalysisPathReport 未返回报告状态。")
        attempts.append({"status": status, "time": int(time.time())})
        if status not in RUNNING_STATUSES:
            break
        time.sleep(max(0, min(poll_interval, deadline - time.monotonic())))
    return report, attempts
