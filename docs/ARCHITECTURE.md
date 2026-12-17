# ARCHITECTURE.md — 架构契约

M3 的产品与科研共用世界编译和物理转移。旧科研程序与实验归档独立保留，新路径不加载它们。

## 1. 职责

| 层 | 目录 | 职责 |
| --- | --- | --- |
| 公共底座 | `studio/{engine,runtime,schemas}/` | 校验、编译、可行动作、信息投影、稳定随机坐标、状态转移、战报和接力 |
| 产品与创作 | `studio/{desktop,server,web,templates,packaging}/` | 本地服务、交互、调参、Mod 分发与可选存档 |
| 新科研 | `studio/benchmark/` | 实验轴、策略分配、独立检查点、多维统计和归档核验 |
| 历史科研 | `core/`、`solvers/`、`scenarios/`、`experiments/` | 已归档程序，独立复现 |

## 2. 依赖与语义

```text
desktop / web -> server -> runtime.loader -> Session -> Timeline -> engine.kernel
benchmark SDK / runner -----------^
python -m studio validate / smoke -^
```

- 公共底座不依赖产品服务或实验编排器。子局映射与回接统一在 `runtime.chain`。网页只使用 HTTP。剧本表达从模板读取。
- 私有投影在决策前完成。逐事件记录区分未发现、仅见接触、零值和具体内容。真实结算按各维度预算校验。决策附注、推理耗时与台词不参与物理指纹。
- `runtime.batch` 为静态二元世界提供向量计算。其适用范围由 `runtime.capabilities.static_batch` 判定。对拍见 `tests/test_m3_runtime.py`。动态世界走座位会话。
- 物理指纹描述已结算的演化，配置哈希标识重放输入。解析器只参与新决策，存档与实验清单额外检查代码摘要。研究归档验证不会重新调用模型。
- 桌面存档和科研检查点分库。实验输出使用新的独立目录。旧版教学 API 仅用于 `tests/toy_fixture/` 回归。

## 3. 目录树结构（已落盘）

带 ★ 的路径**保持原路径以保住 SHA-256 校验**，不得移动。

| 层 | 路径 | 说明 |
| --- | --- | --- |
| 科研底座 ★ | `core/`、`solvers/`、`scenarios/`、`experiments/`、`results/`、`reruns/`、`scripts/` | 原路径冻结，`audit_manifest.json` 中记录的哈希不得改动 |
| 产品线 | `studio/{desktop,server,web,packaging,templates}/` | MEGUMI Studio 全部软件资产统一收拢；`studio/requirements.txt`、`studio/start_desktop.cmd` |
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
