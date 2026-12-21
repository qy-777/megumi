# 二人有限博弈的求解与复核

在预览包根目录，用独立的 Python 3.12 环境运行。

```sh
python -m pip install ./megumi_engine-2.0.0rc24.dev6-py3-none-any.whl "./megumi_solve-0.5.2-py3-none-any.whl[plans,sequence,test]"
python -I -m pytest -q solver/tests
python -I solver/compare.py core/example.py
```

只求完整计划可用 [plans]，只求行为策略可用 [sequence]。演示和全部测试需两种后端。Windows x64 实测 CPython 3.12.13、NumPy 2.5.5、SciPy 1.18.1、Nashpy 0.0.43 和 PyGambit 16.7.0。其他平台请先检查对应 Python 的 PyGambit wheel 可用性。第三方后端按需安装。Nashpy 使用 MIT 许可，SciPy 使用 BSD 三条款许可，HiGHS 使用 MIT 许可。可选 PyGambit 发行元数据为 GPL-2.0-or-later，再分发需另核许可。

## 怎么选方法

| 调用 | 适用范围 | 输出 |
| --- | --- | --- |
| solve(game, "support") | 二人一般和或零和，用 [Nashpy 支持集枚举](https://nashpy.readthedocs.io/en/stable/text-book/support-enumeration.html) 取首个通过偏离检查的混合纳什候选 | strategies 中每个角色的完整计划及概率 |
| solve(game, "lp") | 每个叶节点收益和都为零，用 Nashpy linear_program 调 SciPy 线性规划求极小极大解 | 同上 |
| sequence(game) | 同样限逐叶零和，直接从树构造共享信息集，用 [PyGambit lcp_solve](https://gambitproject.readthedocs.io/en/latest/api/pygambit.nash.lcp_solve.html) 的扩展式有理数模式求解 | behavior 按角色、信息集、动作给出条件概率，使用约分后的有理数字符串 |
| sequence(game, general_sum=True) | 二人一般和，仍用扩展式有理数 LCP，逐叶保留双方原收益 | 返回首个通过独立验算的候选 |

完整计划在开局时每方独立抽一次，持续按该计划查 view["info"]，具体见 compare.py。逐步重抽整个计划可能破坏相关性。行为策略在到达信息集时按当地分布抽动作。这里只检验事前纳什条件，不保证序贯均衡、唯一性或列出所有解。退化博弈可能找不到可接受的数值候选，这不能证明无解。若双方各一次同时行动且需要枚举全部纯策略均衡，另见 [pure](../pure/README.md)。

## 怎样读演示

发送人知道自己的类型，接收人只能看到传来的信号。原问题双方利益各自定义。演示找到一个双方都不愿单独换计划的解，两种类型都不发信，接收人在沉默时投资。低、高类型下实现收益为 (2, −2)、(2, 3)，按 1∶2 先验加权得到 (2, 4/3)。

随后只改收益函数，让发送人的收益等于接收人收益的相反数。这是另一个研究问题。两种零和路径在同一棵新树上都给出 (−4/3, 4/3)。应比较博弈值和双方偏离收益，多解时策略可以不同。演示通过 runpy 运行本地示例，请只传入可信脚本。

## 替换研究问题

按 core 接口定义 Game，分别修改 cases 中的权重和私有信息、menu 返回的可行动作、终局 payoff。相同信息集的所有历史必须提供相同顺序的动作，且本人记得之前的信息集和动作。若按隐藏真相拆分信息集，外部复核无法推断原本想隐藏什么。原始树与所有人的完整解只适合研究者保管。

```python
import json
from pathlib import Path
from megumi_methods import tree
from megumi_solve import solve, verify, sequence, verify_sequence

def analyze(game, mode):
    data = tree(game, limit=4096)
    if mode == "sequence":
        answer = sequence(data)
        check = verify_sequence
    else:
        answer = solve(data, method=mode)
        check = verify
    path = Path("analysis.json")
    path.write_text(json.dumps([data, answer], allow_nan=False), encoding="utf-8")
    data, answer = json.loads(path.read_text(encoding="utf-8"))
    return check(data, answer)
```

上述四个函数也可直接接收 Game。数据复核只需树与结果，不执行提交者的 Python。它验证给定树上的候选解，不能证明树的来源或软件身份。第三方可另从可信模型重建树比对。返回的 gains 按 players 排列，表示固定另一方时，改为最佳应对最多能多赚多少。绝对容差 1e−7，收益单位会影响容差的实际意义。

## 复核与限制

* 完整计划由每个信息集选一个合法动作构成，包含未到达的信息集。verify 用有理数重算各计划对的期望收益，按提交的浮点概率值归一化后检查单方纯计划偏离。概率质量误差上限 1e−12。每方计划上限 support 为 6、lp 为 256。双方计划数之积乘节点数至多 2,000,000，先检查再建矩阵。
* sequence 拒绝未归一输出。verify_sequence 用有理数重算条件概率和期望收益，另以 [SciPy HiGHS](https://docs.scipy.org/doc/scipy/reference/optimize.linprog-highs.html) 求双方最佳应对。每个信息集的行动序列权重之和等于前一个己方序列的权重，对手策略和机会概率进入目标系数。偏离判断含浮点运算。行为概率字符串最长 1024 字符。此路径最多 1024 节点、双方合计 128 个信息集，不展开完整计划。
* 共用限制为两名玩家、完美记忆、根深度 0、最大深度 64、最多 4096 节点。标签非空且至多 1024 字符，机会权重为小于 2⁶³ 的正整数。收益用整数或分数字符串表示，每项最多 64 字符且绝对值不超过 10⁶。树生成仍可能昂贵，这些界限不提供运行时间保证。
* 测试中后手看不到先手动作时匹配硬币的先手价值为 0，看得到时为 −1。另一个用例有 32 种先手私有信息，各有两个选择，产生 2³² 个完整计划。计划路径拒绝，扩展式仍可求解并复核。

## 在原收益上核算

`audit_behavior(data, behavior, general_sum=True)` 只调用 SciPy，不依赖 Gambit。输入是完整行为字典，需含离轨信息集。按两席的原始叶收益和机会权重分别求精确期望。给定对手策略，每个叶的机会与对手路径概率之积乘以本人收益，累加到该叶的本人末序列。HiGHS 优化实现权重，空序列质量为一，各信息集子序列质量之和等于本人的父序列质量。因此可同时更改此前和其后的本人动作。报告 values、best、gains、max_gain 和 passed。mass_error 为逐席最大条件概率和误差，非零直接拒绝。flow_error 为各自最佳响应 LP 的最大绝对等式残差，另检查非负性。`verify_sequence(data, result, general_sum=True)` 还核对申报收益和增益，并拒绝有利偏离。省略 general_sum 默认要求逐叶零和。无候选或全部未通过时抛出异常，不作无解判断。

PyGambit 16.7.0 树入口设置 rational=True、use_strategic=False。[对应源码包](https://pypi.org/project/pygambit/16.7.0/#files) 的 src/solvers/lcp/efglcp.cc 按序列与信息集构造稠密表，FillTableau 保留两席原收益。表尺寸随序列增长，求解时间还取决于有理数运算与枢轴。未保证实时完成或寻找所有均衡。见[计量与复算](../README.md)。

## 0.4.0 容差勘误

0.3.0 在行为复核时将两个收益转成浮点后相减，大基准附近可能误证。请用 0.4.0 重验。测试 threshold 在 109 个等权且彼此可见区分的第一席信息集上，每次选 a 得 999999，选 b 多得 41/400000000。全 a 真实增益严格超过 1/10000000，必须拒绝。

现在对每席保留 HiGHS 独立求最优，并按树遍历时首次遇到的本人信息集逆序处理。每个动作从对应序列的精确目标系数出发，加上后续本人信息集的最优延续。相同信息集内只取一次最大，多个后续信息集向其唯一父序列相加。机会与对手的概率已经计入系数，不会在隐藏历史之间分别取最大。返回 exact_best 和 exact_gains，按分数判定通过。best 保留 HiGHS 浮点目标。objective_error 取后端目标、返回点按精确系数复算的目标、分数最优值间最大绝对差，超过 1/10000000 或非有限输出即报错。此检验共享流系数构造，不独立验证所提交树的物理含义。完整计划法也在把增益转为展示用浮点数前比较分数阈值。对阈值相差极小的输入，不可由展示浮点数自行推断是否过检。
