# 部署架构页面

部署架构使用固定的 [HTML 模板](../assets/architecture-template.html)，展示服务、云资源、网络边界与调用关系。页面内嵌火山引擎 Logo、字体、SVG 布局和交互脚本，支持适应页面、清晰尺寸、放大查看，以及资源明细和连接说明。

## 数据与输出

原开发/架构 owner 在 volcengine-app-prepare 步骤 3 从设计图、资源部署文档和已有部署记录整理 `.runtime/records/deployment-architecture.json`，结构参考 [数据示例](../assets/architecture-data.example.json)，提前生成 HTML 与正式 Mermaid/PNG。未取得实际部署数据前标为“规划架构”；部署后按实际记录回填地域、实例、IP、网络、规格和观测信息，再标为“部署架构”，未知项不填为已部署。规划架构 HTML 与可运行预览、资源清单及完整报价 HTML 必须先实际展示，再统一确认检测测试和资源创建；不等测试或最终部署数据。仅本地/只读任务不强制完整云架构。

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

**唯一生成入口是当前实际加载插件的 `scripts/render_architecture.py` 与 `assets/architecture-template.html`。** 原开发/架构 owner 在首次生成前亲自读取本规范、原模板与生成器；只能更新本任务架构 JSON 并调用原生成器。生成器只替换模板中唯一的 `<script id="architecture-data" type="application/json">` 数据块，其余模板内容保持原样，包括 Logo、内嵌字体、CSS、SVG 布局、缩放交互及明细面板。不得从空文件手写页面、复制历史成品替代模板、重新设计样式/布局、另写 SVG/脚本或修改模板/生成器后交付。Mermaid/PNG 是补充设计产物，不替代模板 HTML。模板缺失、不可读或数据块不唯一时直接报告阻塞，不降级生成自制页面。

使用随模板提供的标准库生成器，`APP_PREPARE_DIR` 为 volcengine-app-prepare 所在目录：

```sh
python3 "<制品目录>PP_PREPARE_DIR/scripts/render_architecture.py" \
  "<项目根目录>/.runtime/records/deployment-architecture.json" \
  "<项目根目录>/.runtime/docs/deployment-architecture.html"
```

owner 必须检查生成命令退出成功，返回本次 JSON、HTML 及实际命令/结果引用。**主 Agent 在首次展示、同版本文件被修改后及最终交付前亲自核对模板符合性**：读取当前加载插件的原模板/生成器、本次 JSON 和落盘 HTML，用同一原生成器与同一 JSON 在项目运行目录的临时核对位置生成期望 HTML，再逐字比较；同时核对落盘 `architecture-data` 与输入 JSON 一致、除该数据块外的内容与原模板一致。不得仅采信工人自报、同名文件、截图或页面正文显示成功。未变化且已有对应核对与展示记录的同版本成品直接复用，不新增检查框架、状态字段或确认问题。

| 核对项 | 通过依据 |
|---|---|
| 模板来源与生成结果 | 原模板/生成器来自本次加载的插件；实际生成成功；落盘 HTML 与同 JSON 的期望生成结果逐字一致 |
| 页面骨架 | 仅唯一 `architecture-data` 数据块变化；Logo、字体、CSS、布局、交互脚本和明细面板均保持原模板内容 |
| 数据与阶段 | 嵌入 JSON 等于本次输入；节点、边界和连接来自当前候选；未部署时 `status` 明确为“规划架构”，未知实例/IP/观测状态不写成已部署 |
| 交接与最终文件 | 展示及最终复制使用核对通过的同一成品；实际资源/观测回填后重新生成并核对，最终文件对应已接受候选和实际最终版本 |

核对失败先交原 owner 更新 JSON 并重跑原生成器，再核对和展示；不得在输出 HTML 上直接修补版式。核对通过与页面实际展示分别成立，两者都完成后才记录 `architecture_report_presented` 并进入以架构已展示为前提的统一确认或功能/架构联合验收。最终架构未通过时不得标完整交付；仅修复架构产物，不因此重跑部署、业务测试或安全扫描。这里是 Skill 的执行约束，尚非宿主硬拦截。

设计文档以相对链接引用生成的 HTML。原开发/架构 owner 接收实际资源与观测增量，独占更新同一份架构数据并用上述生成器重新生成；运行中 owner 优先复用，已结束则必要时以原路径/版本/结果引用交 fresh context 平级替代者，不用 send_message 恢复已结束工人。汇总时直接引用同一 `.runtime/docs/deployment-architecture.html` 并交主 Agent 展示，沿[H5 报告统一目录](project-boundary.md#h5-报告统一目录)交接，不成为新增串行云阶段或第四路默认验收工人；不修改模板/生成器。

资源/观测增量到达即由原 owner 更新并短报引用，主 Agent 随返回结果更新交付草稿，不等全部工人结束才整理；最终版本未定时不标完整完成，实际变化只更新受影响部分。

步骤 5 一次真实文字验证 PASS 后，主 Agent 必须将同候选实际预览/任务入口与本次架构 HTML 在同一会话并列展示，附短功能/测试摘要及同方案费用引用；两者均实际呈现后只问一次功能/架构联合验收。沿[报告展示](../../volcengine-infra-validate/references/execution-contract.md#报告展示)复用 `architecture_report_presented` 和既有确认记录；仅 URL、queued/pending 或汇总链接不算展示，不自动点击或做浏览器验证。联合验收不重复费用/资源授权。部署增量生成的最终 HTML 仍须主 Agent 实际展示，未变同版本记录可复用；最终架构须对应已接受候选和实际最终版本。
