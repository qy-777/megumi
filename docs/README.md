# 文档层 · docs/

总入口见仓库根目录 [`README.md`](../README.md)，架构契约见 [`ARCHITECTURE.md`](ARCHITECTURE.md)。本目录集中全部说明、复现与学术文档。

## M3 入口

- [Mod 编写与自检](MOD_AUTHORING.md) — 单文件、纯数据 ZIP、可选钩子、开局码、断点与回接。
- [无头实验与归档](../studio/benchmark/README.md) — 扫描、轮换、续跑、重放与统计口径。

## 架构与规范
- [ARCHITECTURE.md](ARCHITECTURE.md) — 目录职责、调用方向与红线（冻结科研层 / studio 软件层 / docs 文档层 / paper 规范层）。
- [ENGINE.md](ENGINE.md) — 形式化语义与内核规范。
- [MOD_DEV_GUIDE.md](MOD_DEV_GUIDE.md) — **零源码依赖**的 Mod/模板开发主指南：Hello Mod、字段字典、泛函钩子契约卡、5 种 Effect、剧本配方与体检排错表。
- [LLM_MOD_PROMPT.md](LLM_MOD_PROMPT.md) — **开箱即用的系统提示词**：复制给任意 LLM 即可生成合法 `world.yaml` + `ui.yaml`（含字段表、引擎规则与黄金模板）。
- [API.md](API.md) — 产品化端点：`sandbox_mode`、战报包、遥测、一键反事实、声明式 UI 协议与 `format=llm_fix`。
- [MOD_TEMPLATE_GUIDE.md](MOD_TEMPLATE_GUIDE.md) — 自定义 UI 契约、`.megumi` 包格式与补充钩子示例。

## 复现与审计
- [REPRODUCE.md](REPRODUCE.md) — 环境、全量复现命令与论文编译。
- [REPRODUCTION_AUDIT.md](REPRODUCTION_AUDIT.md) — 一致性抽检结果。
- [EXPERIMENT_TEMPLATE.md](EXPERIMENT_TEMPLATE.md) — Walsh 正交设计与实验模板。
- [MARKET.md](MARKET.md) — Market 场景与 P1 对比口径。

## Studio 工程
- [CONTRIBUTING_TEMPLATES.md](CONTRIBUTING_TEMPLATES.md) — `.megumi` Mod 投稿约定。
- [MOD_DEV_GUIDE.md](MOD_DEV_GUIDE.md) — 声明式字段字典、阶段栅栏槽位与对抗性验收契约。
- [MOD_TEMPLATE_GUIDE.md](MOD_TEMPLATE_GUIDE.md) — 本地 Mod 开发补充指南（自定义 UI / 包格式）。
- [STUDIO_DESKTOP_REPORT.md](STUDIO_DESKTOP_REPORT.md) — 桌面化完工与验收报告。
- [STUDIO_PACKAGING_REPORT.md](STUDIO_PACKAGING_REPORT.md) — 跨平台打包与发布报告。

## 学术博客
- [blog_megumi_rashomon.md](blog_megumi_rashomon.md) — 罗生门式私人记录科普。
- [blog_megumi_academic_draft.md](blog_megumi_academic_draft.md) — 学术向草稿。

### 混编与独立复核

在默认大厅展开「混编测试盒」。这里用已安装模板的原始规则，按参与人顺序编号。可以全部自动，也可以让多个座位分别等人选择。围观流会展示决策说明，私密对局请用普通体验入口。批量对照仅接受自动座位。最佳回应根据当前节点的抽样续局估值，CFR+ 在当前合法动作集上更新遗憾。批量差值按座位与同种子全求解座位的得分相减。

- 本地用 GET /api/llm/presets 和 POST /api/llm/probe 检查服务。密钥在推进请求中传入，服务端不保存。公网模式禁用外部模型和 Mod 代码。
- POST /api/seats/start 建局，POST /api/seats/advance 接受 step、auto、pause、abort。等待时按返回的参与人编号提交合法动作列表。自动对照用 POST /api/seats/batch。
- 终局下载战报。POST /api/replay/import 校验本地配置哈希并重放。POST /api/replay/counterfactual 可传 bundle、at_step 和 actions，固定其余已记录动作。若替换后原动作不再可行，分支会被拒绝。纯数据重放不加载 Python 钩子，模型说明与延迟不在重放范围内。
- 仓库根目录执行 `python -m studio.tools.audit_pack`。工具运行选定的真实回归测试并写出 `audit_pack.md`，完整回归另执行 `python -m pytest -q`。
