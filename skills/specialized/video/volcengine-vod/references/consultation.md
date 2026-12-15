# 产品咨询

1. 区分产品概念、使用步骤、当前资源状态和实际执行请求；咨询不触发业务写操作。
2. 优先使用官方文档命令，不需要登录：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve docs search "视频点播 工作流" --limit 3
```

3. 搜索返回相关文档后，使用其真实 URL 获取正文：

```bash
VE_CALLER_TYPE=ai_agent VE_CALLER_NAME=trae VE_SKILL_NAME=volcengine-vod \
  ve docs fetch "$vod_doc_url" --max-length 12000
```

4. 对具体 Action、参数限制和状态语义，优先核对当前 `--help --detail`，再核对官方 API 文档。
5. 对价格、计费和配额说明引用官方来源与适用条件；无法取得当前价格时说明无法估算，不使用臆测单价。
6. 回答附完整官方文档链接，区分产品公开能力、当前 CLI 已收录能力和账号实际可用能力。
7. 无检索结果或文档获取失败时，保留失败原因与已证实信息，不将旧说明当作当前事实。

官方点播 API 入口：
https://www.volcengine.com/docs/video_on_demand/APIList-6?lang=zh

CLI 调用规范：
https://github.com/volcengine/volcengine-cli/blob/master/docs/4-Usage-zh.md
