# ARCHITECTURE.md — 架构契约

MEGUMI 是**一核双端**仓库：一套形式化底座（事件层 + 私人记录层、三层噪声核、硬资源约束）同时服务科研计算线与大众桌面软件线。本文件只定义目录职责、允许的调用方向与不可越过的红线；不描述实验结论，不解释机制。

## 1. 三条线的职责

| 线 | 目录 | 职责 | 禁止 |
| --- | --- | --- | --- |
| 公共底座 | `core/`、`solvers/`、`studio/schemas/` | 引擎语义、World IR、Policy 协议族、反事实归因、世界体检仪、GraphCFR+ 求解器 | 不得引入 UI 依赖或 SQLite 依赖 |
| 科研线 | `scenarios/`、`experiments/`、`results/`、`reruns/`、`paper/` | 64+4 Walsh 正交设计、OOS 漂移探针、归档数据、形式化规范 | 不得写 `results/`、`reruns/` 中的封存数据 |
| 产品线 | `studio/{desktop,server,web,templates,api,packaging}/` | PyWebView 壳、FastAPI + SQLite、三层分级 UI、`.megumi` Mod 生态 | 不得改写 `core/`、`solvers/` 的语义以适配 UI |
| 文档层 | `docs/` | 架构契约、复现指南、接口说明、学术博客与验收报告 | 不得改写科研归档数值 |

## 2. 允许的调用方向

```
studio/desktop/  ──HTTP 127.0.0.1──▶  studio/server/  ──▶  studio/schemas/  ──▶  core/ (只读语义)
studio/web/      ──标准本地 HTTP API──▶  studio/server/
studio/server/   ──▶  SQLite ~/.megumi_studio/megumi.db, 用户目录 worlds/ 热加载
scripts/megumi_cli.py  ──▶  studio/schemas/ + studio/templates/
scripts/run_market_suite.py ──▶  scenarios/ + experiments/ + solvers/
experiments/         ──▶  results/ (只读)、reruns/ (只写新输出)
```

契约要点：

1. **壳与内核解耦**：`studio/web/` 只通过标准本地 HTTP API 与 `studio/server/` 通信，不使用 PyWebView 私有 Bridge；`studio/desktop/` 只负责起停后台服务与开窗口。
2. **模板与前端解耦**：角色名、动作 label、剧情文本一律来自 `scenario.yaml` / `ui.yaml` 经 API 返回；前端不得硬编码具体角色名或剧情。
3. **数据与代码解耦**：`results/`、`reruns/` 是封存的实验数据与审计清单，`tests/archive_sha256.json` 存校验基准；新复现输出只写 `reruns/`。
4. **双端桥接**：`studio/schemas/` 是唯一共享 IR；科研线的场景协议不 import `studio/server/` 或 `studio/web/`，产品线的模板校验不 import `experiments/`。

## 3. 目录树结构（已落盘）

根目录只保留 `README.md`、`LICENSE`、`CITATION.cff` 三个入口文件。带 ★ 的路径**保持原路径以保住 SHA-256 校验**，不得移动。

| 层 | 路径 | 说明 |
| --- | --- | --- |
| 科研底座 ★ | `core/`、`solvers/`、`scenarios/`、`experiments/`、`results/`、`reruns/`、`scripts/` | 原路径冻结，`audit_manifest.json` 中记录的哈希不得改动 |
| 产品线 | `studio/{desktop,server,schemas,web,api,packaging,templates}/` | MEGUMI Studio 全部软件资产统一收拢；`studio/requirements.txt`、`studio/start_desktop.cmd` |
| 规范层 | `paper/MEGUMI_formal_spec{,_en,_zh}.{tex,pdf}` | 形式化转移语义、识别边界与验证不变量（中英双语） |
| 文档层 | `docs/` | 架构契约、复现指南、接口说明、学术博客与验收报告，含 `docs/README.md` 索引 |
| 测试 | `tests/` | 平铺；`tests/conftest.py` 把 `studio/` 加入 `sys.path`，保持顶层导入稳定 |
| 页面入口 | `index.html` | GitHub Pages 静态入口，指向 `paper/` 下的形式化规范 PDF |
| 用户态 Mod | `~/.megumi_studio/worlds/` | 运行时热加载目录，不入仓；根目录 `worlds/` 已移除 |

## 4. 测试分层约定（目标）

- `tests/studio/`：默认纯 CPU、秒级，CI 必过门禁；覆盖模板校验、API、Play 会话、Mod 导入导出与桌面壳 `--check`。
- `tests/research/`：以 `@pytest.mark.research` 标记，需 GPU / 全量环境；`pytest -m "not research"` 应能在 CPU 上完成默认门禁。
- 当前实际门禁：`pytest -q`、`cd studio/web && npm run build`、`cd studio/web && node check.mjs`、`python studio/desktop/app.py --check`、`python studio/packaging/build.py`。

## 5. 红线

1. 严禁修改 `core/`、`solvers/`、`scenarios/`、`experiments/`、`results/`、`reruns/` 下的任何文件。
2. 严禁覆盖或删除仓库中原有的 `.tex` 或论文 PDF；新论文产物只落在显式指定的新文件名。
3. 前端 UI 与桌面壳由产品线并行维护；文档线只改 `README.md`、`ARCHITECTURE.md` 及学术文档，不与 UI 改动交叉。
4. 归档提交哈希、主种子 `20261215` 与 `audit_manifest.json` 校验路径以 [复现指南](REPRODUCE.md) 与 [审计清单](../results/megumi_n8_t8/audit_manifest.json) 为准，文档不得估算或改写数值。
