# MEGUMI · 多 Agent 交接实测

## 1. 核心发现

- **预警没变成修复。** Transpose 固定组第 2–5 轮连续校验失败，Profiler 第 3 轮已提示线程块可能配错，Coder 后两轮仍未修正。第 5 轮两组源码和网格相同，均用 12 个寄存器、4,224 B 共享内存，零 Spill，唯独线程块不同。
- **附带结论，反而多错 6 题。** 证据表附上游结论、置信度和理由时，15 对、21 错，隐藏三项后为 19 对、15 错。
- **成本预测更准。** 36 题标定，89 种协议盲测的 Token 排序 ρ = 0.984，串行轮数 ρ = 0.969，正确率 ρ = 0.499。事前推荐先给三段原文，按需补四段，与全文均答对 19 题，省 37.3% Token。

## 2. 关键数据对照

### RTX 4070 Ti SUPER · CUDA 12.8 · DeepSeek Flash · 5 轮

| 算子 | 协议 | 初始 ms | 最优 ms | 加速比 | 总 Token | 正确轮数 |
|---|---|---:|---:|---:|---:|---:|
| Transpose 4096² | 固定 | 0.6665 | 0.2636 | 2.53× | 6,035 | 1/5 |
| Transpose 4096² | 动态 | 0.6665 | 0.2636 | 2.53× | 3,767 | 5/5 |
| Softmax 8192×1024 | 固定 | 0.5468 | 0.1007 | 5.43× | 7,736 | 5/5 |
| Softmax 8192×1024 | 动态 | 0.5468 | 0.1093 | 5.00× | 4,554 | 5/5 |

动态协议合计省 39.6% Token，正确轮数 10/10 vs 6/10，Softmax 慢 8.5%。

```cpp
// Transpose 第 5 轮，第 3 轮预警仍未落实
block = (32, 8, 1)   // 固定组：每块只写 8 行，校验失败
block = (32, 32, 1)  // 动态组：写满 32 行，校验通过
```

### 多跳问答 · 60 题盲测

36 题、252 次原子调用（341,876 Token，约 $0.137），不逐一运行 89 种组合，按分支概率加权后[事前锁定](https://github.com/qy-777/megumi-benchmark/blob/7bf7484c6fde2ee9b57b2241fe3f8e7816801528/suites/handoff_qa/atomic/lock.json)。

1. `top3/stop/pull` 先给目录和三段原文，平均 868.44 Token，27/36 题请求核验（75%）。
2. 核验才补四段，按材料长度估计每次追加 1,243.54 Token，平均轮数 1 + 0.75 = **1.75**。
3. 60 × (868.44 + 0.75 × 1,243.54) ≈ **108,066 Token**，实测 **97,786 Token、1.72 轮**。

![89 种协议的事前预测与实测](https://raw.githubusercontent.com/qy-777/megumi-benchmark/7bf7484c6fde2ee9b57b2241fe3f8e7816801528/suites/handoff_qa/atomic/cost_scatter.svg)

| 协议 | 预测 Token | 实测 Token | Token 误差 | 预测轮数 | 实测轮数 |
|---|---:|---:|---:|---:|---:|
| `pointer/stop/stop` | 25,928 | 25,635 | +1.1% | 1.00 | 1.00 |
| `pointer/stop/audit` | 186,734 | 197,704 | -5.5% | 2.50 | 2.53 |
| `top3/stop/pull` | 108,066 | 97,786 | +10.5% | 1.75 | 1.72 |
| `top3/pull/pull` | 126,863 | 116,732 | +8.7% | 2.00 | 2.00 |
| `top6/stop/full` | 190,528 | 171,406 | +11.2% | 1.69 | 1.65 |
| `summary/stop/stop` | 219,917 | 210,512 | +4.5% | 2.00 | 2.00 |
| `schema/stop/pull` | 296,023 | 270,391 | +9.5% | 3.00 | 2.68 |
| `schema/full/full` | 384,193 | 380,545 | +1.0% | 3.00 | 3.00 |

[全部 89 种协议 CSV](https://github.com/qy-777/megumi-benchmark/blob/7bf7484c6fde2ee9b57b2241fe3f8e7816801528/suites/handoff_qa/atomic/cost_predictions.csv) · MAE / MAPE：总 Token **15,239 / 7.61%**，平均轮数 **0.058 / 2.50%**。

**结构化交接**　附上游结论、理由和置信度，15 对、21 错。<br>
隐藏三项后，19 对、15 错，**多对 4 题、少错 6 题**。

## 3. 边界说明

CUDA 动态协议由人工编写，动态组未遇到相同的初始错误，尚未证明 MEGUMI 自动选策的收益。单步 QA 分支等价于 `if-else`，仍须在多轮 CUDA 中验证。

## 4. 一键复现

```sh
# 仓库根目录运行，均无需 API Key。以下离线复算无需 GPU。
python trials/cuda_sprint/stats.py
python trials/atomic/run_offline.py --engine
python trials/factors/check_pitch.py
# trials/atomic/lock.json 事前 SHA-256
# 096e5e753905887f0a3160502838d517e5d23c44a8ffb9d963b147986e4ac892

# GPU 重测需 Windows、CuPy、WSL CUDA 12.8 和 sm_89 GPU
python trials/cuda_sprint/replay.py
python trials/cuda_sprint/timing.py
python trials/cuda_sprint/stats.py
```
