# MEGUMI

三层噪声下的有限群体人类交互博弈<br>
Modeling Encounters as Games Under Multilayer Interference

## 新版论文 · December 2026

**[中文 PDF](paper/MEGUMI_zh.pdf) · [English PDF](paper/MEGUMI_en.pdf)**

两版共用六章结构、三幅矢量图、实验数值表与参考文献。原始记录见[审计汇总](results/MORNING_AUDIT_SUMMARY.md)、[平级竞争](results/megumi_n8_t8_ext/)与[科层组织](results/bureaucracy_n8_t16/)。封存清单记录实验当时的源码哈希。

Both editions share six sections, three diagrams, numerical tables and references. [中文 LaTeX](paper/MEGUMI_zh.tex) · [English LaTeX](paper/MEGUMI_en.tex) · [Layout](paper/preprint.tex) · [TikZ](paper/figures.tex) · [References](paper/references.md)

### 编译 · Build

在仓库根目录运行以下命令。直接编译现有 LaTeX 文件只需 Tectonic。

Run from the repository root with Tectonic installed.

```sh
cd paper
tectonic MEGUMI_zh.tex
tectonic MEGUMI_en.tex
cd ..
```

从[中文引言](paper/intro_zh_review.md)等分章稿、[英文稿](paper/edition_en.md)和原版第 2 节重新生成两版源文件与 PDF，可用[构建脚本](paper/build_edition.py)。

To regenerate both LaTeX sources and PDFs from the manuscripts and the original model definitions, run

```sh
python -m pip install pypandoc_binary==1.17
python paper/build_edition.py
```

## 原版论文 · Previous edition

| Manuscript | PDF | LaTeX |
|---|---|---|
| 中文论文 | [阅读](paper/main_zh.pdf) | [源文件](paper/main_zh.tex) |
| English paper | [Read](paper/main.pdf) | [Source](paper/main.tex) |

[论文历史版本](paper/history/README.md) · [旧版代码与实验](https://github.com/qy-777/megumi/tree/36328f5) · [MIT](LICENSE)

## Python 引擎

从完整历史编译有限博弈树。成对信道分别描述行动的发现、表达、传播和解码。给定行为策略可直接计算多维结果，也可在指定收益下使用批量 CFR+ 或 DCFR。轨迹求解器通过场景协议加载有向图、策略分组和结算规则。

The Python engine compiles full histories, evaluates fixed policies and solves batches of finite games. The included two-period example runs on CUDA, Apple MPS or CPU.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m scenarios.minimal_toy
```

- [纯引擎规范](ENGINE.md) · [场景接口](core/scenario_spec.py) · [参考插件](scenarios/megumi_n8_t8.py)
- [实验方法与自检指南](EXPERIMENT_TEMPLATE.md) · [六步编排器](experiments/templates/standard_pipeline.py)
- [N=4 实验数据](results/megumi_n4_t4/) · [N=8 实验数据](results/megumi_n8_t8/) · [N=8 审计清单](results/megumi_n8_t8/audit_manifest.json)
- [三天方案遴选实验设计](experiments/symmetric/DESIGN.md) · [结果与图表](experiments/symmetric/results/summary.md)
- [重构清单及验证记录](REFACTOR.md)
- [UI 接口与示例](API.md)
- [最小场景](scenarios/minimal_toy.py) · [实验编排](experiments/orthogonal.py)
