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

**多跳问答 · 60 题盲测**

| 协议 | 答对 / 总题 | 答错 | 总 Token | 平均轮数 | 较全文 Token 变化 |
|---|---:|---:|---:|---:|---:|
| MEGUMI 事前推荐 | 19 / 60 | 15 | 97,786 | 1.72 | −37.3% |
| 全文直接作答 | 19 / 60 | 18 | 156,027 | 1.00 | 0.0% |
| 结构化交接（含上游结论） | 15 / 60 | 21 | 224,518 | 2.00 | +43.9% |
| 结构化交接（隐藏上游结论） | 19 / 60 | 15 | 218,895 | 2.00 | +40.3% |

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
