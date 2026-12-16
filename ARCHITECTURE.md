# ARCHITECTURE.md — 架构契约

MEGUMI 是**一核双端**仓库：一套形式化底座（事件层 + 私人记录层、三层噪声核、硬资源约束）同时服务科研计算线与大众桌面软件线。本文件只定义目录职责、允许的调用方向与不可越过的红线；不描述实验结论，不解释机制。

## 1. 三条线的职责

| 线 | 目录 | 职责 | 禁止 |
| --- | --- | --- | --- |
| 公共底座 | `core/`、`schemas/`、`solvers/` | 引擎语义、World IR、Policy 协议族、反事实归因、世界体检仪、GraphCFR+ 求解器 | 不得引入 UI 依赖或 SQLite 依赖 |
| 科研线 | `scenarios/`、`experiments/`、`results/`、`reruns/`、`paper/`、`docs/` | 64+4 Walsh 正交设计、OOS 漂移探针、归档数据、双语论文与复现资料 | 不得写 `results/`、`reruns/` 中的封存数据 |
| 产品线 | `desktop/`、`server/`、`web/`、`templates/`、`worlds/` | PyWebView 壳、FastAPI + SQLite、三层分级 UI、`.megumi` Mod 生态 | 不得改写 `core/`、`solvers/` 的语义以适配 UI |

## 2. 允许的调用方向

```
desktop/  ──HTTP 127.0.0.1──▶  server/  ──▶  schemas/  ──▶  core/ (只读语义)
web/      ──标准本地 HTTP API──▶  server/
server/   ──▶  SQLite .megumi_data/megumi.db, worlds/ 热加载
scripts/studio/      ──▶  schemas/ + templates/ + worlds/
scripts/research/    ──▶  scenarios/ + experiments/ + solvers/
experiments/         ──▶  results/ (只读)、reruns/ (只写新输出)
```

契约要点：

1. **壳与内核解耦**：`web/` 只通过标准本地 HTTP API 与 `server/` 通信，不使用 PyWebView 私有 Bridge；`desktop/` 只负责起停后台服务与开窗口。
2. **模板与前端解耦**：角色名、动作 label、剧情文本一律来自 `scenario.yaml` / `ui.yaml` 经 API 返回；前端不得硬编码具体角色名或剧情。
3. **数据与代码解耦**：`results/`、`reruns/` 是封存的实验数据与审计清单，`tests/archive_sha256.json` 存校验基准；新复现输出只写 `reruns/`。
4. **双端桥接**：`schemas/` 是唯一共享 IR；科研线的场景协议不 import `server/` 或 `web/`，产品线的模板校验不 import `experiments/`。

## 3. 目录树目标与当前落盘映射

`README.md` 的「仓库地图」是目标结构；物理迁移尚未执行，当前落盘路径如下。带 ★ 的路径**保持原路径以保住 SHA-256 校验**，不得移动。

| 目标 | 当前落盘 | 状态 |
| --- | --- | --- |
| `paper/MEGUMI_reframed_*.pdf` | `paper/reframe/MEGUMI_reframed_*.pdf` | 目标态：论文正文从 `docs/` 独立到 `paper/` 下 |
| `paper/ENGINE.md`、`paper/REPRODUCE.md` | `ENGINE.md`、`REPRODUCE.md`（根目录） | 目标态：复现/内核规范独立于产品文档 |
| `paper/notes/` | `paper/reframe/REFRAME.md`、`STRUCTURE_AND_FIGURES.md`、`docs/blog_*.md` | 学术草稿、归因表、推导笔记 |
| ★ `core/`、`scenarios/` | 同名顶层目录 | 保持原路径 |
| `studio/{desktop,server,web}/` | `desktop/`、`server/`、`web/` | 允许「保持顶层但文档隔离」，物理收拢需同步改所有路径引用 |
| `worlds/official/`、`worlds/community/` | `templates/`（3 个官方模板）、`worlds/`（热加载 Mod） | `server/worlds.py` 的 `TEMPLATES` 常量绑定当前路径 |
| `scripts/research/`、`scripts/studio/` | `scripts/run_market_suite.py`、`scripts/megumi_cli.py` | 尚未分子目录 |
| `tests/research/`、`tests/studio/` | `tests/test_*.py` 平铺 | 尚未分子目录；`@pytest.mark.research` 标记当前未注册，仅作目标约定 |

## 4. 测试分层约定（目标）

- `tests/studio/`：默认纯 CPU、秒级，CI 必过门禁；覆盖模板校验、API、Play 会话、Mod 导入导出与桌面壳 `--check`。
- `tests/research/`：以 `@pytest.mark.research` 标记，需 GPU / 全量环境；`pytest -m "not research"` 应能在 CPU 上完成默认门禁。
- 当前实际门禁：`pytest -q`（75 passed）、`cd web && npm run build`、`cd web && node check.mjs`、`python desktop/app.py --check`。

## 5. 红线

1. 严禁修改 `core/`、`solvers/`、`scenarios/`、`experiments/`、`results/`、`reruns/` 下的任何文件。
2. 严禁覆盖或删除仓库中原有的 `.tex` 或论文 PDF；新论文产物只落在显式指定的新文件名。
3. 前端 UI 与桌面壳由产品线并行维护；文档线只改 `README.md`、`ARCHITECTURE.md` 及学术文档，不与 UI 改动交叉。
4. 归档提交哈希、主种子 `20261215` 与 `audit_manifest.json` 校验路径以 [复现指南](REPRODUCE.md) 与 [审计清单](results/megumi_n8_t8/audit_manifest.json) 为准，文档不得估算或改写数值。
