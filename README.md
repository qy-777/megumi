# MEGUMI

**Modeling Encounters as Games Under Multilayer Interference** · 三层噪声下的有限群体人类交互博弈

**Author: Sun Wu** · [ORCID: 0009-0001-3304-3088](https://orcid.org/0009-0001-3304-3088) · [Zenodo DOI](https://doi.org/10.5281/zenodo.25274331) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25274331.svg)](https://doi.org/10.5281/zenodo.25274331) · [项目源码](https://github.com/qy-777/megumi)

本页只做一件事：**分流两类人**。两条线共用同一套形式化底座，调用边界见 [ARCHITECTURE.md](ARCHITECTURE.md)。

## 左门 · 玩桌面端 / 做 Mod

不需要读论文，也不需要 GPU。Windows 在仓库根目录运行：

```sh
start_desktop.cmd               # PyWebView 原生窗口 1360×860
python desktop/app.py --check   # 只验服务健康与静态资源，不弹窗
```

| 入口 | 内容 |
| --- | --- |
| [前端说明](web/README.md) | 三层分级 UI：体验 (Play) / 简易调参 (Tune) / 究极硬核 (Pro)，以及右侧 Mod 库 |
| [Mod 投稿约定](CONTRIBUTING_TEMPLATES.md) | `.megumi` 包格式、官方内置剧本与社区投稿路径 |
| [官方剧本](templates/saekano_shuraba/scenario.yaml) · [世界仓库](worlds/) | 内置模板 + 社区 `worlds/` 热加载 |
| [桌面化完工报告](docs/STUDIO_DESKTOP_REPORT.md) | 验收门禁、启动命令、差异化动作清单与实测复盘/体检示例 |

## 右门 · 读论文 / 跑科研计算

| 入口 | 内容 |
| --- | --- |
| [中文论文 PDF](https://github.com/qy-777/megumi/blob/main/paper/reframe/MEGUMI_reframed_zh.pdf) · [English paper PDF](https://github.com/qy-777/megumi/blob/main/paper/reframe/MEGUMI_reframed_en.pdf) | 研究价值重构版双语全文 |
| [研究价值分析与定位](paper/reframe/REFRAME.md) · [结构与图示方案](paper/reframe/STRUCTURE_AND_FIGURES.md) | 论文组织、图示源码与研究问题清单 |
| [复现指南](REPRODUCE.md) · [一致性抽检](REPRODUCTION_AUDIT.md) | 编译与全量复现命令、抽检结果 |
| [引擎规范](ENGINE.md) · [实验方法](EXPERIMENT_TEMPLATE.md) · [Market 场景](MARKET.md) | 形式化语义、Walsh 正交设计与 OOS 漂移探针 |
| [P1 精简对比报告](results/market_n8_t16_p1/FULL_COMPARISON.md) · [审计清单](results/megumi_n8_t8/audit_manifest.json) | 封存数据与 SHA-256 校验入口 |

复现命令（Windows 用 `.venv\Scripts\python.exe`，Linux/macOS 用 `.venv/bin/python`）；新输出写入 `reruns/`，`results/` 保持封存只读：

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m experiments.run_megumi_n8_t8 --device cuda   # A–F 全量复现
```

## 仓库地图

目标结构与调用边界以 [ARCHITECTURE.md](ARCHITECTURE.md) 为准；`core/`、`scenarios/` 保持原路径以保住 SHA-256 校验，产品端暂保持顶层目录、仅做文档隔离。

```
megumi/
├── README.md                    # 总门户：分流两类人（本页）
├── ARCHITECTURE.md              # 架构契约：公共底座 / 科研线 / 产品线调用边界
├── paper/                       # 理论与学术表达层（当前落盘 paper/reframe/）
│   ├── MEGUMI_reframed_*.pdf    # 双语论文正文
│   ├── ENGINE.md                # 形式化数学语义与内核规范（当前在根目录）
│   ├── REPRODUCE.md             # 论文实验复现指南（当前在根目录）
│   └── notes/                   # 学术草稿、归因表、理论推导笔记
├── core/                        # 公共底座：一核双端共用（保持原路径）
├── schemas/                     # 统一 World IR、Policy 协议族、反事实归因、世界体检仪
├── scenarios/                   # 科学计算与实验层（保持原路径）
├── solvers/                     # GraphCFR+ 均衡求解器
├── experiments/                 # 64+4 Walsh 正交设计、OOS 漂移探针
├── results/ & reruns/           # 封存实验数据与审计清单
├── desktop/ + server/ + web/    # 大众桌面软件层（目标：收拢进 studio/）
├── templates/ + worlds/         # 统一世界与 Mod 仓库（目标：official/ + community/）
├── scripts/
│   ├── research/                # 重型科学计算脚本
│   └── studio/                  # 轻量模板校验/打包工具（当前 scripts/megumi_cli.py）
└── tests/
    ├── research/                # @pytest.mark.research，需 GPU / 全量环境
    └── studio/                  # 默认纯 CPU 秒跑，CI 必过门禁
```

## Citation and Attribution

MEGUMI was developed by Sun Wu as an independent research project. If the framework, its methodology, implementation, or findings contribute to your research, please cite:

> Wu, S. (2026). *MEGUMI: Modeling Encounters as Games Under Multilayer Interference*. Zenodo. https://doi.org/10.5281/zenodo.25274331

Source code is released under the [MIT License](LICENSE), and the preprint under CC BY 4.0; structured metadata is in [`CITATION.cff`](CITATION.cff). The fixed archive for this release is the Git tag `v2026.12.16`; earlier drafts and previous bilingual editions remain available in that tag and in the Git history.
