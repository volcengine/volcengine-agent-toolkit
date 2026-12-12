# 部署架构页面

部署架构使用固定的 [HTML 模板](../assets/architecture-template.html)，展示服务、云资源、网络边界与调用关系。页面内嵌火山引擎 Logo、字体、SVG 布局和交互脚本，支持适应页面、清晰尺寸、放大查看，以及资源明细和连接说明。

## 数据与输出

原开发/架构 owner 在 volcengine-app-prepare 步骤 3 从设计图、资源部署文档和已有部署记录整理 `P/docs/deployment-architecture.json`，结构参考 [数据示例](../assets/architecture-data.example.json)，提前生成 HTML 与正式 Mermaid/PNG。未取得实际部署数据前标为“规划架构”；部署后按实际记录回填地域、实例、IP、网络、规格和观测信息，再标为“部署架构”，未知项不填为已部署。架构/规格与完整报价就绪即早期资源询问，不等 HTML/PNG 完成。仅本地/只读任务不强制完整云架构。

| 字段 | 内容 |
|---|---|
| `title`、`caption`、`status` | 项目标题、部署说明和架构状态 |
| `summary`、`source` | 架构简介及资料时间或来源 |
| `groups` | 地域、VPC、子网、实例等边界；`parent` 表示包含关系 |
| `nodes` | 服务与资源；`group` 表示归属，`details` 写规格和端口等信息 |
| `column`、`row` | 节点从左到右、从上到下的逻辑位置；`row` 可省略 |
| `links` | 节点连接；`from`、`to` 引用节点，`label` 写用途或协议 |
| `kind` | `business` 业务访问、`data` 数据读写、`telemetry` 观测、`external` 外部服务 |

## 生成与交接

使用随模板提供的标准库生成器，`APP_PREPARE_DIR` 为 volcengine-app-prepare 所在目录：

```sh
python3 "$APP_PREPARE_DIR/scripts/render_architecture.py" \
  "$P/docs/deployment-architecture.json" \
  "$P/docs/deployment-architecture.html"
```

设计文档以相对链接引用生成的 HTML。原开发/架构 owner 接收实际资源与观测增量，独占更新同一份架构数据并用上述生成器重新生成；运行中 owner 优先复用，已结束则必要时以原路径/版本/结果引用交 fresh context 平级替代者，不用 send_message 恢复已结束工人。汇总时将最终 HTML 复制到 `W/docs/deployment-architecture.html` 并交主 Agent 展示，不成为新增串行云阶段或第四路默认验收工人；不修改模板/生成器。

资源/观测增量到达即由原 owner 更新并短报引用，主 Agent 随返回结果更新交付草稿，不等全部工人结束才整理；最终版本未定时不标完整完成，实际变化只更新受影响部分。

步骤 5 一次真实文字验证 PASS 后，主 Agent 必须将同候选实际预览/任务入口与本次架构 HTML 在同一会话并列展示，附短功能/测试摘要及同方案费用引用；两者均实际呈现后只问一次功能/架构联合验收。沿[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)复用 `architecture_report_presented` 和既有确认记录；仅 URL、queued/pending 或汇总链接不算展示，不自动点击或做浏览器验证。联合验收不重复费用/资源授权。部署增量生成的最终 HTML 仍须主 Agent 实际展示，未变同版本记录可复用；最终架构须对应已接受候选和实际最终版本。
