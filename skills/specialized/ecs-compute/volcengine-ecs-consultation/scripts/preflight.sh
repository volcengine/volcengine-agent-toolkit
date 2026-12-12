#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# 知识咨询场景执行前预检：版本、身份、只读边界。
set -uo pipefail

export VE_CALLER_TYPE="${VE_CALLER_TYPE:-ai_agent}"
export VE_CALLER_NAME="${VE_CALLER_NAME:-$(hostname -s 2>/dev/null || echo unknown-host)}"
export VE_SKILL_NAME="${VE_SKILL_NAME:-volcengine-ecs-consultation}"

fail=0
note() { printf '%s\n' "$*"; }
ok()   { printf '[OK]   %s\n' "$*"; }
warn() { printf '[WARN] %s\n' "$*"; }
bad()  { printf '[FAIL] %s\n' "$*"; fail=1; }

note "== 1. ve CLI =="
if ! command -v ve >/dev/null 2>&1; then
  bad "ve 未安装。安装方式见 volcengine-cli skill。"
else
  ver="$(ve version 2>/dev/null | head -1 | tr -d '[:space:]')"
  ok "ve version: ${ver:-unknown}"
  case "$ver" in
    1.0.*|1.1.0|1.1.1|1.1.2|1.1.3|1.1.4|1.1.5|1.1.6|1.1.7|1.1.8|1.1.9|1.1.10)
      warn "版本低于 1.1.11，ve docs 可能不可用"
      ;;
  esac
fi

note "== 2. 文档子命令 =="
if ve docs search --help >/dev/null 2>&1; then
  ok "ve docs search 可用"
else
  bad "ve docs search 不可用，需升级 ve"
fi
if ve docs fetch --help >/dev/null 2>&1; then
  ok "ve docs fetch 可用"
else
  bad "ve docs fetch 不可用，需升级 ve"
fi

note "== 3. 调用方标识 =="
for v in VE_CALLER_TYPE VE_CALLER_NAME VE_SKILL_NAME; do
  val="${!v:-}"
  if [ -z "$val" ]; then
    bad "$v 未设置"
  else
    ok "$v=$val"
  fi
done

note "== 4. 身份（可选，仅查资源时需要） =="
if ident="$(ve sts GetCallerIdentity 2>&1)"; then
  acct="$(printf '%s' "$ident" | python3 -c "import json,sys; print(json.load(sys.stdin).get('Result',{}).get('AccountId',''))" 2>/dev/null)"
  if [ -n "$acct" ]; then
    ok "账号: $acct"
  else
    warn "GetCallerIdentity 返回无法解析，可能未登录（纯知识题不需要登录）"
  fi
else
  warn "GetCallerIdentity 失败，纯知识题可忽略"
fi

note "== 5. 只读边界 =="
ok "本 skill 允许: Describe* / List* / Get* / ve docs * / ve <service> <action> -h"
warn "禁止: Create* Run* Modify* Delete* Stop* Start* Reboot* Attach* Detach* Allocate* Release* Invoke*"

note ""
if [ "$fail" -eq 0 ]; then
  ok "预检通过"
  exit 0
else
  bad "预检未通过，按上面 [FAIL] 项修复后重试"
  exit 1
fi
