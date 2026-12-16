# MEGUMI

三层噪声下的有限群体人类交互博弈<br>
Modeling Encounters as Games Under Multilayer Interference

## 新版论文 · December 2026

**[中文 PDF](paper/MEGUMI_zh.pdf) · [English PDF](paper/MEGUMI_en.pdf)**

两版包含第 1–6 节与 11 张实证表。英文版按相同章节精编，两版共用数值表。原始记录见[审计汇总](results/MORNING_AUDIT_SUMMARY.md)、[平级竞争](results/megumi_n8_t8_ext/)与[科层组织](results/bureaucracy_n8_t16/)。封存清单记录实验当时的源码哈希，后续模板更新独立于封存结果。

The English edition follows the same six sections in condensed form. Both editions use the same numerical tables. [Build script](paper/build_edition.py) · [English manuscript](paper/edition_en.md) · [Chinese introduction](paper/intro_zh_review.md)

使用 Times New Roman、SimSun、Microsoft YaHei 字体。安装 `pypandoc_binary==1.17` 和 `typst==0.15.2` 后执行 `python paper/build_edition.py`。公式和公理取自以下原版源文件。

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
