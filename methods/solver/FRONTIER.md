# 多人完美记忆博弈的按需搜索

在可信 CPython 主机上使用 megumi_solve.frontier。安装依赖和解压方式见 [总说明](../README.md)。保留 [dynamic](DYNAMIC.md) 的显式树与完整计划 API。两个模块的计划格式不同。开局私荐整份计划用 search，复核给定联合抽签用 audit。没有协调者时用 independent 检验各席独立抽签，用 pure_search 尝试寻找确定性纳什均衡。后两者不使用联合抽签装置。

~~~python
import runpy
from megumi_solve import frontier as f

demo = runpy.run_path("solver/frontier_trial.py")
game = demo["contest"](8)
trial = f.search(game, tolerance="0", limits={"seconds": 60, "cells": 500000})
if trial["status"] == "budget":
    print(trial["reason"], trial["stats"])
else:
    r = trial["result"]
    print(r["status"], r["max_gain"], r["max_arrival_gain"])
    review = f.audit(game, r["library"], r["support"])
    print(review["status"])

pairs, proposed = demo["pairs"](24)
print(f.independent(pairs, proposed, {s:["1"] for s in pairs.players})["result"]["gains"])
print(f.pure_search(pairs)["result"]["status"])
~~~

## 游戏和信息

- 传入 megumi_methods.Game 即可。沿用 0.4.0 的 _run 和 _serial_runner，要求 plans 为 all 且无自定义菜单。SDK 逐席投影、合法行动、强制行动、前史、结算和逐次回放与原建模器相同。12 席默认宿主保护不改动。固定有限案例和种子，机会与推荐独立。
- 也可给 Episodes(players, weights, run)。前两项分别为至少两位互异席名列表和非空正整数权重列表，每权重小于 2^63。可信确定性函数 run(index, choose) 从零开始执行索引为 index 的完整案例。按时间每遇一个选择就调用一次 choose(player, info, actions)，用返回的合法标签继续实际历史，最后返回按席序的整数或 Fraction 收益列表，绝对值不超过一百万。actions 为至多 4096 个无重标签的非空有序列表，席名、info、标签为 1 到 1024 字符。机会可预先列成根案例，不能在回调内另行随机。实例见 frontier_trial.py。
- 生成器负责同席 info 精确等价于获准看到的观察和此前本人信息集、行动序列。不能用隐藏真值、完整状态哈希或同轮其他席未公开行动区分信息集。每个信息集菜单顺序事先固定，不得依赖隐藏事实。每次访问都检查同席同 info 的有序菜单与上一本人信息集行动对，同一对的更早前缀由递归唯一性保证。重放前缀核对沿途各席和菜单。未访问部分、跨调用确定性、授权观察的真实性和信息是否遗漏不能靠抽查证明。生成器必须自行满足这些条件，不能吞掉回调异常。只把本席私人计划和获准视图交给本席。
- library 按席给无重复的纯计划列表。计划是稀疏字典，列出的信息集选所填非首项，其余所有点无条件选原菜单首项，包括未访问点。结果注明 default 为 first。执行时用 action(plan, view["info"], view["actions"])。重排菜单会改变该模型的默认策略、平局和搜索路径。已访点拒绝显式首项、非法标签和菜单变化。输入库中从未访问的席与信息集对数量记入 unseen_input_infos，这些例外无法复核。搜索在本可通过时标为 unseen，审计也应先检查此数。自行生成的例外均来自已访合法菜单。不要把其他游戏的表挪来使用。

## 精确检验和候选

- support、marginals、逐推荐和逐到达报告沿用 dynamic。每个正质量推荐固定整组对手计划和联合权重，逐根案例运行。遍历本人全部行动时，每次从末尾找到还有下一项的本人决策，保留此前前缀，将该项移到下一标签，重新执行游戏。此后对手按实际历史取行动。只在第一次展开各本人节点时计一次遵循到达质量，避免前缀重放重复计数。每条终局的机会与对手质量全部累到最后的本人行动序列，不乘本人行动概率。复用原逆序递推，同一信息集合并后只优化一次。输出的响应计划在有质量的所有延续上同时最优。
- search 沿用库内 SciPy/HiGHS 福利目标、完整交叉表和逐推荐扩库。verified 只表示以精确分数重验逐推荐开局增益不超过 tolerance，默认 1/10000000。另查 max_arrival_gain 和各点 arrivals。numerical、limit、unseen 均未证。没有全局福利界、离轨信念、逐步建议或序贯均衡承诺。
- pure_search 默认每席首项，也可传每席一份策略的 initial。按旧剖面求各席最佳响应，仅增益严格正的席同时更新。严格零开局与到达增益才 verified。cycle 指下一剖面与 trace 中从零起 cycle_to 那轮相同，limit 表示轮数用完。两者都未证，不排除其他纯解。任一轮可用其 library 和每席 ["1"] 交给 independent 重验。没有搜索一般独立混合均衡。

## 工作量和拒绝

外层自动调用 megumi_budget.measure，请勿再套 measure。外层 ok 只表示运算完成。预算触发返回 budget、reason、stats 且无 result。输入与回调错误、后端故障抛异常。limits 覆盖 DEFAULTS，可另设 rss_bytes。节点数指历次 episode 的全部决策调用加每条路径一项，含重复前缀。depth 为单路径决策数。steps 计 SDK 物理步。infosets 计累计不同信息集，entries 计初始例外条目加全部响应中需要回推的信息集数。responses 为累计逐推荐响应数。plans 为每席最大库长。seats、cases 计人数与根案例数。profiles 计正支持或所需联合格数的峰值，cells 至少按支持数乘席数，私荐建表另计原约束矩阵。限制和计量均为单次调用，遇超限返回最先触发的量。RSS 和时间仅协作检查，不能限制原生库工作区、长时间不返回的回调或全部中间运算。

给定 C 个根案例、S 个正支持剖面、n 席、每席至多 h 次每次 b 项选择，审计至多 C S n b^h 次完整执行，每次重跑前缀。搜索每轮另有 C N 次执行，其中 N 是各席库长之积。联合表仍硬限 N ≤ 65536，N 乘以席数加全部有序换策行数之和 ≤ 2000000。独立乘积支持硬限 65536。高维混合、长时程、稠密机会仍可能超限。纯搜索每轮 S=1，不建联合表，但仍要查所有本人偏离。
