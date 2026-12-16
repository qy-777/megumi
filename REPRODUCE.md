# 复现指南 · REPRODUCE.md

对应 `paper/reframe/MEGUMI_reframed_zh/en.tex` 的全部数值与结论。命令均在仓库根目录执行；Windows 用 `.venv\Scripts\python.exe`，Linux / macOS 用 `.venv/bin/python`（下文统一写 `$PY`）。

### 观测核核验

保留场景参数 `content_vis`。`core.channel.with_contact` 将指定层的行扩为 $[qP,1-q]$，其中 $q$ 为该参数，最后一列为吸收符号 $\bot$。未发现为 `None`。向量轨用 `K+1` 表示未发现、`K` 表示仅知接触，读取后的零值索引为 `0`。CUDA 沿用 `(meta,value)` 的紧凑编码 `(0,4)`、`(1,4)`、`(2,0)`。虚警、确认与沉默判断属于过滤后的记录。快速路径用原随机数槽位分解抽样，保持配对对照。安装后运行 `python -m pytest -q tests/test_contact_kernel.py tests/test_pure_engine_equivalence.py`。

## 1. 环境安装

需要 Python 3.11+、CUDA 可用的 NVIDIA GPU（全量实验在 RTX 4070 Ti SUPER 16 GB 上完成，显存峰值 2.99 GB）与 `fp64` 支持的 PyTorch。

```sh
python3 -m venv .venv
$PY -m pip install --upgrade pip
$PY -m pip install -r requirements.txt
# 若 pip 装到的是 CPU 版 torch，替换为 CUDA wheel（示例）：
$PY -m pip install torch==2.9.1+cu130 --index-url https://download.pytorch.org/whl/cu130
$PY -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0))"
$PY -m unittest discover -s tests -v
```

`requirements.txt` 为 `torch>=2.2`、`numpy>=1.24`、`scipy>=1.11`、`pytest>=8`。CPU 可用于代码检查与单测；全量实验请用 CUDA。

## 2. 一键小规模全树精确核验

`(N=3,T=3,K=3)` 全支撑轨迹实现与表格式 CFR+ 对拍，200 轮迭代，1,093 节点 / 91 信息集 / 729 终局；策略与四维效用最大绝对误差 0.0（容差 1e-3）。结果写入 `reruns/megumi_n8_t8/crosscheck_details.json`，不达标会直接抛闸门错误。

```sh
$PY -m experiments.n8_crosscheck
```

## 3. 快速烟雾测试与全量复现

```sh
# 冒烟：小迭代，核验锚点健康闸门与 B–F 因子接线；输出隔离在 results/megumi_n8_t8/_fast_smoke/
$PY -m experiments.run_megumi_n8_t8 --device cuda --fast

# 全量：前置对拍 → 锚点闸门 → Suite A 双档泛化 → Suite B/C/D → Suite E/F → 双档 OOS
$PY -m experiments.run_megumi_n8_t8 --device cuda
```

全量耗时 1884.1 s（31m24s），主种子 `20261215`，每评估批 65,536 条轨迹，显存峰值 2.99 GB。输出集中在 `results/megumi_n8_t8/`：`audit_manifest.json`、`baseline_diagnostics.json`、`l32_ensemble_results.csv`、`anova_report.md`、`generalization_report.md`、各 suite 的 CSV / ANOVA、`suite_e_reduction.md`、`suite_f_calibration_bias.md`、`suite_d_copula_check.json`、`factor_wiring_check.json`。

科层场景与晨起总审计：

```sh
$PY -m experiments.run_bureaucracy_n8_t16 --stage 1
$PY -m experiments.run_bureaucracy_n8_t16 --stage 2
$PY -m experiments.overnight --through CP-3
```

## 4. 论文编译

需要 Tectonic（或等效 XeLaTeX 工具链），以及 Times New Roman 与 Fandol 字族。

```sh
cd paper/reframe
tectonic MEGUMI_reframed_zh.tex
tectonic MEGUMI_reframed_en.tex
```

两版共用 `reframe_common.tex`（双语宏）、`reframe_body.tex`（章节编排）、`body_1..6*.tex`（共享双语正文）、`reframe_figures.tex`（5 张 TikZ 图）与 `reframe_refs.tex`（参考文献）。结构与图示方案见 `paper/reframe/STRUCTURE_AND_FIGURES.md`，研究价值分析与定位见 `paper/reframe/REFRAME.md`。

## 5. 数值与审计口径

- 主种子 `20261215`；每行 10 组独立矩阵重复；正交设计分辨率 IV/V。
- 一级证据：绝对效应超过 `1e-4`，常规 / BH-FDR 校正 / Lenth 三类 p 值均 < 0.01；总平方和 < `1e-6` 判退化，不报 F/p。
- 双档全局漂移：局部 0.005–0.02、压力 0.03–0.08；单边链路退化 `[-0.08, -0.03]`；零扰动 Oracle 对齐误差 0.0。
- SHA-256 清单见 `results/megumi_n8_t8/audit_manifest.json`（15 项源码）、`results/megumi_n8_t8_ext/audit_manifest.json`（89 项产物 + 55 项源码）、`results/bureaucracy_n8_t16/audit_manifest.json`（157 项产物 + 55 项源码）。清单记录实验当时的源码哈希；后续审计修复改动过部分脚本，历史值不覆盖。
