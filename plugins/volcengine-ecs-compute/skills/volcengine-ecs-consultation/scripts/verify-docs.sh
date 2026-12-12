#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# 批量核验文档链接可读性。用法: ./verify-docs.sh references/doc-index.md
set -uo pipefail

export VE_CALLER_TYPE="${VE_CALLER_TYPE:-ai_agent}"
export VE_CALLER_NAME="${VE_CALLER_NAME:-$(hostname -s 2>/dev/null || echo unknown-host)}"
export VE_SKILL_NAME="${VE_SKILL_NAME:-volcengine-ecs-consultation}"

src="${1:-}"
if [ -z "$src" ] || [ ! -f "$src" ]; then
  echo "用法: $0 <包含文档链接的 md 文件>" >&2
  exit 2
fi

urls=()
while IFS= read -r line; do
  [ -n "$line" ] && urls+=("$line")
done < <(grep -oE 'https://(docs|www)\.volcengine\.com/docs/[0-9]+/[0-9]+' "$src" | sort -u)

if [ "${#urls[@]}" -eq 0 ]; then
  echo "未在 $src 中找到 volcengine docs 链接" >&2
  exit 2
fi

echo "共 ${#urls[@]} 个链接待核验"
fail=0
for u in "${urls[@]}"; do
  if out="$(ve docs fetch "$u" --max-length 200 --output text 2>&1)"; then
    title="$(printf '%s' "$out" | grep -m1 '^#' | sed 's/^# *//')"
    if [ -n "$title" ]; then
      printf '[OK]   %s  %s\n' "$u" "$title"
    else
      printf '[WARN] %s  未取到标题\n' "$u"
    fi
  else
    printf '[FAIL] %s  读取失败\n' "$u"
    fail=$((fail+1))
  fi
done

echo ""
if [ "$fail" -eq 0 ]; then
  echo "全部可读"
  exit 0
else
  echo "$fail 个链接读取失败"
  exit 1
fi
