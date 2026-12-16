# MEGUMI

**Author: Sun Wu** · [ORCID: 0009-0001-3304-3088](https://orcid.org/0009-0001-3304-3088) · [Zenodo DOI](https://doi.org/10.5281/zenodo.25272701) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25272701.svg)](https://doi.org/10.5281/zenodo.25272701)

三层噪声下的有限群体人类交互博弈<br>
Modeling Encounters as Games Under Multilayer Interference

未发现 $\varnothing$ 不进入信道。发现后，三层核输出仅知接触 $\bot$ 或可读内容（包括零向量 $\mathbf{0}$）。详见[复现指南](REPRODUCE.md)。

After detection, `content_vis` sets the readable mass of the channel row. Contact alone is distinct from both an undetected action and a readable zero.

## 研究价值重构版 · December 2026

**[中文 PDF](https://github.com/qy-777/megumi/blob/main/paper/reframe/MEGUMI_reframed_zh.pdf) · [English PDF](https://github.com/qy-777/megumi/blob/main/paper/reframe/MEGUMI_reframed_en.pdf)**

以「事件层与私人记录层可分离、且记录驱动反馈闭合」为研究主线重写的完整双语论文，按科学问题而非执行顺序组织：现象、核心概念、统一形式化模型、识别与约简边界、机制驱动的实验、局限与结论。两版共用一份双语 LaTeX 主体与 5 张矢量图。

A full bilingual rewrite organised around the research question rather than the execution order: phenomenon, event/private-record concepts, unified model, identification and reduction bounds, mechanism-driven experiments, and limits. Both editions share one bilingual LaTeX body and five vector figures.

[研究价值分析与定位](paper/reframe/REFRAME.md) · [结构重构、图示方案与研究问题清单](paper/reframe/STRUCTURE_AND_FIGURES.md) · [共享正文](paper/reframe/reframe_body.tex) · [图示源码](paper/reframe/reframe_figures.tex)

编译两版只需 Tectonic（完整说明见 [REPRODUCE.md](REPRODUCE.md)）：

```sh
cd paper/reframe
tectonic MEGUMI_reframed_zh.tex
tectonic MEGUMI_reframed_en.tex
```

## Citation and Attribution

MEGUMI was developed by Sun Wu as an independent research project. Researchers are welcome to use, reproduce, extend, and build upon MEGUMI. If this framework, its methodology, implementation, or experimental findings contribute to your research, please cite:

> Wu, S. (2026). *MEGUMI: Modeling Encounters as Games Under Multilayer Interference*. Zenodo. https://doi.org/10.5281/zenodo.25272701

The source code is released under the [MIT License](LICENSE), and the preprint is licensed under CC BY 4.0. GitHub provides a structured citation entry through [`CITATION.cff`](CITATION.cff).

The fixed archive for this release is the Git tag `v2026.12.16`, which covers the source code, paper sources and PDFs, experiment configurations, and audited result records. Earlier drafts, the previous bilingual editions and the original audit records remain available in that tag and in the Git history; the repository itself now carries only the final bilingual paper.

## 复现 · Reproduce

在仓库根目录执行（Windows 用 `.venv\Scripts\python.exe`，Linux/macOS 用 `.venv/bin/python`）。新输出写入 `reruns/`，封存数据保留在 `results/`。两套扩展场景的命令见 [复现指南](REPRODUCE.md)，抽检结果见 [复现一致性检查报告](REPRODUCTION_AUDIT.md)。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m experiments.n8_crosscheck                        # 小规模全树精确核验
.venv/bin/python -m experiments.run_megumi_n8_t8 --device cuda --fast  # 快速烟雾测试
.venv/bin/python -m experiments.run_megumi_n8_t8 --device cuda          # A–F 全量复现
```

## MEGUMI-Market

[市场信息摩擦场景与复现说明](MARKET.md) · [P1 全量精简对比报告](results/market_n8_t16_p1/FULL_COMPARISON.md) · [P1 归档与 SHA-256 清单](results/market_n8_t16_p1/) · [P0 历史产物（只读）](results/market_n8_t16/)

P1 采用 κ = 1.25 与 `risk_alert_rate`，统一预算为每配置每轮 3,276 条路径 × 360 轮。完整双语设计、25 格监管网格、约简审计、全局/单边 OOS 与 Oracle 均在该预算下完成。

## Python 引擎

从完整历史编译有限博弈树。成对信道分别描述行动的发现、表达、传播和解码。给定行为策略可直接计算多维结果，也可在指定收益下使用批量 CFR+ 或 DCFR。轨迹求解器通过场景协议加载有向图、策略分组和结算规则。

The Python engine compiles full histories, evaluates fixed policies and solves batches of finite games. The included two-period example runs on CUDA, Apple MPS or CPU.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m scenarios.minimal_toy
```

- [纯引擎规范](ENGINE.md) · [场景接口](core/scenario_spec.py) · [参考插件](scenarios/megumi_n8_t8.py)
- [实验方法与自检指南](EXPERIMENT_TEMPLATE.md) · [六步编排器](experiments/templates/standard_pipeline.py)
- [N=4 实验数据](results/megumi_n4_t4/) · [N=8 实验数据](results/megumi_n8_t8/) · [N=8 审计清单](results/megumi_n8_t8/audit_manifest.json)
- [三天方案遴选实验设计](experiments/symmetric/DESIGN.md) · [结果与图表](experiments/symmetric/results/summary.md)
- [重构清单及验证记录](REFACTOR.md)
- [UI 接口与示例](API.md)
- [最小场景](scenarios/minimal_toy.py) · [实验编排](experiments/orthogonal.py)
