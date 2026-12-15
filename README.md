# MEGUMI — 三层噪声下的有限群体人类交互博弈

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25178089.svg)](https://doi.org/10.5281/zenodo.25178089)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

一套**零 UI 依赖的多主体含噪博弈仿真引擎（TypeScript）** + **交互式 2D 相变热力图与单局回放实验室（React + Vite）**，用于研究有限多元预算、三段能量场含噪信道与经验品分离机制下的策略相变边界。

> **论文、博客与在线体验**：
> - **中文理论稿**：[PDF](paper/main_zh.pdf) · [LaTeX](paper/main_zh.tex)
> - **English manuscript** · [PDF](paper/main.pdf) · [LaTeX](paper/main.tex)
> - **[论文历史版本](paper/history/README.md)** · [旧版 DOI](https://doi.org/10.5281/zenodo.25178089)
> - 本次修订涵盖公理、动态博弈和参数定标。下文的实验与在线演示沿用旧版设定。
> - **大众深度技术博客**：[BLOG_POST_MEGUMI.md](BLOG_POST_MEGUMI.md)（《如何找到属于我的加藤惠》）
> - **在线交互式 Demo（GitHub Pages）**：https://qy-777.github.io/megumi/

---

## 核心特性

1. **三段能量场 Softmax 信道**：$P(\hat{a} \mid a) = e_a \cdot M_{\text{out}}^{\text{eff}}(a) \cdot M_{\text{base}}^{\text{eff}}(a) \cdot M_{\text{in}}^{\text{eff}}(a)$，支持分渠道载波穿透 $\delta_k(a)$、方向势场偏置 $h_k$ 与状态依赖情绪疲劳核。
2. **严格零上帝视角与经验品分离**：执行期严格执行信息集白名单（只见自身动作与对手含噪观测 $\hat{a}$），事后按平滑含噪产出 $V_{\text{delivered}} = S[a][\hat{a}] \cdot V_i(a)$ 结算真实契合度。
3. **CRN 成对差分 SE 临界带**：2D 相变图自动标出统计不可区分的临界过渡带（`.`），拒绝把蒙特卡洛随机抖动包装成伪结论。
4. **交互式三图层实验室**：内置 10 个场景模板（含 8 个 V2 正交基准 + 2 个加藤惠旗舰案例），支持 `最优策略图 / 纯胜率热力图 / 被截胡率热力图` 0ms 切换、本地离线缓存与 JSON 模板自定义编辑。

---

## 快速开始

```bash
# 1. 安装依赖
npm install

# 2. 启动本地交互式相变实验室
npm run dev

# 3. 一键复现论文全部基线退化、2D 相变图与四维正交消融实验（约 60 秒）
npm run reproduce
```

---

## 项目结构

```text
src/
├── core/
│   ├── types.ts          # 广义动作三元组、三段核与状态依赖钩子类型
│   ├── channel.ts        # 能量场 Softmax 核、记忆化缓存与贝叶斯反演
│   ├── engine.ts         # 多主体对称同时博弈引擎（含 shuffleGroupIds 洗牌）
│   ├── sweeper.ts        # 1D/2D 泛化参数扫频器与 CRN 成对 SE 临界带
│   └── solver.ts         # 受限信息双求解器（人类可执行最优 & 纯粹数学最优）
├── scenarios/
│   ├── megumi_flagship.ts      # 旗舰 1：零魔法数字对称加藤惠基准
│   ├── megumi_rare_trait.ts    # 旗舰 2：Low-SNR / Flat-Affect 稀缺特质对照台
│   └── v2_orthogonal_suite.ts  # V2-1 ~ V2-8 正交审计基准套件
├── reproduce_paper.ts    # 论文组 0 / 组 1 / 组 2 一键复现入口
└── App.tsx               # 三图层交互实验室与模板编辑器
```

## 开源协议

本项目采用 [MIT License](LICENSE) 开源。
